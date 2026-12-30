"""A small single-clock SVA sublanguage. Only regenerated syntax reaches the simulator."""
from dataclasses import dataclass
from itertools import product
import re

TOKEN=re.compile(r"\s+|\|->|\|=>|&&|\|\||==|!=|[!()]|1'[bB][01]|[01]|\$?[A-Za-z_][A-Za-z0-9_]*|;")
LITERALS={"0":0,"1":1,"1'b0":0,"1'b1":1}


@dataclass
class Expr:
    sv: str
    fn: object


def binary(a,op,b):
    return Expr(f'({a.sv} {op} {b.sv})', (lambda r:a.fn(r) and b.fn(r)) if op=='&&'
                else (lambda r:a.fn(r) or b.fn(r)))


@dataclass
class Rule:
    trigger: Expr
    delay: int
    check: Expr

    @property
    def sv(self):
        return self.trigger.sv+(' |=> ' if self.delay else ' |-> ')+self.check.sv

    def outcome(self,now,later):
        if not self.trigger.fn(now):
            return 'skip'
        return ('next-' if self.delay else 'same-')+('pass' if self.check.fn(later if self.delay else now) else 'fail')


class Parser:
    def __init__(self,case,code):
        if type(code) is not str or not 1<=len(code)<=320:
            raise ValueError('请写一条断言，最多 320 个字符。')
        self.case=case
        self.tokens=[]
        self.n=0
        self.history=False
        self.level=0
        i=0
        while i<len(code):
            m=TOKEN.match(code,i)
            if not m:
                if code[i] in '{}':
                    raise ValueError('本练习暂不支持拼接。保持多个字段时，请分别写 $stable，再用 && 连接。')
                raise ValueError(f'第 {i+1} 个字符不支持。只填写前件、蕴含符和后件。')
            if not m[0].isspace():
                self.tokens.append((m[0],i+1))
            i=m.end()
        if len(self.tokens)>80:
            raise ValueError('请将条件控制在 80 个词法单元以内。')
        self.tokens.append(('',i+1))

    def peek(self):
        return self.tokens[self.n][0]

    def error(self,msg):
        raise ValueError(f'第 {self.tokens[self.n][1]} 个字符处，'+msg)

    def take(self,part):
        if self.peek()!=part:
            return False
        self.n+=1
        return True

    def need(self,part):
        if not self.take(part):
            self.error('需要 '+part+'。')

    def history_arg(self):
        if not self.history:
            self.error('本题只在 |=> 的后件中使用历史采样值。')
        self.need('(')
        key=self.peek()
        if key not in self.case['history']:
            self.error('请用本题标出的历史字段。')
        self.n+=1
        self.need(')')
        return key

    def atom(self):
        s=self.peek()
        if self.take('('):
            self.level+=1
            if self.level>8:
                self.error('括号最多嵌套 8 层。')
            a=self.logical()
            self.need(')')
            self.level-=1
            return a
        if self.take('!'):
            a=self.atom()
            return Expr('!('+a.sv+')',lambda r:not a.fn(r))
        if self.take('$stable'):
            signal=self.history_arg()
            return Expr('$stable('+signal+')',lambda r:bool(r['eq_'+signal]))
        if s in self.case['history']:
            self.n+=1
            self.need('==')
            self.need('$past')
            if self.history_arg()!=s:
                self.error('请比较同一字段前后两拍的值。')
            return Expr(f'({s} == $past({s}))',lambda r:bool(r['eq_'+s]))
        if s in self.case['flags']:
            self.n+=1
            return Expr(s,lambda r:bool(r[s]))
        if s.lower() in LITERALS:
            self.n+=1
            bit=LITERALS[s.lower()]
            return Expr("1'b"+str(bit),lambda r:bool(bit))
        self.error('需要题内信号、0、1 或括号条件。')

    def comparison(self):
        a=self.atom()
        op=self.peek()
        if op not in ('==','!='):
            return a
        self.n+=1
        value=self.peek().lower()
        if value not in LITERALS:
            self.error('请与 0 或 1 比较。')
        self.n+=1
        bit=LITERALS[value]
        sense=bool(bit)==(op=='==')
        return Expr(f"({a.sv} {op} 1'b{bit})",lambda r:bool(a.fn(r))==sense)

    def conjunction(self):
        term=self.comparison()
        while self.take('&&'):
            term=binary(term,'&&',self.comparison())
        return term

    def logical(self):
        term=self.conjunction()
        while self.take('||'):
            term=binary(term,'||',self.conjunction())
        return term

    def parse(self):
        trigger=self.logical()
        if self.take('|=>'):
            self.history=True
        elif not self.take('|->'):
            self.error('请用 |-> 或 |=> 连接前件和后件。')
        check=self.logical()
        self.take(';')
        if self.peek():
            self.error('只支持一个时钟域和一条单步断言。')
        return Rule(trigger,int(self.history),check)


# Protocol obligations are defined independently of the displayed solution.
def intent(key,a,b):
    if key=='no-entry':
        if a['valid'] and not a['ready']:
            return 'same-fail' if a['take'] else 'same-pass'
    elif key=='keep-word':
        if a['valid'] and not a['ready']:
            return 'next-pass' if b['valid'] and b['eq_data'] and b['eq_src'] else 'next-fail'
    elif key=='flush-run':
        if a['sv'] and not a['sr'] and not a['mv']:
            return 'next-pass' if b['mv'] and not b['ml'] else 'next-fail'
    elif key=='idle-count':
        if a['sv']+a['sr']<2:
            return 'next-pass' if b['eq_samples'] else 'next-fail'
    else:
        raise ValueError('未知题目。')
    return 'skip'


def compare(case,rule):
    current=list(case['flags'])
    following=current+['eq_'+k for k in case['history']] if rule.delay or case['first']!=case['last'] else []
    errors=[]
    counts={'missed':0,'extra':0,'timing':0,'weak':0,'strict':0}
    for bits in product((0,1),repeat=len(current)+len(following)):
        a=dict(zip(current,bits))
        b=dict(zip(following,bits[len(current):]))
        expected=intent(case['id'],a,b)
        got=rule.outcome(a,b)
        if expected==got:
            continue
        reason=('missed' if got=='skip' else 'extra' if expected=='skip' else
                'timing' if expected.split('-')[0]!=got.split('-')[0] else
                'weak' if got.endswith('pass') else 'strict')
        counts[reason]+=1
        if counts[reason]<=3:
            errors.append(dict(current=a,following=b,want=expected,got=got,reason=reason))
    return dict(size=2**(len(current)+len(following)),different=sum(counts.values()),counts=counts,examples=errors)
