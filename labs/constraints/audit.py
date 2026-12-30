"""Offline verification independent of the authored answers."""
import json
from run import CASES,HERE,archive,require

EXPECTED={
    'addr-set': {16,20,24,28},
    'byte-range': {(a<<4)+(n<<1)+w for w in (0,1) for n in range(1,5-2*w) for a in range(17-n)},
    'timer-mask': {0,32,64,96,81,113}|set(range(17,32)),
    'fifo-legal': {1,5,6,7,9,10,11,13,14,15,18}
}
BAD={'addr-set':(12,0),'byte-range':(0,6),'timer-mask':(43,0),'fifo-legal':(0,11)}


def audit():
    names={f"{name}-{mode}.log" for name in EXPECTED for mode in ('starter','reference')}
    require(set(CASES)==set(EXPECTED),'工坊目录不符。')
    require(set(json.loads((HERE/'evidence.json').read_bytes()))==names,'检查记录目录。')
    for name,correct in EXPECTED.items():
        for kind in ('starter','reference'):
            r=archive(dict(id=name,kind=kind))
            require(set(r['target'])==correct and r['passed']==(kind=='reference'),'实测判定有误。')
            counts=len(r['extra']),len(r['missing'])
            require(counts==(BAD[name] if kind=='starter' else (0,0)),'漏放与错放统计有误。')
            require(set(r['seen'])|set(r['unseen'])==set(r['allowed']),'采样账目不符。')
            print('OK constraint',name,kind,'domain',r['size'],'goal',len(correct),
                  'allowed',len(r['allowed']),'observed',len(r['seen']),'remaining',len(r['after']))


if __name__=='__main__':
    audit()
