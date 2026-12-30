"""Route and interaction smoke tests in a disposable Chrome profile. Requires playwright."""
import json
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:38180/'
report = Path(__file__).resolve().parents[1] / 'output/playwright'
report.mkdir(exist_ok=True, parents=True)
data = json.load(urlopen(BASE+'api/library'))
lessons = [l for c in data['chapters'] for l in c['lessons']]+data['source']+data['jobs']['lessons']
problems = []
study_pages = {'study':'#studyStart','study/review':'#studyReview','study/outline':'#studyOutline'}
factory_cases = ('fac-type','fac-path','fac-order')
drain_cases = ('path','overlap','rearm')
byte_cases = ('mask','field','repeat')
lock_cases = ('pair','child','grab')
pack_cases = ('order','align','swap')
triage_cases = {'runs/triage/'+c['id']:c for c in data['triage']['cases']}
assert len(triage_cases)==len(data['triage']['cases'])>=7
assert {p['id']:len(p['points']) for p in data['plans']}=={'spi-plan':2,'uart-plan':2,'fifo-plan':3}
plan_steps = {f"plans/{plan['id']}/{step}":step for plan in data['plans']
              for step in range(1,len(plan['points'])+2)}  # one extra page for closure
assert len(data['core'])==12 and all(len(u['days'])==5 for u in data['core'])
core_days = {f'core/{u+1}/{d+1}':(u,d,day)
             for u,unit in enumerate(data['core']) for d,day in enumerate(unit['days'])}


def visit(page, route):
    page.goto(BASE+'#/'+route)
    parent = route.rsplit('/',1)[0] if route in core_days or route in plan_steps or route in triage_cases else route
    page.locator('#main[data-route="'+parent+'"] h1').first.wait_for(timeout=5000)
    if route=='plans':
        page.locator('#planShelf').wait_for()
        assert {a.get_attribute('href') for a in page.locator('#planShelf .plGoals a').all()}=={'#/'+r for r in plan_steps}
    if route in plan_steps:
        plan_id=parent.split('/')[1]
        page.locator(f'#planBench[data-key="{plan_id}"][data-index="{plan_steps[route]}"][data-state=ready]').wait_for()
    if route=='core':
        assert page.locator('.coCatalog .coItem').count()==12
    if route in core_days:
        # The route key is shared across a unit. Wait for the requested day, too.
        u,d,day = core_days[route]
        page.locator(f'#coToday[data-co="{u}.{d}"]').wait_for()
        assert page.locator('#coToday .coResources a').count()==len(day['ids']),route
        if 'source' in day:
            page.locator('#coSource[data-status=ready]').wait_for()
            src=day['source']
            assert page.locator('#coSource .coLine').count()==src['end']-src['start']+1,route
        else:
            assert page.locator('#coSource').count()==0,route
    if route.startswith('project/') or route.startswith('lesson/uvm-'):
        page.locator('#sourceCode .codebody').first.wait_for(timeout=5000)
    if route.startswith('practice/'):
        page.locator('#predictCode div').first.wait_for(timeout=5000)
    if route in ('lesson/ram-ports','project/ram'):
        page.locator('#ramView .ramSelect').wait_for()
    if route in ('project/rv32i','lesson/signed-load','lesson/retire-trace'):
        page.locator('#retireLab[data-state=ready]').wait_for()
    if route in ('project/divider','lesson/div-steps'):
        page.locator('#dividerLab[data-state=ready]').wait_for()
    if route in ('project/axigpio','lesson/w1c-priority'):
        page.locator('#gpioLab[data-state=ready]').wait_for()
    if route in ('project/rr','lesson/rr-rotate'):
        page.locator('#rrView [data-rr-step="0"]').wait_for()
    if route.startswith('practice/report-'):
        page.locator('#reportLab[data-state=ready]').wait_for()
    if route.startswith('stimulus/'):
        page.locator('#driveLab[data-state=ready]').wait_for()
    if route.startswith('practice/seq-'):
        page.locator('#sequenceLab[data-state=ready]').wait_for()
    if route.startswith('constraints/'):
        page.locator('#csReport[data-mode=preview]').wait_for()
    if route.startswith('practice/rnd-'):
        page.locator('#randomLab[data-state=ready]').wait_for()
    if route.startswith('properties/'):
        page.locator('#prReport[data-mode=preview] #prSample').wait_for()
    if route.startswith('practice/evt-'):
        page.locator('#eventLab[data-state=ready]').wait_for()
    if route in ('project/apbscore','lesson/apb-scoreboard','lesson/apb-merge','lesson/sv-hit-union'):
        page.locator('#apbscoreLab[data-state=ready]').wait_for(timeout=5000)
    if route in ('project/vending','lesson/vending-sale','lesson/vending-buttons','lesson/sv-coin-cap','lesson/sv-bcd-read'):
        page.locator('#vendingLab[data-state=ready]').wait_for()
    if route in ('project/cachewb','lesson/cache-lines','lesson/cache-victim','lesson/sv-mask-expand'):
        page.locator('#cachewbLab[data-state=ready]').wait_for()
    if route in ('project/power','lesson/power-count','lesson/power-fault'):
        page.locator('#powerLab[data-state=ready]').wait_for()
    if route.startswith('bins/'):
        page.locator('#binLab[data-state=ready] #bnReport[data-mode=preview] #bnSample').wait_for()
    if route.startswith('practice/tlm-'):
        page.locator('#tlmLab[data-state=ready]').wait_for()
    if route.startswith('practice/fac-'):
        page.locator('#factoryLab[data-state=ready] #facCreate').wait_for()
    if route.startswith('practice/drn-'):
        page.locator('#drainLab[data-state=ready] #drnFault').wait_for()
    if route.startswith('practice/byt-'):
        page.locator('#byteLab[data-state=ready] #bytCheck').wait_for()
    if route.startswith('practice/lck-'):
        page.locator('#lockLab[data-state=ready] #lckGrant').wait_for()
    if route in ('project/fir4','lesson/fir4-window','lesson/fir4-stall'):
        page.locator('#fir4Lab[data-state=ready]').wait_for()
    if route in ('project/spi-master','lesson/spi-echo'):
        page.locator('#spiByte[data-state=ready]').wait_for()
    if route in ('lesson/uvm-pred-hook','lesson/uvm-pred-check','lesson/job-pred-review'):
        page.locator('#predScope[data-state=ready]').wait_for()
    if route in ('project/apbsram','lesson/apbsram-counts','lesson/apbsram-mutations'):
        page.locator('#apbsramLab[data-state=ready]').wait_for()
    if route in ('lesson/sv-miso-release','lesson/sv-miso-share'):
        page.locator('#misoLab[data-state=ready]').wait_for()
    if route in ('project/spislave','lesson/spi-edge','lesson/spi-commit'):
        page.locator('#spislaveLab[data-state=ready]').wait_for()
    if route in ('lesson/uvm-bash-flip','lesson/uvm-bash-mask','lesson/job-bash-review'):
        page.locator('#bashScope[data-state=ready]').wait_for()
    if route in ('project/nec','lesson/nec-envelope','lesson/nec-snapshot'):
        page.locator('#necLab[data-state=ready]').wait_for()
    if route in ('project/apbi2s','lesson/apbi2s-stream','lesson/apbi2s-irq'):
        page.locator('#apbi2sLab[data-state=ready]').wait_for()
    if route=='lesson/job-apbi2s-coverage':
        page.locator('#branchCase[data-state=ready]').wait_for()
    if route=='lesson/secded-scrub':
        page.locator('#scrubLab[data-state=ready]').wait_for()
    if route=='lesson/sv-word-start':
        page.locator('#wordScope[data-state=ready]').wait_for()
    if route=='lesson/sv-cast-order':
        page.locator('#castOrder[data-state=ready]').wait_for()
    if route in ('project/secded','lesson/secded-map','lesson/secded-flags'):
        page.locator('#secdedLab[data-state=ready]').wait_for()
    if route=='lesson/sv-handle-pass':
        page.locator('#handlePass[data-state=ready]').wait_for()
    if route=='lesson/job-field-migrate':
        page.locator('#flagBridge[data-state=ready]').wait_for()
    if route in ('project/vga','lesson/vga-raster','lesson/vga-tear'):
        page.locator('#vgaLab[data-state=ready]').wait_for()
    if route=='lesson/job-first-pixel':
        page.locator('#bootStudy[data-state=ready]').wait_for()
    if route=='lesson/sv-pulse-window':
        page.locator('#pulseWin[data-state=ready]').wait_for()
    if route in ('project/banks','lesson/banks-contend','lesson/banks-response'):
        page.locator('#banksLab[data-state=ready]').wait_for()
    if route in ('project/memuvm','lesson/memuvm-path','lesson/memuvm-reset'):
        page.locator('#memuvmLab[data-state=ready]').wait_for()
    if route in ('weeks/5','project/uvm-async'):
        page.locator('#identityLab[data-state=ready]').wait_for()
    if route.startswith('assemble/'):
        page.locator('#assembly[data-state=ready][data-step="'+route[-1]+'"]').wait_for()
    if route in ('project/mesi','lesson/mesi-state','lesson/mesi-proof'):
        page.locator('#mesiLab[data-state=ready]').wait_for()
    if route in ('lesson/sv-full-witness','lesson/sv-env-filter','lesson/job-bound'):
        page.locator('#witnessLab[data-state=ready]').wait_for()
    if route in ('lesson/sv-full-witness','lesson/sv-env-filter','lesson/sv-past-valid'):
        page.locator('#wvClass[data-state=ready]').wait_for()
    if route in ('project/cdcbus','lesson/cdc-sample','lesson/cdc-return'):
        page.locator('#cdcbusLab[data-state=ready]').wait_for()
    if route=='lesson/job-cdc-tools':
        page.locator('#cdcReview[data-state=ready]').wait_for()
    if route=='lesson/job-field-review':
        page.locator('#irqLab[data-state=ready]').wait_for()
    if route=='lesson/job-bank-study':
        page.locator('#bankStudy[data-state=ready]').wait_for()
    if route=='lesson/sv-bank-map':
        page.locator('#bankMap[data-state=ready]').wait_for()
    if route.startswith('practice/vsq-'):
        page.locator('#vseqLab[data-state=ready] #vsqDiff').wait_for()
    if route=='lesson/uvm-factory':
        page.locator('#factoryDesk[data-state=ready]').wait_for()
    if route.startswith('practice/fld-'):
        page.locator('#fieldLab[data-state=ready] #fldDiff').wait_for()
    if route=='lesson/job-alu-probe':
        page.locator('#aluProbe[data-state=ready]').wait_for(timeout=14000)
    if route=='weeks/6':
        page.locator('#weekBridge[data-state=ready]').wait_for(timeout=14000)
    if route.startswith('practice/bar-'):
        page.locator('#barrierLab[data-state=ready] #barDiff').wait_for()
    if route in ('project/credit','lesson/credit-return','lesson/credit-queue'):
        page.locator('#creditLab[data-state=ready]').wait_for()
    if route=='lesson/job-credit-selection':
        page.locator('#creditPlan[data-state=ready]').wait_for()
    if route.startswith('practice/tap-'):
        page.locator('#tapLab[data-state=ready] #tapCompare').wait_for()
    if route.startswith('practice/pck-'):
        page.locator('#packLab[data-state=ready] #pckFrame').wait_for()
    if parent=='runs/triage':
        # Every detail shares its route with the queue, so also wait for the new case and verified text.
        case = triage_cases.get(route,data['triage']['cases'][0])
        page.locator(f'#triage[data-state=ready][data-id="{case["id"]}"] #trCheck:enabled').wait_for()
        assert page.locator('#trQueue .trCase').count()==len(triage_cases)
        assert page.locator('#trSelect').input_value()==case['id']
        assert page.locator('#trLog [data-row]').count()==case['log']['end']-case['log']['start']+1
        assert page.locator('#trCode [data-row]').count()==case['code']['end']-case['code']['start']+1
        assert page.locator('#trLog [data-row="'+str(case['log']['line'])+'"]').is_enabled()
    if route in study_pages:
        page.locator(study_pages[route]).wait_for()
    if route in ('project/uartvote','lesson/uart-bits','lesson/uart-noise'):
        page.locator('#uartvoteLab[data-state=ready]').wait_for()
    if route in ('project/manchester','lesson/manchester-pairs','lesson/manchester-phase'):
        page.locator('#manchesterLab[data-state=ready]').wait_for()
    if route in ('project/cachewb','lesson/cache-lines','lesson/cache-victim'):
        page.locator('#cachewbLab[data-state=ready]').wait_for()
    if route in ('project/syncfifo','lesson/fifo-edge','lesson/fifo-wrap'):
        page.locator('#syncfifoLab[data-state=ready]').wait_for()
    if route in ('lesson/sv-funnel','lesson/sv-implication','project/apbtimer'):
        page.locator('#lineageLab[data-state=idle]:not([open]) > summary').wait_for()
        if route=='lesson/sv-funnel':
            page.locator('#lineageLab > summary').click()
            page.locator('#lineageLab[data-state=ready] #lineagePins').wait_for()
    if route in ('lesson/rle-count','lesson/rle-last','project/rle'):
        page.locator('#rleLab[data-state=ready]').wait_for()
    if route in ('lesson/router-hold','lesson/router-slots','project/router2'):
        page.locator('#routerLab[data-state=ready]').wait_for()
    if route.startswith('scorecode/'):
        page.locator('#scoreLab[data-state=ready]').wait_for()
    if route.startswith('methods/'):
        page.locator('#methodLab[data-state=ready]').wait_for()
    if route in ('lesson/timer-reload','lesson/timer-w1c','project/apbtimer'):
        page.locator('#timerLab[data-state=ready]').wait_for()
    if route.startswith('practice/cfg-'):
        page.locator('#configLab[data-state=ready]').wait_for()
    if route=='first':
        page.locator('#firstLab[data-state=ready]').wait_for()
    if route=='runs/signoff':
        page.locator('#signoff[data-state=ready]').wait_for()
    if route in ('project/traffic','lesson/light-count','lesson/light-reset'):
        page.locator('#trafficLab[data-state=ready]').wait_for()
    if route in ('project/ttt','lesson/ttt-bits','lesson/ttt-monitor'):
        page.locator('#tttLab[data-state=ready]').wait_for()
    if route in ('project/nmea','lesson/nmea-commit','lesson/nmea-hold'):
        page.locator('#holdLab[data-state=ready]').wait_for()
    if route in ('project/axiswide','lesson/stream-bytes','lesson/stream-score','lesson/sv-slice'):
        page.locator('#axisLab[data-state=ready]').wait_for()
    if route.startswith('workshop/'):
        page.locator('#expr').wait_for()
    if page.locator('body').evaluate('(el)=>el.scrollWidth>el.clientWidth+2'):
        problems.append(('overflow',route,page.viewport_size))
    if page.get_by_text('undefined',exact=True).count():
        problems.append(('undefined',route))


with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome')
    page = browser.new_page(viewport={'width':1440,'height':950})
    page.on('pageerror',lambda exc:problems.append(str(exc)))
    page.on('response',lambda res:problems.append((res.status,res.url)) if res.status>=400 else None)
    page.set_default_timeout(5000)
    routes = (['home','assemble/1','assemble/2','assemble/3','assemble/4','core',*core_days,'plans',*plan_steps,*study_pages,'first','path','source','jobs','terms','review','wave','projects','map','assertions','reorder',
               'runs','runs/closure','runs/signoff','runs/triage',*triage_cases,'runs/history']+
              ['lesson/'+x['id'] for x in lessons]+['project/'+x['id'] for x in data['projects']]+
              [g+'/'+x['id'] for g in ('assertions','reorder','workshop','stimulus','constraints','methods','scorecode','properties','bins') for x in data[g]]+
              ['practice/'+x['id'] for x in data['exercises']]+['weeks/'+str(i+1) for i in range(len(data['weeks']))]+
              ['debug/'+x['project'] for x in data['faults']])
    lab_shots = {'scorecode/score-fire':'#scoreLab','project/power':'#powerLab','practice/evt-slice':'#eventLab','properties/keep-word':'#prRows',
                 'project/syncfifo':'#syncfifoLab','practice/tlm-snapshot':'#tlmLab',
                 'project/uartvote':'#uartvoteLab','practice/fac-order':'#factoryLab',
                 'project/manchester':'#manchesterLab','practice/drn-rearm':'#drainLab',
                 'project/cachewb':'#cachewbLab','practice/byt-repeat':'#byteLab',
                 'practice/lck-child':'#lockLab','runs/triage/count-c':'.trTrace',
                 'practice/pck-align':'#packLab','practice/tap-order':'#tapLab',
                 'lesson/job-field-review':'#irqLab','lesson/sv-bank-map':'#bankMap',
                 'practice/vsq-join':'#vseqLab','lesson/uvm-factory':'#factoryDesk',
                 'practice/fld-compare':'#fieldLab','lesson/job-alu-probe':'#apRuns',
                 'project/fir4':'#fir4Lab','lesson/spi-echo':'#spiByte','lesson/uvm-pred-hook':'#predScope',
                 'project/apbsram':'#apbsramLab','lesson/sv-miso-release':'#misoLab','lesson/sv-miso-share':'#misoLab',
                 'project/spislave':'#spislaveLab','lesson/uvm-bash-flip':'#bashScope',
                 'project/nec':'#necLab','project/apbi2s':'#apbi2sLab','lesson/job-apbi2s-coverage':'#branchCase',
                 'lesson/secded-scrub':'#scrubLab','lesson/sv-word-start':'#wordScope','lesson/sv-cast-order':'#castOrder',
                 'project/secded':'#secdedLab','lesson/sv-handle-pass':'#handlePass',
                 'lesson/job-field-migrate':'#flagBridge','lesson/objects':'#objectMap',
                 'project/vga':'#vgaLab','lesson/sv-pulse-window':'#pulseWin','lesson/job-first-pixel':'#bootStudy',
                 'project/banks':'#banksLab','assemble/3':'#assembly','project/memuvm':'#memuvmLab','weeks/5':'#identityLab',
                 'lesson/job-bound':'#witnessLab','project/mesi':'#mesiLab',
                 'lesson/job-cdc-tools':'#cdcReview','project/cdcbus':'#cdcbusLab','practice/bar-reset':'#barrierLab',
                 'lesson/job-credit-selection':'#creditPlan','project/credit':'#creditLab',
                 'bins/bin-gate':'#bnData','lesson/sv-funnel':'#lineageLab'}
    assert {x['id'] for x in data['exercises'] if x['runner']=='factorylab'}==set(factory_cases)
    assert {'lesson/uvm-'+name for name in factory_cases}<=set(routes)
    assert {'lesson/uart-bits','lesson/uart-noise','lesson/job-fac-review','debug/uartvote'}<=set(routes)
    assert {x['id'] for x in data['exercises'] if x['runner']=='drainlab'}=={'drn-'+s for s in drain_cases}
    assert {'lesson/uvm-drain-'+name for name in drain_cases}<=set(routes)
    assert {'lesson/manchester-pairs','lesson/manchester-phase','lesson/job-drain-review','debug/manchester'}<=set(routes)
    assert {x['id'] for x in data['exercises'] if x['runner']=='bytelab'}=={'byt-'+s for s in byte_cases}
    assert {'lesson/uvm-byte-'+name for name in byte_cases}<=set(routes)
    assert {'lesson/cache-lines','lesson/cache-victim','lesson/job-byte-review','debug/cachewb'}<=set(routes)
    assert {x['id'] for x in data['exercises'] if x['runner']=='locklab'}=={'lck-'+s for s in lock_cases}
    assert {'lesson/uvm-lock-'+name for name in lock_cases}<=set(routes)
    assert 'lesson/job-lock-review' in routes
    assert {x['id'] for x in data['exercises'] if x['runner']=='packlab'}=={'pck-'+s for s in pack_cases}
    assert {'lesson/uvm-pack-'+name for name in pack_cases}<=set(routes)
    assert 'lesson/job-pack-review' in routes
    assert set(lab_shots)<=set(routes),set(lab_shots)-set(routes)
    for size in ((1440,950),(390,844)):
        page.set_viewport_size(dict(zip(('width','height'),size)))
        for route in routes:
            visit(page,route)
            if route in lab_shots:
                if route=='project/power':
                    page.locator('#powerDiff').click()
                elif route=='practice/evt-slice':
                    page.locator('#evtDiff').click()
                elif route=='properties/keep-word':
                    page.locator('[data-pr-mode="1"]').click()
                    page.locator('#prPlan').click()
                elif route=='practice/tlm-snapshot':
                    page.locator('[data-tlm-step="2"]').click()
                    assert page.locator('.tlmBox').last.locator('[data-used] span b').all_text_contents()==['3C','3C']
                elif route=='practice/fac-order':
                    page.locator('#facCreate').click()
                    assert page.locator('.facBox [data-site=left] span').all_text_contents()==['mul_tester','xor_tester']
                elif route=='lesson/job-alu-probe':
                    page.locator('[data-ap-test=random_test]').click()
                    page.locator('[data-ap-mode=inline]').click()
                    assert 'AT_REQ ns=75 id=2 op=0 a=227 b=145' in page.locator('#apRuns').inner_text()
                elif route=='lesson/job-field-review':
                    page.locator('#irqCase').select_option('11')
                    page.locator('#irqLab[data-step="11"]').wait_for()
                elif route=='lesson/sv-bank-map':
                    page.locator('#bmPresetAlias').click()
                    page.locator('#bankMap[data-clashes="1"][data-accepts="3"]').wait_for()
                elif route=='practice/vsq-join':
                    page.locator('#vsqDiff').click()
                    page.locator('#vseqLab[data-ns="45"]').wait_for()
                elif route=='lesson/uvm-factory':
                    if not page.locator('#fdGuide').evaluate('d=>d.open'):
                        page.locator('#fdGuide > summary').click()
                    page.locator('#fdCheck').wait_for()
                elif route=='practice/fld-compare':
                    page.locator('#fldDiff').click()
                    page.locator('#fieldLab[data-step="3"]').wait_for()
                elif route=='project/fir4':
                    page.locator('#fir4First').click()
                    page.locator('#fir4Lab[data-mode=fault][data-tick="3"]').wait_for()
                elif route=='lesson/spi-echo':
                    page.locator('#sbTx [data-tx="7"]').click()
                    page.locator('#sbGuess').fill('41')
                    page.locator('#sbCheck').click()
                    page.locator('#spiByte[data-checked=right]').wait_for()
                elif route=='lesson/uvm-pred-hook':
                    page.locator('[data-pred-mode=busy]').click()
                    page.locator('#predScope[data-mode=busy]').wait_for()
                elif route=='project/apbsram':
                    page.locator('#apbsramFirst').click()
                    page.locator('#apbsramLab[data-mode=fault][data-tick="36"]').wait_for()
                    page.locator('#apbsramRead2').click()
                    assert 'DEADBEEF' in page.locator('#apbsramValues').inner_text().upper()
                elif route in ('lesson/sv-miso-release','lesson/sv-miso-share'):
                    ns=1411 if route.endswith('release') else 921
                    page.locator(f'#misoTimes [data-time="{ns}"]').click()
                    page.locator(f'#misoLab[data-ns="{ns}"]').wait_for()
                elif route=='project/spislave':
                    page.locator('#spislaveFirst').click()
                    page.locator('#spislaveLab[data-mode=fault][data-tick="270"]').wait_for()
                elif route=='lesson/uvm-bash-flip':
                    page.locator('[data-bash-case=stuck]').click()
                    page.locator('#bsReveal').click()
                    page.locator('#bashScope[data-case=stuck] #bsPinPair').wait_for()
                elif route=='project/nec':
                    page.locator('#necFirst').click()
                    page.locator('#necLab[data-mode=fault][data-tick="56250"]').wait_for()
                elif route=='project/apbi2s':
                    page.locator('#apbi2sDiff').click()
                    page.locator('#apbi2sLab[data-mode=fault][data-step="20"]').wait_for()
                elif route=='lesson/job-apbi2s-coverage':
                    page.locator('#bcInst').click()
                    page.locator('#branchCase[data-view=instance] #bcMeter').filter(has_text='6 / 8').wait_for()
                elif route=='lesson/secded-scrub':
                    page.locator('#scrubBlind').click()
                    page.locator('#scrubWitness').click()
                    page.locator('#scrubLab[data-mode=blind][data-tick="9"]').wait_for()
                elif route=='lesson/sv-word-start':
                    page.locator('[data-bw-slot="12"]').click()
                    page.locator('#wordScope[data-got="29"]').wait_for()
                elif route=='lesson/sv-cast-order':
                    page.locator('[data-bw-byte="255"]').click()
                    page.locator('#bwByteDown').click()
                    page.locator('#castOrder[data-byte="254"]').wait_for()
                elif route=='project/secded':
                    page.locator('#secdedOverall').click()
                    page.locator('#secdedLab[data-mask="4000000000"]').wait_for()
                    page.locator('#secdedDiff').click()
                    page.locator('#secdedLab[data-mode=fault][data-tick="13"]').wait_for()
                elif route=='lesson/objects':
                    if not page.locator('#objectMap').evaluate('el=>el.open'):
                        page.locator('#objectMap > summary').click()
                    page.locator('#objectMap[data-state=ready]').wait_for()
                elif route=='lesson/sv-handle-pass':
                    page.locator('[data-hp-group="1"]').click()
                    page.locator('[data-hp-at="0"]').click()
                    assert '12 · 新包' in page.locator('#hpRows').inner_text()
                elif route=='lesson/job-field-migrate':
                    page.locator('#fbMode').select_option('a31')
                    page.locator('[data-fb-tab=irq]').click()
                    page.locator('#flagBridge[data-tab=irq]').wait_for()
                elif route=='project/vga':
                    page.locator('#vgaFirst').click()
                    page.locator('#vgaLab[data-x="3"][data-y="240"]').wait_for()
                elif route=='lesson/job-first-pixel':
                    page.locator('#btCompare').click()
                    page.locator('#bootStudy[data-t="80"][data-run="1"]').wait_for()
                elif route=='lesson/sv-pulse-window':
                    page.locator('#pwEnd').click()
                    page.locator('#pulseWin[data-x="752"]').wait_for()
                elif route=='project/banks':
                    page.locator('#banksDiff').click()
                    page.locator('#banksLab[data-mode=fault][data-tick="5"]').wait_for()
                elif route=='project/memuvm':
                    page.locator('#memuvmDiff').click()
                    page.locator('#memuvmLab[data-mode=fault][data-tick="7"]').wait_for()
                elif route=='project/uartvote':
                    page.locator('#uartvoteDiff').click()
                    page.locator('#uartvoteLab[data-mode=fault][data-tick="4"]').wait_for()
                elif route=='project/manchester':
                    page.locator('#manchesterDiff').click()
                    page.locator('#manchesterLab[data-mode=fault][data-tick="2"]').wait_for()
                elif route=='practice/drn-rearm':
                    page.locator('#drnFault').click()
                    page.locator('#drainLab[data-fault=true][data-time="12"]').wait_for()
                    assert page.locator('.drnBox').last.locator('.drnCount strong').all_text_contents()==['2','1','1']
                elif route=='project/cachewb':
                    page.locator('#cachewbDiff').click()
                    page.locator('#cachewbLab[data-mode=fault][data-tick="15"]').wait_for()
                    note=page.locator('#cachewbExplain').inner_text()
                    assert '0x30' in note and 'ack=0' in note
                elif route=='practice/byt-repeat':
                    page.locator('#bytCheck').click()
                    page.locator('#byteLab[data-check=true]').wait_for()
                    assert '检查失败' in page.locator('.bytBox').last.inner_text()
                    page.locator('#bytRaw summary').click()
                    assert 'q=b542 mirror=a642 reports=2 bad=1' in page.locator('#bytRaw').inner_text()
                elif route=='practice/pck-align':
                    page.locator('#pckFrame').click()
                    page.locator('#packLab[data-frame=true]').wait_for()
                    assert page.locator('.pckBox').first.locator('[data-cell=bad]').count()==0
                    assert page.locator('.pckBox').last.locator('[data-cell=bad]').count()==4
                    page.locator('#pckRaw summary').click()
                    assert 'count=16 first=001 last=010 mismatch=13 bad=1' in page.locator('#pckRaw').inner_text()
                elif route=='practice/lck-child':
                    page.locator('#lckGrant').click()
                    page.locator('#lockLab[data-at="20"][data-grant=true]').wait_for()
                    assert '本次取件为空' in page.locator('.lckBox').last.inner_text()
                    page.locator('#lckCalc summary').click()
                    page.locator('[data-lck-owner="A"]').click()
                    assert page.locator('#lckAnswer strong').all_text_contents()==['C 读','空拍']
                elif route=='runs/triage/count-c':
                    row=page.locator('#trLog [data-row="45"]')
                    row.click()
                    assert row.get_attribute('aria-pressed')=='true'
                    assert 'L45' in page.locator('#trPick').inner_text()
                    row.click()
                    assert row.get_attribute('aria-pressed')=='false'
                elif route=='lesson/sv-funnel':
                    page.locator('[data-lineage-tick="14"]').click()
                    page.locator('[data-lineage-choice=transfer]').click()
                    page.locator('#lineageLab[data-result=right]').wait_for()
                page.locator(lab_shots[route]).screenshot(path=report/(route.replace('/','-')+str(size[0])+'.png'))
            if route in ['home','core','core/1/3','plans','plans/spi-plan/1','plans/fifo-plan/4',*study_pages,'lesson/edge','weeks/1','project/spi-master','wave','practice/nibble-order','lesson/uvm-driver',
                         'assertions/reset-guard','reorder/cross-id','practice/reset-check','runs','runs/closure','workshop/fire',
                         'project/axigpio','stimulus/drive-pattern','practice/seq-arb',
                         'constraints/byte-range','practice/rnd-hook','project/router2','project/rle','methods/write-copy','project/traffic','project/axiswide']:
                page.screenshot(path=report/(route.replace('/','-')+str(size[0])+'.png'))
        print('Checked',len(routes),'routes at',size,flush=True)
    page.set_viewport_size({'width':1280,'height':850})
    for width in [390,1280]:
        page.set_viewport_size({'width':width,'height':875})
        visit(page,'home')
        assert [a.get_attribute('href') for a in page.locator('.projectCard').all()]==[
          '#/project/traffic','#/project/pwm','#/project/ram']
        visit(page,'lesson/light-count')
        page.locator('[data-action="answer:1"]').click()
        page.locator('#quiz .right a[href="#/project/traffic"]').click()
        page.locator('#main[data-route="project/traffic"] #trafficLab[data-state=ready]').wait_for()
        page.locator('[data-action="answer:2"]').click()
        page.locator('#quiz [data-action=jumpRun]').click()
        assert page.locator('[data-action=run]').evaluate(
          '(b)=>document.activeElement===b && b.getBoundingClientRect().top<innerHeight && b.getBoundingClientRect().top>=0')
        assert page.locator('#runStatus').inner_text()=='' and '实战已通关' not in page.locator('#gate').inner_text()
        page.locator('[data-traffic-step="6"]').click()
        page.locator('#trafficNext').click()
        assert page.locator('#trafficLab').get_attribute('data-fault')=='mismatch'
        assert '77 ns' in page.locator('.tlStamp').inner_text()
        page.locator('#trafficNext').click()
        assert page.locator('#trafficLab').get_attribute('data-fault')=='stopped'
        page.locator('#trafficDiff').click()
        assert page.locator('#trafficLab').get_attribute('data-step')=='7'
        page.locator('#trafficQuiz summary').click()
        page.locator('[data-traffic-check="mutex"]').click()
        assert page.locator('#trafficFeedback').get_attribute('data-result')=='retry'
        page.locator('[data-traffic-check="phase"]').click()
        assert page.locator('#trafficFeedback').get_attribute('data-result')=='correct'
        page.locator('[data-traffic-mode=timing]').click()
        assert not page.locator('#trafficQuiz').is_visible()
        page.locator('#trafficDiff').click()
        assert '第 3 步 · 37 ns' in page.locator('.tlStamp').inner_text()
        page.locator('#trafficLog summary').click()
        assert [r.inner_text().split('got=')[-1] for r in page.locator('.tlRaw code').all()]==['001/100','010/100']
        page.locator('[data-traffic-step="8"]').click()
        assert [r.inner_text().split('got=')[-1] for r in page.locator('.tlRaw code').all()]==['100/001','100/001']
        assert page.locator('#trafficLab').get_attribute('data-fault')=='none'
        assert page.locator('body').evaluate('(el)=>el.scrollWidth<=el.clientWidth+2')
        page.locator('[data-traffic-mode=fault]').click()
        page.locator('#trafficDiff').click()
        assert page.locator('#trafficLab').get_attribute('data-fault')=='mismatch'
        visit(page,'project/axiswide')
        assert page.locator('[data-axis-lane="m2"].masked').count()==1
        page.locator('[data-axis-jump="hit"]').click()
        assert page.locator('#axisLab').get_attribute('data-tick')=='7'
        assert page.locator('[data-axis-lane="m2"].bad').count()==1
        assert page.locator('[data-axis-step="8"]').is_disabled()
        page.locator('[data-axis-mode="normal"]').click()
        page.locator('[data-axis-step="8"]').click()
        assert 'A1' in page.locator('.axReceived').inner_text().upper()
        visit(page,'methods/write-reply')
        page.locator('#methodArchive').click()
        page.locator('#methodFirst').wait_for()
        assert '-1' in page.locator('.mTable').inner_text()
        assert page.locator('#methodLab [data-m-row="1"]').get_attribute('aria-pressed')=='true'
    print('PASS beginner recommendations, quiz to project, run focus, both traffic comparisons, stream masks and UVM response archive on mobile and desktop',flush=True)
    visit(page,'project/axigpio')
    assert page.locator('#gpioLab').get_attribute('data-tick')=='3'
    page.locator('[data-gpio-step="4"]').click()
    assert page.locator('#gpioLab').get_attribute('data-tick')=='4'
    page.locator('[data-gpio-first]').click()
    assert page.locator('#gpioLab').get_attribute('data-tick')=='3'
    prediction=page.locator('.gpAnswer').inner_text()
    page.locator('[data-gpio-bit="2"]').click()
    assert prediction!=page.locator('.gpAnswer').inner_text()
    page.locator('[data-gpio-reset]').click()
    assert prediction==page.locator('.gpAnswer').inner_text()
    visit(page,'stimulus/drive-pattern')
    page.locator('#driveGuide summary').press('Enter')
    assert '46 ns' in page.locator('#driveGuide').inner_text()
    visit(page,'lesson/edge')
    page.locator('[data-action="edgeFlip:2"]').click()
    assert 'Q 更新为 0' in page.locator('#edge p').inner_text()
    page.locator('[data-action="edgeReset"]').click()
    page.locator('[data-action="answer:0"]').click()
    page.locator('#note').fill('自检备忘 <试题>')
    page.locator('[data-action="bookmark"]').click()
    visit(page,'review/wrong')
    page.locator('.lessonrow').first.click()
    page.locator('[data-action="answer:1"]').click()
    page.reload()
    assert page.locator('#note').input_value()=='自检备忘 <试题>'
    visit(page,'review/wrong')
    assert page.locator('.empty').count()==1
    visit(page,'project/spi-master')
    page.locator('[data-action="answer:1"]').click()
    assert '通关条件' in page.locator('#gate').inner_text()
    page.select_option('#selectFile',index=1)
    page.locator('.codebar').get_by_text('SPI_Master.v',exact=True).wait_for()
    page.locator('[data-action=log]').click()
    assert 'SWEEP PASS 1024' in page.locator('.log').inner_text()
    page.keyboard.press('Escape')
    visit(page,'weeks/1')
    page.locator('#work').fill('独立作品测试')
    for box in page.locator('.criterion input').all():
        box.check()
    page.reload()
    assert page.locator('#work').input_value()=='独立作品测试'
    assert '已完成自评' in page.locator('#weekStatus').inner_text()
    visit(page,'source')
    page.get_by_role('button',name='报告与收尾',exact=True).click()
    assert page.locator('.lessonrow').count()==11
    for name in drain_cases:
        assert page.locator(f'.lessonrow[href="#/lesson/uvm-drain-{name}"]').count()==1
    for name in ('uvm-ready-end','uvm-check-tail','uvm-pre-abort','uvm-finish-status'):
        assert page.locator(f'.lessonrow[href="#/lesson/{name}"]').count()==1
    page.locator('[data-action="topic:4"]').click()
    for name in byte_cases:
        assert page.locator(f'.lessonrow[href="#/lesson/uvm-byte-{name}"]').count()==1
    for name in ('uvm-bash-flip','uvm-bash-mask'):
        assert page.locator(f'.lessonrow[href="#/lesson/{name}"]').count()==1
    page.locator('[data-action="topic:3"]').click()
    for name in ('uvm-tlm-peek','uvm-tlm-snapshot','uvm-tlm-full'):
        assert page.locator(f'.lessonrow[href="#/lesson/{name}"]').count()==1
    page.locator('[data-action="topic:1"]').click()
    for name in factory_cases:
        assert page.locator(f'.lessonrow[href="#/lesson/uvm-{name}"]').count()==1
    page.keyboard.press('Control+k')
    page.locator('#query').fill('CPOL')
    assert page.locator('#matches .term').count()>=1
    page.keyboard.press('Escape')
    visit(page,'practice/nibble-order')
    page.locator('[data-action="predict:0"]').click()
    visit(page,'review/wrong')
    page.locator('.lessonrow').first.click()
    page.locator('[data-action="predict:1"]').click()
    assert '预测正确' in page.locator('#prediction').inner_text()
    visit(page,'review/wrong')
    assert page.locator('.empty').count()==1
    visit(page,'wave')
    page.locator('[data-action="wavePreset:3"]').click()
    assert '75%' in page.locator('.coverage').inner_text()
    page.locator('[data-action="waveFlipA:6"]').click()
    assert '100%' in page.locator('.coverage').inner_text()
    visit(page,'map')
    for index,trace in enumerate(data['architecture']['trace']):
        if index:
            page.locator('[data-action="mapNext"]').click()
        assert page.locator('.node.chosen').get_attribute('data-action')=='node:'+trace['node']
        page.locator('.codebody .lit').first.wait_for()
    page.locator('[data-action="node:wrmon"]').click()
    assert 'wr_monitor' in page.locator('.mapdetails h2').inner_text()
    for f in data['faults']:
        visit(page,'debug/'+f['project'])
        page.locator('[data-action="evidence:'+str(f['answer'])+'"]').click()
        assert '找到了关键证据' in page.locator('#finding').inner_text()
        ticket=page.locator('#ticketLab[data-project="'+f['project']+'"]')
        ticket.locator('button#ticketPreview,[role=alert]').first.wait_for(timeout=15000)
        assert ticket.get_attribute('data-state')=='ready',(f['project'],ticket.inner_text())
        assert page.locator('#ticketLab mark').text_content()==f['lines'][f['answer']]
        page.locator('[data-action=debugLog]').click()
        assert 'DETECTED' in page.locator('dialog[open] .log').inner_text()
        page.keyboard.press('Escape')
        page.locator('dialog').wait_for(state='hidden')
    def click(name):
        page.locator('[data-action="'+name+'"]').click()

    def close_modal():
        page.keyboard.press('Escape')
        page.locator('dialog').wait_for(state='hidden')

    for w in [360,390,1280]:
        page.set_viewport_size({'width':w,'height':800})
        visit(page,'assertions/reset-guard')
        assert page.locator('.tickScroll').evaluate('el=>el.scrollWidth===el.clientWidth')
        click('benchTick:8')
        assert '判断正确' in page.locator('#resolution').inner_text()
        visit(page,'reorder/missing')
        click('benchStep:6')
        assert '还有 1 笔' in page.locator('.qbox').first.inner_text()
        assert not page.locator('#resolution').inner_text()
        click('benchGuess:6')
        assert '判断正确' in page.locator('#resolution').inner_text()
    for x in data['assertions']:
        visit(page,'assertions/'+x['id'])
        click('benchTick:1')
        assert '已加入错题' in page.locator('#resolution').inner_text()
        visit(page,'review/wrong')
        page.reload()
        page.locator('.lessonrow').first.click()
        assert page.url.endswith('#/assertions/'+x['id'])
        click('benchTick:'+str(x['failCycle']))
        assert '判断正确' in page.locator('#resolution').inner_text()
        click('benchSwap')
        assert page.locator('.tick span.different').count()>0
        assert not page.locator('.tick:enabled').count()
        click('benchSwap')
        click('benchFile:faultLog')
        assert 'VIOLATION '+x['label']+' cycle='+str(x['failCycle'])+' ' in page.locator('.logKeys').inner_text()
        close_modal()
        click('benchFile:source')
        assert 'assert property' in page.locator('dialog .codebody').inner_text()
        close_modal()
    for x in data['reorder']:
        visit(page,'reorder/'+x['id'])
        first = [0,0]
        for step in range(1,len(x['events'])+2):
            click('benchStep:'+str(step))
            for j,box in enumerate(page.locator('.qbox').all()):
                if box.locator('.issue').count() and not first[j]:
                    first[j] = step
        assert first==[x['expected'],x['fifoExpected']],(x['id'],first)
        click('benchGuess:'+str(x['expected']))
        assert '判断正确' in page.locator('#resolution').inner_text()
        click('benchFile:log')
        assert 'RESULT by_id_first=%d fifo_first=%d'%(first[0],first[1]) in page.locator('.logKeys').inner_text()
        close_modal()
    for x in data['exercises']:
        if not x.get('faultLogKey'):
            continue
        visit(page,'practice/'+x['id'])
        click('predict:'+str(x['answer']))
        assert x['result'] in page.locator('#prediction').inner_text()
        click('svFaultLog:'+x['id'])
        assert 'UVM' in page.locator('dialog .log').inner_text()
        close_modal()
    visit(page,'review/wrong')
    assert page.locator('.empty').count()==1
    page.keyboard.press('Control+k')
    page.locator('#query').fill('跨 ID 先回')
    page.locator('#matches a').first.click()
    page.locator('#main[data-route="reorder/cross-id"]').wait_for()
    click('benchPrev')
    click('benchNext')
    assert page.locator('.events button.selected').get_attribute('data-action')=='benchStep:3'
    print('PASS assertion timing, dual scoreboards, reset logs, mobile samples and review',flush=True)
    for w in (360, 1330):
        page.set_viewport_size({'width':w,'height':850})
        visit(page,'lesson/pwm-phase')
        page.locator('[data-slot="0"]').click()
        assert '第 0、4 拍' in page.locator('.pulseNote').inner_text()
        page.locator('#delay').press('Home')
        page.locator('[data-slot="-1"]').click()
        assert '逐拍相同' in page.locator('.pulseNote').inner_text()
        page.locator('#duty').press('End')
        assert '93.75%' in page.locator('.pulseNote').inner_text()
        assert page.locator('.slot .digit1').count()==30
        visit(page,'project/systolic')
        for value, target in zip((-385,-384,-383,-129,-128,-127,127,128,129,383,384,385),
                                 (-2,-2,-1,-1,-1,0,0,1,1,1,2,2)):
            page.locator(f'[data-wide="{value}"]').click()
            assert page.locator('.numResult b').all_inner_texts()==[
                str(value/256),str((value+128)//256),str(target)]
        page.locator('[data-wide="128"]').click()
        assert page.locator('.numResult b').all_inner_texts()==['0.5','1','1']
        page.locator('.numeric').screenshot(path=report/f'quantize{w}.png')
    print('PASS PWM log sampling and fixed-point boundary checks',flush=True)
    for width in (360,1280):
        page.set_viewport_size({'width':width,'height':860})
        visit(page,'lesson/ram-ports')
        page.locator('#ramView [data-addr="4"]').click()
        assert page.locator('.ramRead b').all_inner_texts()==['0xA0','0xA4']
        page.locator('#ramView [data-bit="2"]').click()
        page.locator('#ramView .feedback.right').wait_for()
        page.locator('#ramView').screenshot(path=report/f'ram-{width}.png')
        visit(page,'project/rv32i')
        page.locator('#retireDiff').click()
        assert page.locator('[aria-current=step]').get_attribute('data-rt-step')=='1'
        assert '3ffffffe' in page.locator('#retireLab').inner_text().lower()
        page.locator('#retireNext').click()
        assert '未执行' in page.locator('#retireLab').inner_text()
        page.locator('[data-rt-mode=bytes]').click()
        page.locator('[data-rt-step="2"]').click()
        assert 'ffffff80' in page.locator('#retireLab').inner_text().lower()
        page.locator('.rtReset summary').click()
        assert '12345678' in page.locator('.rtReset').inner_text()
        page.locator('#retireLab').screenshot(path=report/f'cpu-{width}.png')
        visit(page,'runs')
        click('batchPreset:all')
        assert page.locator('[data-job]:checked').count()==len(data['projects'])
        click('batchPreset:negative')
        assert page.locator('[data-job]:checked').count()==len(data['faults'])
        click('batchPreset:clear')
        assert page.locator('[data-action="batchStart:regression"]').is_disabled()
        visit(page,'runs/closure')
        click('batchClear')
        page.locator('[data-cover=close-r2]').check()
        assert page.locator('#coverageTotal').inner_text()=='8 / 12'
        click('batchCell:4')
        assert '第 12 笔' in page.locator('#binEvidence').inner_text()
        click('batchCase:close-r0')
        click('batchFile:close-r0.faultLog')
        assert 'PROBE_FAIL response mapping' in page.locator('dialog .log').inner_text()
        close_modal()
    print('PASS RAM and CPU replay, project presets, trade counts and negative evidence',flush=True)
    for width in (360,1320):
        page.set_viewport_size({'width':width,'height':850})
        visit(page,'lesson/rr-rotate')
        page.locator('[data-rr-pick="2"]').click()
        page.locator('.rrHint.right').wait_for()
        page.locator('[data-rr-step="1"]').click()
        assert '010' in page.locator('.rrCompare .rrMismatch').inner_text()
        page.locator('[data-rr-dir="1"]').click()
        assert '已终止' in page.locator('.rrCompare').inner_text()
        visit(page,'lesson/div-steps')
        page.locator('[data-dv-answer="1"]').click()
        page.locator('#dividerDiff').click()
        page.locator('#dividerLab .dvBad').first.wait_for()
        page.locator('[data-dv-step="4"]').click()
        page.locator('#dividerRestart').click()
        for x in data['exercises']:
            if x['runner']!='reporting':
                continue
            visit(page,'practice/'+x['id'])
            assert page.locator('#reportLab').get_attribute('data-step')=='-1'
            page.locator('#reportReveal').click()
            page.locator('#reportDiff').click()
            page.locator('#reportLab[data-mode=both][data-step="2"]').wait_for()
            page.locator('#reportNext').click()
            page.locator('#reportLab[data-step="3"]').wait_for()
            assert page.locator('body').evaluate('(el)=>el.scrollWidth<=el.clientWidth+2')
            if x['id']=='report-action':
                page.locator('#reportLab').screenshot(path=report/f'report-{width}.png')
            page.locator('#reportHide').click()
            page.locator('#reportReveal').wait_for()
    print('PASS round robin, restoring division and reporting traces on desktop and mobile',flush=True)
    page.locator('[data-action=theme]').click()
    assert page.evaluate("JSON.parse(localStorage.getItem('ic-academy.v1')).dark===true")
    page.locator('html.dark').wait_for()
    page.reload()
    page.locator('html.dark').wait_for()
    page.locator('#reportLab[data-state=ready]').wait_for(timeout=18000)
    assert page.evaluate("document.documentElement.classList.contains('dark')")
    browser.close()
assert not problems,problems
print('PASS browser checks')
