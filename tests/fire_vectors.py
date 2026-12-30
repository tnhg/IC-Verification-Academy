"""Compare the first SV workshop preview with independent truth tables and Icarus 11."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from labs.workshop import engine

HERE=ROOT/'research/round30/fire'
NAMES=['rst_n','valid','ready']
EXTRA=[
    ('valid && ready','00010001'),
    ('!rst_n && valid && ready','00010000'),
    ('rst_n || valid && ready','00011111'),
    ('(rst_n || valid) && ready','00010101'),
    ('!(!rst_n || !valid || !ready)','00000001'),
    ('!valid || ready && rst_n','11001101'),
    ("1'b1 && (1'B0 || valid)",'00110011'),
    ('('*12+'ready'+')'*12,'01010101'),
    ('!1'+'||0'*47,'00000000'),
    ('  rst_n&&\n(valid\t&&ready) ','00000001'),
]
BAD=['!!valid','! !ready','0'+'||0'*48,'',' ', 'valid=0','valid;','2',"1'bx",'valid & ready','~valid','ready === valid',
     'vAlid','valid ready','💡','10','valid ||','rst_n && (ready','ready)','0 || ()',
     '((1))1','valid \u00a0&& ready',' &&ready','('*13+'1'+')'*13,'!'*96+'1',' '*240+'1']


def vectors():
    # DNF on the minority of rows has at most four terms. Row 000 is on the left.
    for number in range(256):
        bits=format(number,'08b')
        invert=bits.count('1')>4
        terms=[]
        for j,bit in enumerate(bits):
            if (bit=='1')==invert:
                continue
            terms.append('('+' && '.join(('!' if val=='0' else '')+signal
                        for signal,val in zip(NAMES,format(j,'03b')))+')')
        expr=' || '.join(terms) or '0'
        yield ('!('+expr+')' if invert else expr),bits
    yield from EXTRA


def design(cases):
    sources=[]
    for idx,(expr,want) in enumerate(cases):
        _,src=engine.solve({'id':'fire','expr':expr})
        assert src.count('module workshop;')==1 and src.count('      total = total + 1;')==1
        # Keep the actual generated assignment, binary input order and supplied specification.
        head=src.split('      total = total + 1;')[0]
        rows=re.findall(r"^    rst_n=.*check_one.*;$",src,re.M)
        assert len(rows)==8
        body=head.replace('module workshop;',f'module fire_{idx};')+(
            '      total = total + 1;\n'
            f'      $display("OBS {idx} %d %b%b%b %b %b",total,rst_n,valid,ready,want,got);\n'
            '    end\n  endtask\n  initial begin\n    total = 0;\n'+'\n'.join(rows)+'\n  end\nendmodule\n')
        sources.append(body)
    return ''.join(sources).encode('ascii')


def run():
    src=design(list(vectors()))
    with tempfile.TemporaryDirectory(prefix='fire_') as tmp:
        folder=Path(tmp)
        (folder/'fire.sv').write_bytes(src)
        ivl=str(engine.IV/'lib/x86_64-linux-gnu/ivl')
        iv=[str(engine.IV/'bin/iverilog'),'-B',ivl]
        vvp=[str(engine.IV/'bin/vvp'),'-M',ivl]
        if not Path(iv[0]).exists():
            iv,vvp=['/usr/bin/iverilog'],['/usr/bin/vvp']
        def invoke(cmd):
            result=subprocess.run(cmd,cwd=folder,timeout=40,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            if result.returncode:
                raise RuntimeError(result.stdout.decode('utf8','replace')[:2000])
            return result.stdout
        version=invoke(iv+['-V']).splitlines()[0]
        assert version.startswith(b'Icarus Verilog version 11.0 ')
        assert not invoke(iv+['-Wall','-g2012','-o','sim','fire.sv'])
        print(version.decode())
        print('Testbench SHA256',hashlib.sha256(src).hexdigest())
        print(invoke(vvp+['sim']).decode(),end='')


def check(cases,report):
    version,stamp,*lines=report.decode('ascii').splitlines()
    assert version.startswith('Icarus Verilog version 11.0 ')
    assert stamp=='Testbench SHA256 '+hashlib.sha256(design(cases)).hexdigest()
    assert len(lines)==len(cases)*8
    seen=set()
    for line in lines:
        match=re.fullmatch(r'OBS (\d+) +([1-8]) ([01]{3}) ([01]) ([01])',line)
        assert match,line
        case,n,bits,expected,got=match.groups()
        i,j=int(case),int(n)-1
        assert (i,j) not in seen and i<len(cases)
        assert bits==format(j,'03b') and expected=='00000001'[j] and got==cases[i][1][j],line
        seen.add((i,j))
    print('PASS Icarus 11.0 measured',len(seen),'individual rows, 256 truth tables and',len(EXTRA),'extra drafts')


def compare():
    cases=list(vectors())
    cmd=['node',str(ROOT/'tests/fire_vectors.mjs')]
    subprocess.run(cmd,input=json.dumps(dict(cases=cases,bad=BAD)).encode('ascii'),check=True,cwd=ROOT)
    return cases


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--simulate',action='store_true',help=argparse.SUPPRESS)
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--archive-only',action='store_true',help='Check the measured archive using Python only')
    parser.add_argument('--record',action='store_true')
    args=parser.parse_args()
    if args.simulate:
        run()
        sys.exit(0)
    cases=list(vectors()) if args.archive_only else compare()
    archive=HERE/'observations.log'
    if args.live or args.record:
        cmd=['wsl.exe','-d','Ubuntu-20.04','-e','/usr/bin/python3'] if os.name=='nt' else [sys.executable]
        raw=subprocess.check_output(cmd+['-B','tests/fire_vectors.py','--simulate'],cwd=ROOT,timeout=100)
        check(cases,raw)
        if args.record:
            assert not archive.exists()
            archive.parent.mkdir(exist_ok=True,parents=True)
            archive.write_bytes(raw)
    check(cases,archive.read_bytes())
