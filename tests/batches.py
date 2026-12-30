"""HTTP state-machine checks. The injected runner is a test double, never simulator evidence."""
import json
import sys
import threading
import time
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server


def invoke(route='',payload=None,expected=200,origin=None):
    raw=None if payload is None else json.dumps(payload).encode()
    req=Request(base+'/api/'+route,data=raw,headers={'Content-Type':'application/json','Origin':origin or base})
    try:
        response=urlopen(req,timeout=10)
    except HTTPError as ex:
        response=ex
    with response as res:
        result=json.load(res)
        assert res.status==expected,(route,result,res.status,expected)
        return result


def wait_for(batch,terminal):
    for _ in range(100):
        r=invoke('batches/'+batch)
        if r['status']==terminal and not server.LOCK.locked():
            return r
        time.sleep(0.05)
    raise AssertionError(r)


def entry(name,fault=False):
    return dict(id=name,fault=fault)


def plan(*entries,purpose='regression'):
    return dict(purpose=purpose,entries=entries)


def stub(project,fault,expected_commit):
    assert len(expected_commit)==40
    if project=='uvm-async':
        raise RuntimeError('synthetic checker failure')
    if project=='uvm-spi':
        started.set()
        assert release.wait(10)
    return dict(output='TEST DOUBLE ONLY')


def launch(path):
    srv=server.make_server(0,path,runner=stub)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    return srv,'http://127.0.0.1:'+str(srv.server_port)


def close(s):
    s.shutdown()
    s.server_close()


started,release=threading.Event(),threading.Event()
with tempfile.TemporaryDirectory() as directory:
    srv,base=launch(directory)
    a,b=entry('pwm'),entry('pwm',True)
    try:
        assert invoke('batches')==[]
        invoke('batches',plan(a),403,'http://example.org')
        for invalid in (plan(),plan(a,a),plan(a,purpose='closure'),plan(entry('uvm-bridge'),purpose='closure'),
                        plan(entry('lfsr',True)),plan(dict(a,command='bad')),plan(entry('../run')),
                        plan(entry('pwm',1)),plan(entry([],False)),None):
            invoke('batches',invalid if invalid else {},400)
        invoke('batches/'+'0'*16,None,404)
        record=invoke('batches',plan(a,entry('uvm-async'),b),202)
        r=wait_for(record['id'],'failed')
        assert [j['status'] for j in r['jobs']]==['passed','failed','detected']
        assert 'synthetic' in r['jobs'][1]['output']
        assert r['jobs'][-1]['command'].endswith(' --fault')
        summary=invoke('batches')[0]
        assert summary['total']==3 and summary['passed']==summary['failed']==summary['detected']==1
        print('PASS invalid input, failure isolation, counts, and expected-fault separation')
        record=invoke('batches',plan(entry('uvm-spi'),a,b),202)
        assert started.wait(3)
        invoke('batches',plan(a),409)
        invoke('run',a,409)
        invoke('wave',dict(write='0'*12,read='1'*12),409)
        path='batches/'+record['id']
        invoke(path+'/stop',{},403,'http://example.org')
        assert invoke(path+'/stop',{})['status']=='stopping'
        release.set()
        r=wait_for(record['id'],'stopped')
        assert [j['status'] for j in r['jobs']]==['passed','skipped','skipped']
        print('PASS mutual exclusion, same-origin stop, finish running job, skip pending jobs')
    finally:
        release.set()
        close(srv)
    path=Path(directory)/'batches.json'
    saved=json.loads(path.read_text('utf-8'))
    saved[0]['status']='running'
    saved[0]['jobs'][1]['status']='running'
    saved[0]['jobs'][2]['status']='queued'
    path.write_text(json.dumps(saved),encoding='utf-8')
    srv,base=launch(directory)
    try:
        summary=invoke('batches')
        assert summary[0]['status']=='interrupted' and summary[0]['interrupted']==summary[0]['skipped']==1
        assert summary[1]['status']=='failed'
        fresh=invoke('batches',plan(a),202)
        assert wait_for(fresh['id'],'complete')['jobs'][0]['status']=='passed'
        print('PASS history restoration and interrupted work stays incomplete after restart')
    finally:
        close(srv)
for bad in ['BRIDGE_TRACE n=2 write=1 addr=00000000 wait=2 err=1','BRIDGE_TRACE invalid']:
    try:
        server.parse_trace(bad)
    except ValueError:
        pass
    else:
        raise AssertionError('Corrupted evidence accepted')
print('PASS malformed and discontinuous samples rejected')
