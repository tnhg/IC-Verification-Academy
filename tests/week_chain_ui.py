"""Walk weeks 5 to 7 in read-only Chrome sessions. No simulation.

Keep next to bridge_ui.py. Run python tests/week_chain_ui.py [--shots DIR] [--port PORT].
"""
import argparse
from pathlib import Path
import sys
sys.dont_write_bytecode=True
from bridge_ui import Visit, site, expect, sync_playwright


class Walk(Visit):
    def route(self, dest):
        page="/".join(dest.split("/")[:2])
        self.q(f'#main[data-route="{page}"]').wait_for()
        assert self.page.url.endswith("#/"+dest)
        assert self.page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")

    def follow(self, dest, selector=None):
        a=self.q(selector or f'#main a[href="#/{dest}"]:visible').first
        expect(a).to_have_attribute("href","#/"+dest)
        (a.tap if self.width<600 else a.click)()
        self.route(dest)

    def join(self, dest):
        self.page.goto(self.base+"#/"+dest)
        self.route(dest)

    def work(self,n):
        field=self.q(f'#work[data-week="{n-1}"]')
        expect(field).to_be_editable()
        return field

    def lesson_chain(self):
        self.join("weeks/5")
        fifth=self.work(5).input_value()
        self.follow("assemble/1/week-5")
        for n,answers in enumerate(((1,0),(2,1),(1,0),(0,1)),1):
            self.q(f'#assembly[data-step="{n}"][data-state=ready]').wait_for()
            if n==3:
                self.tap('[data-sample="2"]')
                expect(self.q('#asPair')).to_contain_text('3C')
            for j,k in enumerate(answers):
                self.tap(f'[data-pick="{j}-{k}"]')
            self.tap('#asCheck')
            expect(self.q('#asFeedback')).to_contain_text('通过')
            if n==4:
                self.tap('#asSave')
                self.follow("weeks/5","#asNext a")
            else:
                self.follow(f"assemble/{n+1}/week-5","#asNext a")
        assert self.work(5).input_value().startswith(fifth+'\n\n')
        self.follow("weeks/6")
        self.arrive()
        sixth=self.work(6).input_value()
        self.follow("lesson/memuvm-path/week-6")
        self.q('#memuvmLab[data-state=ready]').wait_for()
        self.tap('#memuvmRead')
        self.tap('#memuvmNext')
        self.follow("lesson/memuvm-reset/week-6")
        self.q('#memuvmLab[data-state=ready]').wait_for()
        self.tap('#memuvmDiff')
        self.tap('#memuvmFail')
        expect(self.q('#weekBack a')).to_have_attribute('href','#/weeks/6')
        self.follow("project/memuvm/week-6")
        self.follow("weeks/6","#weekBack a")
        self.follow("project/uvm-alu/week-6")
        self.tap('#main [data-action="log"]')
        raw=self.q("#dialog pre").inner_text()
        assert [s for s in raw.splitlines() if s.startswith('ALU_TRACE sample=1 ')]==[
            "ALU_TRACE sample=1 a=206 b=198 result=404","ALU_TRACE sample=1 a=125 b=124 result=1"]
        self.page.keyboard.press('Escape')
        self.follow("debug/uvm-alu/week-6")
        expect(self.q('.weekAgain a')).to_have_attribute("href","#/weeks/6")
        self.follow("weeks/6","#weekBack a")
        assert sixth==self.work(6).input_value()
        self.follow("weeks/7")

    def ticket(self,mode):
        seventh=self.work(7)
        original=seventh.input_value()
        assert original.strip()
        if mode=="cleared":
            seventh.fill("")
        elif mode=="custom":
            seventh.fill("请保留我的标注\n项目为 ALU")
        before=seventh.input_value()
        self.follow("lesson/job-ticket/week-7")
        self.follow("project/uvm-alu/week-7")
        self.follow("debug/uvm-alu/week-7")
        self.q("#ticketLab[data-state=locked]").wait_for()
        expect(self.q("#weekBack a")).to_have_attribute("href","#/weeks/7")
        expect(self.q(".weekAgain a")).to_have_attribute("href","#/weeks/7")
        self.tap('[data-action="evidence:1"]')
        self.q('#ticketLab[data-state=ready]').wait_for()
        expect(self.q('#ticketScope')).to_be_visible()
        expect(self.q('.weekAgain a')).to_have_attribute("href","#/weeks/7")
        self.q("#diagnosis").fill("先看被动探针，正常 add_test 与故障 add_test 都是 seed 1。")
        self.q("#ticketExpect").fill("ADD 应返回 0x0194。")
        actual="注错组 L95–96，55 ns 返回 0x0008。"
        self.q("#ticketActual").fill(actual)
        self.q("#ticketClose").fill("去掉变异后复跑两个测试，核准 n、pending，再确认临时副本仍能被检出。")
        self.tap('#ticketPreview')
        expect(self.q("#ticketMarkdown")).to_contain_text(actual)
        self.page.keyboard.press("Escape")
        self.tap("#ticketAppend")
        expect(self.q('#ticketStatus')).to_contain_text("已追加")
        self.shot("ticket_"+mode,"#ticketStatus")
        self.tap('#ticketAppend')
        expect(self.q('#ticketStatus')).to_contain_text("相同内容")
        self.follow("weeks/7",".weekAgain a" if mode=="cleared" else '#ticketLab a[href$="#/weeks/7"]')
        after=seventh.input_value()
        assert after.count(actual)==1
        if before:
            assert after.startswith(before+"\n\n"),(mode,after[:75])
        else:
            assert original[:22] not in after and after.startswith("### "),after[:75]
        self.shot("work_"+mode,"#work")
        self.page.reload()
        expect(seventh).to_have_value(after)
        self.join("debug/uvm-alu/week-7")
        self.q('#ticketLab[data-state=ready]').wait_for()
        expect(self.q('#ticketActual')).to_have_value(actual)
        self.follow("weeks/7","#weekBack a")
        expect(seventh).to_have_value(after)
        assert not self.page.evaluate("""()=>{
          const s=JSON.parse(localStorage.getItem("ic-academy.v1"))
          return Object.keys(s.ran||{}).length||Object.keys(s.checks||{}).length
        }""")

    def reject_spurious(self):
        for dest in ("debug/uvm-alu/week-5","debug/uvm-alu/week-7/extra","lesson/memuvm-path/week-5"):
            self.join(dest)
            assert not self.q("#weekBack,.weekAgain").count(),dest


def run(base,shots):
    errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome")
        for width,mode in [(320,"default"),(390,"cleared"),(1440,"custom")]:
            v=Walk(browser,base,width,shots,errors)
            try:
                v.lesson_chain()
                v.ticket(mode)
                if width==320:v.reject_spurious()
                print(f"PASS {width}px weeks 5→6→7, RAM, memuvm, ALU, debug origins, report {mode}, duplicate and reload",flush=True)
            finally:
                v.ctx.close()
        browser.close()
    assert not errors,errors
    print("PASS isolated 3-week path without simulations")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shots',type=Path)
    parser.add_argument('--port',type=int)
    args=parser.parse_args()
    with site(args.port) as base:
        run(base,args.shots)
