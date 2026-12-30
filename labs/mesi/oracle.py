"""Independent event-level model for one line and three peers."""
from collections import Counter
from itertools import product

LETTERS="ISEM"
# (rst_n, read mask, write mask), C0 uses bit zero.
# The prefix follows the failing engine trace through the first invalid state.
TIMELINE=[(0,0,0),(1,0,2),(1,6,0),(1,4,2),(1,1,0),(1,4,0),(1,7,0),
          (1,0,4),(1,1,0),(1,0,1),(0,0,0),(1,1,0),(1,0,1),(1,0,0)]


def check(ok,why):
    if not ok:
        raise ValueError(why)


def mask(state,char):
    return sum((value==char)<<k for k,value in enumerate(state))


def legal(state,rd,wr):
    # Local writes all count, local reads count only on an invalid copy.
    # Derive the request budget without consulting the DUT's bus outputs.
    return not (rd&wr) and bin(wr | (rd&mask(state,"I"))).count("1")<=1


def multi(state,rd,wr):
    check(legal(state,rd,wr),"outside the environment")
    owner=wr or (rd&mask(state,"I"))
    if not owner:
        return state,0,0
    k=owner.bit_length()-1
    new=list("III")
    if wr:
        new[k]="M"
        return "".join(new),0,wr if state[k] in "IS" else 0
    if state=="III":
        new[k]="E"
    else:
        for peer,ch in enumerate(state):
            if peer==k or ch!="I":
                new[peer]="S"
    return "".join(new),owner,0


def single(state,rd,wr,snoop):
    check(not (rd and wr) and snoop in (0,1,2),"single-line inputs")
    if snoop:
        return "I" if snoop==2 or state=="I" else "S"
    return "M" if wr else "E" if rd and state=="I" else state


def obligations(state,rd,wr):
    # Non-empty conditions for P4/P5, P6 (including P9), P7 and P8.
    _,bus_r,bus_w=multi(state,rd,wr)
    for k,ch in enumerate(state):
        mark=f"c{k}_"
        if bus_r & (1<<k):
            yield mark+("cold" if state=="III" else "shared")
        if wr & (1<<k):
            yield mark+"write_"+ch
        if bus_w & ~(1<<k):
            yield mark+"invalidate_"+ch
        if bus_r & ~(1<<k) and ch in "EM":
            yield mark+"downgrade_"+ch


def activation():
    # Supplement only. This fragment adds named cover statements, no assume.
    rows=["`ifdef FORMAL","    always @(posedge clk) begin"]
    for k in range(3):
        st=f"state[{k}]"
        miss=f"{st} == ST_I && cpu_read[{k}]"
        conditions=[("cold",miss+f" && !other_has_line[{k}]"),("shared",miss+f" && other_has_line[{k}]")]
        for tag,signal,states in [("write","cpu_write","ISEM"),("invalidate","snoop_readex_in","ISEM"),
                                  ("downgrade","snoop_read_in","EM")]:
            conditions.extend((tag+"_"+ch,f"{st} == ST_{ch} && {signal}[{k}]") for ch in states)
        for tag,condition in conditions:
            rows.append(f"        c{k}_{tag}: cover(rst_n && $past(rst_n && {condition}));")
    return "\n".join(rows+["    end","`endif",""])


def encoded(state):
    return "".join(format(LETTERS.index(c),'02b') for c in state)


def explore(peer):
    # Shortest reset-to-state paths; no forcing of the state registers.
    inputs=([(r,w,0) for r,w in product(range(8),repeat=2)] if peer else
            [(r,w,s) for r,w,s in product(range(2),range(2),range(3))])
    start="III" if peer else "I"
    paths={start:[]}
    states=[start]
    cells=Counter()
    reaches=Counter()
    lines=[]
    for old in states:
        for r,w,s in inputs:
            if (peer and not legal(old,r,w)) or (not peer and r and w):
                continue
            if peer:
                new,br,bx=multi(old,r,w)
                reaches.update(obligations(old,r,w))
                if "M" in new or "E" in new:
                    check(new.count("I")==2,"inconsistent model")
            else:
                new,br,bx=single(old,r,w,s),0,0
            record=f"{r} {w} {s} {encoded(old)} {encoded(new)} {br} {bx}"
            if new not in paths:
                paths[new]=paths[old]+[record]
                states.append(new)
            cells[old]+=1
            lines.append("0 0 0 0 0 0 0 0\n")
            lines.extend("1 "+entry+"\n" for entry in paths[old])
            lines.append("2 "+record+"\n")
    return "".join(lines),dict(cells),dict(reaches)


def protocol():
    state="III"
    for tick,(rst,rd,wr) in enumerate(TIMELINE):
        if not rst:
            state="III"
        result,bus_r,bus_w=multi(state,rd,wr)
        yield tick,rst,rd,wr,state,bus_r,bus_w,result
        state=result
