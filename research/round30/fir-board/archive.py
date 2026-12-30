"""Collect only redacted text reports. Raw projects and bitstreams remain in .runs."""
import argparse
import json
import os
from pathlib import Path
import re
from build import HERE, ROOT, VENDOR, check, digest, inventory

SHARED = ('drc.rpt', 'timing.rpt', 'utilization.rpt')
EXTRA = ('board.txt', 'bram.txt', 'clocks.rpt', 'coverage.rpt', 'exceptions.rpt', 'io.rpt', 'routes.rpt',
         'drc_async.rpt', 'fanout.txt')


def redact(path, root):
    txt = path.read_bytes().decode('utf8').replace('\r\n', '\n')
    paths = [(str(root), '<RUN>'), (str(HERE), '<CHECK>'), (str(ROOT), '<ROOT>'),
             (os.getenv('USERPROFILE', ''), '<USER>')]
    for p, dummy in paths:
        for variant in (p, p.replace('\\', '/')):
            if p:
                txt = re.sub(re.escape(variant), dummy, txt, flags=re.I)
    host = os.getenv('COMPUTERNAME')
    if host:
        txt = re.sub(re.escape(host), '<HOST>', txt, flags=re.I)
    txt = re.sub(r"(?i)'[a-z]:[/\\][^'\n]*[/\\]2023\.2[/\\]data[/\\]ip'", "'<VIVADO>/data/ip'", txt)
    txt = re.sub(r'(?m)^# Running On: [^,]+,', '# Running On: <HOST>,', txt)
    txt = re.sub(r'(?m)^([#|] Host\s+:\s+)\S+', r'\1<HOST>', txt)
    check(not re.search(r'(?i)([a-z]:[/\\]|DESKTOP-|[\\/]Users[\\/])', txt), f'path left in {path.name}')
    return txt.encode('utf8')


def collect(first, second, fixed, sim, out):
    inventory(VENDOR)
    check(out.parent == HERE and not out.exists(), 'destination must be a fresh sibling')
    out.mkdir()
    meta = {}
    synced = []
    check(sim.parent == HERE / '.runs' and sim.is_dir(), 'invalid simulation directory')
    for base, mode in zip([first, second, fixed], ['original', 'inspect', 'revision']):
        check(base.parent == (HERE / '.runs') and base.is_dir(), 'pass three .runs build folders')
        repo = base / 'fir4'
        inventory(repo, extra=True, revision=mode=='revision')
        result = json.loads((base / 'result.json').read_bytes())
        check(result['mode'] == mode and result['exit'] == 0 and result['unchanged'], mode)
        prod = repo / 'build/basys3'
        check((prod / 'golden4096.mem').read_bytes() == (VENDOR / 'fpga/vectors/golden4096.hex').read_bytes(), 'ROM staging')
        bit = (prod / 'basys3_top.bit').read_bytes()
        pos = bit.index(bytes.fromhex('aa995566'))
        check(len(bit) == result['size'] and digest(bit) == result['sha256'] and
              result['sync'] == pos and result['synced_sha256'] == digest(bit[pos:]), 'bitstream changed')
        synced.append(bit[pos:])
        files = {'generator.log': base / 'generator.log', 'console.log': base / 'console.log',
                 'tool.log': repo / 'vivado.log'}
        if mode in ('original', 'revision'):
            simrepo = sim/mode/'origin'
            inventory(simrepo, extra=True, revision=mode=='revision')
            check((simrepo/'button_tb.sv').read_bytes()==(HERE/'button_tb.sv').read_bytes(), 'probe changed')
            files['simulation.log'] = sim / (mode+'.log')
        if mode!='original':
            check((base/'inspect_board.tcl').read_bytes()==(HERE/'inspect_board.tcl').read_bytes(), 'Tcl changed')
        for fname in SHARED + (EXTRA if mode != 'original' else ()):
            files[fname] = prod / fname
        folder = out / mode
        folder.mkdir()
        result['files'] = {}
        for name, src in files.items():
            raw = redact(src, base)
            (folder / name).write_bytes(raw)
            result['files'][name] = digest(raw)
        meta[mode] = result
    meta['identical_from_sync'] = synced[0] == synced[1]
    meta['revision_differs'] = synced[1] != synced[2]
    (out / 'results.json').write_bytes((json.dumps(meta, indent=2)+'\n').encode())
    print(out.name, 'same payload after sync:', meta['identical_from_sync'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original')
    parser.add_argument('inspect')
    parser.add_argument('revision')
    parser.add_argument('sim')
    parser.add_argument('--out', default='comparison')
    args = parser.parse_args()
    collect(*[(HERE/'.runs'/f).resolve() for f in [args.original,args.inspect,args.revision,args.sim]],
            (HERE/args.out).resolve())
