"""Rebuild one source/instance coverage comparison from raw Verilator output."""
from collections import Counter,defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tarfile import open as tar_open

BASE=Path(__file__).resolve().parent
ARCHIVE=BASE/'full-cov.tar.gz'
PIN='cc774b3a150b8aa279fc81fbc01f5585b1834c7e3272949bb322162a03c69cee'
TARGET='apb_i2s_core.v'
DIRECTIONS=('cond_then','cond_else')


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def point(line):
    key,sep,count=line[3:].rpartition(b"' ")
    require(sep and count.isdigit(),'invalid point')
    fields=dict(field.split('\x02',1) for field in key.decode('utf8').split('\x01') if '\x02' in field)
    require(fields['f'].endswith('/apb_i2s/rtl/verilog/'+TARGET) and fields['l']=='314','wrong source')
    require((fields['o'],fields['n']) in [('cond_then','37'),('cond_else','38')],'wrong arm')
    require(fields['h']=='tb_apb_i2s.apb_i2s_inst0.u_core','hierarchy changed')
    require(fields['page'].startswith('v_branch/apb_i2s_core'),'wrong page')
    return fields['page'].split('/')[1],fields['o'],int(count)


def inspect():
    require(sha256(ARCHIVE.read_bytes()).hexdigest()==PIN,'raw channel archive changed')
    records={}
    evidence={}
    with tar_open(ARCHIVE,'r|gz') as stream:
        for entry in stream:
            if not entry.isfile():
                continue
            name=entry.name
            require(name not in evidence and 0<entry.size<=30000000,'unexpected tar entry')
            data=stream.extractfile(entry).read()
            if name in ('coverage.html','results.txt','files.txt','submit_flat.f'):
                evidence[name]=data
                continue
            match=re.fullmatch(r'dats/cov_([a-z0-9_]+)__([a-z0-9_]+)\.dat',name)
            require(match and name not in records,'unknown or duplicate database '+name)
            cfg,case=match.groups()
            require(data.startswith(b'# SystemC::Coverage-3\n'),'invalid database')
            rows=[]
            for n,line in enumerate(data.split(b'\n'),1):
                if (b'\x01l\x02314\x01' in line and b'/apb_i2s_core.v\x01' in line
                        and b'\x01page\x02v_branch/' in line):
                    page,arm,num=point(line)
                    rows.append((page,arm,num,n))
            require(len(rows) in (0,2),'incomplete arm pair')
            records[name]=(cfg,case,rows)
    outcomes=dict(line.split() for line in evidence['results.txt'].decode().splitlines() if line.strip())
    require(len(outcomes)==len(records)==325 and Counter(outcomes.values())=={'PASS':301,'SKIP':24},
            'matrix status')
    measurements=[]
    missing=[]
    groups=defaultdict(list)
    for name,(cfg,case,rows) in sorted(records.items()):
        outcome=outcomes[cfg+'__'+case]
        if not rows:
            missing.append([cfg,case,outcome])
            continue
        require(rows[0][0]==rows[1][0] and [v[1] for v in rows]==list(DIRECTIONS),'tuple')
        row=[cfg,case,outcome,rows[0][0],rows[0][2],rows[1][2],rows[0][3],rows[1][3]]
        measurements.append(row)
        groups[row[3]].append(row)
    def stats(rows):
        return [[max(row[k] for row in rows),sum(row[k]>0 for row in rows)] for k in (4,5)]
    inst={group:stats(rows) for group,rows in sorted(groups.items())}
    acc=stats(measurements)
    text=evidence['coverage.html'].decode()
    raw=json.JSONDecoder().raw_decode(text.split('const DATA = ',1)[1])[0][TARGET]
    source=raw['src'][313].strip()
    require(source=='assign rx_in = loopback_i ? sd_q : i2s_sd_i;','wrong source statement')
    for key,view,target in [('acc',[acc],(2,2)),('inst',list(inst.values()),(6,8))]:
        reported=raw['v'][key]['v_branch']['lines']['314']
        observed=sorted((DIRECTIONS[j],cnt,hit) for pair in view for j,(cnt,hit) in enumerate(pair))
        require(sorted((r['k'],r['c'],r['n']) for r in reported['d'])==observed and not reported['w'],
                key+' report details or waivers')
        require((sum(cnt>0 for _,cnt,_ in observed),len(observed))==target==
                (reported['hit'],reported['tot']),key+' summary')
    return dict(source=source,files=len(records),inst=inst,acc=acc,rows=measurements,missing=missing)


if __name__=='__main__':
    result=inspect()
    export=BASE/'branch.json'
    if '--record' in sys.argv:
        export.write_bytes((json.dumps(result,separators=(',',':'))+'\n').encode())
    require(result==json.loads(export.read_bytes()),'web rows differ from raw evidence')
    print('PASS',result['files'],'databases',len(result['rows']),'pairs',len(result['missing']),
          'without a point, no waiver on line 314; source 2/2, instance 6/8')
    print(result['inst'])
