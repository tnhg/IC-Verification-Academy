"""Pin and verify the excerpts used in the beginner portfolio.

Run python -B tools/core.py --pin only after reviewing the selected evidence.
The default (and the distribution audit) never re-pins changed files.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / 'content/core.json'
LABS = ('exercises', 'assertions', 'reorder', 'methods', 'stimulus', 'constraints',
        'workshop', 'properties', 'bins')


def check(data, registry, pin=False):
    def require(ok, description):
        if not ok:
            raise ValueError(f'Beginner portfolio: {description}')

    projects = {p['id']: p for p in data['projects']}
    lessons = [x for ch in data['chapters'] for x in ch['lessons']] + data['source'] + data['jobs']['lessons']
    refs = set(projects) | {x['id'] for x in lessons} | {x['id'] for k in LABS for x in data[k]}
    courses, cache, excerpts = data['core'], {}, 0
    require(len(courses)==12,'expected twelve portfolio assignments')
    for n,unit in enumerate(courses,1):
        title = unit['title']
        require(all(isinstance(unit[k], str) and unit[k].strip() for k in
                    ['title','goal','pitfall','example','template','interview']),title)
        require(len(unit['days'])==5 and len(set(unit['criteria']))==3,title)
        quiz=unit['quiz']
        require(quiz['q'] and quiz['why'] and len(quiz['options'])==len(set(quiz['options']))==3 and
                type(quiz['answer']) is int and 0<=quiz['answer']<3,title)
        require(any(d.get('source') for d in unit['days']),title+' has no sources')
        for i,d in enumerate(unit['days'],1):
            label = f'{n}.{i} {title}'
            require(d['title'] and d['task'] and set(d['ids']) and refs.issuperset(d['ids']),label)
            s=d.get('source')
            if not s:
                continue
            project=projects[s['project']]
            require(project['id'] in d['ids'],label+' missing project reference')
            key=project['logKey'] if s['path'] is None else next(
                (f['key'] for f in project['files'] if f['path']==s['path']),None)
            require(key in registry,label+' source not registered')
            if key not in cache:
                raw=registry[key].read_text('utf-8-sig')
                cache[key]=(sha256(raw.encode()).hexdigest(),raw.rstrip('\n').split('\n'))
            digest,lines=cache[key]
            lo,hi=s['start'],s['end']
            require(type(lo) is int and type(hi) is int and 1<=lo<=hi<=len(lines),label+' bad range')
            require(any(x.strip() for x in lines[lo-1:hi]),label+' empty evidence')
            if pin:
                s.update(commit=project['commit'],digest=digest)
            require(s.get('commit')==project['commit'] and s.get('digest')==digest,
                    label+' unexpected project or changed evidence')
            excerpts+=1
    print('PASS portfolio: 12 assignments, 60 sessions,',excerpts,'evidence ranges,',
          len(cache),'verified files and 12 quizzes',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--pin',action='store_true')
    args=parser.parse_args()
    sys.path.insert(0,str(ROOT))
    import server
    data,registry=server.library()
    check(data,registry,args.pin)
    if args.pin:
        CORE.write_bytes((json.dumps(data['core'],ensure_ascii=False,indent=2)+'\n').encode())
