"""Validate the traceability exercises against the admitted project revision."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def require(ok, error):
    if not ok:
        raise ValueError('Test plan: '+error)


def check(data, registry, pin=False):
    cases = data['plans']
    lessons = {x['id'] for c in data['chapters']+[data['jobs'],{'lessons':data['source']}] for x in c['lessons']}
    projects = {x['id']:x for x in data['projects']}
    faults = {x['project']:x for x in data['faults']}
    require(len(cases)>=3 and len({c['id'] for c in cases})==len(cases), 'case ids')
    total=sources=questions=0
    def quiz(q):
        nonlocal questions
        require(len(q['options'])==len(set(q['options']))==3 and all(q['options'])
                and type(q['answer']) is int and q['answer'] in range(3) and q['why'], case['id']+' bad choice')
        questions+=1
    for case in cases:
        name=case['id']
        p=projects[case['project']]
        require(re.fullmatch(r'[a-z]+(?:-[a-z]+)*',name) and p['canInject'], name)
        require(set(case['lessonIds']) and lessons.issuperset(case['lessonIds']),name+' lesson ids')
        spec={e['id'] for e in case['spec']}
        require(len(spec)==len(case['spec']) and all(e['text'] for e in case['spec']),name+' requirements')
        byid={s['id']:s for s in case['sources']}
        require(len(byid)==len(case['sources']),name+' duplicate source ids')
        for s in case['sources']:
            label=name+'/'+s['id']
            if s['kind'] in ('base','fault'):
                require(s['path'] is None,label+' unexpected file path')
                key=faults[p['id']]['key'] if s['kind']=='fault' else p['logKey']
            else:
                require(s['kind'] in ('tb','rtl') and s['path'],label+' bad kind')
                key=next((f['key'] for f in p['files'] if f['path']==s['path']),None)
            require(key in registry,label+' unknown file')
            text=registry[key].read_text('utf-8-sig')
            lines=text.rstrip('\n').split('\n')
            require(1<=s['start']<=s['line']<=s['end']<=len(lines) and lines[s['line']-1].strip(),label+' line range')
            digest=sha256(text.encode()).hexdigest()
            if pin:
                s.update(digest=digest,commit=p['commit'])
            require(s.get('digest')==digest and s.get('commit')==p['commit'],label+' file/revision changed')
            sources+=1
        require(len({point['id'] for point in case['points']})==len(case['points'])>=2,name+' point ids')
        for point in case['points']:
            require(point['requirement'] in spec and byid[point['hit']]['kind']=='base' and point['why'],name+' coverage')
            for k in ('stimulus','observe','check','cover'):
                quiz(point[k])
            require(point['expected'],name+' missing calculation')
            for calc in point['expected']:
                require(calc['radix'] in (2,10,16) and isinstance(calc['answer'],str) and
                        re.fullmatch(r'[0-9A-Fa-f]+',calc['answer']) and calc['why'],name+' response')
                int(calc['answer'],calc['radix'])
            total+=1
        close=case['closure']
        first=close['first']
        anchor=byid[first['source']]
        require(anchor['kind']=='fault' and first['line']==anchor['line'] and
                first['why'] and close['example'],name+' failed check')
        for k in ('defect','gap','action'):
            quiz(close[k])
    print('PASS',len(cases),'test plans,',total,'test points,',sources,'evidence ranges,',
          questions,'design and review choices',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--pin',action='store_true')
    args=parser.parse_args()
    sys.path.insert(0,str(ROOT))
    import server
    data,registry=server.library()
    check(data,registry,args.pin)
    if args.pin:
        (ROOT/'content/plans.json').write_bytes((json.dumps(data['plans'],ensure_ascii=False,indent=2)+'\n').encode())
