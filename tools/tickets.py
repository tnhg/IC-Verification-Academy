"""Resolve fixed local evidence spans for the learner's defect report."""
from hashlib import sha256
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parents[1]


def excerpt(file,expected,number,following=0):
    raw=file.read_bytes()
    if sha256(raw).hexdigest()!=expected:
        raise ValueError('归档文件校验失败。')
    rows=raw.decode('utf-8-sig').splitlines()
    if not 1<=number<=number+following<=len(rows) or not all(r.strip() for r in rows[number-1:number+following]):
        raise ValueError('证据行不完整。')
    return dict(path=file.relative_to(ROOT).as_posix(),line=number,sha=expected,
                lines=rows[number-1:number+following])


def resolve(data,files,name):
    p=next((x for x in data['projects'] if x['id']==name),None)
    f=next((x for x in data['faults'] if x['project']==name),None)
    anchors=json.loads((ROOT/'content/tickets.json').read_bytes())
    if not p or not f or name not in anchors:
        raise KeyError(name)
    a=anchors[name]
    if a['commit']!=p['commit']:
        raise ValueError('项目版本与证据不一致。')
    n=1 if name in ('router2','power') else 0
    normal=excerpt(files[p['logKey']],a['normalSHA'],a['normal'],n)
    fault=excerpt(files[f['key']],a['faultSHA'],a['fault'],2 if name=='router2' else 1 if name in ('power','rle','uvm-bridge') else 0)
    if f['lines'][f['answer']] not in fault['lines'][0] or fault['path']!=f['path']:
        raise ValueError('案例中的关键片段与原文不同。')
    command='python labs/rtl/mutation.py' if name=='uart' else p['command']+' --fault'
    return dict(id=name,commit=p['commit'],normal=normal,fault=fault,kind=a['kind'],tip=a['tip'],
                normalCommand=p['command'],faultCommand=command)
