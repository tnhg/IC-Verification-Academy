"""Independent Mode 0 expectations, driven by complete external frame descriptions."""
from hashlib import sha256

# start, clock count, R/W + address, payload and optional trailing bits
FRAMES=[(8,16,0x800000),(152,15,0x04a500),(288,16,0x840000),
        (432,24,0x0469ff),(640,24,0x8400ff)]
SAMPLES=845


def check(cond,message):
    if not cond:
        raise ValueError(message)


def sha(data):
    return sha256(data).hexdigest()


def pins(early=False):
    # Each serial data bit lasts eight clocks. A falling edge changes the
    # master's data. Two synchronizer clocks later, the slave updates MISO.
    rows=[dict(cs_n=1,sclk=0,mosi=0,miso='z',we=0,addr=0,wd=0,q=0) for _ in range(SAMPLES)]
    value=0
    for start,n,payload in FRAMES:
        header=payload>>16
        reading=bool(header&128)
        readback=0xb5 if header==128 else value
        for k in range(start,start+8*n+4):
            age=k-start
            idx=age//8
            output_idx=(age-2)//8
            row=rows[k]
            row.update(cs_n=0,sclk=int(idx<n and age%8>=4),
                       mosi=(payload>>(23-idx))&1 if idx<n else 0,miso='0')
            if reading and 8<=output_idx<16:
                row["miso"]=str(readback>>(15-output_idx)&1)
        # The normal simulation and the deliberate fault share the healthy
        # expected.mem. The alternative is used only to audit the fault transcript.
        bits=15 if early else 16
        if not reading and n>=bits:
            k=start+8*(bits-1)+4+2
            value=(payload>>(24-bits))&255
            rows[k].update(we=1,addr=header,wd=value)
            for r in rows[k+1:]:
                r['q']=value
    return rows


def memory():
    return ''.join('{miso}{we}{q:08b}\n'.format(**r)for r in pins()).encode()


def events(fault):
    result=[]
    first=-1
    bad=0
    for tick,(row,exp) in enumerate(zip(pins(fault),pins())):
        if row!=exp:
            if not bad:
                first=tick
            bad+=1
        result.append(("TRACE tick={t} cs_n={cs_n} sclk={sclk} mosi={mosi} miso={miso} we={we} "
                       "addr={addr:02x} wd={wd:02x} q={q:02x} em={e[miso]} ew={e[we]} eq={e[q]:02x}")
                      .format(t=tick,e=exp,**row))
    result.append(f"CHECK samples={SAMPLES} mismatches={bad} first={first}")
    return result


def sweep():
    # 128 addresses, then every possible byte for the five writable registers.
    rows=[]
    size=128*7
    rows.append(f"MAP addresses=128 frames={size}")
    size+=5*256*2
    rows.append(f"DATA addresses=5 bytes=256 frames={size}")
    fixed=size+7
    trials=4*10
    for half in (40,43,47,160):
        size+=10*32*3
        rows.append(f"BOUND half_ns={half} phases=10 lengths=0..31 frames={size}")
    short=trials*2*16
    exact=fixed+trials*(2+32)
    long=trials*2*15
    writes=128+5*256+trials*16
    bits=16*fixed+trials*sum(2*n+16 for n in range(32))
    rows.append(f"SWEEP PASS frames={size+7} cuts={short} exact={exact} long={long} checked_bits={bits} "
                f"writes={writes} pulses={writes}")
    return rows
