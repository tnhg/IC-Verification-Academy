"""Independently check native XSim action positions, log integrity and companion projects."""
import json
from run import CASES,HERE,archive,verify,check

# (normal completed end ticks, fault completed end ticks, extra attempts cut by the trace, differences)
EXPECTED={
    'no-entry':([2,3,4,7,8],[2,3,4],([],[]),2),
    'keep-word':([3,4,5,8,9],[3,4],([],[4]),2),
    'flush-run':([257],[257],([],[]),32),
    'idle-count':([257,258,259,260,262,264],[257],([264],[257]),8)
}
BAD={'no-entry':([5,6,9],[3]),'keep-word':([],[4]),'flush-run':([260,262],[257]),'idle-count':([],[])}
FAULT={'no-entry':(3,3),'keep-word':(3,4),'flush-run':(256,257),'idle-count':(256,257)}


def audit():
    check(set(CASES)==set(EXPECTED),'Unexpected exercise')
    check(set(json.loads((HERE/'evidence.json').read_bytes()))==
          {name+'-'+kind+'.log' for name in CASES for kind in ('starter','reference')},'Archive files')
    rejected=0
    for name,(good,bad,pending,diff) in EXPECTED.items():
        for kind in ('reference','starter'):
            r=archive(dict(id=name,kind=kind))
            ref=kind=='reference'
            check(r['passed']==ref and r['matrix']['different']==(0 if ref else diff),'Wrong accepted property')
            if ref:
                check((CASES[name]['first'],CASES[name]['last'])==FAULT[name],'Fault position')
                check([item['fails'] for item in r['pair']]==[[],[FAULT[name][1]]],'Earliest violation')
                delay=int(name!='no-entry')
                for i,run in enumerate(r['pair']):
                    ends=bad if i else good
                    check([(a['start'],a['end']) for a in run['checks']]==[(t-delay,t) for t in ends],'SVA action times')
                    check(run['pending']==pending[i],'Pending attempts')
            else:
                check(tuple(b['fails'] for b in r['pair'])==BAD[name],'Faulty starter results')
            data=r['log']
            for original,damaged in [('SHA256 ','SHA256 0'),('EXIT 0','EXIT 4'),('Built simulation','Lost simulation'),
                                     ('-sv_seed 1','-sv_seed 2'),('-testplusarg FAULT','-testplusarg OTHER'),
                                     ('BEGIN fault=1','BEGIN fault=0'),('TRACE tick=1 ','TRACE tick=2 '),
                                     ('run -all\n','run -all\nERROR: unexpected\n'),('Started: ','Started: 1'),
                                     ('HIT tick=','FAIL tick='),('END ticks=','END ticks=1'),
                                     ('$finish called','cancelled'),('Exiting xsim','Truncated sim'),
                                     ('Time: ','Time: 1'),('Scope: /lesson','Scope: /test')]:
                check(original in data,'Missing test sentinel')
                try:
                    verify(r,data.replace(original,damaged,1))
                except RuntimeError:
                    rejected+=1
                else:
                    raise ValueError('Accepted altered log '+original)
    print('OK SVA writing | 8 XSim builds, 16 waveforms, 4 expected assertion sites,',rejected,'bad records rejected')


if __name__=='__main__':
    audit()
