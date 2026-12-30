"""Exercise preview, archive, and real cross coverage over an ephemeral HTTP service."""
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
    req=Request(base+'/api/bins'+endpoint,data=json.dumps(payload).encode(),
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
    for c in server.bins.catalog():
        for mode in ('starter','reference'):
            a=send('/archive',dict(id=c['id'],kind=mode))
            p=send('/preview',dict(id=c['id'],settings=c[mode]))
            assert a['mode']==mode and a['passed']==p['correct']==(mode=='reference')
            assert p['sha']==a['sha'] and 'log' not in p
            for x,y in zip(a['rows'],p['rows']):
                assert y['counts']==x['counts'] and x['proof'] and 'proof' not in y
    print('PASS four offline previews, eight archives and step counts')
    for name,opts in [
        ('bin-gate',{'gate':['en','en']}),('bin-gate',{'gate':['$finish']}),
        ('bin-gate',{'gate':[{}]}),('bin-space',{'accepted':0,'before':True,'omit':[]}),
        ('bin-space',{'accepted':True,'before':True,'omit':[True]}),
        ('bin-twice',dict(least=2,steps='000')),('bin-twice',dict(least=1,steps='0'*11+'9')),
        ('bin-waits',dict(cut=8,more=[])),('bin-waits',dict(cut=2,more=['ghost'])),
        ('bin-waits',dict(cut=True,more=[])),('bin-waits',dict(cut=2,more=[],cmd='x'))]:
        for url in ('/preview',''):send(url,dict(id=name,settings=opts),400)
    for url in ('/preview','/archive',''):send(url,{},403,'http://example.invalid')
    with server.LOCK:
        send('',dict(id='bin-gate',settings={'gate':[]}),409)
    print('PASS 22 invalid input checks, separate origins and busy simulation')
    import itertools
    cases=[]
    for n in range(8):
        for extras in itertools.combinations(server.bins.EXTRAS,n):
            p=server.bins.preview(dict(id='bin-waits',settings=dict(cut=3,more=list(extras))))
            if p['correct']:cases.append(extras)
    assert len(cases)==2 and all(len(x)==4 for x in cases)
    print('PASS all 128 supplement sets, precisely 2 minimal solutions')
    if not live:return
    for key,s,expect,picks,hit,total in [
        ('bin-gate',dict(gate=['en','ready']),False,2,2,4),
        ('bin-space',dict(accepted=True,before=False,omit=[5,0]),False,10,2,4),
        ('bin-twice',dict(least=2,steps='222212111120'),True,11,4,4),
        ('bin-twice',dict(least=2,steps='0'*12),False,0,0,4),
        ('bin-waits',dict(cut=3,more=list(cases[1])),True,38,12,12)]:
        req=dict(id=key,settings=s)
        p=send('/preview',req)
        assert (p['correct'],p['samples'],p['hits'],p['total'])==(expect,picks,hit,total),(key,p['counts'])
        r=send('',req)
        assert r['mode']=='live' and r['passed']==expect and r['sha']==p['sha']
        assert r['counts']==p['counts'] and 'XSim' in p['source']
        print('PASS XSim',key,picks,'samples,',hit,'of',total,'target met',expect,flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--live',action='store_true')
    with tempfile.TemporaryDirectory() as tmp:
        srv=server.make_server(0,Path(tmp))
        base='http://127.0.0.1:'+str(srv.server_port)
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        try:test(ap.parse_args().live)
        finally:srv.shutdown();srv.server_close()
