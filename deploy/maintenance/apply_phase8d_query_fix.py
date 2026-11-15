"""Audited, output-equivalent query repair; preserve all experiment records."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path('/opt/btc-phase8d')
sys.path.insert(0, str(ROOT))
from phase8d import core, store

policy = json.loads((ROOT/'phase8d.policy.json').read_text())
source = ROOT/'news/store.py'
candidate = Path('/tmp/phase8d-news-store-optimized.py')
old = source.read_bytes()
new = candidate.read_bytes()
expected = b"runs = c.execute('SELECT * FROM runs WHERE feed_id=? AND started_at<=? ORDER BY started_at,id',"
replacement = b"runs = c.execute('''SELECT id,started_at,available_at,status,source_json,interval_seconds,\n                entries,rejected,duplicates,http_status,error FROM runs\n                WHERE feed_id=? AND started_at<=? ORDER BY started_at,id''',"
assert old.count(expected) == 1 and old.replace(expected, replacement) == new
assert json.loads(Path('/tmp/phase8d-query-equivalence.json').read_text())['exact_equal'] is True
manifest = core.source_manifest()
old_contract = core.digest({'config':policy, 'sources':manifest})
manifest['news/store.py'] = hashlib.sha256(new).hexdigest()
new_contract = core.digest({'config':policy, 'sources':manifest})
backup = ROOT/'maintenance-20261115-query-fix'
backup.mkdir(mode=0o700, exist_ok=False)
(backup/'store.py').write_bytes(old)
(backup/'manifest-before.json').write_text(core.canonical(core.source_manifest()))
(backup/'equivalence.json').write_bytes(Path('/tmp/phase8d-query-equivalence.json').read_bytes())
import sqlite3
with store.connect(policy['db']) as c:
    assert c.execute("SELECT value FROM settings WHERE key='contract'").fetchone()[0] == old_contract
    with sqlite3.connect(backup/'events.sqlite3') as b:c.backup(b)
    temporary=source.with_suffix('.py.query-fix')
    temporary.write_bytes(new)
    os.replace(temporary, source)
    try:
        with c:
            c.execute('CREATE TABLE IF NOT EXISTS maintenance_log(applied REAL, reason TEXT, old_contract TEXT, new_contract TEXT, manifest_json TEXT)')
            c.execute('INSERT INTO maintenance_log VALUES(?,?,?,?,?)',(time.time(),'Equivalent news health projection; indexed archive queries; forecasts/config/records unchanged',old_contract,new_contract,core.canonical(manifest)))
            c.execute("UPDATE settings SET value=? WHERE key='contract' AND value=?",(new_contract,old_contract))
    except BaseException:
        source.write_bytes(old)
        raise
print('Audited query repair applied; previous source, contract, database preserved')
