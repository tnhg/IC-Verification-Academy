"""Verify the two archived Vivado transcripts and their exact input version without programming a board."""
from pathlib import Path
from hashlib import sha256
import json
import re

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
LAB=ROOT/'labs/spislave'
data=json.loads((HERE/'results.json').read_bytes())


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


src=json.loads((LAB/'source.json').read_bytes())
require(src['commit']=='3f3cad908f17d679aca7bd360ec0430fa99fe560','wrong SPI version')
require(len(data['inputs'])==5,'expected three RTL files, one XDC and one Tcl')
for name,digest in data['inputs'].items():
    require(src['files'][name]==digest==sha256((LAB/'vendor/spislave'/name).read_bytes()).hexdigest(),name)
for number,kind in enumerate(('impl','repeat'),1):
    run=data[kind]
    require(run['exit']==0 and run['length']==1241912 and run['offset']==156 and
            run['sync_to_end']=='9d726d5a6925716f9fb0cf4e9e6a33946e6081b9175d7f74db999946b3323be3',
            'bitstream metadata')
    for filename in ('console.log','tool.log','timing.rpt','utilization.rpt'):
        name=str(number)+'-'+filename
        buf=(HERE/name).read_bytes()
        require(sha256(buf).hexdigest()==run['files'][name],name)
        text=buf.decode('utf8')
        if filename.endswith('.log'):
            stages=re.findall(r'^(synth_design|opt_design|place_design|route_design|write_bitstream) completed successfully$',text,re.M)
            require(stages==['synth_design','opt_design','place_design','route_design','write_bitstream'],name)
            require('Vivado v2023.2' in text and 'xc7s25csga324-1' in text and
                    'Bitgen Completed Successfully.' in text and
                    not re.search(r'^(?:ERROR|FATAL|CRITICAL WARNING):',text,re.M),name)
            require(text.count('WARNING: [Synth 8-7080]')==1,name)
            require(text.count('The system cannot find the path specified.')==(2 if filename=='console.log' else 0),name)
        elif filename=='timing.rpt':
            require('All user specified timing constraints are met.' in text and
                    re.search(r'^sys_clk_pin\s+79\.413\s+0\.000\s+0\s+205\s+0\.143\s+0\.000\s+0\s+205\s+41\.166\s+0\.000\s+0\s+83\s*$',text,re.M),name)
        else:
            require('baby_spi_top' in text and 'Routed' in text,name)
print('PASS SPI two Vivado runs, five matched inputs, routed timing reports, bitstream receipts; external I/O excluded')
