"""Cross-check the two-slot prediction model against the shipped upstream FIFO and its BUG_1 control."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
TOP = next(d for d in ROOT.parents if (d/"labs/syncfifo/source.json").is_file())
RTL = TOP/"labs/syncfifo/vendor/syncfifo/rtl/sync_fifo.v"
SHA = "7b1ab9727ee093893913ee981fd2a597c606581f7b7f78e72dabb620b2463026"


def run(fault):
    assert hashlib.sha256(RTL.read_bytes()).hexdigest()==SHA
    probe = (ROOT/"probe.sv").read_bytes()
    prefix = "fault" if fault else "normal"
    commands = [
        ["xvlog","-sv",*(["-d","BUG_1"] if fault else []),"sync_fifo.v","probe.sv"],
        ["xelab","-timescale","1ns/1ps","-mt","off","probe","-s","sim"],
        ["xsim","sim","-sv_seed","1","-runall"],
    ]
    head = f"SHA256 {SHA} sync_fifo.v\nSHA256 {hashlib.sha256(probe).hexdigest()} probe.sv\n"
    with tempfile.TemporaryDirectory(dir=ROOT,prefix=prefix+"-") as tmp:
        shutil.copyfile(RTL,Path(tmp)/RTL.name)
        (Path(tmp)/"probe.sv").write_bytes(probe)
        transcript=head
        for cmd in commands:
            tool=shutil.which(cmd[0])
            if not tool:
                raise RuntimeError(cmd[0]+" missing")
            env=os.environ.copy()
            env.setdefault("PROCESSOR_ARCHITECTURE","AMD64")
            p=subprocess.run([tool,*cmd[1:]],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                             cwd=tmp,env=env,stdin=subprocess.DEVNULL,timeout=90)
            out=p.stdout.decode("utf8","backslashreplace").replace("\r","")
            out=out.replace(Path(tmp).as_posix()+"/","").replace(tmp+"\\","")
            out=re.sub(r"(?m)^Running: .*?xelab\.exe ","Running: xelab ",out)
            transcript+="$ "+" ".join(cmd)+"\n"+out+f"EXIT {p.returncode}\n"
            if p.returncode:
                raise RuntimeError(transcript)
    return transcript


def check(fault,log):
    assert hashlib.sha256(RTL.read_bytes()).hexdigest()==SHA
    psha=hashlib.sha256((ROOT/"probe.sv").read_bytes()).hexdigest()
    assert log.startswith(f"SHA256 {SHA} sync_fifo.v\nSHA256 {psha} probe.sv\n")
    assert re.findall(r"^\$ (.+)$",log,re.M)==[
        "xvlog -sv "+("-d BUG_1 " if fault else "")+"sync_fifo.v probe.sv",
        "xelab -timescale 1ns/1ps -mt off probe -s sim","xsim sim -sv_seed 1 -runall"]
    assert "Vivado Simulator v2023.2" in log and "xsim v2023.2" in log
    assert not re.search(r"^(?:ERROR|WARNING|FATAL|CRITICAL WARNING):",log,re.M|re.I)
    assert re.findall(r"^EXIT .*$",log,re.M)==["EXIT 0"]*3 and "$finish called at time : 1240 ns" in log
    assert log.endswith("EXIT 0\n") and log.count("\nrun -all\n")==1
    rows=[]
    firsts=[]
    errors=[]
    for h in (2,3,4):
        for mask in range(1<<h):
            seq=f"{mask:0{h}b}"
            first=0
            for step,w in enumerate(seq,1):
                edge=f"h={h} mask={mask} n={step}"
                before,after=[(x%4 if fault else min(x,2)) for x in
                              (seq[:step-1].count("1"),seq[:step].count("1"))]
                rows.append(f"PIN {edge} wr={w} count={before} full={int(before==2)} empty={int(before==0)}")
                rows.append(f"AFTER {edge} count={after} full={int(after==2)} empty={int(after==0)}")
                if first and step==first+1 and before!=2:
                    errors.append((seq,step))
                if not first and before==2 and w=="1":
                    first=step
                    firsts.append((seq,step))
    assert re.findall(r"^(?:PIN|AFTER) .*",log,re.M)==rows and len(rows)==192
    assert firsts==[("111",3),("0111",4),("1011",4),("1101",4),("1110",3),("1111",3)]
    assert errors==([("1110",4),("1111",4)] if fault else [])
    print(f"PASS {'BUG_1' if fault else 'original'} 28 paths, 96 active edges, 192 pin snapshots, witnesses={firsts}, failures={errors}")


def cross(iverilog,logs):
    """Use the observed pin records, not the model, to compare overlapping trajectories."""
    lines=iter(iverilog.splitlines())
    for fault,tag in enumerate(("normal","BUG_1")):
        assert next(lines)=="RTL "+tag
        raw=iter(s for s in logs[fault].splitlines() if s.startswith(("PIN ","AFTER ")))
        def fields():
            return dict(pair.split("=",1) for pair in next(raw).split()[1:])
        edges=0
        for h in range(2,7):
            for mask in range(1<<h):
                for n in range(1,h+1):
                    row=next(lines)
                    key=f"TRACE n={h} mask={mask} t={n} "
                    assert row.startswith(key) and re.fullmatch(r"wr=[01] pre=[0-3] full=[01] after=[0-3]",row[len(key):]),row
                    if h>4:
                        continue
                    pre,post=fields(),fields()
                    for record in (pre,post):
                        assert [int(record[k]) for k in ("h","mask","n")]==[h,mask,n]
                    wanted=key+f"wr={pre['wr']} pre={pre['count']} full={pre['full']} after={post['count']}"
                    assert row==wanted,(tag,row,wanted)
                    edges+=1
        assert next(raw,None) is None and edges==96
        assert next(lines)=="DONE paths=124 edges=640"
        assert re.fullmatch(r"witness\.sv:\d+: \$finish called at 7646000 \(1ps\)",next(lines))
        print(f"PASS XSim vs Icarus {tag}: N=2..4, 28 paths, {edges} matching edges, wr/pre/full/after")
    assert next(lines,None) is None


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled.")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true",help="Rebuild both variants and update verified logs.")
    parser.add_argument("--icarus",type=Path,default=TOP/"labs/syncfifo/logs/witness.log")
    args=parser.parse_args()
    logs=[]
    for fault,name in enumerate(("normal","fault")):
        path=ROOT/(name+".log")
        text=run(fault) if args.live else path.read_text(encoding="utf8")
        check(fault,text)
        logs.append(text)
    cross(args.icarus.read_text(encoding="utf8"),logs)
    if args.live:
        for name,text in zip(("normal","fault"),logs):
            (ROOT/(name+".log")).write_bytes(text.encode("utf8"))
