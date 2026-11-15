"""Allowlisted read-only report; seven-bin scores never masquerade as binary Brier."""
import json,time
from pathlib import Path
from html import escape
from .runtime import connect
from phase8d import evaluation
from phase8d.core import ENGINES
from ui import card,styled_table

NAMES={'gpt6_astra':'GPT-6 Astra','claude_fable':'Claude Fable','jev':'Jev','kairos':'Kairos General','kairos_news':'Kairos News（7区分）'}

def report(path,base_records,symbol):
    if not Path(path).exists():return {'status':'not_started','records':[],'comparison':{}}
    with connect(path,True) as c:
        c.execute('BEGIN')
        rows=[dict(r) for r in c.execute('SELECT * FROM predictions ORDER BY cutoff,event')]
        outs={r['event']:json.loads(r['result_json']) for r in c.execute('SELECT * FROM evaluations')}
        health=[dict(r) for r in c.execute('SELECT * FROM health')]
        started=float(c.execute("SELECT value FROM settings WHERE key='started'").fetchone()[0])
    public=[];lookup={r['id']:r for r in base_records};paired=[]
    for r in rows:
        if r['symbol']!=symbol:continue
        raw=json.loads(r['result_json']) if r['result_json'] else {}
        item={k:r[k] for k in ('event','symbol','cutoff','target','status','error','base_input_id','news_set_id','requested','completed')}
        item.update({k:raw.get(k) for k in ('decision','probabilities','p_rising','p_falling','p_flat')});item['evaluation']=outs.get(r['event']);public.append(item)
        b=lookup.get(r['event']);o=item['evaluation']
        if r['status']=='ok' and o and o['status']=='ok' and b and b.get('evaluation') and b['evaluation']['status']=='ok' and all(b['calls'].get(e,{}).get('status')=='ok' for e in ENGINES) and b['input_id']==r['base_input_id'] and b['news_set_id']==r['news_set_id'] and b['evaluation']['reference_quote_id']==o['reference_quote_id'] and b['evaluation']['end_quote_id']==o['end_quote_id']:
            paired.append((b,item))
    comparison={}
    for e in (*ENGINES,'kairos_news'):
        judged=correct=trades=unavailable=0;total=0;positions=[]
        for b,n in paired:
            if e=='kairos_news':action=n['decision'];p=n['evaluation']['paper'];completed=n['completed']
            else:
                action=evaluation.decision(b['calls'][e]['probability_up']);p=b['evaluation']['engines'].get(e,{});completed=b['calls'][e]['completed_at']
            if action!='ABSTAIN':
                judged+=1;correct+=int((action=='UP')==bool(b['evaluation']['price_up']))
                positions.append((p.get('entry_at',completed),b['id'],b['target'],p))
            if p.get('status')=='executed':trades+=1;total+=p['net_return']
            elif action!='ABSTAIN':unavailable+=1
        busy=0;portfolio=0;portfolio_n=0;portfolio_unavailable=0
        for at,eid,target,p in sorted(positions,key=lambda r:(r[0],r[1])):
            if at<busy:continue
            busy=p.get('exit_at',target+15)
            if p.get('status')=='executed':portfolio+=p['net_return'];portfolio_n+=1
            else:portfolio_unavailable+=1
        comparison[e]=dict(n=len(paired),judged=judged,accuracy=correct/judged if judged else None,abstentions=len(paired)-judged,trades=trades,net_usd=total*1000,unavailable=unavailable,portfolio_n=portfolio_n,portfolio_usd=portfolio*1000,portfolio_unavailable=portfolio_unavailable)
    for h in health:h['stale']=time.time()-h['observed']>30
    return dict(status='ok',started=started,health=health,records=public[-100:][::-1],comparison=comparison,events=len(public),valid_predictions=sum(r['status']=='ok' for r in public),paired_count=len(paired),bin_brier_mean=sum(n['evaluation']['bin_brier'] for _,n in paired)/len(paired) if paired else None)

def render(d,stamp):
    if d['status']=='not_started':return ''
    if d['status']!='ok':return card('Kairos News', '<p>追加比較のデータを現在取得できません。</p>')
    rows=[]
    for e,r in d['comparison'].items():rows.append([NAMES[e],r['n'],r['judged'],'—' if r['accuracy'] is None else f"{r['accuracy']:.1%}",r['abstentions'],f"${r['net_usd']:.2f}",r['portfolio_n'],f"${r['portfolio_usd']:.2f}",r['unavailable']])
    body='<p>Kairos Newsは同じニュース・指標を使う7区分質問です。専用モデルやnews_returnプロファイルではありません。上昇3区分・下落3区分の確率を合計し、横ばい（−0.15%超〜＋0.15%未満）が最大、または同率なら見送ります。</p>'
    body+=f'<p>追加開始：{stamp(d["started"])}。新方式開始後、5方式すべてで入力・評価価格が一致したイベントだけを比較します。1取引1,000ドル、既存と同じコスト。過去の予測は再実行しません。</p>'
    body+=styled_table(['方式','共通評価数','判断数','的中率','見送り数','損益合計','重複保有なし取引数','重複保有なし損益','価格不足'],rows)
    body+='<p>上昇区分の確率合計は「少しでも上がる確率」と異なるため、既存の二値Brier・LogLossには混ぜません。</p>'
    body+=styled_table(['処理','状態','最終更新'],[[h['worker'],'更新遅延' if h['stale'] else h['status'],stamp(h['observed'])] for h in d['health']])
    recent=[]
    for r in d['records'][:15]:
        o=r.get('evaluation');p=o.get('paper',{}) if o else {}
        result='未評価' if not o else '価格不足' if o['status']!='ok' else '見送り' if r['decision']=='ABSTAIN' else '的中' if o['direction_correct'] else '外れ'
        probs=' / '.join('—' if r[k] is None else f'{r[k]:.1%}' for k in ('p_falling','p_flat','p_rising'))
        recent.append([stamp(r['cutoff']),escape(r['status']),probs,{'UP':'上昇','DOWN':'下落','ABSTAIN':'見送り'}.get(r['decision'],'—'),result,f"${p['net_return']*1000:.2f}" if p.get('status')=='executed' else '—',escape(r.get('error') or '')])
    body+=styled_table(['受信時刻','応答','下落 / 横ばい / 上昇','判断','評価','仮想損益','理由'],recent)
    return card('追加比較：Kairos News（7区分）',body)
