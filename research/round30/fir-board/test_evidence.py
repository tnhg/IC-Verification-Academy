"""Damage only disposable copies. Recompute file digests to exercise semantic checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import tempfile

from audit import HERE, verify, digest, check

TESTS = (
    ('original/tool.log', 'write_bitstream completed successfully', 'write_bitstream stopped', 'build stages'),
    ('original/console.log','is read successfully','was not read','ROM or bitstream'),
    ('original/drc.rpt','CHECK-3#1 Warning','omitted','capped DRC'),
    ('inspect/drc_async.rpt','control pin test/retired_reg_rep_rep_0/', 'control pin test/other/', 'DRC endpoints'),
    ('inspect/bram.txt',"INITP_00 256'h1","INITP_00 256'h0",'RAM primitive contents'),
    ('inspect/bram.txt',"INIT_00 256'hF","INIT_00 256'h0",'RAM primitive contents'),
    ('revision/drc.rpt','Violations found: 0','Violations found: 1','default DRC'),
    ('revision/tool.log','RULE_VERBOSE REQP-1839 Warning 1000','RULE_VERBOSE REQP-1839 Info 1000','DRC order'),
    ('revision/routes.rpt','fully routed nets............. :         324','fully routed nets............. :         323','routing status'),
    ('revision/coverage.rpt','unconstrained_internal_endpoints (0)','unconstrained_internal_endpoints (1)','timing coverage'),
    ('revision/timing.rpt','3.307','3.306','timing summary disagreement'),
    ('revision/board.txt','btnC IN U18','btnC IN U17','actual IO'),
    ('revision/board.txt','FDRE','FDCE','synchronizer primitive'),
    ('revision/fanout.txt','test/dut/','test/other/','FIR sync-reset load count'),
    ('original/simulation.log','captured=1 done=0','captured=0 done=1','missed-pulse boundary'),
    ('revision/simulation.log','first_clear_edge=3','first_clear_edge=1','reset timing'),
    ('revision/simulation.log','checked=61','checked=60','corrupt reference must be caught'),
    ('revision/simulation.log','PASS basys3 wrapper','NOT RUN basys3 wrapper','original wrapper'),
)


def run():
    here=HERE/'.runs'
    here.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='damage-',dir=here) as tmp:
        p=Path(tmp)/'copy'
        shutil.copytree(HERE/'reports',p)
        with redirect_stdout(StringIO()):
            verify(p)
        record=p/'results.json'
        meta=record.read_bytes()
        for key,old,new,why in TESTS:
            f=p/key
            original=f.read_bytes()
            check(old.encode() in original,key+' missing mutation target')
            changed=original.replace(old.encode(),new.encode(),1)
            f.write_bytes(changed)
            mode,name=key.split('/')
            fields=json.loads(meta)
            fields[mode]['files'][name]=digest(changed)
            record.write_text(json.dumps(fields),encoding='utf8')
            try:
                with redirect_stdout(StringIO()):
                    verify(p)
            except ValueError as err:
                check(str(err)==why,f'{key} expected {why!r}, got {err!r}')
            else:
                raise ValueError('bad evidence accepted: '+key)
            f.write_bytes(original)
            record.write_bytes(meta)
    print(f'PASS fir4-board rejected {len(TESTS)}/{len(TESTS)} record mutations after updating their individual hashes')


if __name__=='__main__':
    run()
