"""Read the cold_start JSON trace and summarize usable time and request critical path."""
import json
from pathlib import Path
from statistics import median
import sys

root=Path(__file__).resolve().parent
data=json.loads((root/(sys.argv[1]+'.json')).read_text('utf-8'))
print('browser',data['browser'],'sources identical',data['before']==data.get('after'))
groups={}
for run in data['runs']:
    groups.setdefault((run['variant'],run['n'],run['shared']),[]).append(run)
for key,runs in groups.items():
    windows=[w for r in runs for w in r['windows']]
    print('\n',key,len(windows),'windows,',sum(len(r['server']) for r in runs),'requests,',
          sum(len(w['errors']) for w in windows)+sum(len(r['bad_status'])+len(r['server_errors']) for r in runs),'errors')
    print('usable windows',sum(w['summary']['ready']>0 for w in windows), '/', len(windows))
    if 'clientPorts' in runs[0]:print('distinct browser ports by trial',[r['clientPorts'] for r in runs])
    summaries=[w['summary'] for w in windows if w['summary']['ready']>0 and 'catalog' in w['summary']]
    if not summaries: continue
    def show(label,values):
        vals=list(values)
        print(label,round(median(vals)),[round(min(vals)),round(max(vals))])
    print('CSS/JS counts',sorted(set((s['css']['n'],s['js']['n']) for s in summaries)))
    show('home ready', (s['ready'] for s in summaries))
    complete=[r for r in runs if all(w['summary']['ready']>0 for w in r['windows'])]
    if complete: show('last home window', (max(w['summary']['ready'] for w in r['windows']) for r in complete))
    show('FCP', (s['paint'] for s in summaries))
    show('JS last', (s['js']['end'] for s in summaries))
    show('catalog start', (s['catalog']['start'] for s in summaries))
    show('catalog queue', (s['catalog']['request']-s['catalog']['start'] for s in summaries))
    show('catalog server', (req['ms'] for r in runs for req in r['server'] if req['name']=='/api/library'))
    show('catalog first byte', (s['catalog']['ttfb'] for s in summaries))
    show('catalog total duration', (s['catalog']['duration'] for s in summaries))
    show('catalog completion minus last JS', (s['catalog']['end']-s['js']['end'] for s in summaries))
    show('home after catalog', (s['ready']-s['catalog']['end'] for s in summaries))
    print('catalog byte sizes',sorted(set(s['catalog']['bytes'] for s in summaries)))
