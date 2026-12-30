"""Grade only reproducible, version-checked classroom evidence."""
from hashlib import sha256
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def check(data, registry):
    def require(ok, why):
        if not ok:
            raise ValueError('Regression triage: '+why)
    training = data['triage']
    records = training['cases']
    projects = {p['id']: p for p in data['projects']}
    lessons = {s['id'] for ch in data['chapters']+[data['jobs'],{'lessons':data['source']}] for s in ch['lessons']}
    actions = {a['id'] for a in training['actions'] if a['label'] and a['hint']}
    require(actions == {'build','issue','hold','pass','merge','detect'} and len(training['actions'])==6, 'actions')
    require({t['action'] for t in records}==actions, 'incomplete practice')
    previous = {}
    for t in records:
        name = t['id']
        require(re.fullmatch('[a-z][a-z0-9-]+', name) and name not in previous, 'id '+name)
        require(all(t[k].strip() for k in ('title','goal','spec','command','why','next','example')),name)
        require(t['lessonIds'] and set(t['lessonIds'])<=lessons, name+' links')
        require(t['number']['label'] and t['number']['why'] and
                re.fullmatch('0|[1-9][0-9]{0,8}',t['number']['answer']), name+' value')
        if t['project'] is not None:
            p = projects[t['project']]
            require(p['commit']==t['commit'], name+' revision')
        else:
            require(t['fixture'] and all(t[k]['path'].startswith('labs/triage/') for k in ('code','log')),
                    name+' fixture')
        if t['action']=='merge':
            require(previous.get(t['group'])=='issue', name+' unexplained merge')
        else:
            require(t['group']==(name if t['action']=='issue' else None),name+' group')
        require(t['controls'] and all(s['label'] for s in t['controls']),name+' missing controls')
        for k,source in [('code',t['code']),('log',t['log'])]+[('control',s) for s in t['controls']]:
            file=registry[source['key']]
            require(file==ROOT/source['path'], name+' path')
            body=file.read_text('utf-8-sig')
            require(sha256(body.encode()).hexdigest()==source['digest'],name+' changed '+k)
            lines=body.rstrip('\n').split('\n')
            require(1<=source['start']<=source['line']<=source['end']<=len(lines), name+' lines')
            accepted=source.get('select',[source['line']])
            require(source['line'] in accepted and all(type(n) is int and source['start']<=n<=source['end']
                    and lines[n-1].strip() for n in accepted),name+' support')
        previous[name]=t['action']
    print('PASS regression triage',len(records),'records and',len(actions),'actions')
