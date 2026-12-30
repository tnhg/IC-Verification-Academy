"""Independent cycle model of the classroom sequence. It does not read the simulator output."""
# ACCESS tick -> byte offset and write data. None is an APB read.
ACTIONS={
    2:(0,3),4:(4,None),6:(4,4),8:(8,9),10:(12,0x12345678),12:(0,7),
    14:(12,0xfeedabcd),17:(4,2),19:(12,0xdeadc0de),21:(0,7),
    25:(4,None),27:(0,1),29:(8,9),31:(12,0xdeadbeef),33:(0,3),
    36:(4,2),38:(16,None),40:(4,2),42:(0,3),44:(4,None),47:(16,None)
}


def trace(fault):
    due=None
    cell=None
    for t in range(48):
        phase="IDLE"
        a,value=0,None
        if t in (0,23):
            # Reset cancels any pending operation. It never clears the SRAM array.
            phase="RESET"
            en=mode=done=sticky=word=held=rdata=0
            due=None
        elif t in ACTIONS:
            phase="ACCESS"
            a,value=ACTIONS[t]
        elif t+1 in ACTIONS:
            phase="SETUP"
            a,value=ACTIONS[t+1]

        busy=int(due is not None)
        rd=0
        if value is None and phase in ("SETUP","ACCESS"):
            rd={4:busy+2*done+4*sticky,16:rdata}[a]
        write=phase=="ACCESS" and value is not None
        req=write and a==0 and bool(value & 2)
        start=int(req and en and not busy)
        finish=int(t==due)
        if write:
            if a==0:
                if req and not start:sticky=1
                en=value & 1
                if not busy:mode=value>>2 & 1
            if a==4:
                if value&2:done=0
                if value&4:sticky=0
            if a==8 and not busy:word=value & 1023
            if a==12 and not busy:held=value

        if start:
            due=t+3
        if finish:
            due=None
            done=1
            # A nonblocking read obtains the old data, even if the faulty
            # memory is also updated from WDATA at this same clock edge.
            if not mode:rdata=cell
            if mode or fault:cell=held
        memory="xxxxxxxx" if cell is None else f"{cell:08x}"
        yield (f"SRAM tick={t} phase={phase} wr={int(value is not None)} addr={a:02x} "
               f"wdata={value or 0:08x} prdata={rd:08x} ready=1 err=0 start={start} finish={finish} "
               f"busy={int(due is not None)} done={done} sticky_err={sticky} en={en} mode={mode} "
               f"word={word:03x} held={held:08x} rdata={rdata:08x} cell={memory}")
