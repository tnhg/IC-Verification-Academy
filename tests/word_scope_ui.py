"""Cross-check all sampling choices against source bits, not the widget's own formula."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import argparse
import sys
import tempfile
import threading

ROOT=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT))
import server


def verify(page,base,width,shots):
    page.set_default_timeout(17000)
    page.goto(base+'/#/lesson/sv-word-start')
    q=page.locator
    q('#wordScope[data-state=ready]').wait_for()
    if width==390:
        page.get_by_role('button',name='深色模式').click()
    q('#bwLucky').click()
    assert '碰巧' in q('#bwCheck').inner_text()
    q('#bwMiss').click()
    assert '不匹配' in q('#bwCheck').inner_text()
    q('#bwNext').click()
    assert q('#wordScope').get_attribute('data-focus')=='1'
    q('#bwPrev').click()
    q('#wordScope summary').click()
    q('#bwFocus').press('End')
    assert q('#wordScope').get_attribute('data-focus')=='9'
    words=[0,0x85,0x52,0xff,0xc0,0x01]
    rows=page.evaluate("""()=>{
      const find=x=>document.querySelector('#wordScope '+x)
      const result=[]
      for(const slot of [8,12]){
        find('[data-bw-slot="'+slot+'"]').click()
        for(let i=0;i<6;i++){
          find('[data-bw-word="'+i+'"]').click()
          for(let j=0;j<3;j++){
            find('[data-bw-offset="'+j+'"]').click()
            const bits=find('#bwStream').textContent
            const h=find('#bwCheck div:nth-child(2) b').textContent
            const pins=[]
            for(let k=0;k<10;k++){
              const range=find('#bwFocus')
              range.value=k
              range.dispatchEvent(new Event('input'))
              pins.push([find('#bwNote').textContent,find('#bwRaw').textContent])
            }
            result.push([slot,i,j,bits,h,pins])
          }
        }
      }
      return result
    }""")
    assert len(rows)==36
    log=(ROOT/'labs/exercises/logs/serial-window.log').read_text('utf8').splitlines()
    for slot,i,j,bits,h,pins in rows:
        stream='0'+''.join(f'{w:08b}'.ljust(slot,'0') for w in words)+'0'
        start=i*slot
        assert bits==stream[start:start+10] and int(h,16)==int(bits[j:j+8],2)
        for k,(note,raw) in enumerate(pins):
            n=start+k
            expected=f'PIN slot={slot} n={n} ws={(n//slot)%2} sd={stream[n]} shift={int(stream[max(n-7,0):n+1],2):02x}'
            assert expected in raw and f'第 {n} 拍' in note
            for line in raw.splitlines():
                a,b=line.split('  ',1)
                assert log[int(a[1:])-1]==b
    q('[data-bw-slot="8"]').click()
    q('[data-bw-word="2"]').click()
    q('[data-bw-offset="0"]').click()
    assert q('#wordScope').get_attribute('data-got')=='A9'
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
    if shots:
        q('#wordScope').screenshot(path=shots/f'word-{width}.png')
    q('#wordScope a[href="#/lesson/sv-cast-order"]').click()
    q('#castOrder[data-state=ready]').wait_for()
    q('[data-bw-byte="255"]').click()
    assert '浏览器' in q('#bwCastNotice').inner_text()
    assert q('#bwByteUp').is_disabled()
    q('#bwByteDown').click()
    assert '0xFE' in q('#bwCurrent').inner_text()
    q('#bwByteUp').click()
    assert '0xFF' in q('#bwCurrent').inner_text()
    values=page.evaluate("""()=>Array.from({length:256},(_,i)=>{
        const slider=document.querySelector('#bwByte')
        slider.value=i
        slider.dispatchEvent(new Event('input'))
        return Array.from(document.querySelectorAll('#bwCastRows span'),e=>e.textContent)
    })""")
    for x,(a,b,c) in enumerate(values):
        assert int(a,2)==int(c,2)==x//2 and int(b,2)==((x-256 if x>127 else x)//2)%256
    q('[data-bw-byte="133"]').click()
    assert 'XSim' in q('#bwCastNotice').inner_text()
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
    if shots:
        q('#castOrder').screenshot(path=shots/f'cast-{width}.png')
    print('PASS',width,'36 windows, 360 pin positions with original lines, 256 signed cases',flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--shots',type=Path)
    args=parser.parse_args()
    if args.shots:
        args.shots.mkdir(exist_ok=True,parents=True)
    errors=[]
    class ReadOnly(server.App):
        def do_POST(self):
            errors.append(self.path)
            self.reply({'error':'read only'},405)
        def log_message(self,*args):
            pass
    with tempfile.TemporaryDirectory() as td,server.make_server(0,Path(td)) as srv:
        srv.RequestHandlerClass=ReadOnly
        base=f'http://127.0.0.1:{srv.server_port}'
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(channel='chrome')
                for width in (320,390,1440):
                    page=browser.new_page(viewport={'width':width,'height':760},is_mobile=width<500,has_touch=width<500)
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    verify(page,base,width,args.shots)
                    page.close()
                page=browser.new_page()
                db,_=server.library()
                for ex in db['exercises']:
                    if ex['id'] not in ('serial-window','shift-cast'):
                        continue
                    for k in ('key','logKey'):
                        target=base+'/api/text/'+ex[k]
                        page.route(target,lambda r:r.fulfill(json={'text':'unreadable'}))
                        page.goto(base+'/#/lesson/'+ex['lesson'])
                        page.locator('.bwLab[data-state=error] [role=alert]').wait_for(timeout=12000)
                        page.unroute(target)
                browser.close()
            assert not errors,errors
            print('PASS 4 invalid XSim sources and logs rejected, no POST')
        finally:
            srv.shutdown()


if __name__=='__main__':
    main()
