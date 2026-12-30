"""Reconstruct locations using division and remainder for 10 parameter sets."""
from hashlib import sha256
from pathlib import Path
import json
import re

BASE=Path(__file__).resolve().parent
RTL=BASE.parent/'banks/vendor/banks/rtl/bank_mapper.sv'
REV='e5c56d438ece163236cf3108da25618bf9890b82'


def need(ok,msg):
    if not ok:
        raise ValueError(msg)


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def header(fault):
    need(digest(RTL)=='c43943c106a06d9ab7b130fa648dea643bef9554f551c227067d7437290456c3','Unexpected mapper')
    return (f'BANKS {REV} fault={int(fault)}\nSHA256 {digest(RTL)} bank_mapper.sv\n'
            f'SHA256 {digest(BASE/"sweep.sv")} sweep.sv\n')


def commands(fault):
    define=['-d','BUG_MAP_ALIAS'] if fault else []
    return [['xvlog','-sv',*define,'bank_mapper.sv','sweep.sv'],
            ['xelab','-timescale','1ns/1ps','-mt','off','sweep','-s','banklab'],
            ['xsim','banklab','-sv_seed','1','-runall']]


def expected(fault):
    maps={(mode,n):{} for mode in (0,1) for n in (1,2,4,8,16)}
    for address in range(256):
        for (mode,n),seen in maps.items():
            row,low=divmod(address,n)
            bank=low^(row%n) if mode else low
            if fault and mode and n>1:
                row-=row%2
            first=seen.get((bank,row),-1)
            seen.setdefault((bank,row),address)
            yield f'MAP a={address} n={n} mode={mode} bank={bank} row={row} first={first}'
    unique=sum(map(len,maps.values()))
    yield f'RESULT locations=2560 distinct={unique} aliases={2560-unique}'


def check(log,fault):
    need(log.startswith(header(fault)),'Bank mapper digest')
    need(not re.search(r'(?im)^\s*(?:(?:CRITICAL )?WARNING|ERROR|FATAL|ASSERTION FAILED):',log),'XSim diagnostics')
    need(re.findall(r'(?m)^\$ (.+)$',log)==[' '.join(x) for x in commands(fault)],'Run commands')
    need(re.findall(r'(?m)^EXIT .+$',log)==['EXIT 0']*3 and log.endswith('EXIT 0\n'),'Exit code')
    lines=log.splitlines()
    records=list(expected(fault))
    start=lines.index('run -all')+1
    end=start+len(records)
    need(lines[start:end]==records and len(re.findall(r'(?m)^[ \t]*(?:MAP|RESULT)\b',log))==len(records),
         'Mapped locations and aliases')
    need(log.count('$finish')==1 and len(lines)>end and lines[end].startswith('$finish called at time : 256 ns :')
         and log.count('Built simulation snapshot banklab')==1,'Timing and snapshot')
    stages=['$ '+ ' '.join(cmd) for cmd in commands(fault)]
    anchors=[stages[0],'EXIT 0',stages[1],'Built simulation snapshot banklab','EXIT 0',stages[2],'run -all']
    need([s for s in lines[:start] if s in anchors]==anchors,'Simulator phase sequence')
    return ('DETECTED BUG_MAP_ALIAS ' if fault else 'PASS bank_mapper ')+records[-1]


if __name__=='__main__':
    pins=json.loads((BASE/'evidence.json').read_bytes())
    need(set(pins)=={'logs/normal.log','logs/fault.log','sweep.sv'} and
         all(digest(BASE/p)==s for p,s in pins.items()),'Archive digests')
    for key in ('normal','fault'):
        print(check((BASE/'logs'/(key+'.log')).read_text('utf8'),key=='fault'))
