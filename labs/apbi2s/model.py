"""Predict the APB stream with a Python FIFO, two IRQ causes and known frame timing."""
from collections import deque

CTRL,STATUS,THRESH,IRQ_EN,IRQ_PEND,TXDATA,FORMAT=4,12,16,20,24,28,40
OPERATIONS=[
    (FORMAT,), (IRQ_PEND,), (IRQ_EN,1,15), (TXDATA,0xfeed0001,3), (STATUS,),
    (THRESH,1,15), (TXDATA,0xa55a8001,15), (STATUS,), (TXDATA,0x7e811234,15),
    (STATUS,), (CTRL,3,15), (STATUS,), (FORMAT,8,15), (FORMAT,), (IRQ_PEND,1,1),
    (IRQ_EN,4,1), (IRQ_PEND,), (STATUS,), (IRQ_PEND,), (IRQ_PEND,4,1),
    (IRQ_PEND,), (IRQ_PEND,4,1), (IRQ_PEND,), (CTRL,0,15), (STATUS,)
]
START=41
FRAME=512
TICKS=list(range(10,59,3))+[START+FRAME+3,START+FRAME+6]+[START+2*FRAME+i for i in range(0,13,3)]+[START+3*FRAME+19]

def trace(fault):
    out=[]
    queue=deque()
    enable=threshold=mask=sticky=0
    fmt=2
    def pending():
        return sticky|int(len(queue)<=threshold)
    def irq():
        return int(bool(pending()&mask))
    for n,(op,tick) in enumerate(zip(OPERATIONS,TICKS),1):
        if n in (12,18,25):
            frame={12:1,18:2,25:3}[n]
            first=START+FRAME*(frame-1)+4
            word=queue.popleft() if queue else 0
            line=(f"FRAME index={frame} first={first} last={first+504} left={word&65535:04x} "
                  f"right={word>>16:04x} word={word:08x}")
            out.append((first+504,0,line))
        pre=irq()
        address=op[0]
        wr=int(len(op)>1)
        lanes=op[2] if wr else 0
        if wr:
            data=op[1]
            if address==CTRL:enable=data
            if address==IRQ_EN:mask=data
            if address==TXDATA and lanes==15:queue.append(data)
            if address==THRESH:threshold=data
            if address==FORMAT and not enable:fmt=data
            if address==IRQ_PEND:
                # At boundary 3 the queue is empty and the underrun event competes with W1C.
                event=4 if tick==START+2*FRAME and enable==3 and not queue else 0
                clear=data&4 if lanes&1 else 0
                sticky=((sticky|event)&~clear) if fault else (sticky&~clear)|event
        else:
            registers={STATUS:(0xc0000000 if enable==3 else 0)|len(queue),FORMAT:fmt,IRQ_PEND:pending()}
            data=registers[address]
        out.append((tick,1,f"APB step={n} tick={tick} wr={wr} addr={address:02x} strb={lanes:x} "
                            f"data={data:08x} irq_pre={pre} irq_post={irq()}"))
        if fault and n==21:
            out.append((tick,2,f"READ_MISMATCH step=21 tick={tick} expected=00000005 actual={data:08x}"))
        if fault and n in (20,21):
            out.append((tick,3,f"IRQ_MISMATCH step={n} tick={tick} expected=1 actual={irq()}"))
    errors=sum(1 for _,order,_ in out if order>1)
    yield from (line for _,_,line in sorted(out))
    yield f"FINAL start={START} transactions={len(OPERATIONS)} frames=3 samples=193 errors={errors}"
    if fault:
        yield "FATAL: probe.sv:127: CLASSROOM_IRQ_CHECK"
        yield "       Time: 15960000  Scope: apbi2s_probe"
    else:
        yield "PASS apbi2s_probe"
        yield "probe.sv:129: $finish called at 15960000 (1ps)"
