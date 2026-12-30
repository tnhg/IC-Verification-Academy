"""Exercise the same HTTP endpoints as the student UI on an isolated loopback port."""
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import sys, time, json, threading, argparse
from datetime import datetime

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


def post(endpoint, payload):
    req = Request(base + endpoint, data=json.dumps(payload).encode(),
                  headers={"Content-Type":"application/json", "Origin":base})
    try:
        with urlopen(req,timeout=1860 if payload.get('id')=='credit' else 1260 if payload.get('id')=='nmea' else 720) as res:
            return json.load(res)
    except HTTPError as exc:
        raise AssertionError(exc.read().decode()) from exc


def check_wave():
    for w, r in [('111110101010','000011011111'),('101100000100','111011110001'),
                 ('111111110000','000111111110'),('000000000000','111111111111'),
                 ('111111100000','000000100000'),('111111000000','000000100000')]:
        q, out = [], 0
        rows = post('/api/wave',dict(write=w, read=r))['rows']
        assert len(rows)==12,rows
        for i,(j,used,actual) in enumerate(rows):
            can_write = len(q)<4
            if r[i]=='1' and q:
                out = q.pop(0)
            if w[i]=='1' and can_write:
                q.append(i+1)
            assert (i+1,len(q),out)==(j,used,actual)
        print('PASS waveform', w, r, flush=True)


def check_run(project, fault):
    name = project['id']
    start = time.perf_counter()
    output = post('/api/run',dict(id=name, fault=fault))['output']
    assert ('DETECTED' if fault else 'PASS') in output,output
    print(name, 'DETECTED' if fault else 'PASS', round(time.perf_counter()-start,1), 's', flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('ids', nargs='*')
    args=parser.parse_args()
    data = server.library()[0]
    groups = {'sv-exercises':[e for e in data['exercises'] if e['runner']=='exercises'],
              **{k:[e for e in data['exercises'] if e['runner']==k] for k in ('ralreset','reporting','seqflow','objects','broadcast','configlab','randomlab','eventlab','tlmlab','factorylab','drainlab','bytelab','locklab','packlab','taplab','barrierlab','fieldlab','vseqlab')},
              **{k:data[k] for k in (*server.DRILLS,'closure')}}
    entries = data['projects'] + [item for items in groups.values() for item in items]
    valid = {'wave', *groups}|{x['id'] for x in entries}
    if set(args.ids)-valid:
        raise SystemExit('Unknown targets: '+str(set(args.ids)-valid))
    for name,items in groups.items():
        if name in args.ids:
            args.ids.extend(e['id'] for e in items)
    print('Started',datetime.now().astimezone().isoformat(timespec='seconds'),flush=True)
    srv = server.ThreadingHTTPServer(('127.0.0.1',0), server.App)
    base = 'http://127.0.0.1:'+str(srv.server_port)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    if not args.ids or 'wave' in args.ids:
        check_wave()
    failures = []
    for project in entries:
        if args.ids and project['id'] not in args.ids:
            continue
        try:
            check_run(project,False)
            if project.get('canInject') or project in data['assertions'] or project in data['closure']:
                check_run(project,True)
        except Exception as e:
            failures.append(project['id'])
            print('FAIL',project['id'],e,flush=True)
    srv.shutdown()
    srv.server_close()
    if failures:
        raise SystemExit('Failed: '+str(failures))
    print('All selected checks passed',datetime.now().astimezone().isoformat(timespec='seconds'))
