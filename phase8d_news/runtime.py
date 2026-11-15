"""Single-attempt sidecar; never mutates or resets the original four-engine ledger."""
import argparse,fcntl,json,os,sqlite3,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from phase8d import adapters,store as base_store
from phase8d.core import canonical,digest
from phase8pre2 import market
from . import core

@contextmanager
def connect(db,readonly=False):
    c=sqlite3.connect(Path(db).resolve().as_uri()+('?mode=ro' if readonly else '?mode=rwc'),uri=True,timeout=5);c.row_factory=sqlite3.Row
    if readonly:c.execute('PRAGMA query_only=ON')
    try:yield c
    finally:c.close()

def initialize(policy):
    db=policy['db'];Path(db).parent.mkdir(parents=True,exist_ok=True)
    manifest={p.name:digest(p.read_text()) for p in Path(__file__).parent.glob('*.py')}
    contract=digest({'policy':policy,'source':manifest})
    with connect(db) as c,c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript('''CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS predictions(event TEXT PRIMARY KEY,symbol TEXT,cutoff REAL,target REAL,status TEXT,error TEXT,base_input_id TEXT,news_set_id TEXT,request_hash TEXT,request_json TEXT,reference_quote INTEGER,requested REAL,completed REAL,result_json TEXT);
        CREATE TABLE IF NOT EXISTS evaluations(event TEXT PRIMARY KEY,result_json TEXT);
        CREATE TABLE IF NOT EXISTS health(worker TEXT PRIMARY KEY,observed REAL,status TEXT);''')
        old=c.execute("SELECT value FROM settings WHERE key='contract'").fetchone()
        if old and old[0]!=contract:raise ValueError('immutable_news_sidecar_contract_changed')
        c.execute('INSERT OR IGNORE INTO settings VALUES(?,?)',('contract',contract))
        c.execute('INSERT OR IGNORE INTO settings VALUES(?,?)',('policy',canonical(policy)))
        c.execute('INSERT OR IGNORE INTO settings VALUES(?,?)',('started',str(time.time())))

def recover(db):
    with connect(db) as c,c:c.execute("UPDATE predictions SET status='unknown',error='restart_no_retry' WHERE status='started'")

def reserve(policy,event,clock=time.time):
    now=clock()
    with connect(policy['db']) as c,c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT 1 FROM predictions WHERE event=?',(event['id'],)).fetchone():return None
        status='started';error=None;req=None;f=None
        if now>event['cutoff']+60:status='unavailable';error='late_event_no_replay'
        elif not event['input_json']:
            if event['status'] not in ('unavailable','interrupted'):return None
            status='unavailable';error='base_input_unavailable'
        else:
            f=json.loads(event['input_json']);req=core.request(f,policy['model'])
            if len(canonical(req).encode())+512>16384:status='unavailable';error='input_limit'
            elif not os.environ.get('KAIROS_API_KEY'):status='unavailable';error='missing_credential'
            elif c.execute('SELECT count(*) FROM predictions WHERE requested>=?',(int(now)//86400*86400,)).fetchone()[0]>=policy['max_daily_calls']:status='unavailable';error='daily_call_limit'
            elif c.execute('SELECT count(*) FROM predictions WHERE requested>=?',(now-30*86400,)).fetchone()[0]>=policy['max_rolling30_calls']:status='unavailable';error='rolling_call_limit'
        c.execute('INSERT INTO predictions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(event['id'],event['symbol'],event['cutoff'],event['target'],status,error,f['input_id'] if f else None,f['state']['news_set_id'] if f else None,digest(req) if req else None,canonical(req) if req else None,event['reference_quote'],now if status=='started' else None,None,None))
    return req if status=='started' else None

def predict(policy,event,clock=time.time,provider=None):
    req=reserve(policy,event,clock)
    if req is None:return
    start=clock();result={'status':'error','error':None,'cost_kind':'unknown','cost_usd':None}
    try:
        if start>event['cutoff']+60:raise ValueError('late_dispatch_no_replay')
        raw=(provider or (lambda r:adapters.post('kairos',r,min(45,max(1,event['cutoff']+120-clock())))))(req)
        result.update(core.parse(raw));result['raw']=adapters.redact(raw);result['status']='ok'
        if clock()>event['cutoff']+120:result.update(status='late',error='completion_deadline')
    except adapters.ProviderError as e:result.update(error=e.code,http_status=e.http_status)
    except Exception as e:result['error']=str(e) if isinstance(e,ValueError) else 'provider_or_output_invalid'
    end=clock();result.update(requested_at=start,completed_at=end)
    with connect(policy['db']) as c,c:c.execute("UPDATE predictions SET status=?,error=?,requested=?,completed=?,result_json=? WHERE event=? AND status='started'",(result['status'],adapters.redact(result.get('error')),start,end,canonical(adapters.redact(result)),event['id']))

def evaluate(policy,clock=time.time):
    with connect(policy['db']) as c,market.connect(policy['quotes_db'],True) as prices:
        rows=c.execute("SELECT * FROM predictions WHERE status='ok' AND target+20<=? AND event NOT IN (SELECT event FROM evaluations)",(clock(),)).fetchall()
        for r in rows:
            result=json.loads(r['result_json']);ref=prices.execute('SELECT * FROM quotes WHERE id=?',(r['reference_quote'],)).fetchone();end=market.after(prices,r['symbol'],r['target']);entry=market.after(prices,r['symbol'],r['completed'])
            if entry and entry['observed']>=r['target']:entry=None
            out=core.outcome(result,ref,end,entry,policy)
            with c:c.execute('INSERT OR IGNORE INTO evaluations VALUES(?,?)',(r['event'],canonical(out)))

def cycle(policy,pool,pending):
    with connect(policy['db'],True) as c:started=float(c.execute("SELECT value FROM settings WHERE key='started'").fetchone()[0])
    with base_store.connect(policy['base_db'],True) as c:
        rows=[dict(r) for r in c.execute("SELECT * FROM events WHERE kind='live' AND cutoff>=? ORDER BY cutoff,id",(started,))]
    with connect(policy['db'],True) as c:known={r[0] for r in c.execute('SELECT event FROM predictions')}
    for r in rows:
        if r['id'] not in known and r['id'] not in pending and len(pending)<4:pending[r['id']]=pool.submit(predict,policy,r)
    for eid in list(pending):
        if pending[eid].done():pending.pop(eid).result()
    evaluate(policy)

def main():
    a=argparse.ArgumentParser();a.add_argument('--policy',required=True);a.add_argument('--env-file',required=True);args=a.parse_args()
    os.umask(0o077);policy=json.loads(Path(args.policy).read_text())
    from dotenv import dotenv_values
    key=dotenv_values(args.env_file,interpolate=False).get('KAIROS_API_KEY')
    if key:os.environ['KAIROS_API_KEY']=key
    initialize(policy);lock=open(policy['db']+'.lock','a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);recover(policy['db'])
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending={}
        while True:
            status='ok'
            try:cycle(policy,pool,pending)
            except Exception:status='cycle_failed'
            with connect(policy['db']) as c,c:c.execute('INSERT OR REPLACE INTO health VALUES(?,?,?)',('kairos_news',time.time(),status))
            time.sleep(1)
if __name__=='__main__':main()
