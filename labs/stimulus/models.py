"""External reference models for four deterministic stimulus labs."""
from itertools import combinations
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CASES = {c['id']:c for c in json.loads((HERE/'cases.json').read_text('utf-8'))}
LIMIT = 12


def validate(data):
    if type(data) is not dict or set(data) != {'id','vectors'} or type(data['id']) is not str:
        raise ValueError('请提供题号和逐拍输入。')
    case = CASES.get(data['id'])
    if case is None:
        raise ValueError('未知激励练习。')
    rows = data['vectors']
    if type(rows) is not list or not 1 <= len(rows) <= LIMIT:
        raise ValueError('一次实验需要 1 到 12 拍。')
    for i, row in enumerate(rows, 1):
        if type(row) is not list or len(row)!=len(case['signals']):
            raise ValueError('第 %d 拍信号数量不对。'%i)
        for val, (name, width, _) in zip(row,case['signals']):
            if type(val) is not int or val not in range(1<<width):
                raise ValueError('第 %d 拍 %s 应为 0 到 %d 的整数。'%(i,name,(1<<width)-1))
    return case, rows


def pattern(vectors):
    history = ''
    since_hit = held = 0
    for bit, in vectors:
        history += str(bit)
        since_hit = (since_hit % 4)+1 if bit else 0
        if bit:
            held += 1
        elif held!=2:
            held = 0
        yield [int(history.endswith('1111')), int(history.endswith('111')),
               int(since_hit==4), int(held>=4)]


def memory(vectors):
    normal, alias, always, masked = ([0]*8 for _ in range(4))
    for enable, wa, data, ra in vectors:
        if enable:
            normal[wa] = data
            alias[wa%4] = data
            masked[wa] = data//2*2
        always[wa] = data
        yield [normal[ra], alias[ra%4], always[ra], masked[ra]]


def rotation(vectors):
    starts = [0,0,0,0]
    for req, accept in vectors:
        choices = [r for r in range(3) if req & (1<<r)]
        grants = []
        for mode, start in enumerate(starts):
            if not choices:
                grants.append(0)
                continue
            winner = min(choices, key=lambda r:(r-start)%3)
            grants.append(1<<winner)
            if (accept or mode==2) and mode!=1:
                starts[mode] = ((start if mode==3 else winner)+1)%3
        yield grants


def pulse(vectors):
    phase = duty = held = 0
    for reset, setting in vectors:
        if reset:
            duty=held=setting
            phase=0
            yield [0]*4
        else:
            yield [int(phase<duty), int(phase<=duty), int(phase<setting), int(phase<held)]
            phase=(phase+1)%4
            if phase==0:
                duty=setting


REFERENCE = {'seqdet':pattern, 'ram':memory, 'rr':rotation, 'pwm':pulse}


def first_mismatch(trace):
    return [next((i for i,r in enumerate(trace,1) if r[0]!=r[col]),None) for col in (1,2,3)]


def reduce_rows(project, rows, first):
    """Shortest order-preserving subsequence with the exact same killed mutant set."""
    target = tuple(map(bool,first))
    if not any(target):
        return None
    attempts = 0
    for size in range(1,len(rows)):
        for indices in combinations(range(len(rows)),size):
            attempts+=1
            trial=[rows[i] for i in indices]
            trace=list(REFERENCE[project](trial))
            if tuple(map(bool,first_mismatch(trace)))==target:
                return {'keep':[i+1 for i in indices], 'trials':attempts}
    return {'keep':list(range(1,len(rows)+1)), 'trials':attempts}


def metrics(project, vectors):
    """Scenario observations. These are distinct from mutant detections."""
    if project=='ram':
        tests=[('禁止写入',lambda e,w,d,r:not e),
               ('同址写读',lambda e,w,d,r:e and w==r),
               ('只差最高位',lambda e,w,d,r:e and w^r==4),
               ('写入奇数',lambda e,w,d,r:e and d%2)]
    elif project=='rr':
        tests=[('空闲',lambda r,a:r==0),('单路成交',lambda r,a:a and r in (1,2,4)),
               ('多路成交',lambda r,a:a and r in (3,5,6,7)),
               ('下游停顿',lambda r,a:r and not a)]
    elif project=='seqdet':
        bits=''.join(str(v[0]) for v in vectors)
        return [[label,[i for i in range(1,len(bits)+1) if bits[:i].endswith(tail)]]
                for label,tail in [('三个 1','111'),('四个 1','1111'),('重叠命中','11111'),('前缀中断','110')]]
    else:
        ticks=[[],[],[],[]]
        phase=last=0
        for i,(reset,d) in enumerate(vectors,1):
            if reset:
                ticks[0].append(i)
                phase=0
                last=d
                continue
            if phase==0:
                ticks[1].append(i)
            if phase==3:
                ticks[3].append(i)
                last=d
            elif d!=last:
                ticks[2].append(i)
            phase=(phase+1)%4
        return [[name,t] for name,t in zip(['复位','周期起点','边界前设定不同','周期末拍'],ticks)]
    return [[name,[i for i,row in enumerate(vectors,1) if pred(*row)]] for name,pred in tests]
