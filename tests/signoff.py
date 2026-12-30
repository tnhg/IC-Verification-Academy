"""Reconstruct gate decisions from raw output; reject incomplete or altered transcripts."""
from collections import Counter
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from labs.signoff.audit import archive,validate


def decide(log):
    transactions = re.findall(r'^OBS ns=\d+ id=(\d+) op=(\d+) ',log,re.M)
    checks = re.findall(r'^COMPARE index=\d+ id=(\d+) expected=(\w+) actual=(\w+)',log,re.M)
    counts=Counter(i for i,_,_ in checks)
    reasons=set()
    if not re.search('^CLOSE .+ pending=0$',log,re.M) or len(transactions)!=8:
        reasons.add('incomplete')
    if {op for _,op in transactions}!=set('0123'):
        reasons.add('operation')
    if any(counts[tag]==0 for tag,_ in transactions):
        reasons.add('unmatched')
    if any(v>1 for v in counts.values()):
        reasons.add('repeated')
    if any(a!=b for _,a,b in checks):
        reasons.add('difference')
    if re.search(r'^UVM_(?:ERROR|FATAL)\s*:\s*[1-9]',log,re.M):
        reasons.add('report')
    return reasons


if __name__=='__main__':
    goal=[{'incomplete','report'},set(),{'unmatched'},{'operation'},{'difference','report'},{'repeated','unmatched'}]
    count=0
    for number,run in enumerate(archive()['runs'],1):
        text=run['log']
        assert decide(text)==goal[number-1]
        for line in text.splitlines():
            if not re.match(r'^(?:OBS |COMPARE |CLOSE |UVM_(?:ERROR|FATAL)|\$ |# xsim |PLAN |SHA256 |EXIT |--- UVM Report Summary|\$finish )',line):
                continue
            bad=text.replace(line+'\n','',1)
            try:
                validate(bad,number)
            except ValueError:
                count+=1
                continue
            raise AssertionError(f'{number} accepted removed line: {line}')
        for old,new in [('pin=00fb','pin=00fa'),('coverage=25.0','coverage=75.0'),('ns=50','ns=45'),
                        ('-sv_seed 1','-sv_seed 3'),('mask=0011','mask=0111'),
                        ('UVM_ERROR :    0','UVM_ERROR :    4'),('EXIT 0','EXIT 1'),
                        ('index=1 id=1','index=1 id=3')]:
            if old not in text:
                continue
            try:
                validate(text.replace(old,new,1),number)
            except ValueError:
                count+=1
                continue
            raise AssertionError(f'{number} accepted {old} -> {new}')
    print(f'PASS six independent raw-log verdicts, {count} tampered or incomplete logs rejected')
