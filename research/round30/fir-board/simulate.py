"""Run two original upstream regressions and the local interrupt/fault probe on each wrapper."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from build import HERE, ROOT, COMMIT, TOP, inventory, check, digest
from audit import simulation, source

SIM_TRACE = {
    'original': 'acc2de84418d30119ff6833f7a27234923850e7199ccc72733884725897eb6f5',
    'revision': 'f83a91d35286c83a00196983c01c74505a60772ec441ae7f638797f7b6248187'
}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    flag=parser.add_mutually_exclusive_group()
    flag.add_argument('--keep', action='store_true', help='Keep staged copies and both simulation logs under .runs')
    flag.add_argument('--compact', action='store_true', help='Emit only 3 deterministic summary lines')
    opts=parser.parse_args()
    if os.name == 'nt':
        return subprocess.call(['wsl.exe', '-d', 'Ubuntu-20.04', '-e', '/usr/bin/python3',
                                '-B', '-s', 'simulate.py', *sys.argv[1:]], cwd=HERE)
    source()
    sys.path.insert(0, str(ROOT / 'labs/fir4'))
    import setup_tools as tools
    parent = HERE / '.runs'
    parent.mkdir(exist_ok=True)
    if opts.keep:
        base = Path(tempfile.mkdtemp(prefix='tb-', dir=parent))
        print('RUN',base.name,flush=True)
        simulate(tools, base, False)
    else:
        with tempfile.TemporaryDirectory(prefix='tb-',dir=parent) as folder:
            simulate(tools, Path(folder), opts.compact)
    print('PASS fir4-board | original=1 revision=1 controlled_faults=detected hardware=untested')
    return 0


def simulate(tools,base,compact):
    for revised, mode in enumerate(['original', 'revision']):
        work = base / mode
        work.mkdir()
        env = tools.shell(work)
        repo = tools.stage(work)
        if revised:
            shutil.copyfile(HERE/'revision/basys3_top.v', repo/TOP)
        inventory(repo, revision=bool(revised))
        shutil.copyfile(HERE/'button_tb.sv', repo/'button_tb.sv')
        path = base / (mode+'.log')
        with path.open('w', encoding='utf8') as log:
            print(COMMIT, mode, tools.IV, tools.VVP, sep='\n', file=log)
            for cmd in ['make -f Makefile.de2 basys3-top extended-bist',
                        'iverilog -g2012 -Wall -s button_tb -o build/button rtl/fir4_pipeline.v '
                        'fpga/common/fir_bist4096.v fpga/basys3/basys3_top.v button_tb.sv',
                        'vvp build/button +revision='+str(revised)]:
                print('$',cmd,file=log,flush=True)
                result = subprocess.run(cmd.split(), cwd=repo, env=env, stdout=log, stderr=subprocess.STDOUT,timeout=120)
                print('EXIT',result.returncode,file=log,flush=True)
                check(result.returncode==0,mode+' '+cmd)
        txt=path.read_text()
        simulation(txt,bool(revised))
        check(digest(txt.encode())==SIM_TRACE[mode],mode+' transcript drift')
        inventory(repo,extra=True,revision=bool(revised))
        if not compact:
            print(txt,end='')
        print(f'BOARD {mode} wrapper=1 bist=2 interruptions=4 clear_edge={3 if revised else 1} '
              f'bad_reference=60 recovery=4096 capture_3ns={1-revised}',flush=True)


if __name__=='__main__':
    sys.exit(main())
