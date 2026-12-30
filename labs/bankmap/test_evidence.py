"""Exercise the content checker independently of the archive digests."""
from audit import BASE, check


def changes(log):
    lines=log.splitlines(keepends=True)
    start=lines.index('run -all\n')+1
    for config in range(10):
        i=start+2550+config
        row=lines[i]
        for field in row.split()[1:]:
            yield log.replace(row,row.replace(field,field.split('=')[0]+'=999'))
        yield log.replace(row,'')
        yield log.replace(row,row*2)
        yield log.replace(lines[i-1]+row,row+lines[i-1])
    for a,b in [('EXIT 0','EXIT 1'),('aliases=','alias='),('Built simulation snapshot banklab',''),
                ('# xsim','  Warning: invalid\n# xsim'),('256 ns','255 ns'),
                ('run -all\n','run -all\npartial\n'),('SHA256','SHA1'),('-sv_seed 1','-sv_seed 2'),
                ('# xsim','  MAP bogus\n# xsim'),('xvlog ','xvlog -d INVALID ')]:
        assert a in log
        yield log.replace(a,b,1)
    yield log.replace('EXIT 0\n','',1).replace('run -all\n','EXIT 0\nrun -all\n')
    yield log[:-6]


if __name__=='__main__':
    for fault in (False,True):
        log=(BASE/'logs'/('fault.log' if fault else 'normal.log')).read_text('utf8')
        check(log,fault)
        for index,corrupt in enumerate(changes(log),1):
            if corrupt==log:
                raise AssertionError(index)
            try:
                check(corrupt,fault)
            except ValueError:
                continue
            raise AssertionError((fault,index))
        print('PASS bank map fault=%d rejected %d damaged transcripts'%(fault,index))
