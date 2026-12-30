"""Generate one standalone SV testbench for an expression from a closed grammar."""
from itertools import product
from pathlib import Path
import json
import os
import re
import subprocess
import sys
import tempfile

DIR = Path(__file__).resolve().parent
IV = DIR.parent/'bonus/.runtime/usr'
CASES = {c['id']:c for c in json.loads((DIR/'cases.json').read_text('utf-8'))}
TOKEN = re.compile(r"[0-9]{1,2}'[bBdDhH][0-9a-fA-F_]+|[0-9]+|[A-Za-z_][A-Za-z_0-9]*|"
                   r"===|!==|==|!=|<=|>=|&&|\|\||[+\-*~<>()!&|^]")
UNARY = ('!', '~', '|', '&', '^')
BINARY = ('===', '!==', '==', '!=', '<', '>', '<=', '>=', '&&', '||', '&', '|', '^', '+', '-', '*')


def formula(raw, names):
    """Only emit variable names from the schema and canonical, validated tokens."""
    if type(raw) is not str or not 1 <= len(raw) <= 240:
        raise ValueError('请填写不超过 240 个字符的表达式。')
    pos, stack, operand = 0, [], True
    tokens = []
    while pos < len(raw):
        if raw[pos] in ' \t\n\r':
            pos += 1
            continue
        col = str(pos+1)
        m = TOKEN.match(raw, pos)
        if not m:
            if raw[pos] == '=':
                raise ValueError('第 '+col+' 个字符是赋值符。比较两个量可用 == 或 ===。')
            raise ValueError('第 '+col+' 个字符不在本题语法内。只填右侧表达式，不写分号或注释。')
        pos = m.end()
        token = m[0]
        if len(tokens) >= 96:
            raise ValueError('表达式太长，试着用更少的操作完成检查。')
        if operand:
            if token == '(':
                if len(stack) >= 12:
                    raise ValueError('括号嵌套超过 12 层。')
                stack.append(col)
            elif token in UNARY:
                pass
            elif token in names:
                operand = False
            elif token[0].isdigit():
                if "'" in token:
                    width, body = token.split("'")
                    width = int(width)
                    base = body[0].lower()
                    digits = body[1:].replace('_','').lower()
                    if not 1 <= width <= 32 or not digits or len(digits)>32 or body[1]=='_':
                        raise ValueError('请用 1 到 32 位的常量，例如 4\'d1。')
                    if any(c not in {'b':'01','d':'0123456789','h':'0123456789abcdef'}[base] for c in digits):
                        raise ValueError('第 '+col+' 个字符起的常量与进制不符。')
                    try:
                        value = int(digits, {'b':2,'d':10,'h':16}[base])
                    except ValueError:
                        raise ValueError('第 '+col+' 个字符起的常量与进制不符。') from None
                    if value >= (1 << width):
                        raise ValueError('常量超过指定位宽，请检查数值。')
                    token = str(width)+"'"+base+digits
                else:
                    if int(token) > 2147483647:
                        raise ValueError('无位宽十进制常量请使用 0 至 2147483647。')
                    token = str(int(token))
                operand = False
            elif token[0].isalpha() or token[0]=='_':
                raise ValueError('没有信号 '+token+'。本题可用 '+', '.join(names)+'。')
            else:
                raise ValueError('第 '+col+' 个字符前缺少一个值。')
        elif token == ')':
            if not stack:
                raise ValueError('第 '+col+' 个字符多出一个右括号。')
            stack.pop()
        elif token in BINARY:
            operand = True
        else:
            raise ValueError('第 '+col+' 个字符前缺少运算符。')
        tokens.append(token)
    if stack:
        raise ValueError('第 '+stack[-1]+' 个字符的左括号尚未闭合。')
    if operand:
        raise ValueError('表达式还缺少一个值。')
    return ' '.join(tokens)


def samples(cid):
    """Independent truth tables. Tests for the divider are generated as loops in SV."""
    if cid=='fire':
        for reset, valid, ready in product(range(2),repeat=3):
            yield (reset, valid, ready), (reset, valid, ready)==(1,1,1)
    elif cid=='write-hit':
        for we, wa, ra in product(range(2),range(8),range(8)):
            yield (we,wa,ra), bool(we and wa==ra)
    elif cid=='strict':
        for expected, a, b in product(range(4),'01xz','01xz'):
            yield (a+b, expected), format(expected,'02b')==a+b
    elif cid=='response':
        for err, a, b in product(range(2),'01xz','01xz'):
            yield (err,a+b), a+b==('10' if err else '00')
    elif cid=='one-grant':
        for req, grant in product(range(8),repeat=2):
            allowed = [1<<i for i in range(3) if req & (1<<i)] or [0]
            yield (req,grant), grant in allowed
    else:
        raise ValueError('没有这组输入。')


def generate(case, expr):
    names = list(case['signals'])
    source = ['// Standalone exercise: '+case['id'], 'module workshop;']
    fmt = ' '.join(name+'=%b' for name in names)
    for key,(width,_) in case['signals'].items():
        source.append(f'  logic [{width-1}:0] {key};')
    source += ['  logic got;', '  integer total, errors, positives, a, b, c, e;',
               '  task automatic check_one(input logic want);', '    begin',
               f'      got = ({expr});',
               '      total = total + 1;',
               '      if (want) positives = positives + 1;',
               '      if (got !== want) begin',
               '        errors = errors + 1;',
               '        if (errors <= 4)',
               '          $display("MISS %0d '+fmt+' want=%b got=%b", total, '+', '.join(names)+', want, got);',
               '      end', '    end', '  endtask', '  initial begin',
               '    total = 0; errors = 0; positives = 0;']
    if case['id']=='div-check':
        source += ['    for (a=0; a<16; a=a+1)',
                   '      for (b=1; b<16; b=b+1)',
                   '        for (c=0; c<16; c=c+1)',
                   '          for (e=0; e<16; e=e+1) begin',
                   '            n=a; d=b; q=c; r=e;',
                   '            check_one((c == a/b) && (e == a%b));',
                   '          end']
    else:
        for values, want in samples(case['id']):
            row = []
            for k,v in zip(names,values):
                bits = case['signals'][k][0]
                val = v if isinstance(v,str) else format(v,'0%db'%bits)
                row.append(f"{k}={bits}'b{val};")
            source.append('    '+' '.join(row)+f" check_one(1'b{int(want)});")
    source += ['    $display("CHECK total=%0d errors=%0d positives=%0d", total, errors, positives);',
               '    if (errors != 0) $fatal(1, "Condition failed");',
               '  end','endmodule','']
    return '\n'.join(source)


def solve(request):
    if type(request) is not dict or set(request)!={'id','expr'} or type(request['id']) is not str:
        raise ValueError('请指定题目和表达式。')
    case = CASES.get(request['id'])
    if case is None:
        raise ValueError('请选择工坊内的题目。')
    return case, generate(case, formula(request['expr'], case['signals']))


def run_local(source, case):
    """No shell, source is generated by solve() only, Icarus gets fixed arguments."""
    packaged = (IV/'bin/iverilog').is_file()
    ivl = str(IV/'lib/x86_64-linux-gnu/ivl')
    compiler, vvp = ([str(IV/'bin/iverilog'),'-B',ivl], [str(IV/'bin/vvp'),'-M',ivl]) if packaged else (
        ['/usr/bin/iverilog'], ['/usr/bin/vvp'])
    with tempfile.TemporaryDirectory(prefix='sv-judge-') as folder:
        path = Path(folder)
        (path/'workshop.sv').write_text(source,encoding='ascii')
        def execute(argv):
            return subprocess.run(argv, cwd=folder, env={'HOME':folder,'LANG':'C','PATH':'/usr/bin:/bin'},
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                  text=True, timeout=8)
        ver = execute(compiler+['-V']).stdout.splitlines()[0]
        if not ver.startswith('Icarus Verilog version 11.0 '):
            raise RuntimeError('需要 Icarus Verilog 11.0，请按安装说明准备环境。')
        build = execute(compiler+['-g2012','-Wall','-s','workshop','-o','sim','workshop.sv'])
        if build.returncode or build.stdout.strip():
            raise ValueError('编译未通过，请核对运算符与位宽。\n'+build.stdout[:300])
        sim = execute(vvp+['sim'])
        lines = sim.stdout.splitlines()
        match = re.findall(r'^CHECK total=(\d+) errors=(\d+) positives=(\d+)$',sim.stdout,re.M)
        if len(match)!=1:
            raise RuntimeError('未拿到完整仿真结果。')
        total, errors, positives = map(int,match[0])
        failed = [row for row in lines if row.startswith('MISS ')]
        if (total!=case['total'] or positives!=case['positives'] or not 0<=errors<=total
            or sim.returncode!=int(errors!=0) or len(failed)!=min(errors,4)
            or (errors and 'FATAL: workshop.sv:' not in sim.stdout)):
            raise RuntimeError('仿真计数与题目不符，本次不计成绩。')
        rows=[]
        for row in failed:
            tag, step, *pairs = row.split()
            values = dict(pair.split('=') for pair in pairs)
            if set(values)!=set(case['signals'])|{'want','got'}:
                raise RuntimeError('检查点缺少信号。')
            rows.append(dict(index=int(step),**values))
        return dict(total=total,errors=errors,positives=positives,misses=rows,output=sim.stdout,tool=ver)


def judge(request):
    case,source = solve(request)
    if os.name=='nt':
        child = subprocess.run(['wsl.exe','-d','Ubuntu-20.04','-e','/usr/bin/python3','-B','engine.py'],
                               input=json.dumps(request).encode('ascii'),stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE,cwd=DIR,timeout=28)
        if child.returncode:
            raise RuntimeError('请检查 WSL Ubuntu-20.04 及 Icarus 11.0 环境。')
        result=json.loads(child.stdout.decode('utf-8'))
        if result.get('error'):
            raise ValueError(result['error'])
    else:
        result=run_local(source,case)
    result['source']=source
    return result


if __name__=='__main__':
    try:
        question=json.load(sys.stdin)
        if os.name=='nt':
            result=judge(question)
        else:
            case,source=solve(question)
            result=run_local(source,case)
        print(json.dumps(result))
    except (ValueError,RuntimeError) as exc:
        print(json.dumps({'error':str(exc)}))
