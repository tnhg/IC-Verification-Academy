"""Reconcile the recorded covergroups with known counts and corruptions without invoking Vivado."""
if __package__:
    from . import run
else:
    import run

EXPECTED={
    'bin-gate':[(8,[5,1,1,1],4,4),(2,[0,1,0,1],2,4)],
    'bin-space':[(15,[3,4,1,1,4,2],6,6),(10,[0,4,1,1,4,0],4,4)],
    'bin-twice':[(8,[0,3,1,1,3,0],4,4),(13,[0,4,2,2,5,0],4,4)],
    'bin-waits':[(34,[6,6,7,0,1,0,4,1,8,1,0,0],8,12),(38,[6,8,5,1,1,1,4,5,4,1,1,1],12,12)]
}


def audit():
    checked=0
    for key,values in EXPECTED.items():
        for i,kind in enumerate(('starter','reference')):
            data=run.archive(dict(id=key,kind=kind))
            run.require(data['passed']==bool(i))
            run.require(tuple(data[f] for f in ('samples','counts','hits','total'))==values[i])
            log=data['log']
            proof=next(x for x in log.splitlines() if x.startswith('CHECK '))
            token='FIFO t=1 ' if key in ('bin-space','bin-twice') else 'GATE n=1 ' if key=='bin-gate' else 'CHECK n=34 '
            for orig,alt in [(data['sha'],'wrong'),('$ xelab','$ xvlog'),('EXIT 0','EXIT 1'),
                             ('v2023.2','v2023.1'),('take=','take=2'),('pct=','pct=1'),(proof+'\n',''),
                             (proof,proof+'\n'+proof),(token,token+'extra '),('DONE ','DONE .'),
                             ('$finish called','NO STOP'),('exit\n','CHECK wrong\nexit\n'),('exit\n','Fatal: invalid\nexit\n')]:
                broken=log.replace(orig,alt,1)
                run.require(broken!=log,orig)
                try:run.verify(data,broken)
                except ValueError:checked+=1
                else:raise AssertionError(orig)
    print('PASS 8 XSim coverage runs, counts and steps,',checked,'invalid logs rejected')


if __name__=='__main__':
    audit()
