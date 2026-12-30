"""Independently enumerate exercise domains. --live tests native randomization via HTTP."""
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import argparse,json,re,sys,tempfile,threading

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import server
from labs.constraints import run as lab


def post(endpoint,payload,status=200,origin=None):
    req=Request(base+'/api/constraints'+endpoint,data=json.dumps(payload).encode(),
                headers={'Content-Type':'application/json','Origin':origin or base})
    try:
        resp=urlopen(req,timeout=300)
    except HTTPError as err:
        resp=err
    with resp:
        data=json.load(resp)
        assert resp.status==status,(resp.status,status,data.get('error'))
        return data


def tests(live):
    variants={
      'addr-set':"// 同一个集合\naddr inside {8'h10, 20, 24, 28};",
      'byte-range':"len > 0; len <= 4; addr + len <= 16; wr != 0 -> len < 3;",
      'timer-mask':"wr == 0 -> strb == 0;\nwr == 1 -> (reg_id == 0 && strb > 0) || (reg_id inside {2,3} && strb == 1);",
      'fifo-legal':"used inside {[0:4]}; rd + wr >= 1; rd == 1 -> used > 0; wr == 1 -> used < 4;"
    }
    assert set(variants)==set(lab.CASES)
    corrupted=0
    for name,code in variants.items():
        ex=lab.CASES[name]
        req=dict(id=name,code=code,seed=37)
        reference=post('/archive',dict(id=name,kind='reference'))
        start=post('/archive',dict(id=name,kind='starter'))
        check=post('/preview',req)
        assert check['allowed']==reference['target']==reference['allowed'] and check['exact'] and 'seen' not in check
        assert not start['exact'] and reference['passed']
        assert not start['draws'] if name=='fifo-legal' else len(start['draws'])==lab.SAMPLES
        assert check['sha']!=reference['sha']
        for r in (reference,start):
            log=r['log']
            changes=[('SHA256 ','SHA256 0'),('xsim v2023.2','xsim v2022.1'),
                     ('EXIT 0','EXIT 1'),('run -all\n','run -all\nERROR: mismatch\n'),
                     ('DOMAIN bits=','DOMAIN bits=1'),('END domain=','END domain=0'),
                     ('-sv_seed 7','-sv_seed 3'),('Exiting xsim','Halted xsim'),
                     ('$finish called','FAIL called'),('Built simulation snapshot sim','no build'),
                     ('END domain=','DRAW n=1 key=0\nEND domain=')]
            if r['draws']:changes.extend([('DRAW n=1 ','DRAW n=0 '),('DRAW n=2 key=','DRAW n=2 key=999')])
            else:changes.extend([('MISS n=1','MISS n=2'),('WARNING:','Warning:')])
            if r['supplement'] is not None:changes.append(('TARGET key=','TARGET key=9'))
            for before,after in changes:
                altered=log.replace(before,after,1)
                assert altered!=log
                try: lab.verify(r,altered)
                except RuntimeError:corrupted+=1
                else:raise AssertionError((name,before))
        if live:
            key=check['allowed'][-1]
            run=post('',dict(req,pick=key))
            assert run['passed'] and run['supplement']==key and len(run['draws'])==16
            assert set(run['after'])==set(run['target'])-set(run['seen'])-{key}
            print('PASS XSim alternate',name,'seed',req['seed'],'random unique',len(run['seen']),'chosen',key,flush=True)
    print('PASS rejected',corrupted,'altered transcript checks')
    p=dict(id='addr-set',code="addr == 0;",seed=11)
    for invalid in ('','addr = 1;', 'addr == -1;', 'abc == 7;', 'addr < 15', 'addr[8]==0;',
                    'addr[1:2] == 1;', "addr == 1'b11;", 'addr == 12; endclass', 'addr==0; $finish;',
                    'addr inside {[4:1]};','// comment only', 'addr==1; '*13, 'addr<8;\x00',
                    'addr[0] == x;', '('*10+'addr==4'+')'*10+';', 'addr==1; /* code */',
                    '1'*721, 'addr ? 1 : 0;', 'addr<4 -> addr<2 -> addr==0;',1,{},[]):
        post('/preview',dict(p,code=invalid),400)
    for obj in [None,[],{},dict(p,id='missing'),dict(p,id=1),dict(p,seed=True),dict(p,seed=0),
                dict(p,seed=1000000),dict(p,pick=True),dict(p,pick=1),dict(p,source='other.sv')]:
        post('',obj,400)
    post('/archive',dict(id='addr-set',kind='../'),400)
    post('/preview',p,403,origin='http://example.invalid')
    server.LOCK.acquire()
    try:
        post('',p,409)
        assert post('/preview',p)['allowed']==[0]
        assert post('/archive',{'id':'addr-set','kind':'reference'})['passed']
    finally:server.LOCK.release()
    print('PASS grammar, malformed payloads, origin, busy lock and offline access')
    ex=lab.CASES['addr-set']
    for i,text in enumerate([ex['reference']]+[row[1] for row in ex['examples']]):
        q=post('/preview',dict(p,code=text))
        assert q['allowed']==[[16,20,24,28],[28],[]][i]
    assert q['conflict']==[1,3]
    assert q['rejects'][28]==[3] and 0 not in q['conflict']
    assert post('/preview',dict(p,code='!(addr != 1);'))['allowed']==[1]
    print('PASS original lesson range, single legal value and irreducible conflict')
    if live:
        unsat=post('',dict(p,code=ex['examples'][1][1]))
        assert not unsat['passed'] and not unsat['seen'] and not unsat['draws'] and 'MISS n=1 ok=0' in unsat['log']
        r1=post('',dict(p,code=ex['reference']))
        r2=post('',dict(p,code=ex['reference']))
        assert r1['draws']==r2['draws'] and r1['sha']==r2['sha']
        print('PASS real no-solution guard, XSim seed 11 replayed exactly',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true')
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        srv=server.make_server(0,Path(tmp))
        base=f'http://127.0.0.1:{srv.server_port}'
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        try: tests(args.live)
        finally:
            srv.shutdown()
            srv.server_close()
