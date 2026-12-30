"""Count reference events without running HDL. Input is one 32-bit xorshift seed."""
MASK=(1<<32)-1


def rnd(x):
    x ^= (x<<13) & MASK
    x ^= x>>17
    return x ^ ((x<<5) & MASK)


def replay(seed):
    state=rnd((seed*0x9e3779b1+12345) & MASK) or 1
    now=0
    due=0
    en=mode=addr=data=0
    starts=no_en=blocked=ignored=reset_busy=collisions=errors=rdata=reads=0

    def transfer(index,word=None):
        # Advance SETUP and ACCESS together. A pending operation is busy at
        # the sampling edge if its completion is due that edge or later.
        nonlocal now,en,mode,addr,data,starts,no_en,blocked,ignored,errors,rdata,reads,collisions,due
        now+=2
        busy=now<=due
        if index>5 or (word is not None and index in (4,5)):errors+=1
        if word is None:
            reads+=1
            if index==4:rdata+=1
        elif index==0:
            if word&2:
                if not en:no_en+=1
                elif busy:blocked+=1
                else:
                    starts+=1
                    due=now+3
            en=word&1
            wr=word>>2 & 1
            if not busy:mode=wr
            elif mode!=wr:ignored+=1
        elif index==1:
            if now==due and word&2:collisions+=1
        elif index==2:
            if not busy:addr=word&1023
            elif addr!=word&1023:ignored+=1
        elif index==3:
            if not busy:data=word
            elif data!=word:ignored+=1

    for _ in range(3000):
        x=rnd(state)
        y=rnd(x)
        z=rnd(y)
        state=z
        # The low seven bits run to 127; residues 0..27 have extra weight.
        op=(x & 127)%100
        if op<25:
            transfer(0,(3,7,1,5,0,2,6,z)[y&7])
        elif op<40:
            transfer(2,z&15 if y&15 else z)
        elif op<50:
            transfer(3,(MASK,0,z,z)[y&3])
        elif op<58:
            transfer(1,z&7 if y&7 else z)
        elif op<80:
            transfer((0,1,1,1,2,3,4,5)[y&7])
        elif op<86:
            addr6=y>>2 & 63
            transfer(addr6+6 if addr6<=5 else addr6)
        elif op<90:
            transfer((4,5,z>>2 & 63,z>>2 & 63)[y&3],z)
        elif op<93:
            transfer(z>>2 & 63,y if y&1 else None)
        elif op<95:
            now+=1
            if now<due:reset_busy+=1
            due=en=mode=addr=data=0
            now+=1
        elif op<98:
            if z&1:transfer(0,1)
            transfer(0,7 if y&1 else 3)
            now+=(y>>1 & 3)
            kind=y>>3 & 3
            if kind<3:transfer(1,(2,6,None)[kind])
            else:transfer(2 if z&2 else 3,z)
        else:
            now+=1+(y&3)
        if (z>>8 & 3)==0:now+=1+(z>>10 & 3)
    # Ten drain clocks complete any remaining operation.
    return dict(seed=seed,checks=2*(now+10)+reads,ops=starts-reset_busy,start_ok=starts,
                start_err_en=no_en,start_err_busy=blocked,ignored_busy=ignored,setclr_done=collisions,
                reset_busy=reset_busy,pslverr=errors,rdata_reads=rdata)
