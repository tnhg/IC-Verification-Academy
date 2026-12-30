"""Inspect screening evidence offline, or rerun the 10 formal checks under Linux."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree
import argparse
import json
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
REV='7572e2a10ebea0da58ede673c64cee3ec6c97181'
MANIFEST="65f9dce01aee8837ee3a346880b8085081b87ecb01e9bc6f4e3b4de2355b29a3"
RUNTIME="981490e77e3a5b646c5daf9a3b704c3f8b0d0d22e9dceedd7f5ff8dcc520cc4d"
BITWUZLA="d826fd0ea337f30f988657b44ce3e4867fc81f093f54c8b92178093fad3b4cbb"
CASES={
    'reset':0,'free':0,'decode':0,'eq_reset':4,'eq_free':2,
    'guard':0,'witness':0,'broken_decode':0,'decode2':0,'broken_decode2':2
}


def check(ok,txt):
    if not ok:
        raise ValueError(txt)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def result(tag,text,exit_code):
    want=CASES[tag]
    status={0:'PASS',2:'FAIL',4:'UNKNOWN'}[want]
    check(exit_code==want and f"DONE ({status}, rc={want})" in text and 'ERROR:' not in text,tag)
    if tag in ('reset','free','guard'):
        check("successful proof by k-induction" in text,tag)
    if tag=="witness":
        check("Reached cover statement in step 2" in text,tag)
    if tag=="broken_decode2":
        check("seg7_props.svh:220." in text and "in step 1" in text,tag)
    if tag in ('decode','broken_decode','decode2'):
        check('Checking assertions in step 0' in text and ('Checking assertions in step 1' in text)==(tag=='decode2'),tag)
    print(tag,status,exit_code,flush=True)


def audit():
    check(digest(HERE/"seg7.json")==MANIFEST,"Input list")
    files=json.loads((HERE/"evidence.json").read_bytes())
    check(set(files)=={p.name for p in HERE.iterdir() if p.suffix in ('.log','.xml','.txt')},
          "Evidence set")
    for name,value in files.items():
        check(digest(HERE/name)==value,name)
    tests=ElementTree.parse(HERE/'seg7-ci.xml').findall(".//testcase")
    check(len(tests)==8 and not any(list(case) for case in tests),"Unexpected CI checks")
    check("TESTS=8 PASS=8 FAIL=0 SKIP=0" in (HERE/"seg7-ci.log").read_text("utf8"),"RTL")
    for tag in CASES:
        log=(HERE/f"seg7_{tag}.log").read_text('utf8')
        check(log.splitlines()[0]=="$ sby -f formal/seg7_"+tag+".sby",tag)
        result(tag,log,int(log.splitlines()[-1].split()[-1]))
    print("Screening only. P7 cannot fire, decoder mutation missed with depth 1.")


def rerun(source,solver):
    check(sys.platform.startswith('linux'),"Use Ubuntu x86_64")
    tool=next(p/'labs/mesi/runtime.py' for p in HERE.parents if (p/'labs/mesi/runtime.py').is_file())
    check(digest(tool)==RUNTIME,"Check labs/mesi/runtime.py")
    sys.path.insert(0,str(tool.parent))
    import runtime
    inputs=json.loads((HERE/"seg7.json").read_bytes())
    check(digest(source)==inputs["archive_sha256"] and digest(solver)==BITWUZLA,"Archive digest")
    with tempfile.TemporaryDirectory(dir='/tmp',prefix='seg7-screen-') as temp:
        work=Path(temp)
        env=runtime.stage(work,sys.stdout)
        with ZipFile(solver) as z:
            bit=work/'bin/bitwuzla.real'
            bit.write_bytes(z.read('Bitwuzla-Linux-x86_64-static/bin/bitwuzla'))
            bit.chmod(0o700)
            wrap=bit.with_name('bitwuzla')
            wrap.write_text('#!/bin/sh\nif [ "$*" = "--smt2 -i" ]; then set -- --lang smt2; fi\n'
                            'exec "$YLIB/ld-linux-x86-64.so.2" --library-path "$YLIB" "'+str(bit)+'" "$@"\n')
            wrap.chmod(0o700)
            check(subprocess.check_output(['bitwuzla','--version'],cwd=work,env=env).strip()==b'0.11.1','Bitwuzla')
        with ZipFile(source) as z:
            check(z.comment.decode()==REV,"Unexpected commit")
            contents={n.split('/',1)[1]:z.read(n) for n in z.namelist() if not n.endswith('/')}
            check({k:sha256(v).hexdigest() for k,v in contents.items()}==inputs["files"],"Source mismatch")
        for tag in CASES:
            files=contents.copy()
            if tag in ('guard','witness','broken_decode','decode2','broken_decode2'):
                key='decode' if 'decode' in tag else 'reset'
                script=files[f'formal/seg7_{key}.sby'].decode().replace('[tasks]\n'+key,'[tasks]\n'+tag)
                prop='formal/seg7_props.svh'
                if tag=='guard':
                    files[prop]+=b"\n    always @(posedge clk) assert (!(f_out_of_reset && rst_n && !f_rst_n_d));\n"
                if tag=='witness':
                    script=script.replace('mode prove','mode cover')
                    files[prop]+=b"\n    always @(posedge clk) cover (f_seen_reset && rst_n && !f_rst_n_d);\n"
                if tag.endswith('2'):
                    script=script.replace("depth 1","depth 2")
                if tag.startswith('broken'):
                    rtl="src/tt_um_kouskos56_seg7.v"
                    check(files[rtl].count(b"7'b011_1111")==1,"Unexpected mutation point")
                    files[rtl]=files[rtl].replace(b"7'b011_1111",b"7'b011_1110")
                files[f'formal/seg7_{tag}.sby']=script.encode()
            wd=work/tag
            for name,data in files.items():
                dst=wd/name
                check(wd in dst.resolve().parents,"Input path")
                dst.parent.mkdir(parents=True,exist_ok=True)
                dst.write_bytes(data)
            child=subprocess.run(['sby','-f',f'formal/seg7_{tag}.sby'],env=env,cwd=wd,stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT,text=True,timeout=90)
            try:
                result(tag,child.stdout,child.returncode)
            except ValueError:
                print(child.stdout,file=sys.stderr)
                raise


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('--rerun',nargs=2,metavar=('SOURCE_ZIP','SOLVER_ZIP'),type=Path)
    ns=args.parse_args()
    audit()
    if ns.rerun:
        rerun(*ns.rerun)
