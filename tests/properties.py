"""Exercise preview, archive, and both compiled RTL variants over an ephemeral HTTP service."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import threading
from urllib.error import HTTPError
from urllib.request import Request,urlopen

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server


def send(endpoint,payload,status=200,origin=None):
    req=Request(base+'/api/properties'+endpoint,data=json.dumps(payload).encode(),
                headers={'Content-Type':'application/json','Origin':origin or base})
    try:
        reply=urlopen(req,timeout=190)
    except HTTPError as e:
        reply=e
    with reply:
        obj=json.load(reply)
        assert reply.status==status,(reply.status,obj.get('error'))
        return obj


def test(live):
    plans={
        'no-entry':("(ready==0 && valid == 1) |-> (take == 1'b0);",3,8,2,12,5),
        'keep-word':('valid && !ready |=> src == $past(src) && data == $past(data) && valid;',4,64,2,12,5),
        'flush-run':('!(mv || sr) && sv |=> !ml && mv',257,256,32,265,258),
        'idle-count':('!sr || !sv |=> samples == $past(samples)',257,32,8,265,258)
    }
    for name,(code,tick,total,wrong,good,bad) in plans.items():
        req={'id':name,'code':code}
        pre=send('/preview',req)
        assert pre['mode']=='preview' and not pre['passed'] and 'log' not in pre
        assert pre['matrix']['size']==total and not pre['matrix']['different']
        for mode in ('starter','reference'):
            r=send('/archive',dict(id=name,kind=mode))
            assert r['mode']==mode and r['passed']==(mode=='reference')
            assert r['matrix']['different']==(0 if mode=='reference' else wrong)
            assert [len(item['rows']) for item in r['pair']]==[good,bad]
            for item in r['pair']:
                for row in item['rows']:
                    assert r['log'].splitlines()[row['line']-1]==row['trace']
                for a in item['checks']:
                    raw=r['log'].splitlines()
                    assert f"Started: {a['start']*10+15} ns" in raw[a['stamp']-1]
                    assert raw[a['line']-1]==('HIT' if a['passed'] else 'FAIL')+f" tick={a['end']} ns={a['end']*10+15}"
        assert r['pair'][0]['fails']==[] and r['pair'][1]['fails']==[tick]
        if live:
            x=send('',req)
            assert x['passed'] and x['mode']=='live' and x['pair']==r['pair'] and x['sha']!=r['sha']
            print('PASS XSim original + modified',name,good+bad,'ticks, failure',tick,flush=True)
    for code in (None,False,1,{},[],'','!x |-> valid','valid |-> 0; $finish;','valid /* test */ |-> 1;',
                 'ready |-> ready |=> valid','valid |=> $stable(clk)','valid |-> $stable(data)',
                 'valid |=> data == $past(src)','valid |=> samples == $past(samples)','valid |-> !',
                 'valid |=> #1 valid', 'valid === 0 |=> ready','a'*321,'('*9+'ready'+')'*9+' |-> 1',
                 'valid |-> '+('! '*81)+'valid'):
        send('',dict(id='keep-word',code=code),400)
    for req in ([],None,{},dict(id='other',code='1 |-> 1'),dict(id='keep-word',code='1 |-> 1',path='bad')):
        send('',req,400)
    send('/archive',dict(id='keep-word',kind='live'),400)
    send('/preview',{},403,origin='http://example.invalid')
    send('',{},403,origin='http://example.invalid')
    req=dict(id='keep-word',code='valid && !ready |=> valid && $stable(data)')
    with server.LOCK:
        send('',req,409)
        dat=send('/preview',req)
        assert dat['matrix']['counts']['weak']==2
        assert all(e['following']['eq_src']==0 and e['following']['eq_data']==1 for e in dat['matrix']['examples'])
        shown=send('/archive',dict(id='keep-word',kind='starter'))
        assert shown['observed'] and not shown['passed']
    print('PASS bounded grammar, unsupported inputs, origin, concurrency, source-only counterexamples',flush=True)
    if live:
        silent=send('',dict(id='keep-word',code='valid && !valid |=> valid'))
        assert not silent['passed'] and all(not r['checks'] for r in silent['pair'])
        wrong=send('',dict(id='no-entry',code='valid && !ready |=> !take'))
        assert not wrong['passed'] and wrong['matrix']['counts']['timing']>0
        print('PASS real vacuity and timing error controls',flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--live',action='store_true')
    with tempfile.TemporaryDirectory() as tmp:
        srv=server.make_server(0,Path(tmp))
        base='http://127.0.0.1:'+str(srv.server_port)
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        try:test(ap.parse_args().live)
        finally:srv.shutdown();srv.server_close()
