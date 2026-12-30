"""Independent transaction and report checks for the six ALU review exercises."""
import hashlib
import json
import re
if __package__:
    from .run import ROOT, BUILD_CMDS, simcmd, header, sources
else:
    from run import ROOT, BUILD_CMDS, simcmd, header, sources


def require(ok, message):
    if not ok:
        raise ValueError(message)


def expected(n):
    """Predict from the scenario contract independently of the HDL recorder."""
    now = 30
    hits = 0
    samples = []
    comparisons = 0
    events = [f'PLAN run={n} target=8 operations=4']
    schedule = [0,1,2,2 if n==4 else 3]*2
    for tag, op in enumerate(schedule,1):
        a,b = 230+tag, 17+3*tag
        pin = [a+b,a&b,a^b,a*b][op]
        now += (40 if op==3 else 20)
        hits |= 1<<op
        coverage = bin(hits).count('1')*25
        events.append(f'OBS ns={now} id={tag} op={op} a={a:02x} b={b:02x} pin={pin:04x} mask={hits:04b} coverage={coverage:.1f}')
        samples.append(dict(tag=tag,op=['ADD','AND','XOR','MUL'][op],a=f'{a:02X}',b=f'{b:02X}',
                            pin=f'{pin:04X}',ns=now,coverage=coverage,checks=[],mask=f'{hits:04b}'))
        repeat = 0 if (tag==7 and n in (3,6)) else 2 if (tag==6 and n==6) else 1
        for _ in range(repeat):
            comparisons += 1
            actual = pin ^ int(n==5 and tag==7)
            events.append(f'COMPARE index={comparisons} id={tag} expected={pin:04x} actual={actual:04x}')
            samples[-1]['checks'].append(dict(index=comparisons,expected=f'{pin:04X}',actual=f'{actual:04X}'))
            if pin != actual:
                events.append('UVM_ERROR @ 190000: uvm_test_top [ALU_DIFF] id=7 expected=00cb actual=00ca')
        if n==1 and tag==5:
            events.append('UVM_FATAL @ 150000: uvm_test_top [ABORT] stopped after response 5')
            break
    else:
        events.append(f'CLOSE received=8 checked={comparisons} mismatches={int(n==5)} pending=0')
    return events, samples


def validate(log,n):
    require(type(n) is int and n in range(1,7), 'Unknown exercise')
    require(log.startswith(header()+'$ xvlog ') and len(sources())==15,'Changed sources')
    cmds=(*BUILD_CMDS,simcmd(n))
    lines=log.splitlines()
    require([s for s in lines if s.startswith('$ ')]==['$ '+' '.join(c) for c in cmds],'Unexpected command')
    require([s for s in lines if s.startswith('EXIT')]==['EXIT 0']*3 and lines[-1]=='EXIT 0','Tool exit')
    require(not re.search(r'^(?:ERROR|FATAL|CRITICAL WARNING|Fatal|Error):',log,re.M|re.I),'Tool diagnostic')
    for s in lines:
        if s.startswith('WARNING:'):
            require('[XSIM 43-4468]' in s and 'xlnx_uvm_package.sv' in s and 'RANDC variable' in s, s)
    events,rows=expected(n)
    ns=rows[-1]['ns']
    markers=['$ xvlog ', 'EXIT 0\n$ xelab ', 'Built simulation snapshot signoff',
             f'EXIT 0\nplan-{n}.args\n-testplusarg PLAN={n}\n$ xsim ',
             '****** xsim v', '# xsim {signoff} -testplusarg PLAN='+str(n)+' -autoloadwcfg -runall -sv_seed 1',
             '\nUVM-1.2\n', 'Running test release_test...', '\nPLAN run=', '\nOBS ns=',
             '[ABORT] stopped after response 5' if n==1 else '\nCLOSE ']
    if n!=1:
        markers.append(f"@ {ns*1000}: reporter [TEST_DONE] 'run'")
    markers.extend([f'@ {ns*1000}: reporter [UVM/REPORT/SERVER]', '--- UVM Report Summary ---',
                    '** Report counts by severity','** Report counts by id',f'$finish called at time : {ns} ns :',
                    'Exiting xsim at '])
    require(all(log.count(k)==1 for k in markers if k!='\nOBS ns=') and
            [log.index(k) for k in markers]==sorted(log.index(k) for k in markers),'Incomplete or unordered transcript')
    evidence=[]
    nums=[]
    for lineno,s in enumerate(lines,1):
        if s.startswith(('PLAN ','OBS ','COMPARE ','CLOSE ','UVM_FATAL ','UVM_ERROR ','UVM_WARNING ')):
            if re.match(r'UVM_(?:ERROR|FATAL|WARNING)\s*:',s):
                continue
            evidence.append(re.sub(r'^(UVM_(?:ERROR|FATAL)) .*/review\.sv\(\d+\) @ ',r'\1 @ ',s))
            nums.append(lineno)
    require(evidence==events, f'Scenario {n} transaction evidence changed')
    sev = dict(INFO=3 if n==1 else 4,WARNING=0,ERROR=int(n==5),FATAL=int(n==1))
    counts = re.findall(r'^UVM_(\w+)\s*:\s*(\d+)\s*$',log,re.M)
    require(counts==[(k,str(v)) for k,v in sev.items()],'Severity summary')
    counts_by_id=dict.fromkeys(['RNTST','UVM/COMP/NAMECHECK','UVM/RELNOTES','ABORT' if n==1 else 'TEST_DONE'],'1')
    if n==5:
        counts_by_id['ALU_DIFF']='1'
    ids=re.findall(r'^\[([^]]+)\]\s+(\d+)\s*$',log,re.M)
    require(sorted(ids)==sorted(counts_by_id.items()),'Incorrect message IDs')
    # The server emits its own summary banner after computing the counts.
    info=[
        s.split('[',1)[-1].split(']',1)[0] for s in lines if s.startswith('UVM_INFO ') and '@ ' in s]
    require(info==['UVM/RELNOTES','RNTST','UVM/COMP/NAMECHECK']+
            ([] if n==1 else ['TEST_DONE'])+['UVM/REPORT/SERVER'],'Info messages')
    for k,line in zip(events,nums):
        if k.startswith('OBS '):
            record=rows[int(k.split()[2][3:])-1]
            record['lines']=[line]
        if k.startswith(('COMPARE ','UVM_FATAL ','UVM_ERROR ')):
            record['lines'].append(line)
    return dict(number=n,log=log,rows=rows,severity=sev,closed=n!=1,exit=0,
                summaryLine=lines.index('--- UVM Report Summary ---')+1)


def read_set(folder):
    results=[validate((folder/f'run-{n}.log').read_text(encoding='utf-8'),n) for n in range(1,7)]
    require(len({run['log'].split('\nplan-')[0] for run in results})==1, 'Mixed builds')
    return dict(runs=results,source=(ROOT/'review.sv').read_text(encoding='utf-8'),
                revision=header().splitlines()[0].split()[-1])


def digest(folder):
    return {f'run-{n}.log':hashlib.sha256((folder/f'run-{n}.log').read_bytes()).hexdigest() for n in range(1,7)}


def archive():
    folder=ROOT/'logs'
    require(json.loads((ROOT/'evidence.json').read_bytes())==digest(folder),'Invalid signoff archives')
    return read_set(folder)


if __name__=='__main__':
    docs=archive()
    print('PASS ALU signoff: 6 XSim runs, 45 output samples, 44 comparison records, 5 controls and 1 accepted run')
