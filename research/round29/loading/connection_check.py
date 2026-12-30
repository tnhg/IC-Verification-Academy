"""Check the existing traces only. No network access."""
from collections import Counter
import json
from pathlib import Path
from statistics import median

here=Path(__file__).resolve().parent
source=None
initial=json.loads((here/'fresh.json').read_text('utf-8'))['fileHashes']
for name in ('socket1','fresh11','warm11'):
    data=json.loads((here/(name+'.json')).read_text('utf-8'))
    assert data['fileHashes']==data['checkedFiles'] and data['before']==data['after']
    source=source or data['fileHashes']
    assert data['fileHashes']==source
    print(name,data['before'],'server',source['server.py'])
    print('changed from fresh.json',sorted(k for k in set(initial)|set(source) if source.get(k)!=initial.get(k)))
    assert not data['interception']
    assert len(data['runs'])==(1 if name=='socket1' else 9)
    for n,shared in ((1,False),(3,False),(3,True)):
        subset=[r for r in data['runs'] if (r['n'],r['shared'])==(n,shared)]
        if not subset:continue
        times=[]
        ports=[]
        for r in subset:
            assert not r['bad_status'] and not r['server_errors']
            assert len(r['server'])==n*104
            assert len(r['primed'])==int(name=='warm11')
            if r['primed']:
                assert r['primed'][0]['name']=='/api/library' and r['primed'][0]['status']==200
            assert len(r['windows'])==n
            for w in r['windows']:
                assert not w['errors'] and w['summary']['ready']>0
                assert w['summary']['js']['n']==100 and w['summary']['css']['n']==0
                assert w['data']['nav']['protocol']=='http/1.1'
                assert {resource['protocol'] for resource in w['data']['resources']}=={'http/1.1'}
                # Catalog content changed once between the smoke check and the two formal runs.
                assert w['summary']['catalog']['bytes']==(1541547 if name=='socket1' else 1546184)
                times.append(w['summary']['ready'])
            client=Counter(x['clientPort'] for x in r['server'])
            assert len(client)==r['clientPorts']
            ports.append(len(client))
        print('pages',n,'shared',shared,'requests/trial',104*n,'ports',ports,'ms',median(times),min(times),max(times))
