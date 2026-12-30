"""Compare the second run against the original by configuration and test, not by seed."""
from hashlib import sha256
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
LAB=HERE.parents[2]/'labs/apbi2s'
sys.path.insert(0,str(LAB))
import matrix
from units import parse


def require(ok,why):
    if not ok:
        raise ValueError(why)


def verdict(r):
    lines=[(n,'PASS' if 'SIMULATION PASSED' in s else 'SKIP') for n,s in r['lines']
           if 'SIMULATION SKIPPED' in s or 'SIMULATION PASSED' in s]
    require(len(lines)==1,'missing or repeated verdict')
    return lines[0]


def main():
    raw=(HERE/'wrapper-summary.txt').read_text('utf8')
    pins=dict(re.findall(r'^([a-z-]+\.log) ([0-9a-f]{64})$',raw,re.M))
    require(len(pins)==7 and all(sha256((HERE/f).read_bytes()).hexdigest()==digest for f,digest in pins.items()),
            'second run files')
    for task in ['lint','regression','sweep','coverage']:
        record=(HERE/('wrapper-'+task+'.txt')).read_text('utf8').strip()
        require(record in raw and 'extended.py '+task+'\nPASS apbi2s' in record and ' exit=0 ' in record,task)
    print(matrix.lint(HERE))
    print(matrix.coverage(HERE))
    rows=['suite\tconfig\ttest\tarchived_seed\tfresh_seed\tstatus\tarchived_log_line\tfresh_log_line']
    for kind,file in [('regression','regression.log'),('sweep','sweep-pairs.log')]:
        print(matrix.functionals(HERE,kind=='sweep'))
        a,b=[parse((p/file).read_text('utf8'),kind) for p in (LAB/'logs',HERE)]
        require(a.keys()==b.keys(),kind)
        for pair,r in a.items():
            next_run=b[pair]
            i,first=verdict(r)
            j,second=verdict(next_run)
            require(first==second and r['seed']!=next_run['seed'],pair)
            rows.append('\t'.join(map(str,(kind,*pair,r['seed'],next_run['seed'],first,i,j))))
    require(len(rows)==476 and rows==(HERE/'seed-comparison.tsv').read_text('utf8').splitlines(),'per-test evidence')
    print('PASS 475 different seeds across two suites, same per-pair outcome')


if __name__=='__main__':
    main()
