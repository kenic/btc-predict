import unittest,tempfile,json,os
from pathlib import Path
from unittest.mock import patch
from phase8d_news import core,runtime
from phase8d import evaluation

class NewsTests(unittest.TestCase):
    def raw(self,p):return {'model':'DMIND/Kairos','answers':{'return_distribution':{'choice':max(p,key=p.get),'probabilities':p}}}
    def test_grouped_probability_not_largest_bin(self):
        p=dict(zip(core.BINS,[.12,.12,.12,.3,.12,.12,.1]))
        r=core.parse(self.raw(p));self.assertEqual(r['decision'],'DOWN');self.assertAlmostEqual(r['p_falling'],.36)
    def test_flat_and_tie_skip(self):
        for probs in ([.05,.05,.05,.7,.05,.05,.05],[.1,.1,.1,.1,.2,.2,.2]):
            r=core.parse(self.raw(dict(zip(core.BINS,probs))))
            self.assertEqual(r['decision'],'ABSTAIN' if probs[3]==.7 else 'UP')
        p=dict(zip(core.BINS,[.2,.1,.1,.2,.1,.1,.2]))
        self.assertEqual(core.parse(self.raw(p))['decision'],'ABSTAIN')
    def test_validation_and_bounds(self):
        p=dict(zip(core.BINS,[0,0,0,1,0,0,0]));p['bin_0']=float('nan')
        with self.assertRaises(ValueError):core.parse(self.raw(p))
        self.assertEqual([core.actual_bin(x) for x in [-.0061,-.006,-.003,-.0015,0,.0015,.003,.006,.0061]],['bin_0','bin_1','bin_2','bin_2','bin_3','bin_4','bin_4','bin_5','bin_6'])
    def test_input_keeps_main_state(self):
        state={'symbol':'BTC-USD','news':[{'title':'A','summary':'B'}],'technical':{'x':2},'cutoff':1,'target_end':14401}
        req=core.request({'state':state},'DMIND/Kairos')
        self.assertTrue(all(req['state'][k]==v for k,v in state.items()));self.assertNotIn('news_text',state)
    def test_paper_matches_original_costs(self):
        a={'id':1,'bid':99,'ask':101,'observed':1};b={'id':2,'bid':104,'ask':106,'observed':5}
        for side,p in [('UP',.9),('DOWN',.1)]:self.assertEqual(core.paper(side,a,b),evaluation.paper({'probability_up':p},a,b,5,5))
    def test_deadline_and_no_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            policy={'db':str(Path(tmp)/'test.db'),'model':'DMIND/Kairos','max_daily_calls':2,'max_rolling30_calls':4}
            runtime.initialize(policy)
            e=dict(id='a',symbol='BTC-USD',cutoff=100,target=14500,status='complete',input_json=json.dumps({'input_id':'i','state':{'symbol':'BTC-USD','news_set_id':'n','news':[{'title':'t'}]}}),reference_quote=1)
            calls=[]
            with patch.dict(os.environ,{'KAIROS_API_KEY':'test'}):
                runtime.predict(policy,e,lambda:161,lambda r:calls.append(r))
                runtime.predict(policy,e,lambda:105,lambda r:calls.append(r))
            self.assertFalse(calls)
            with runtime.connect(policy['db'],True) as c:self.assertEqual(c.execute('SELECT error FROM predictions').fetchone()[0],'late_event_no_replay')
    def test_failed_call_never_retried(self):
        with tempfile.TemporaryDirectory() as tmp:
            policy={'db':str(Path(tmp)/'test.db'),'model':'DMIND/Kairos','max_daily_calls':2,'max_rolling30_calls':4}
            runtime.initialize(policy);e=dict(id='a',symbol='BTC-USD',cutoff=100,target=14500,status='complete',input_json=json.dumps({'input_id':'i','state':{'symbol':'BTC-USD','news_set_id':'n','news':[{'title':'t'}]}}),reference_quote=1)
            calls=[]
            def fail(r):calls.append(r);raise OSError('unknown')
            with patch.dict(os.environ,{'KAIROS_API_KEY':'test'}):
                runtime.predict(policy,e,lambda:105,fail);runtime.predict(policy,e,lambda:106,fail)
            self.assertEqual(len(calls),1)

    def test_full_prediction_evaluation_and_public_redaction(self):
        from phase8pre2 import market
        from phase8d_news import views
        with tempfile.TemporaryDirectory() as tmp:
            policy={'db':str(Path(tmp)/'test.db'),'quotes_db':str(Path(tmp)/'quotes.db'),'model':'DMIND/Kairos','max_daily_calls':2,'max_rolling30_calls':4,'fee_bps_per_side':5,'slippage_bps_per_side':5}
            runtime.initialize(policy);market.initialize(policy['quotes_db'])
            with market.connect(policy['quotes_db']) as c,c:
                for row in [(1,'BTC-USD',99,99.5,99,101,'{}'),(2,'BTC-USD',106,107,100,102,'{}'),(3,'BTC-USD',14500,14501,110,112,'{}')]:
                    c.execute('INSERT INTO quotes VALUES(?,?,?,?,?,?,?)',row)
            e=dict(id='a',symbol='BTC-USD',cutoff=100,target=14500,status='complete',input_json=json.dumps({'input_id':'i','state':{'symbol':'BTC-USD','news_set_id':'n','news':[{'title':'t'}]}}),reference_quote=1)
            raw=self.raw(dict(zip(core.BINS,[.01,.01,.01,.07,.3,.3,.3])));raw['private_marker']='not_public'
            with patch.dict(os.environ,{'KAIROS_API_KEY':'test'}):runtime.predict(policy,e,lambda:105,lambda req:raw)
            runtime.evaluate(policy,lambda:14521)
            with runtime.connect(policy['db'],True) as c:
                o=json.loads(c.execute('SELECT result_json FROM evaluations').fetchone()[0]);self.assertEqual(o['status'],'ok');self.assertEqual(o['direction_correct'],1);self.assertEqual(o['paper']['entry_quote_id'],2)
            public=views.report(policy['db'],[],'BTC-USD');self.assertEqual(public['valid_predictions'],1);self.assertNotIn('not_public',json.dumps(public));self.assertNotIn('request_json',json.dumps(public))
