"""Check every inline dictionary link against the course as it is displayed."""
from collections import Counter


def check(data):
    terms = Counter(t[0] for t in data['terms'])
    lessons = {x['id']: x for ch in data['chapters']+[data['jobs'], {'lessons':data['source']}]
               for x in ch['lessons']}
    marks = Counter()
    for key, entries in data['anchors'].items():
        lesson = lessons[key]
        used = set()
        for link in entries:
            name, scope = link['term'], link['scope']
            if terms[name] != 1 or not link['tip'] or link['to'] not in lessons or link['to']==key:
                raise ValueError('Invalid reader link '+key+' '+name)
            if scope not in ('code','body') or not link['match']:
                raise ValueError('Missing reader target '+key+' '+name)
            sources = [lesson.get('code','')] if scope=='code' else [b['text'] for b in lesson['body']]
            for fragment in link['match']:
                found = next(((idx,s.index(fragment)) for idx,s in enumerate(sources) if fragment in s),None)
                if not found or not fragment.strip():
                    raise ValueError('Missing reader passage '+key+' '+fragment)
                i, j = found
                span = {(scope,i,n) for n in range(j,j+len(fragment))}
                if span & used:
                    raise ValueError('Overlapping reader links '+key+' '+fragment)
                used.update(span)
                marks[scope]+=1
    if len(data['anchors'])<10 or not marks['code'] or not marks['body']:
        raise ValueError('Introductory annotations missing')
    print('PASS reading aids in',len(data['anchors']),'lessons,',marks['body'],'in text,',marks['code'],'in code')
