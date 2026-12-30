"""Verify archived runs or produce a new set after checking all four real RTL lanes."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from run import HERE, validate, run, design, bench, check_vcd, parse, reduce_rows
from models import CASES

SCENARIOS={
    'drive-pattern':([[int(b)] for b in '011011111010'],[7,9,6],list(range(2,10))),
    'drive-ram':([[0,1,0,2],[1,4,3,0],[0,4,2,4],[1,0,1,0]],[2,3,3],[2,3]),
    'drive-rr':([[7,0],[2,1],[7,0],[7,1],[7,1],[7,1]],[3,4,3],[2,3,4]),
    'drive-pwm':([[0,1],[0,0],[0,0],[0,2],[0,2],[0,2]],[1,1,5],[1,2,3,4,5])
}
FILE=HERE/'evidence.json'


def require(ok, context):
    if not ok:
        raise ValueError(str(context))


def check_one(case, rows, entry):
    verified=parse(case,rows,entry['transcript'])
    for k,v in verified.items():
        require(entry[k]==v,(case['id'],k))
    require(entry['tool'].startswith('Icarus Verilog version 11.0 '),case['id'])
    require(entry['tb']==bench(case,rows),case['id']+' testbench')
    check_vcd(case,entry)


def verify(case, rows, entry):
    project=case['project']
    rtl,commit,sha=design(project)
    require(entry['id']==case['id'] and entry['project']==project and entry['commit']==commit and
            entry['sha']==sha and entry['signature']==hashlib.sha256((rtl+entry['tb']).encode('utf-8')).hexdigest(),
            case['id']+' version')
    check_one(case,rows,entry)
    expected=reduce_rows(project,rows,entry['first'])
    red=entry['reduced']
    if not expected:
        require(red is None,case['id'])
        return
    require(red['keep']==expected['keep'] and red['trials']==expected['trials'],case['id']+' reduction')
    if len(red['keep'])<len(rows):
        shorter=[rows[i-1] for i in red['keep']]
        check_one(case,shorter,red['replay'])
        require(list(map(bool,red['replay']['first']))==list(map(bool,entry['first'])),case['id']+' detections')
    else:
        require('replay' not in red,case['id']+' unexpected replay')


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--record',action='store_true',help='Replace teaching evidence only after all runs succeed')
    ap.add_argument('--live',action='store_true',help='Repeat without touching archived evidence')
    args=ap.parse_args()
    fresh=args.record or args.live
    evidence={} if fresh else json.loads(FILE.read_text('utf-8'))
    for key,case in CASES.items():
        vectors,first,keep=SCENARIOS[key]
        for label,rows in [('starter',case['starter']),('directed',vectors)]:
            plan=dict(id=key,vectors=rows)
            validate(plan)
            name=key+'-'+label
            if fresh:
                evidence[name]=run(plan)
            result=evidence[name]
            verify(case,rows,result)
            if label=='directed':
                require(result['first']==first and result['reduced']['keep']==keep,name)
            else:
                require(not all(result['first']),name)
            broken=deepcopy(result)
            broken['vcd']=broken['vcd'].replace(' baseline ', ' missing ')
            try:
                check_vcd(case,broken)
            except RuntimeError:
                pass
            else:
                raise ValueError('Broken waveform accepted')
            print('PASS',name,'first',result['first'],'keep',(result['reduced'] or {}).get('keep'))
    require(len(evidence)==len(CASES)*2,'Unexpected sample set')
    if args.record:
        FILE.write_bytes((json.dumps(evidence,ensure_ascii=False,indent=2)+'\n').encode('utf8'))


if __name__=='__main__':
    main()
