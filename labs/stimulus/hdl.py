"""Compile the pinned upstream RTL and three single-defect variants together."""
from pathlib import Path
import hashlib
import json

LABS = Path(__file__).resolve().parents[1]
DESIGNS = {
    'seqdet':('sequence','moore_overlap.sv','seq_detect','4ac957e5b34b130c33befacffa81c9048ced04eef05527b43e4b3182241f7076'),
    'rr':('arbitration','round_robin_arbiter.sv','round_robin_arbiter','b1a0274319a1edf40f9b8b0f08f3a14c144b627f3541346ee92f1ad83b6cd007'),
    'ram':('peripheral','simple_dual_port_ram.sv','simple_dual_port_ram','782356e75f0ec6aa3ef43ec052f0a7868310ecc6fbd78e41c652f434247ae2c1'),
    'pwm':('basics','pwm.sv','pwm','01953d5dd45e79af0302208922017e215ae4c61d57a37c8e309e98f4b0ee2bb1')
}

CONFIG = {
    'seqdet':('', 'clk, rst_n, i_data', 'i_data=0; rst_n=0; #5 clk=1; #5 clk=0; rst_n=1;'),
    'rr':('#(.WIDTH(3))', 'clk, rst_n, req, accept', 'req=0; accept=0; rst_n=0; #5 clk=1; #5 clk=0; rst_n=1;'),
    'ram':('', 'clk, we, wa, wd, ra', '''we=1; ra=0; wd=0;
    for (addr=0;addr<8;addr=addr+1) begin
      wa=addr; #5 clk=1; #5 clk=0;
    end'''),
    'pwm':('#(.WIDTH(2))', 'clk, reset, duty','reset=1; duty=0; #5 clk=1; #5 clk=0;')
}

OLD_UPDATE = """if (index_of_grant(grant) == WIDTH - 1)
        next_priority <= {PTR_W{1'b0}};
      else
        next_priority <= index_of_grant(grant) + 1'b1;"""
PATCHES = {
    'seqdet':[
        [('(state == S4)', '((state == S4) || (state == S3))')],
        [('S4: next_state = i_data ? S4', 'S4: next_state = i_data ? S1')],
        [('S2: next_state = i_data ? S3 : S0', 'S2: next_state = i_data ? S3 : S2')]],
    'rr':[
        [(OLD_UPDATE, 'next_priority <= 0;')],
        [('accept && (|grant)', '(|grant)')],
        [(OLD_UPDATE, "next_priority <= (next_priority==WIDTH-1) ? 0 : next_priority+1'b1;")]],
    'ram':[
        [('memory[write_address]', 'memory[write_address % 4]'),
         ('memory[read_address]', 'memory[read_address % 4]')],
        [('if (write_en)', "if (1'b1)")],
        [('<= write_data;', "<= write_data & 8'hfe;")]],
    'pwm':[
        [('counter < duty_reg);', 'counter <= duty_reg);')],
        [('counter < duty_reg);', 'counter < duty);')],
        [("if (counter == {WIDTH{1'b1}})", "if (1'b0)")]]
}


def design(project):
    folder,file,module,expected = DESIGNS[project]
    path = LABS/folder/'vendor'/project/'rtl'/file
    raw = path.read_bytes()
    manifest = json.loads((LABS/folder/'source.json').read_text('utf-8'))
    if hashlib.sha256(raw).hexdigest()!=expected or manifest['files']['rtl/'+file]!=expected:
        raise RuntimeError('上游 RTL 版本不匹配，未运行。')
    rtl = raw.decode('utf-8').replace('\r\n','\n')
    text=[]
    for i,changes in enumerate([[]]+PATCHES[project]):
        copy=rtl
        for before,after in [('module '+module+' ', 'module variant_'+str(i)+' ')]+changes:
            if copy.count(before)!=1:
                raise RuntimeError('未能唯一定位注错点。')
            copy=copy.replace(before,after)
        text.append(copy)
    header='`timescale 1ns/1ps\n`define DISABLE_WAVES\n'
    return header+'\n'.join(text), manifest['commit'], expected


def bench(case,rows):
    project=case['project']
    params,ports,initial=CONFIG[project]
    width=case['output'][1]
    names=['baseline','fault_a','fault_b','fault_c']
    source=['`timescale 1ns/1ps','module stimulus_tb;', '  reg clk;']
    if project in ('rr','seqdet'):
        source.append('  reg rst_n;')
    if project=='ram':
        source.append('  integer addr;')
    for key,bits,_ in case['signals']:
        source.append(f'  reg [{bits-1}:0] {key};')
    source.append(f'  wire [{width-1}:0] '+', '.join(names)+';')
    for i,signal in enumerate(names):
        source.append(f'  variant_{i} {params} dev{i}({ports}, {signal});')
    source+=['  initial begin','    clk=0;', '    $dumpfile("trace.vcd");',
             '    $dumpvars(1, stimulus_tb);','    '+initial]
    for step,vector in enumerate(rows,1):
        drive=' '.join(f"{key}={bits}'d{value};" for (key,bits,_),value in zip(case['signals'],vector))
        sample=f'$display("SAMPLE {step} %0d %0d %0d %0d %0d", $time, baseline, fault_a, fault_b, fault_c);'
        source.append('    '+drive)
        if project=='rr':
            source+=['    #4 '+sample,'    #1 clk=1; #5 clk=0;']
        else:
            source+=['    #5 clk=1; #1 '+sample,'    #4 clk=0;']
    source+=['    $display("END_STIMULUS");','    $finish;','  end','endmodule','']
    return '\n'.join(source)
