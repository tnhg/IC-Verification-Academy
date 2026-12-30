"""Audit all three actual builds, independent routed memory, exclusions, reset probes and diagnostics."""
from collections import Counter
import difflib
import json
from pathlib import Path
import re
import sys

from archive import SHARED, EXTRA
from build import COMMIT, HERE, VENDOR, TOP, SYNC, digest, check, inventory

ROM_SHA = '19bcb1dd9485a14a1f2ac163cef1a6aa7e0c9a57efd1fc99352311314c1e43bc'
# Board reference: Digilent Basys3 rev B clock, centre pushbutton, LD0 ... LD15.
PINS = dict(zip(['clk','btnC']+[f'led[{i}]' for i in range(16)],
                'W5 U18 U16 E19 U19 V19 W18 U15 U14 V14 V13 V3 W3 U3 P3 N3 P1 L1'.split()))


def text(p):
    return p.read_bytes().decode('utf8').replace('\r\n','\n')


def source():
    inventory(VENDOR)
    expected = (HERE/'revision/basys3_top.v').read_bytes()
    check(digest(expected)==SYNC and (HERE/'revision/LICENSE').read_bytes()==(VENDOR/'LICENSE').read_bytes(), 'revision')
    patch = ''.join(difflib.unified_diff(text(VENDOR/TOP).splitlines(True), expected.decode().splitlines(True),
                                         fromfile='a/'+TOP, tofile='b/'+TOP))
    check(patch==text(HERE/'revision/sync.patch'), 'one-file diff')
    for fname, sha in [('inspect_board.tcl','99890da754c5d892f8920fc45e2d54bb2fa5089172f97d94fcded97b5d227a4f'),
                       ('button_tb.sv','cc5e24f15fff7ceb1fee965efd2e9b28123840d6c0d6b91e077abe5b22f32398')]:
        check(digest(text(HERE/fname).encode())==sha, fname+' changed')
    xdc = text(VENDOR/'fpga/basys3/basys3.xdc')
    fields = re.findall(r'PACKAGE_PIN (\w+)\s+IOSTANDARD LVCMOS33\} \[get_ports \{?(\w+(?:\[\d+\])?)',xdc)
    check(len(fields)==18 and {name:pin for pin,name in fields}==PINS,'pin mapping')
    check(re.findall(r'^set_false_path (.+)$',xdc,re.M)==['-from [get_ports btnC]','-to [get_ports {led[*]}]'],'exceptions')
    mem = (VENDOR/'fpga/vectors/golden4096.hex').read_bytes()
    check(digest(mem)==ROM_SHA,'board ROM SHA')
    words = [int(s,16) for s in mem.splitlines()]
    check(len(words)==4096 and words[0]==0x200004000 and max(words)<1<<35,'ROM dimensions')
    # Direct sum using signed source samples. No import from the author's golden generator.
    x=[0,0,0]+[((w>>19)^32768)-32768 for w in words]
    for i,w in enumerate(words):
        weight=x[i]+3*x[i+1]+3*x[i+2]+x[i+3]
        check(weight==((w & 0x7ffff)^0x40000)-0x40000, f'weight {i}')
    return words


def reconstruct(report):
    """Each RAMB36E1 contributes eight data bits and one parity lane at each address."""
    blocks = re.split(r'(?m)^RAM ',report)[1:]
    check(len(blocks)==4,'expected 4 physical RAMB36E1')
    words = [0]*4096
    banks = set()
    for b in blocks:
        name,kind,loc=b.splitlines()[0].split()
        bank=int(name.rsplit('_',1)[-1])
        check(kind=='RAMB36E1' and loc.startswith('RAMB36_') and bank not in banks,'bank identity')
        banks.add(bank)
        check('PROP READ_WIDTH_A 9\n' in b and 'PROP READ_WIDTH_B 0\n' in b,'9-bit RAM port')
        writes=re.findall(r'^WIRE (WE\S+) (.+)$',b,re.M)
        check(len(writes)==12 and all(n=='test/<const0>' for _,n in writes),'ROM write controls')
        def unpack(key,count):
            chunks=re.findall(r"^PROP "+key+r"_([A-F0-9]{2}) 256'h([A-F0-9]{64})$",b,re.M)
            check(sorted(int(k,16) for k,v in chunks)==list(range(count)),key)
            return sum(int(v,16)<<(256*int(k,16)) for k,v in chunks)
        data=unpack('INIT',128).to_bytes(4096,'little')
        parity=unpack('INITP',16)
        for i,d in enumerate(data):
            words[i]|=(d|(((parity>>i)&1)<<8))<<(9*bank)
    check(banks=={0,1,2,3},'bank indices')
    return words


def simulation(t,fixed):
    check(t.startswith(COMMIT+'\n'+('revision' if fixed else 'original')+'\nIcarus Verilog version 12.0'),'simulator identity')
    check(re.findall(r'^EXIT (.*)$',t,re.M)==['0']*3 and not re.search(r'^FATAL|^ERROR',t,re.M),'simulation exit')
    check(t.count('PASS basys3 wrapper: power-on, re-run, bad vector, watchdog, recovery, empty ROM')==1,'original wrapper')
    for trial in range(2):
        check(t.count(f'PASS extended BIST trial={trial} outputs=4096 good_cycles=16388 fault_detected=1 '
                      'watchdog_detected=1 unknown_word_detected=1 unknown_drain_detected=1 timeout_cycles=131072')==1,
              'original BIST controls')
    check(t.count('warning: Some design elements have no explicit time unit')==3,'Icarus diagnostics')
    runs=re.findall(r'^BIST run=(\d+) accepted=4096 checked=4096 retired=4096 pass=1 fail=0 timeout=0$',t,re.M)
    check(runs==(['0','5','7'] if fixed else ['0','5','7','8']),'BIST recovery')
    for idx,(ns,n) in enumerate([(1,4096),(3,37),(7,1023),(9,3071),(1,4096),(3,4096),(7,60)],1):
        check(f'PRESS run={idx} offset_ns={ns} previous={n} first_clear_edge={3 if fixed else 1}\n' in t,'reset timing')
        if 2<=idx<=5:
            check(f'INTERRUPT run={idx} retired={n} phase_before_edge={idx-2}\n' in t,'interruption position')
    check('BAD_REFERENCE index=60 checked=61 retired=60 fail=1 timeout=0\n' in t,'corrupt reference must be caught')
    check(f'SHORT_PULSE duration_ns=3 captured={int(not fixed)} done={int(fixed)}\n' in t,'missed-pulse boundary')
    check(f'PASS button_tb revision={int(fixed)}\n' in t,'missing classroom end')


def transcript(t,mode,console):
    fixed=mode=='revision'
    check('Vivado v2023.2' in t and 'xc7a35tcpg236-1' in t,'tool, device')
    stages=re.findall(r'^(synth_design|opt_design|place_design|route_design|write_bitstream) completed successfully$',t,re.M)
    check(stages=='synth_design opt_design place_design route_design write_bitstream'.split(),'build stages')
    check(not re.search(r'^(ERROR|CRITICAL WARNING|FATAL):',t,re.M),'critical Vivado diagnostic')
    check("data file 'build/basys3/golden4096.mem' is read successfully" in t and
          'Bitgen Completed Successfully.' in t and '\nWrote build/basys3/basys3_top.bit\n' in t,'ROM or bitstream')
    expected=Counter({'Synth 8-589':2,'Synth 8-3917':4,'Synth 8-7080':1})
    if not fixed:
        expected.update({'DRC CHECK-3':1,'DRC REQP-1839':20})
    check(Counter(re.findall(r'^WARNING: \[([^]]+)\]',t,re.M))==expected,mode+' diagnostics')
    if not console:
        check('The system cannot find the path specified.' not in t,'unexpected path error in tool report')
    if mode!='original':
        check(0<t.find('\nWrote build/')<t.find('\nRULE_VERBOSE REQP-1839 Warning 1000\n')<t.find('\nINSPECTION_DONE\n'),'DRC order')


def endpoints(d,fixed,words):
    board=d['board.txt']
    ports=re.findall(r'^IO (\S+) (IN|OUT) (\w+) LVCMOS33$',board,re.M)
    check(len(ports)==18 and {n:p for n,_,p in ports}==PINS and all((k=='IN')==(n in ('btnC','clk')) for n,k,_ in ports),'actual IO')
    for row in ('PART xc7a35tcpg236-1','CLOCK clk100 10.000 0.000 5.000','CONFIG CONFIG_VOLTAGE 3.3',
                'CONFIG CFGBVS VCCO','CONFIG BITSTREAM.CONFIG.UNUSEDPIN PULLUP'):
        check(row in board.splitlines(),row)
    check(re.findall(r'^ASYNC \S+ (\w+)',board,re.M)==[('FDRE' if fixed else 'FDCE')]*2,'synchronizer primitive')
    exc=d['exceptions.rpt']
    check(exc.count('false')==4 and '[get_ports btnC]' in exc and '[get_ports {led[*]}]' in exc,'exceptions')
    cov=d['coverage.rpt']
    check(cov.count('unconstrained_internal_endpoints (0)')==2 and cov.count('no_input_delay (1)')==2
          and cov.count('no_output_delay (14)')==2,'timing coverage')
    check(re.findall(r'^btnC$',cov,re.M)==['btnC'] and
          set(map(int,re.findall(r'^led\[(\d+)\]$',cov,re.M)))==set(range(16))-{12,13},'excluded ports')
    routed=dict(re.findall(r'# of ([a-z ]+)\.+\s+:\s+(\d+)',d['routes.rpt']))
    check(int(routed['routable nets'])>0 and routed['routable nets']==routed['fully routed nets']
          and routed['nets with routing errors']=='0','routing status')
    check(reconstruct(d['bram.txt'])==words,'RAM primitive contents')
    async_report=d['drc_async.rpt']
    check('Checks: REQP-1839' in async_report and f'Violations found: {0 if fixed else 52}\n' in async_report,'full DRC count')
    reported=re.findall(r'control pin (\S+) .*?driven by a register \(reset_sync_reg\[1\]\)',async_report)
    pins=[f'ADDRARDADDR[{k}]' for k in range(3,15)]+['ENARDEN']
    affected={f'test/retired_reg_rep_rep_{i}/{pin}' for i in range(4) for pin in pins}
    check(len(reported)==(0 if fixed else 52) and set(reported)==(set() if fixed else affected),'DRC endpoints')
    f=d['fanout.txt']
    actual=set(re.findall(r'^FANOUT reset_sync_reg\[1\]/Q (\S+) RAMB36E1$',f,re.M))
    check(actual==affected|{f'test/retired_reg_rep_rep_{i}/REGCEAREGCE' for i in range(4)},'BIST fan-out')
    check(len(re.findall(r'^FANOUT reset_sync_reg\[1\]/Q test/dut/\S+/R FDRE$',f,re.M))==103,'FIR sync-reset load count')
    print(f"  routed {routed['fully routed nets']} nets, 4096/4096 physical INIT words, REQP-1839 {len(reported)}, FIR reset loads 103")


def verify(folder):
    words=source()
    check(digest(text(HERE/'support.tcl').encode())=='cceef6fc88af7fb935d20c56817efa6356e397cbec10b2b5110ba5eccb58c2b8',
          'support Tcl')
    check(digest(text(HERE/'support.log').encode())=='5e78d3ed3d9ca1a734efc8aeb67b7a8829b6434c9dd6c0d406a849473589d71a',
          'device query')
    raw=text(folder/'results.json')
    locked=folder==(HERE/'reports')
    if locked:
        check(digest(raw.encode())=='248c8ac39c4cf01396927787b9d9f4661cf4914a4292c60ebf9aa00355116a4f','archive fingerprint')
    meta=json.loads(raw)
    for mode in ('original','inspect','revision'):
        f=meta[mode]
        fixed=mode=='revision'
        check(f['commit']==COMMIT and f['exit']==0 and f['source_files']==64 and f['unchanged'] and f['rom']==ROM_SHA,'source/build record')
        check(f.get('replacement',{})==({TOP:SYNC} if fixed else {}),'replacement scope')
        check(f['size']==2192118 and f['sync']==154 and all(re.fullmatch('[0-9a-f]{64}',f[k]) for k in ('sha256','synced_sha256')),'bitstream receipt')
        files={'generator.log','tool.log','console.log',*SHARED}
        if mode!='original': files.update(EXTRA)
        if mode!='inspect': files.add('simulation.log')
        check(files==set(f['files']),'report list')
        d={name:text(folder/mode/name) for name in files}
        for name,s in d.items():
            check(digest(s.encode())==f['files'][name],mode+'/'+name)
        for name in ('tool.log','console.log'):
            transcript(d[name],mode,name=='console.log')
        if locked:
            check(d['console.log'].count('The system cannot find the path specified.')==2,'path notices')
        check(ROM_SHA in d['generator.log'],'ROM generator output')
        drc=d['drc.rpt']
        check('Ruledeck: default' in drc and 'Fully Routed' in drc and f'Violations found: {0 if fixed else 21}\n' in drc,'default DRC')
        if not fixed:
            check('CHECK-3#1 Warning' in drc and drc.count('#20 Warning')==1,'capped DRC')
        u=d['utilization.rpt']
        for key,amount in [('Slice LUTs',126),('Slice Registers',170),('RAMB36E1',4),('DSPs',0),('Bonded IOB',18)]:
            check(re.search(r'^\| '+key+r'\s+\|\s+'+str(amount)+r'\s*\|',u,re.M),key)
        t=d['timing.rpt']
        check('All user specified timing constraints are met.' in t and 'Routed' in t,'timing closure under constraints')
        row=re.search(r'^clk100 +([\d.]+) +0.000 +0 +499 +([\d.]+) +0.000 +0 +499 +4.500 +0.000 +0 +175 *$',t,re.M)
        check(row is not None,'timing values')
        for report in (t,d.get('coverage.rpt',t)):
            match=[line.split() for line in report.splitlines() if line.rstrip().endswith(' 175') and '499' in line]
            check(match==[row[0].split()[1:],row[0].split()],'timing summary disagreement')
        if locked:
            check(row.groups()==(('3.307','0.122') if fixed else ('3.338','0.160')),'archived slack')
        for key,value in zip(('max','min'),row.groups()):
            check(f'Worst {key}-delay slack: {value} ns' in d['console.log'],'Tcl timing disagreement')
        if mode!='inspect': simulation(d['simulation.log'],fixed)
        print(f"{mode}: WNS +{row[1]} ns WHS +{row[2]} ns, default DRC {0 if fixed else 21}")
        if mode!='original': endpoints(d,fixed,words)
    check(meta['identical_from_sync'] and meta['revision_differs'] and
          meta['original']['synced_sha256']==meta['inspect']['synced_sha256']!=meta['revision']['synced_sha256'],'sync-to-end receipts')
    print('PASS evidence verification | original board has unresolved asynchronous RAM warnings | no hardware trial')


if __name__=='__main__':
    verify(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else HERE/'reports')
