"""Independent physical codeword, queue and expected read model."""
from datetime import datetime,timedelta
from hashlib import sha256
import json
from run import CASES,RTL,LABS,BUILD,PLAY

def require(test,note):
    if not test:
        raise ValueError(note)


def sha(raw):
    return sha256(raw).hexdigest()


def source():
    raw=(LABS/"secded/source.json").read_bytes()
    require(sha(raw)=="e5f492188f2cff050e085240a43a8bb2518cb2db0fa42b97f4e0c2e630e990b7","Pinned source manifest")
    meta=json.loads(raw)
    require(sha(RTL.read_bytes())==meta["files"]["rtl/secded_sram.sv"],"Changed upstream SRAM")
    require(sha((RTL.parents[1]/"LICENSE").read_bytes())==meta["files"]["LICENSE"],"Changed MIT license")
    return meta


WARNING="""warning: Some design elements have no explicit time unit and/or
       : time precision. This may cause confusing timing results.
       : Affected design elements are:
       :   -- module secded_sram declared here: secded_sram.sv:1""".splitlines()
A,B,C=0xa5a51234,0x87654321,0x11223344
ILLEGAL={"blind":8,"stale":28,"steal":34}
FIRST={"blind":7,"stale":27,"steal":34}
VERDICTS={"normal":"CHECKED normal | 42 samples, 15 reads, 2 repairs",
          "matrix":"CHECKED matrix | 2304 collisions, 144 cancelled, 2160 repairs, 11856 doubles blocked"}
for name,t in ILLEGAL.items():
    VERDICTS[name]=f"DETECTED {name} | first={FIRST[name]} illegal={t} readback={t+1}"


def encode(word):
    # Derive logical columns by reserving powers of two. The SRAM stores a packed word.
    data=word
    group=0
    for p in range(1,39):
        if p&(p-1):
            if data&1:
                group^=p
            data>>=1
    code=word|(group<<32)
    return code|((bin(code).count("1")%2)<<38)


def pins(word,delta):
    count=bin(delta).count("1")
    require(count<=2,"Unsupported number of errors")
    return word^(delta if count==2 else 0),int(count==1),int(count==2)


def schedule():
    ops=["wait"]*42
    ops[0]="reset"
    puts={1:A,10:A,19:C,23:A,27:B,30:A,34:B,36:A,39:B}
    flips={2:1,5:2,11:1,15:2,24:1,31:1,37:1}
    for ticks,label in [(puts,"host"),(flips,"flip"),([3,4,9,16,21,22,29,35,41],"read"),
                        ([6,12,17,25,32,38],"scan"),([8,14,20,28,40],"slot")]:
        for t in ticks:
            require(ops[t]=="wait","Ambiguous stimulus")
            ops[t]=label
    for t,op in enumerate(ops):
        yield t,op,9 if t in (19,22) else 3,puts.get(t,flips.get(t,0)),int(op=="slot" or t in (19,34))


def timeline(mode):
    """A hand-derived port-ownership plan plus independent reference and actual storage histories."""
    bad=ILLEGAL.get(mode)
    queued={13,18,26,33}
    pending={13,18,19,26,33}
    if mode=="blind":
        queued.add(7)
        pending.add(7)
    if mode=="stale":
        pending.add(27)
    actual={}
    reference={}
    data=corr=unc=want=wc=wu=0
    rows=[]
    for t,op,address,arg,grant in schedule():
        if op=="flip":
            for mem in (reference,actual):
                word,delta=mem[address]
                mem[address]=(word,delta^arg)
        normal_repair=t in (14,20)
        desired=op=="host" or normal_repair
        value=arg if op=="host" else A if normal_repair else 0
        if desired:
            reference[address]=(value,0)
        write=int(desired or t==bad)
        wb=int(normal_repair or t==bad)
        wd=(A^3 if mode=="blind" else A) if t==bad else value
        wa=address if write else 0
        if write:
            actual[wa]=(wd,0)
        valid=int(op in ("read","scan"))
        if valid:
            data,corr,unc=pins(*actual[address])
            want,wc,wu=pins(*reference[address])
        raw="xxxxxxxxxx"
        if 3 in actual:
            word,delta=actual[3]
            raw=f"{encode(word)^delta:010x}"
        ns=16+t*10
        rows.append(f"TRACE tick={t} ns={ns} op={op} addr={address} arg={arg:08x} slot={grant} "
                    f"pre={int(t-1 in pending)} add={int(t in queued)} pending={int(t in pending)} "
                    f"wb={wb} write={write} wa={wa} wd={wd:08x} raw={raw} valid={valid} "
                    f"data={data:08x} corr={corr} unc={unc} want={want:08x} wc={wc} wu={wu}")
        if t==bad:
            rows.append(f"ILLEGAL tick={t} wb={wb} write={write} wd={wd:08x} "
                        f"expected_write={int(desired)} expected_wd={value:08x}")
        if bad is not None and t==bad+1:
            require(valid and (data,corr,unc)!=(want,wc,wu),"Missing witness")
            return rows+[f"FATAL: tb.sv:74: READBACK tick={t} illegal={bad} data={data:08x} "
                         f"unc={unc} want={want:08x} wu={wu}",
                         f"       Time: {ns}000  Scope: tb.step","EXIT 1"]
    return rows+["PASS steps=42 reads=15 repairs=2","tb.sv:139: $finish called at 426000 (1ps)","EXIT 0"]


def matrix():
    return ([f"BIN phase={p} bit={b} cancel=16 other=240" for p in range(3) for b in (0,32,38)]+
            [f"DOUBLE address={a} cumulative={(a+1)*741}" for a in range(16)]+
            ["PASS collisions=2304 writes=2160 retries=720 double_blocked=11856",
             "matrix.sv:110: $finish called at 918746000 (1ps)","EXIT 0"])


def validate(text,mode):
    from run import MATRIX
    meta=source()
    lines=text.splitlines()
    require(text.endswith("\n") and len(lines)>2 and datetime.fromisoformat(lines[1]).utcoffset()==timedelta(0),
            "Incomplete or invalid UTC header")
    bug=0 if mode=="matrix" else CASES.index(mode)
    command=MATRIX if mode=="matrix" else BUILD.format(bug)
    expected=[meta["repo"]+" @ "+meta["commit"],lines[1],"RTL sha256="+meta["files"]["rtl/secded_sram.sv"],
              "CASE "+mode+" BUG="+str(bug),"Icarus Verilog version 12.0 (stable) ()",
              "Icarus Verilog runtime version 12.0 (stable) ()","$ "+command,*WARNING,"EXIT 0","$ "+PLAY]
    expected+=matrix() if mode=="matrix" else timeline(mode)
    for num,(actual,want) in enumerate(zip(lines,expected),1):
        require(actual==want,f"{mode} transcript line {num}: {actual!r} vs {want!r}")
    require(len(lines)==len(expected),mode+" extra or missing records")
    return VERDICTS[mode]
