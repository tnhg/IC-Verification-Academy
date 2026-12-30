"""Build address lists from pinned T12 stimulus. Compare the worst bank to local measurements."""
import argparse
import ast
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import random
import re
from types import SimpleNamespace

BASE=Path(__file__).resolve().parent
HASHES={'tb/env/sequences.py':'5c99f76ab79782c30543a53ffdd1734593da5f2dd64fa87e5a0423e17868f5b9',
        'tb/env/ref_model.py':'12da26fae57292f717a2679f9b7236958c4628ab4352e02e023605b989333392',
        'tb/test_scratchpad.py':'7e1ddc4a07745fdf67a48b29f4b5a7084fcce8ff741530dc0d66152d53f437a5',
        'scripts/sim.py':'2ad4a07561df21f8caebbf81aa91573c367ea89447856160464676de88762779'}


def require(ok,part):
    if not ok:
        raise ValueError(part)


def generate(root):
    # Load only the two fixed, simulator-independent definitions. No package initialization.
    ns={'random':random}
    for path,signature in HASHES.items():
        src=(root/'vendor/banks'/path).read_bytes()
        require(sha256(src).hexdigest()==signature,path)
        for fn in ast.parse(src).body:
            if isinstance(fn,ast.FunctionDef) and fn.name in ('warp_workloads','bank_of'):
                exec(compile(ast.Module([fn],type_ignores=[]),path,'exec'),ns)
    groups=[ns['warp_workloads'](SimpleNamespace(n_clients=32,words=4096,n_banks=32,map_mode=m)) for m in (0,1)]
    require(len(groups[0])==16 and groups[0].keys()==groups[1].keys(),'workloads')
    return {key:[group[key] for group in groups] for key in groups[0]}


def verify(groups,raw):
    rows=re.findall(r'(?m)^\| (\w+) \| (\d+) \| (\d+) \|$',raw)
    require(len(rows)==len(groups)==16 and {r[0] for r in rows}==groups.keys(),'T12 study rows')
    for name,a,b in rows:
        pair=groups[name]
        require((pair[0]!=pair[1])==(name=='hot_bank'),'Address equivalence for '+name)
        for mode,cycles in enumerate((a,b)):
            batch=pair[mode]
            require(len(batch)==32 and all(0<=x<4096 for x in batch),'32 requests')
            counts=Counter((x%32)^(x//32%32 if mode else 0) for x in batch)
            require(max(counts.values())==int(cycles),name)
    print('PASS T12 16 workloads x 2 modes x 32 clients | 15 paired inputs | hot_bank addresses differ')


def main(record):
    root=BASE.parent/'banks'
    file=BASE/'inputs.json'
    table=root/'logs/study.md'
    groups=generate(root)
    raw=table.read_text('utf8')
    verify(groups,raw)
    if record:
        file.write_bytes((json.dumps(groups,separators=(',',':'))+'\n').encode())
        digests={p.name:sha256(p.read_text('utf8').encode()).hexdigest() for p in (file,table)}
        (BASE/'evidence.json').write_bytes((json.dumps(digests,indent=2)+'\n').encode())
    require(groups==json.loads(file.read_bytes()),'Generated addresses')
    pins=json.loads((BASE/'evidence.json').read_bytes())
    for p in (file,table):
        require(sha256(p.read_text('utf8').encode()).hexdigest()==pins[p.name],p.name)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--record',action='store_true')
    main(parser.parse_args().record)
