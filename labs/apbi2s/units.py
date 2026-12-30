"""Associate each native APB read with its suite, archived line, seed and simulation time."""
from pathlib import Path
import re
from setup_tools import ROOT,check

APB=re.compile(r"^PASS:  APB read check -- address: 0x([a-f0-9]{8}) -- value: 0x([a-f0-9]{8}) -- size: (\d+) -- mode: (\d+) +(\d+) ns$")
MARK=re.compile(r"^CLOCK_CHECK real_ns=(\d+)\.0 int_ns=(\d+) fmt_t=(\d+) addr=([a-f0-9]{8}) data=([a-f0-9]{8})$")
def parse(text,suite):
    cfg=test=seed=None
    blocks={}
    prefix="@@ LOG " if suite=="sweep" else "| Start simulation:"
    for i,line in enumerate(text.splitlines(),1):
        if suite=="regression" and line.startswith("Config "):cfg=line.split()[1]
        if line.startswith(prefix):
            if suite=="sweep":cfg,test=line[7:].split()
            else:test=line.split()[-1]
            check((cfg,test) not in blocks,"Repeated simulation")
            key=(cfg,test)
            blocks[key]={"lines":[],"suite":suite,"cfg":cfg,"test":test}
            active=False
        if test is None:continue
        if active:
            blocks[key]["lines"].append((i,line))
            if line.startswith("SIMULATION SEED:"):blocks[key]["seed"]=int(line.split()[-1])
            if "$finish called at " in line:test=None
        if line=="Start Verilog simulation..." or line.startswith("----------") and line.endswith(" RUN"):active=True
    check(len(blocks)==(325 if suite=="sweep" else 150),"Wrong native matrix size")
    return blocks

def rows(folder=ROOT/"logs"):
    records=[]
    for suite,file in (("regression","regression.log"),("sweep","sweep-pairs.log")):
        blocks=parse((folder/file).read_text(encoding="utf8"),suite)
        items=[r for r in blocks.values() if any(l.endswith(" ns") for _,l in r["lines"])]
        calls=[l for r in items for _,l in r["lines"] if l.endswith(" ns")]
        check(all(APB.fullmatch(l) for l in calls),"Unclassified time suffix")
        check((len(items),len(calls))==((51,605) if suite=="regression" else (111,1409)),"Unexpected APB time sample count")
        records.extend(items)
    return records

def cmd(row):
    return ["./run",row["test"],"-config",row["cfg"],"-seed",str(row["seed"]),"-nodump"]


def compare(raw,destination=None,archive=ROOT/"logs"):
    from setup_tools import META,sha
    expected=rows(archive)
    blocks=raw.split("@@ REPLAY ")
    header=f"REPLAY {META['commit']} format.sv {sha((ROOT/'format.sv').read_bytes())}\n"
    check(blocks.pop(0)==header and len(blocks)==len(expected),"Timing replay header or length")
    fields=["suite","config","test","seed","original_file","original_line","replay_line","clock_line","address","data","raw_label","real_ns"]
    table=["\t".join(fields)]
    start=2
    for original,text in zip(expected,blocks):
        lines=text.splitlines()
        cfg=original["cfg"]
        test=original["test"]
        suite=original["suite"]
        check(lines[0]==suite+" "+" ".join(cmd(original)) and lines[-1]=="EXIT 0","Wrong replay target")
        check(len(lines)>10 and lines[1].startswith("Config "+cfg+": ") and
              lines[2:10]==["Cleanup..."," "+"="*55,"| Start simulation:             "+test," "+"="*55,
                           ""," Seed: "+str(original["seed"]),"","Start Verilog simulation..."],"Unexpected replay header")
        obs=[]
        body=[]
        for n,line in enumerate(lines[10:-1],start+10):
            match=MARK.fullmatch(line)
            if match:obs.append((n,match.groups()))
            else:body.append((n,line))
        check(len(body)==len(original["lines"]),"Different output length")
        ix=0
        for (line_no,line),(replacement_no,actual) in zip(original["lines"],body):
            source=APB.fullmatch(line)
            if source is None:
                check(actual==line,f"{suite} {cfg}/{test}: unexpected change at native line {line_no}")
                continue
            check(ix<len(obs),"Missing independent clock reading")
            reference_no,(rt,integer,fmt,addr,word)=obs[ix];ix+=1
            check(abs(reference_no-replacement_no)==1,"Observer not adjacent to APB report")
            check(addr==source[1] and word==source[2],"Wrong APB read address or word")
            check(rt==integer==fmt and int(source[5])==10*int(rt),"Unexpected APB time ratio")
            check(actual==re.sub(r" +\d+ ns$"," "+rt+" ns",line),"More than the time changed")
            file="regression.log" if suite=="regression" else "sweep-pairs.log"
            table.append("\t".join(map(str,(suite,cfg,test,original["seed"],file,line_no,replacement_no,
                                        reference_no,addr,word,source[5],rt))))
        check(ix==len(obs)>0,"Unmatched clock marker")
        start+=len(lines)
    data="\n".join(table)+"\n"
    check(len(table)==2015,"Did not verify every read")
    if destination:destination.write_text(data,encoding="utf8")
    else:check((archive/"time-map.tsv").read_text("utf8")==data,"Time map mismatch")
    return "PASS apbi2s time replay | 51+111 invocations | 605+1409 APB readings | same other simulation output"
