"""Read-only onboarding follow-up. Run beside onboarding.py, optionally --shots DIR or --port N."""
import argparse
import json
from pathlib import Path
import sys
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

sys.dont_write_bytecode = True
from onboarding import EDGE, STUDY, Learner, local_site


class Visit(Learner):
    def configure(self, minutes):
        self.open_path("study")
        self.named(f"{minutes} 分钟")
        self.named("读源码与实测日志")
        self.named("启用计划")
        self.q("#main .stAgenda").wait_for()

    def check_home(self, path, minutes, count, total):
        self.home()
        assert self.hero().split("/study-")[0] == path, self.hero()
        duration = self.q("#main .hero .time")
        expect(duration).to_have_text(f"{minutes} 分钟")
        expect(duration).to_be_visible()
        expect(duration).to_be_in_viewport(ratio=1)
        expect(self.q(".stBanner")).to_contain_text(f"剩余 {count} 项，共约 {total} 分钟")
        self.capture(f"60-{count}-left")
        print(f"PASS {self.width}px {path} {minutes} min, {count} tasks / {total} min", flush=True)

    def feedback(self, correct, answer, href, label):
        if correct:
            self.quiz(answer)
        else:
            self.tap(f'#quiz [data-action="answer:{(answer+1)%3}"]')
        link = self.q("#quiz .feedback." + ("right" if correct else "bad") + " a").first
        expect(link).to_be_visible()
        expect(link).to_have_attribute("href", href)
        link.scroll_into_view_if_needed()
        self.capture(label + ("-right" if correct else "-wrong"))
        return link

    def sixty(self, edge, traffic):
        self.configure(60)
        expect(self.q(".stAgenda")).to_contain_text("待做 59 分钟")
        self.check_home(EDGE, 12, 6, 59)
        self.tap("#main .hero a.primary")
        self.arrive("lesson/edge")
        self.tap('[data-action="edgeFlip:2"]')
        self.tap(self.feedback(True, edge, STUDY, "day"))
        self.arrive("study")
        expect(self.q(".stAgenda")).to_contain_text("待做 47 分钟")
        self.check_home("#/first", 8, 5, 47)
        self.tap("#main .hero a.primary")
        self.arrive("first")
        for key, value in (("ns",100),("ew",100),("next",None),("obs",7),
                           ("next",None),("toggle",1),("toggle",2),("next",None)):
            attr = f'[data-value="{value}"]' if value is not None else ""
            self.tap(f'[data-fc="{key}"]'+attr)
        self.q('[data-fc="export"]').wait_for()
        self.tap('#main a[href^="#/project/traffic/quiz"]')
        self.arrive("project/traffic")
        self.feedback(False, traffic, STUDY, "traffic")
        link = self.feedback(True, traffic, STUDY, "traffic")
        expect(self.q("#quiz .feedback.right")).to_contain_text("实战通关还需本机重跑")
        self.tap(link)
        self.arrive("study")
        expect(self.q(".stAgenda")).to_contain_text("已做约 27 分钟 待做 31 分钟")
        self.check_home("#/lesson/binary", 14, 3, 31)
        assert self.p.evaluate("""()=> {
          const d=JSON.parse(localStorage.getItem('ic-academy.v1'))
          return d.done.edge && !Object.keys(d.ran||{}).length
        }""")
        print(f"PASS {self.width}px traffic quiz offers the schedule after both answers, no run credited", flush=True)

    def origins(self, edge):
        self.configure(30)
        for path, marker in (("plans/spi-plan/2", '#planBench[data-index="2"][data-state=ready]'),
                             ("core/1/1", '#coToday[data-co="0.0"]')):
            self.open_path(path)
            for correct in (False, True):
                self.q(marker).wait_for()
                self.tap(f'#main a[href^="{EDGE}"]')
                self.arrive("lesson/edge")
                self.tap(self.feedback(correct, edge, "#/"+path, path.split("/")[0]))
                self.arrive(path.rsplit("/",1)[0])
                expect(self.p).to_have_url(self.base+"#/"+path)
                expect(self.q(marker)).to_be_visible()
            print(f"PASS {self.width}px wrong and right answers return to {path}", flush=True)

    def rest(self):
        self.p.clock.set_fixed_time("2027-01-02T09:00:00+08:00")
        self.p.reload()
        self.arrive("home")
        self.configure(30)
        self.home()
        assert self.hero() == STUDY, self.hero()
        expect(self.q(".hero")).to_contain_text("今天是休息日")
        expect(self.q(".hero")).to_contain_text("01/04 周一")
        self.capture("rest")
        self.tap("#main .hero a.primary")
        self.arrive("study")
        expect(self.q(".stAgenda")).to_contain_text("01/04 周一的任务")
        expect(self.q(".stAgenda")).to_contain_text("待做 20 分钟")
        expect(self.q(f'.stAgenda a[href^="{EDGE}"]').first).to_be_visible()
        self.capture("monday")
        print(f"PASS {self.width}px Saturday break opens Monday 01/04", flush=True)


def run(base, shots):
    with urlopen(base+"api/library", timeout=20) as response:
        data = json.load(response)
    edge = next(x["quiz"]["answer"] for c in data["chapters"] for x in c["lessons"] if x["id"]=="edge")
    traffic = next(x["quiz"]["answer"] for x in data["projects"] if x["id"]=="traffic")
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for width, task, args in ((320,"sixty",(edge,traffic)), (390,"sixty",(edge,traffic)),
                                  (320,"origins",(edge,)), (320,"rest",()), (1440,"rest",())):
            visit = Visit(browser,base,width,shots,errors)
            try:
                getattr(visit,task)(*args)
            except Exception as exc:
                message = f"{width}px {task}: {type(exc).__name__} {str(exc)[:500]}"
                print("FAIL", message, flush=True)
                errors.append(message)
                visit.capture(task+"-error")
            finally:
                visit.context.close()
        browser.close()
    if errors:
        raise AssertionError(errors)
    print("PASS read-only schedule, project feedback, SPI test plan and portfolio origins. No simulations.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int)
    parser.add_argument("--shots", type=Path)
    args = parser.parse_args()
    with local_site(args.port) as base:
        run(base, args.shots)
