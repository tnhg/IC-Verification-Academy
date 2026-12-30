"""Write the first fault report from a lesson, recover it next day and review revisions.

Run python -B tests/ticket_path_ui.py [--port N] [--shots DIR].
Use fresh Chrome contexts, no storage injection and GET-only loopback requests.
Reports are checked in memory and never published.
"""
import argparse
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT=next(p for p in Path(__file__).resolve().parents if (p/'server.py').is_file())
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'tests'))
from journey_ui import Session, expect, site, sync_playwright, urlopen


BRIDGE='uvm-bridge'
ROUTER='router2'
PREVIOUS='我的周记录 · 已核对正常组，尚未进行本机复跑。\n请保留这段手写文字。'
CASES={
    BRIDGE:dict(
        expect='APB 从端给出错误时，桥应将错误传递给读响应。读数据正确也要检查响应。',
        actual='正常对照第 12 笔读地址 3ebe3f28，从端 err=1。注错组独立检查器在 1365 ns 报响应映射异常。',
        notes='交易号和地址来自正常日志。故障日志不能单独证明地址。',
        close='核对读写和成功失败的四种组合。正常组均应正确映射，教学注错仍应被识别。',
        update='正常日志 L158 的第 12 笔读等待一拍，地址 3ebe3f28。故障 L159–160 只表明 1365 ns 首次报告响应映射错误。'),
    ROUTER:dict(
        expect='O0 中已有 A001，下游没有接收时不能让目的地同为 O0 的 B001 替换旧包。',
        actual='第 4 拍触发 HOLD_BROKEN。应保留 A001，实际 O0 已显示 B001。',
        notes='应核对两个出口的就绪条件是否相互独立。这里先记作排查假设。',
        close='确认原版第 3 拍未接收 I1，第 4 拍保持 A001，第 5 拍正常换入。保留故障副本作负例。',
        update='注错组 L37 第 3 拍已误接收 I1。第 4 拍才看到 B001 替换 A001，随后保持检查报错。')
}
FIELD={'expect':'#ticketExpect','actual':'#ticketActual','notes':'#diagnosis','close':'#ticketClose'}


class Learner(Session):
    def go(self,target):
        if self.mobile:
            self.tap('#header [data-action="menu"]')
        self.tap('#side a[href="#/'+target+'"]')
        self.ready(target)

    def snap(self,key,selector):
        self.q(selector).first.evaluate('e=>e.scrollIntoView({block:"center"})')
        self.shot(key)

    def layout(self):
        widths=self.p.evaluate("""()=>[document.documentElement,...document.querySelectorAll(
        '#ticketVersions,#ticketSync,#ticketLab,[data-ticket-entry]')].map(e=>[e.clientWidth,e.scrollWidth])""")
        assert all(body<=window+1 for window,body in widths),(self.w,widths)
        assert not self.errors,self.errors

    def ungraded(self):
        state=self.stored()
        assert not state['ran'] and not state['checks'] and not state['done']
        assert not state['study']['credits']

    def download(self,selector):
        with self.p.expect_download() as job:
            self.tap(selector)
        result=job.value
        assert result.suggested_filename.endswith('.md')
        return result.path().read_text(encoding='utf8')

    def ticket(self,name):
        self.ready('debug/'+name)
        self.q(f'#ticketLab[data-project="{name}"][data-state="ready"]').wait_for()

    def from_lesson(self,name):
        self.go('jobs')
        self.link('lesson/job-ticket')
        path='debug/'+name
        expect(self.q(f'#main a[href="#/{path}"]').first).to_be_visible()
        self.link(path)
        expect(self.q('#ticketLab')).to_have_attribute('data-state','locked')
        wrong,correct=(1,2) if name==BRIDGE else (3,2)
        self.tap(f'[data-action="evidence:{wrong}"]')
        expect(self.q('#finding .bad')).to_be_visible()
        expect(self.q('#ticketLab')).to_have_attribute('data-state','locked')
        self.tap(f'[data-action="evidence:{correct}"]')
        self.ticket(name)
        expect(self.q('#ticketSync')).to_contain_text('尚未加入')

    def verify_bridge(self,md):
        # Independent line anchors for this exercise, including the *next*
        # line after the fatal report. Do not print the local path on L160.
        group_data={}
        for kind,filename,begin,count in (
            ('normal','labs/uvm/logs/bridge.log',158,1),
            ('fault','labs/uvm/faults/bridge.fault.log',159,2)):
            raw=(ROOT/filename).read_bytes()
            lines=raw.decode('utf-8-sig').splitlines()[begin-1:begin-1+count]
            assert len(lines)==count
            assert filename in md and sha256(raw).hexdigest() in md
            cards=self.q(f'[data-ticket-source="{kind}"] [data-line]')
            assert cards.count()==count,(kind,cards.count())
            for i,text in enumerate(lines):
                n=begin+i
                assert cards.nth(i).get_attribute('data-line')==str(n)
                assert cards.nth(i).locator('code').text_content()==text,(kind,n)
                assert f'{n}  {text}' in md,(kind,n)
            group_data[kind]='\n'.join(lines)
        assert 'BRIDGE_TRACE n=12 write=0 addr=3ebe3f28 wait=1 err=1' in group_data['normal']
        assert '1365 ns' not in group_data['normal']
        assert 'Fatal: PROBE_FAIL response mapping\nTime: 1365 ns' in group_data['fault']
        assert '3ebe3f28' not in group_data['fault']
        assert md.index('158  BRIDGE_TRACE')<md.index('159  Fatal:')<md.index('160  Time: 1365 ns')

    def write(self,name):
        self.from_lesson(name)
        for key,selector in FIELD.items():
            self.q(selector).fill(CASES[name][key])
        self.tap('#ticketPreview')
        shown=self.q('#ticketMarkdown').text_content()
        self.tap('#dialog [data-action=close]')
        md=self.download('#ticketDownload')
        assert shown==md
        assert all(CASES[name][k] in md for k in FIELD)
        if name==BRIDGE:
            self.verify_bridge(md)
        assert '待复测' in md and '未关闭' in md
        self.layout()
        self.ungraded()
        return self.append(name,1)

    def append(self,name,version):
        before=self.stored()['works'].get('6','')
        self.tap('#ticketAppend')
        expect(self.q('#ticketSync')).to_contain_text('已收录')
        added=self.stored()['works']['6']
        assert before in added and len(added)>len(before)
        assert f'第 {version} 版' in added
        assert CASES[name]['actual' if version==1 else 'update'] in added
        heading=added.rfind('### [教学注错] ')
        assert heading>=len(before)
        self.editions[(name,version)]=added[heading:].rstrip('\n')
        self.tap('#ticketAppend')
        assert self.stored()['works']['6']==added
        self.ungraded()
        self.layout()
        return added

    def work(self,names):
        expect(self.q('#work')).to_have_attribute('data-week','6')
        box=self.q('#ticketVersions')
        expect(box).to_be_visible()
        assert box.evaluate("e=>!!(e.compareDocumentPosition(document.querySelector('#work')) & Node.DOCUMENT_POSITION_FOLLOWING)")
        expect(self.q('#ticketVersions [data-ticket-entry]')).to_have_count(len(names))
        for name in names:
            entry=self.q(f'#ticketVersions [data-ticket-entry="{name}"]')
            expect(entry).to_be_visible()
            expect(entry.locator(f'[data-ticket-locate="{name}"]')).to_be_visible()
            expect(entry.locator(f'[data-ticket-open="{name}"]')).to_have_attribute('href',f'#/debug/{name}/week-7')
        self.layout()
        self.ungraded()
        return self.q('#work').input_value()

    def locate(self,name,version,previous=False):
        prefix=f'[data-ticket-entry="{name}"] '
        if previous:
            self.tap(prefix+'details summary')
            self.tap(prefix+f'[data-ticket-previous="{version-1}"]')
        else:
            self.tap(f'[data-ticket-locate="{name}"]')
        box=self.q('#work')
        # Read back the selection, checking the actual target rather than
        # trusting a selected button or counting rendered badges.
        part=box.evaluate('e=>e.value.slice(e.selectionStart,e.selectionEnd)')
        assert part==self.editions[(name,version)],(name,version,len(part),'incomplete selection')
        assert f'第 {version} 版' in part,(name,version,len(part))
        assert CASES[name]['actual' if version==1 else 'update'] in part
        assert CASES[name]['close'] in part and CASES[name]['expect'] in part
        assert PREVIOUS not in part
        for other in CASES:
            if other!=name:
                assert CASES[other]['actual'] not in part
        if version==2:
            assert CASES[name]['actual'] not in part
        # Do not scroll the page from the test. The first line of the
        # selection and at least three more must fit in the visible editor.
        top,height,view,client,line=box.evaluate("""async e=>{
            await new Promise(f=>requestAnimationFrame(()=>requestAnimationFrame(f)))
            const probe=e.cloneNode(false),cs=getComputedStyle(e),line=parseFloat(cs.lineHeight)
            probe.removeAttribute('id')
            Object.assign(probe.style,{position:'fixed',visibility:'hidden',left:0,top:0,
                width:cs.width,height:'0px',minHeight:0,overflowY:'scroll'})
            e.after(probe)
            probe.value=e.value.slice(0,e.selectionStart)+'#'
            const top=probe.scrollHeight-parseFloat(cs.paddingBottom)-line-e.scrollTop
            probe.remove()
            return [top,e.clientHeight,e.getBoundingClientRect().top,innerHeight,line]
        }""")
        assert top>=-3 and top+4*line<=height,(self.w,name,version,top,height)
        assert view+top>=-3 and view+top+4*line<=client,(self.w,name,view,top,client)
        print('  selection',name,version,len(part),'chars, title offset',round(top),'px',flush=True)

    def open_case(self,name):
        self.tap(f'[data-ticket-open="{name}"]')
        self.ticket(name)
        assert self.p.url.endswith(f'#/debug/{name}/week-7')
        expect(self.q('#ticketLab a[href="#/weeks/7"]')).to_be_visible()

    def back_to_work(self):
        self.tap('#ticketLab a[href="#/weeks/7"]')
        self.ready('weeks/7')

    def verify_revisit(self,name,others,work):
        self.open_day(5)
        self.go('weeks')
        names=[name,*others]
        assert self.work(names)==work
        self.snap('shelf','#ticketVersions')
        self.locate(name,1)
        self.open_case(name)
        expect(self.q('#ticketSync')).to_contain_text('已收录')
        for key,selector in FIELD.items():
            expect(self.q(selector)).to_have_value(CASES[name][key])
        if others:
            # The fourth source is the analysis box above the ticket; it
            # contributes to the Markdown even though it lives outside the form.
            self.q('#diagnosis').fill(CASES[name]['notes']+' 另记一条未复测假设。')
            expect(self.q('#ticketSync')).to_contain_text('未同步')
            self.q('#diagnosis').fill(CASES[name]['notes'])
            expect(self.q('#ticketSync')).to_contain_text('已收录')
        # A local edit must not silently change the submitted work.
        self.q('#ticketActual').fill(CASES[name]['update'])
        expect(self.q('#ticketSync')).to_contain_text('未同步')
        assert self.stored()['works']['6']==work
        self.snap('unsynced','#ticketSync')
        self.p.reload()
        self.ticket(name)
        expect(self.q('#ticketActual')).to_have_value(CASES[name]['update'])
        expect(self.q('#ticketSync')).to_contain_text('未同步')
        self.back_to_work()
        assert self.work(names)==work
        self.open_case(name)
        changed=self.append(name,2)
        self.back_to_work()
        assert self.work(names)==changed
        self.locate(name,2)
        self.shot('located')
        self.locate(name,1,previous=True)
        self.shot('previous')
        for other in others:
            self.locate(other,1)
        if others:
            # Insert learner text above the saved versions; the index must
            # follow their new boundaries and ignore this fenced quotation.
            fence=chr(96)*8
            excerpt='个人摘要\n'+fence+'text\n'+self.editions[(name,1)]+'\n'+fence+'\n'
            self.q('#work').fill(excerpt+changed)
            assert self.work(names)==excerpt+changed
            self.locate(name,2)
            self.q('#work').fill(changed)
            assert self.work(names)==changed
        week=self.download('[data-action="workDownload:6"]')
        portfolio=self.download('[data-action=portfolio]')
        for md in (week,portfolio):
            assert changed in md
            assert md.count(CASES[name]['actual'])==md.count(CASES[name]['update'])==1
            assert md.index(CASES[name]['actual'])<md.index(CASES[name]['update'])
            assert md.count('待复测')>=2
            for other in others:
                assert md.count(CASES[other]['actual'])==1
            if others:
                assert md.count(PREVIOUS)==1
        self.open_case(name)
        expect(self.q('#ticketSync')).to_contain_text('已收录')
        self.ungraded()
        self.layout()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int)
    parser.add_argument('--shots',type=Path)
    args=parser.parse_args()
    args.preview=None
    if args.shots:
        args.shots.mkdir(exist_ok=True,parents=True)
    service=nullcontext(f'http://127.0.0.1:{args.port}/') if args.port else site()
    with service as base,sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome')
        db=json.load(urlopen(base+'api/library',timeout=30))
        for width,name,others in [(320,BRIDGE,[]),(390,ROUTER,[]),(1440,BRIDGE,[ROUTER])]:
            s=Learner(browser,base,db,width,args)
            s.editions={}
            if others:
                s.go('weeks')
                s.link('weeks/7')
                s.q('#work').fill(PREVIOUS)
            work=s.write(name)
            for other in others:
                work=s.write(other)
            s.verify_revisit(name,others,work)
            assert not s.errors,s.errors
            s.ctx.close()
            print('PASS',width,name,'lesson, logs, first version, next day, stale draft, latest selection and portfolio',flush=True)
        browser.close()


if __name__=='__main__':
    main()
