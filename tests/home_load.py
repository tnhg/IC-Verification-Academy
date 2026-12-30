"""Three uncached home visits in isolated profiles. No course progress or simulator actions."""
import argparse
import statistics
from playwright.sync_api import sync_playwright

parser=argparse.ArgumentParser()
parser.add_argument('--port',type=int,default=38180)
parser.add_argument('--visits',type=int,default=3)
args=parser.parse_args()
intervals=[]
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chrome')
    for _ in range(args.visits):
        errors=[]
        page=browser.new_page(viewport={'width':390,'height':844})
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('request',lambda r:errors.append(r.url) if r.method!='GET' else None)
        page.goto(f'http://127.0.0.1:{args.port}/#/home',wait_until='commit')
        page.locator('#main[data-route="home"] h1').first.wait_for(timeout=18000)
        data=page.evaluate("""()=>{
          const list=performance.getEntriesByType('resource')
          const catalog=list.filter(e=>e.name.endsWith('/api/library'))
          return {visible:Math.round(performance.now()),requests:list.length,library:catalog.length,
            start:Math.round(catalog[0].startTime),end:Math.round(catalog[0].responseEnd),
            css:list.filter(e=>e.name.endsWith('.css')).length,js:list.filter(e=>e.name.endsWith('.js')).length}
        }""")
        assert not errors and data['library']==1,(data,errors)
        intervals.append(data['visible'])
        print('GET',data,flush=True)
        page.context.close()
    browser.close()
print('Median home heading ms',statistics.median(intervals))
