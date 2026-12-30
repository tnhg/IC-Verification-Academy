"""Independent schedule from NEC unit lengths, without reading the internal FSM."""
from hashlib import sha256

UNIT=1125
START=-16
LAST=432037
SAMPLES=LAST-START+1
# tick, LOAD_ADDR or SEND, data. Inputs stay stable through capture.
REQUESTS=((-10,"L",0xa5),(-2,"S",0x3c),(2000,"L",0x5a),(6000,"S",0x81),
          (215998,"S",0x42),(216008,"S",0x69),(432018,"S",0))
STIM={t+j:(int(k=="L"),int(k=="S"),d) for t,k,d in REQUESTS for j in range(4)}
SHOW={START,-12,-1,12,13,38,39,64,65,56249,215999,216001,432029,432033,LAST}
SHOW.update(t+j for t,_,_ in REQUESTS for j in (0,2,4))


def check(cond,msg):
    if not cond:
        raise ValueError(msg)


def sha(blob):
    return sha256(blob).hexdigest()


def frame(address,command,broken=False):
    # Build the complete waveform first, independent of the DUT's counters.
    payload=(address,address if broken else 255-address,command,255-command)
    bits=[(value >> i) & 1 for value in payload for i in range(8)]
    units=[1]*16+[0]*8
    for bit in bits:
        units+=[1]+[0]*(1+2*bit)
    units+=[1]+[0]*71
    check(len(units)==192 and sum(bits)==16,"The selected addresses are balanced")
    return units


def pins(broken=False):
    """Output byte bits 2,1,0 represent BUSY, ENVELOPE and gated IR_OUT."""
    result=bytearray(SAMPLES)
    # SEND arrives two clocks after the first sample. t=6002 and t=216000
    # see BUSY high before that edge. The load at 2002 is for frame two.
    for tick,address,command in ((0,0xa5,0x3c),(216010,0x5a,0x69),(432020,0x5a,0)):
        first=tick-START
        until=min(432030,tick+192*UNIT)-START
        # Continuous carrier toggles every 26 clocks, independently of SEND.
        for env in frame(address,command,broken):
            last=min(until,first+UNIT)
            if not env:
                result[first:last]=b'\x04'*(last-first)
            else:
                result[first:last]=bytes(6+(((n+START+13)//26)&1) for n in range(first,last))
            first=last
            if first>=until:
                break
    return result


def marked(expected):
    out=bytearray(expected)
    for i,value in enumerate(expected):
        if (i+START in SHOW) or (i and (value^expected[i-1])&6):
            out[i]|=8
    return out


def memory():
    lookup=[f"{v:x}\n".encode() for v in range(16)]
    return b"".join(lookup[n] for n in marked(pins()))


def events(fault):
    # The simulator always receives the *healthy* reference. Only offline
    # replay also predicts the exact signature of the deliberately broken DUT.
    want=pins()
    got=pins(True) if fault else want
    records=[]
    first=-1
    bad=0
    for i,mark in enumerate(marked(want)):
        tick=i+START
        v,w=got[i],want[i]
        different=v!=w
        if mark&8 or (i and (got[i-1]^v)&6) or (different and not bad):
            load,send,data=STIM.get(tick,(0,0,0))
            rst=int(tick>=-12 and not 432030<=tick<432033)
            records.append(f"TRACE tick={tick} rst_n={rst} load={load} send={send} din={data:02x} "
                           f"busy={v>>2} env={v>>1&1} ir={v&1} wb={w>>2} we={w>>1&1} wi={w&1}")
        if different:
            if not bad:
                first=tick
            bad+=1
    records.append(f"CHECK samples={SAMPLES} rows={len(records)} mismatches={bad} first={first}")
    return records
