"""Verify the four-beat exercise across real JSON downloads and fresh import profiles.

Run python -B tests/edge_backup_ui.py [--port N] [--shots DIR].
No profile data is injected into localStorage. Corrupt and legacy files are made
from the same bytes a student downloads. Each case gets a clean Chrome context.
"""
import argparse
from contextlib import contextmanager, nullcontext
import json
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p/'server.py').is_file())
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT/'tests'))
from journey_ui import Session, expect, site, sync_playwright, urlopen


PLAN = 'study-l.edge.0'
SOURCE = {'d': '0100', 'pos': 3}
DEFAULT = {'d': '0110', 'pos': 1}


class Reader(Session):
    def open_storage(self):
        if self.mobile:
            self.tap('#header [data-action=menu]')
        self.tap('#side [data-action=storage]')
        expect(self.q('#dialog [data-action=export]')).to_be_visible()

    def download(self):
        self.open_storage()
        with self.p.expect_download() as f:
            self.tap('#dialog [data-action=export]')
        download = f.value
        assert download.suggested_filename.endswith('.json')
        blob = download.path().read_bytes()
        doc = json.loads(blob)
        assert doc['version'] == 1
        self.p.keyboard.press('Escape')
        expect(self.q('#dialog')).not_to_be_visible()
        return blob

    def restore(self, blob):
        self.open_storage()
        self.q('#restore').set_input_files({
            'name': '进度备份.json', 'mimeType': 'application/json', 'buffer': blob
        })
        expect(self.q('#dialog')).not_to_be_visible()
        expect(self.q('#toast.on')).to_have_text('已合并学习记录')
        self.ready('home')
        data = self.stored()
        assert data['study']['prefs'] and not data['study']['prefs']['live']
        self.ungraded()
        return data

    def ungraded(self):
        data = self.stored()
        assert not any(data.get(k) for k in ['done', 'wrong', 'ran', 'predict'])
        assert not any(data['study'].get(k) for k in ['credits', 'marks', 'reviews', 'memory'])

    def wave(self, draft):
        bits, at = draft['d'], draft['pos']
        edge = self.q('#edge')
        expect(edge).to_be_visible()
        expect(edge.locator('.stepper span')).to_have_text(f'第 {at+1} / 4 拍')
        expect(edge.locator('[data-action^="edgeFlip:"]')).to_have_text(list(bits))
        expect(edge.locator(f'[data-action="edgeFlip:{at}"].sel')).to_have_count(1)
        rows = edge.locator('.linevalues').evaluate_all(
            'xs=>xs.map(x=>[...x.querySelectorAll("button")].map(b=>b.textContent).join(""))')
        assert rows == ['1234', '0'+bits[:3], bits], rows
        assert ('已改对' in edge.inner_text()) == (bits == '0100')
        self.ungraded()

    def go_home(self):
        self.q('#edge').evaluate('e=>e.scrollIntoView({block:"center"})')
        self.p.wait_for_function("""()=>JSON.parse(localStorage.getItem('ic-academy.v1'))
            .reader?.points?.edge?.part==='work'""")
        # The phone's menu button lives at the very top. Scrolling up to reach
        # it moves the reader bookmark, so reopen the homepage in a new tab.
        self.open_day(4)

    def read(self, draft, scheduled=True):
        path = 'lesson/edge/'+(PLAN+'/' if scheduled else '')+'at/work'
        self.href('.rdResume', path)
        self.hero(path if scheduled else 'lesson/edge/'+PLAN)
        self.tap('.rdResume')
        self.ready('lesson/edge')
        assert self.p.url.endswith('#/'+path), self.p.url
        expect(self.q('#studyDock')).to_have_attribute('data-key','l.edge.0')
        self.wave(draft)

    def evidence(self,draft):
        # A restored draft must select the matching archived observation,
        # including the cursor, even when the archive is opened afterwards.
        self.tap('#edgeScope > summary')
        scope = self.q('#edgeScope')
        expect(scope).to_have_attribute('data-state','ready')
        bits, step = draft['d'], draft['pos']+1
        expect(scope).to_have_attribute('data-bits',bits)
        expect(scope).to_have_attribute('data-step',str(step))
        expect(self.q('#esRaw')).to_contain_text(f'SAMPLE bits={bits} step={step} ')
        assert self.stored()['edgeDraft'] == draft
        self.ungraded()


def modified(original, *, draft=..., tag=..., old=False, no_reader=False):
    data = json.loads(original)
    body = data['data']
    if draft is not ...:
        body['edgeDraft'] = draft
    point = body['reader']['points']['edge']
    if tag is not ...:
        point['task'] = tag
    if old:
        del body['edgeDraft']
        del point['task']
    if no_reader:
        del body['reader']
    return json.dumps(data, ensure_ascii=False).encode('utf-8')


def checks(profile):
    # Use the real UI to generate a meaningful backup, with the cursor on a
    # different beat than the edited bit. No manual grading or simulation.
    with profile(320) as s:
        s.plan()
        s.home()
        s.begin()
        s.ready('lesson/edge')
        s.tap('[data-action="edgeFlip:2"]')
        s.tap('#edge [data-action=edgeNext]')
        s.wave(SOURCE)
        s.go_home()
        backup = s.download()
        source = json.loads(backup)['data']
        assert source['edgeDraft'] == SOURCE
        p = source['reader']['points']['edge']
        assert p['part'] == 'work' and p['task'] == PLAN, p
    with profile() as s:
        dst = s.restore(backup)
        assert dst['edgeDraft'] == SOURCE
        assert dst['reader']['points']['edge'] == p
        again = json.loads(s.download())['data']
        assert again['edgeDraft'] == SOURCE and again['reader']['points']['edge'] == p
        s.read(SOURCE)
        s.evidence(SOURCE)
        s.shot('backup-restored')
    print('PASS actual 320 export, clean desktop import, second export, planned bookmark and scope sample')

    for reset in (False, True):
        with profile(390) as s:
            s.plan()
            s.home()
            s.begin()
            s.ready('lesson/edge')
            s.tap('[data-action="edgeFlip:0"]')
            local = {'d': '1110', 'pos': 0}
            s.wave(local)
            if reset:
                s.tap('#edge [data-action=edgeReset]')
                local = DEFAULT
                s.wave(local)
            s.go_home()
            assert s.stored()['edgeDraft'] == local
            assert s.restore(backup)['edgeDraft'] == local
            s.read(local)
            s.evidence(local)
            s.shot('backup-reset' if reset else 'backup-local')
        print('PASS 390 local', 'explicit reset' if reset else 'edited first D', 'wins after restart and import')

    # Invalid snapshots must be rejected as a unit, without losing a valid
    # bookmark or loading the cursor alone. Boolean values are not integers.
    bad = [dict(SOURCE, d=x) for x in ('101','01001','10X1','1111\n',1010,['0','1','0','0'])]
    bad += [dict(SOURCE, pos=x) for x in (-1,4,1.5,True,'2',None)]
    bad += [{'pos': 2}, {'d': '0100'}]
    for draft in bad:
        with profile() as s:
            assert s.restore(modified(backup, draft=draft)).get('edgeDraft') is None, draft
            s.read(DEFAULT)
    print('PASS',len(bad),'malformed bit strings, cursor values and missing fields ignored')

    with profile() as s:
        extra = dict(SOURCE, oldQ='1111', newQ='1111', solved=True)
        assert s.restore(modified(backup,draft=extra))['edgeDraft'] == SOURCE
        s.read(SOURCE)
    print('PASS old/new Q recomputed from D, extra fields discarded')

    for older in (False, True):
        with profile() as s:
            data = s.restore(modified(backup,old=True,no_reader=older))
            assert data.get('edgeDraft') is None
            if older:
                expect(s.q('.rdResume')).to_have_count(0)
                s.hero('lesson/edge/'+PLAN)
                s.begin()
                s.ready('lesson/edge')
                s.wave(DEFAULT)
            else:
                s.read(DEFAULT,scheduled=False)
    print('PASS version 1 with no waveform or task, with and without a reader record')

    stale = []
    for tag in ('study-l.binary.0', 'study-l.edge.99', 'study-l.edge.0/at/work', [PLAN]):
        with profile() as s:
            merged = s.restore(modified(backup,tag=tag))
            assert merged['edgeDraft'] == SOURCE
            left = json.loads(s.download())['data']['reader']['points']['edge'].get('task')
            if left is not None:
                stale.append(left)
            s.read(SOURCE,scheduled=False)
            assert 'binary' not in s.p.url
    print('PASS wrong-lesson, nonexistent, malformed and non-text tasks cannot select a reading route')
    assert not stale, f'invalid task survived a fresh export: {stale}'
    print('PASS re-export contains no invalid schedule task')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port',type=int)
    ap.add_argument('--shots',type=Path)
    args = ap.parse_args()
    args.preview = None
    if args.shots:
        args.shots.mkdir(parents=True,exist_ok=True)
    service = nullcontext(f'http://127.0.0.1:{args.port}/') if args.port else site()
    with service as base, sync_playwright() as pw:
        db = json.load(urlopen(base+'api/library',timeout=30))
        browser = pw.chromium.launch(channel='chrome')

        @contextmanager
        def profile(width=1440):
            s = Reader(browser,base,db,width,args)
            try:
                yield s
                assert not s.errors, s.errors
            finally:
                s.ctx.close()

        try:
            checks(profile)
        finally:
            browser.close()


if __name__ == '__main__':
    main()
