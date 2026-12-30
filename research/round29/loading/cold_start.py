"""Measure first usable homepage from fresh isolated browser windows without request interception.

Run with Python 3.11+ and Playwright Chrome, e.g. python -B cold_start.py --out before --repeat 3.
'live' uses the real application handler. 'links' forces only / to send raw web/index.html.
No browser profile, build, simulation or outbound connection is used.
"""
import argparse
import asyncio
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys
import tempfile
import threading
from time import perf_counter
from urllib.request import urlopen

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
ROOT=next(p for p in HERE.parents if (p/'server.py').is_file())
sys.path.insert(0,str(ROOT))
from playwright.async_api import async_playwright
import server

INIT="""() => {
  performance.setResourceTimingBufferSize(2048);
  window.__homeProbe={began:performance.now(),work:[]};
  new PerformanceObserver(list => {
    for(const t of list.getEntries()) window.__homeProbe.work.push([t.startTime,t.duration])
  }).observe({type:'longtask',buffered:true});
  const observer=new MutationObserver(()=>{
    if(!document.querySelector('#main[data-route="home"] .hero a.primary'))return;
    observer.disconnect();
    window.__homeProbe.ready=performance.now();
    requestAnimationFrame(()=>requestAnimationFrame(()=>window.__homeProbe.painted=performance.now()));
  });
  observer.observe(document,{childList:true,subtree:true,attributes:true,attributeFilter:['data-route']})
}"""
PERF="""() => {
  const snapshot=r=>({name:new URL(r.name).pathname,initiator:r.initiatorType,
    start:r.startTime,connect:r.connectEnd-r.connectStart,request:r.requestStart,ttfb:r.responseStart,
    end:r.responseEnd,duration:r.duration,bytes:r.encodedBodySize,status:r.responseStatus,protocol:r.nextHopProtocol});
  return {...window.__homeProbe,nav:snapshot(performance.getEntriesByType('navigation')[0]),
    resources:performance.getEntriesByType('resource').map(snapshot),
    paints:performance.getEntriesByType('paint').map(r=>[r.name,r.startTime]),
    state:document.querySelector('#main')?.dataset.route,
    homepage:document.querySelector('#main .hero a.primary')?.getAttribute('href'),
    inline:document.querySelectorAll('style[data-source]').length,
    external:document.querySelectorAll('link[rel="stylesheet"]').length};
}"""


@contextmanager
def serve(variant):
    requests=[]
    failures=[]
    class ReadOnly(server.App):
        def do_GET(self):
            t=perf_counter()
            try:
                if variant=='links' and self.path=='/':
                    return self.reply((ROOT/'web/index.html').read_bytes(),mime='text/html; charset=utf-8')
                return super().do_GET()
            except Exception as exc:
                failures.append(f'{self.path} {exc!r}')
                raise
            finally:
                requests.append({'name':self.path,'status':getattr(self,'code',None),'clientPort':self.client_address[1],
                                 'ms':round((perf_counter()-t)*1000,3)})
        def do_POST(self):
            failures.append('POST '+self.path)
            self.reject_post(405)
        def send_response(self,code,message=None):
            self.code=code
            return super().send_response(code,message)
        def log_message(self,*args):
            pass
    with tempfile.TemporaryDirectory(prefix='cold-',dir=HERE) as tmp:
        with server.make_server(0,Path(tmp)) as app:
            app.RequestHandlerClass=ReadOnly
            thread=threading.Thread(target=app.serve_forever,kwargs={'poll_interval':.05},daemon=True)
            thread.start()
            try:
                yield f'http://127.0.0.1:{app.server_port}/',requests,failures
                assert not app.batches.history()
            finally:
                app.shutdown()
                thread.join(5)


def group(r):
    if r['name'].endswith('.css'):return 'css'
    if r['name'].endswith('.js'):return 'js'
    if r['name'].startswith('/api/'):return 'api'
    return 'misc'


def summary(s):
    result={key:round(s.get(key,-1)) for key in ('ready','painted')}
    result.update({'paint':round(dict(s['paints']).get('first-contentful-paint',-1)),
                   'dom':s['state'],'inline':s['inline'],'external':s['external'],
                   'html_end':round(s['nav']['end']),'html_size':s['nav']['bytes'],
                   'long_ms':round(sum(d for t,d in s['work'] if t<=s.get('ready',1e6)))})
    for category in ('css','js','api'):
        rows=[r for r in s['resources'] if group(r)==category]
        result[category]=dict(n=len(rows),begin=round(min((r['start'] for r in rows),default=0)),
                              end=round(max((r['end'] for r in rows),default=0)),
                              bytes=sum(r['bytes'] for r in rows),
                              worst=round(max((r['duration'] for r in rows),default=0)))
    lib=next((r for r in s['resources'] if r['name']=='/api/library'),None)
    if lib:
        result['catalog']={k:round(lib[k]) for k in ('start','request','ttfb','end','duration','bytes')}
    return result


async def window(page,base):
    errors=[]
    page.on('console',lambda msg: errors.append(msg.text[:160]) if msg.type=='error' else None)
    page.on('requestfailed',lambda req:errors.append(f'{req.failure} {req.url}'))
    page.on('pageerror',lambda exc:errors.append(f'pageerror {exc}'))
    await page.add_init_script('('+INIT+')()')
    try:
        await page.goto(base,wait_until='commit',timeout=25000)
        await page.locator('#main[data-route="home"] .hero a.primary, #reloadCourse').first.wait_for(timeout=25000)
        await page.wait_for_timeout(160)
    except Exception as exc:
        errors.append(str(exc)[:240])
    raw=await page.evaluate(PERF)
    for req in [raw['nav'],*raw['resources']]:
        if req.get('status',200)!=200:
            errors.append(f"{req.get('status')} {req['name']}")
    if not raw.get('ready') or raw.get('state')!='home' or not raw.get('homepage'):
        errors.append('no usable home')
    return {'summary':summary(raw),'errors':errors,'data':raw}


async def trial(browser,variant,n,round_no,shared,intercept,prime):
    with serve(variant) as (base,requests,failures):
        primed=[]
        if prime:
            with urlopen(base+'api/library',timeout=30) as response:
                assert response.status==200 and json.load(response)['app']=='ic-verify-academy'
            await asyncio.sleep(.05)
            primed=requests.copy()
            requests.clear()
        count=1 if shared else n
        ctx=await asyncio.gather(*(browser.new_context(viewport={'width':1440,'height':800},locale='zh-CN')
                                   for _ in range(count)))
        if intercept:
            async def get(route):
                req=route.request
                if req.method!='GET' or not req.url.startswith(base):
                    return await route.abort()
                return await route.continue_()
            for context in ctx:
                await context.route('**/*',get)
        pages=await asyncio.gather(*(ctx[i%count].new_page() for i in range(n)))
        try:
            wins=await asyncio.gather(*(window(page,base) for page in pages))
        finally:
            await asyncio.gather(*(c.close() for c in ctx))
    bad=[r for r in requests if r['status']!=200]
    name=f"{variant} {'shared' if shared else 'separate'} n={n} #{round_no}"
    ports=len({r['clientPort'] for r in requests})
    result={'variant':variant,'shared':shared,'n':n,'trial':round_no,'windows':wins,'primed':primed,
            'clientPorts':ports,
            'server':requests,'server_errors':failures,'bad_status':bad}
    print(name,'http=',len(requests),'ports=',ports,'errors=',len(bad)+len(failures)+sum(len(w['errors']) for w in wins),
          'server_ms=',{k:[round(r['ms']) for r in requests if r['name']==k] for k in ('/','/api/library')},flush=True)
    for w in wins:
        s=w['summary']
        fmt=lambda g:f"{s[g]['n']}@{s[g]['begin']}-{s[g]['end']}"
        print(f"  ready={s['ready']}ms painted={s['painted']} FCP={s['paint']} html={s['html_end']} "
              f"css={fmt('css')} js={fmt('js')} api={fmt('api')} long={s['long_ms']} errors={w['errors']}",flush=True)
    return result


async def measure(a):
    sig=lambda:sha256(b''.join(p.read_bytes() for p in [ROOT/'server.py',*sorted(p for p in (ROOT/'web').glob('*') if p.is_file())])).hexdigest()
    files=lambda:{p.relative_to(ROOT).as_posix():sha256(p.read_bytes()).hexdigest()
                  for p in [ROOT/'server.py',*sorted(p for p in (ROOT/'web').rglob('*') if p.is_file())]}
    data={'before':sig(),'fileHashes':files(),'interception':a.intercept,'primed':a.prime,'runs':[]}
    out=HERE/(a.out+'.json')
    groups={}
    async with async_playwright() as pw:
        b=await pw.chromium.launch(channel='chrome')
        data['browser']=b.version
        print('Chrome',b.version,'source',data['before'],flush=True)
        try:
            for k in range(a.repeat):
                variants=a.modes if k%2==0 else list(reversed(a.modes))
                for n in (1,3):
                    for shared in ([False,True] if a.shared and n==3 else [False]):
                        if a.only_shared and not shared:continue
                        for variant in variants:
                            row=await trial(b,variant,n,k+1,shared,a.intercept,a.prime)
                            data['runs'].append(row)
                            out.write_text(json.dumps(data,ensure_ascii=False,indent=1),'utf-8')
                            groups.setdefault((variant,n,shared),[]).extend(w['summary']['ready'] for w in row['windows'])
        finally:
            await b.close()
    data['after']=sig()
    data['checkedFiles']=files()
    print('all files match:',data['fileHashes']==data['checkedFiles'])
    print('source changed during run:',data['before']!=data['after'])
    for name,values in groups.items():
        times=[r for r in values if r>0]
        print(name,'usable',len(times),'/',len(values),'median/min/max',
              (median(times),min(times),max(times)) if times else 'none')
    out.write_text(json.dumps(data,ensure_ascii=False,indent=1),'utf-8')


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--modes',choices=['live','links'],nargs='+',default=['live','links'])
    ap.add_argument('--shared',action='store_true',help='also open three pages in the same fresh profile')
    ap.add_argument('--only-shared',action='store_true',help='measure just the shared three-page case')
    ap.add_argument('--intercept',action='store_true',help='diagnostic only, use Playwright GET routing like journey_ui')
    ap.add_argument('--prime',action='store_true',help='GET /api/library once before the cold browser(s)')
    ap.add_argument('--repeat',type=int,default=3)
    ap.add_argument('--out',default='cold')
    opts=ap.parse_args()
    if opts.only_shared:opts.shared=True
    if not opts.out.replace('-','').replace('_','').isalnum():ap.error('invalid output name')
    asyncio.run(measure(opts))
