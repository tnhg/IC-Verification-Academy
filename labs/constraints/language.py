"""Finite, positive-width SystemVerilog constraint expressions used by the teaching bench."""
from dataclasses import dataclass
import operator
import re

TOKEN = re.compile(r"\s+|[a-zA-Z_][a-zA-Z_0-9]*|[0-9]+'[hHbBdD][a-fA-F0-9_]+|[0-9]+|==|!=|>=|<=|&&|\|\||->|[()!+\[\]{}:;,<>]")
OPS = {"==":operator.eq,"!=":operator.ne,"<":operator.lt,"<=":operator.le,">":operator.gt,">=":operator.ge}
CHINESE = {"==":"等于","!=":"不等于","<":"小于","<=":"不超过",">":"大于",">=":"至少为"}


@dataclass(frozen=True)
class Expr:
    sv: str
    desc: str
    test: object
    procedural: str = ""

    @property
    def plain(self):
        return self.procedural or self.sv


def join(a, op, b):
    if op == "->":
        return Expr(f"{a.sv} -> {b.sv}",f"若 {a.desc}，则 {b.desc}",
                    lambda row:not a.test(row) or b.test(row), f"(!({a.plain}) || {b.plain})")
    both = op=="&&"
    return Expr(f"({a.sv} {op} {b.sv})",f"（{a.desc}{'，且' if both else '，或'}{b.desc}）",
                lambda row:(a.test(row) and b.test(row)) if both else (a.test(row) or b.test(row)),
                f"({a.plain} {op} {b.plain})")


class Parser:
    def __init__(self, fields, src):
        if type(src) is not str or len(src)>720:
            raise ValueError("约束正文最多 720 个字符。")
        self.fields=fields
        self.tokens=[]
        self.pos=0
        self.depth=0
        self.end=1
        for line,s in enumerate(src.splitlines(),1):
            self.end=line
            s=s.split("//")[0]
            i=0
            while i<len(s):
                m=TOKEN.match(s,i)
                if not m:
                    raise ValueError(f"第 {line} 行第 {i+1} 列有不支持的字符。只填写约束块里的条件。")
                if not m[0].isspace():
                    self.tokens.append((m[0],line,i+1))
                i=m.end()
        if len(self.tokens)>160:
            raise ValueError("条件过长。请将整题控制在 160 个词法单元以内。")
        self.tokens.append(("",self.end,1))

    def peek(self):
        return self.tokens[self.pos][0]

    def error(self,why):
        _,line,col=self.tokens[self.pos]
        raise ValueError(f"第 {line} 行第 {col} 列，{why}")

    def take(self,s):
        if self.peek()==s:
            self.pos+=1
            return True
        return False

    def want(self,s):
        if not self.take(s):
            self.error("此处需要 "+s+" 。")

    def number(self):
        s=self.peek()
        if not s or not s[0].isdigit() or len(s)>20:
            self.error("此处需要非负的整数字面量。")
        if "'" in s:
            w,other=s.split("'")
            width=int(w)
            if not 1<=width<=16 or other[1]=='_' or other.endswith('_') or '__' in other:
                self.error("只接受 1 至 16 位的二、十、十六进制数。")
            try:
                val=int(other[1:].replace('_',''),{"h":16,"b":2,"d":10}[other[0].lower()])
            except ValueError:
                self.error("数字不符合标明的进制。")
            if val>=2**width:
                self.error("数值超过声明位宽，请避免截位。")
        else:
            val=int(s)
            if val>65535:
                self.error("本练习的常量上限为 65535。")
        self.pos+=1
        return val

    def value(self):
        name=self.peek()
        if name and name[0].isdigit():
            n=self.number()
            return Expr(str(n),str(n),lambda _row:n)
        if name not in self.fields:
            self.error("请使用本题字段 "+"、".join(self.fields)+" 或非负整数。")
        self.pos+=1
        if not self.take("["):
            return Expr(name,name,lambda r:r[name])
        high=self.number()
        low=self.number() if self.take(":") else high
        self.want("]")
        if high>=self.fields[name] or low>high:
            self.error(f"{name} 的取位范围是 [{self.fields[name]-1}:0]，请从高位写到低位。")
        op=f"{name}[{high}]" if high==low else f"{name}[{high}:{low}]"
        return Expr(op,op,lambda r:(r[name]>>low)&((1<<(high-low+1))-1))

    def addition(self):
        items=[self.value()]
        while self.take("+"):
            items.append(self.value())
        if len(items)==1:
            return items[0]
        # Force a 32-bit unsigned context. The bounded grammar cannot overflow this sum.
        code="(32'd0 + "+" + ".join(x.sv for x in items)+")"
        return Expr(code," 与 ".join(x.desc for x in items)+" 之和",lambda r:sum(x.test(r) for x in items))

    def atom(self):
        neg=self.take("!")
        if self.take("("):
            self.depth+=1
            if self.depth>8:
                self.error("括号最多嵌套 8 层。")
            a=self.logical()
            self.want(")")
            self.depth-=1
            if neg:
                return Expr("!("+a.sv+")","不满足（"+a.desc+"）",lambda r:not a.test(r),"!("+a.plain+")")
            return a
        if neg:
            self.error("取反请写 !(条件)。")
        a=self.addition()
        if self.take("inside"):
            self.want("{")
            spans=[]
            while True:
                if self.take("["):
                    lo=self.number()
                    self.want(":")
                    hi=self.number()
                    self.want("]")
                    if hi<lo:
                        self.error("inside 的区间先写下界，再写上界。")
                else:
                    lo=hi=self.number()
                spans.append((lo,hi))
                if not self.take(","):
                    break
            self.want("}")
            values=", ".join(str(l) if l==h else f"[{l}:{h}]" for l,h in spans)
            desc=" 或 ".join(str(l) if l==h else f"{l} 至 {h}" for l,h in spans)
            check=" || ".join(f"({a.plain} == {l})" if l==h else
                               f"({a.plain} >= {l} && {a.plain} <= {h})" for l,h in spans)
            return Expr(f"({a.sv} inside {{{values}}})",a.desc+" 取 "+desc,
                        lambda r:any(l<=a.test(r)<=h for l,h in spans),"("+check+")")
        op=self.peek()
        if op not in OPS:
            self.error("请用 ==、!=、<、<=、>、>= 或 inside 连接比较项。")
        self.pos+=1
        b=self.addition()
        return Expr(f"({a.sv} {op} {b.sv})",f"{a.desc} {CHINESE[op]} {b.desc}",
                    lambda r:OPS[op](a.test(r),b.test(r)))

    def conjunction(self):
        a=self.atom()
        while self.take("&&"):
            a=join(a,"&&",self.atom())
        return a

    def logical(self):
        a=self.conjunction()
        while self.take("||"):
            a=join(a,"||",self.conjunction())
        return a

    def parse(self):
        result=[]
        while self.peek():
            if len(result)>=12:
                self.error("每题最多 12 条约束。")
            start=self.tokens[self.pos][1]
            term=self.logical()
            if self.take("->"):
                term=join(term,"->",self.logical())
            if not self.take(";"):
                self.error("每个条件后要有半角分号。条件约束只支持一层 -> 。")
            result.append((start,term))
        if not result:
            raise ValueError("至少写一条约束。先试试题目的起始写法。")
        return result
