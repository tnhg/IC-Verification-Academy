"""Recognizer for four tiny, closed method bodies. Never emit user-supplied text."""
import re

NAMES = ("score-fire","score-predict","score-match","score-close")
CMP = ("===","!==","==","!=")
COUNTS = ("accepted","compared","mismatches","unexpected","pending")
PINS = ("rst_n","valid","ready")
TOKEN = re.compile(r"[A-Za-z_][A-Za-z_0-9]*|1'b[01]|0|===|!==|==|!=|&&|\|\||[().{};,=!<>+^&]")


def tokens(code):
    if type(code) is not str or not 1 <= len(code) <= 640:
        raise ValueError("请填写 1 到 640 个字符的方法主体。")
    result = []
    for line_no,raw in enumerate(code.replace("\r\n","\n").replace("\r","\n").split("\n"),1):
        if any(ord(c)<32 and c!="\t" or 0xD800<=ord(c)<=0xDFFF for c in raw):
            raise ValueError(f"第 {line_no} 行含有不支持的控制字符。")
        line = raw.partition("//")[0]
        i = 0
        while i<len(line):
            if line[i] in " \t":
                i += 1
                continue
            match = TOKEN.match(line,i)
            if not match:
                raise ValueError(f"第 {line_no} 行第 {i+1} 列含有本题没有开放的字符。")
            result.append((match[0],line_no,i+1))
            if len(result)>128:
                raise ValueError("语句过长，最多 128 个词法单元。")
            i=match.end()
    if not result:
        raise ValueError("请填写至少一条有效语句。")
    return result


class Parser:
    def __init__(self, name, code):
        self.name = name
        self.items = tokens(code)
        self.i = 0

    def peek(self):
        return self.items[self.i][0] if self.i<len(self.items) else None

    def error(self, reason):
        if self.i<len(self.items):
            _,row,col=self.items[self.i]
            raise ValueError(f"第 {row} 行第 {col} 列，{reason}")
        raise ValueError("已到末尾，"+reason)

    def take(self,*choices):
        # The emitted string comes from the fixed grammar, never from the token stream.
        for fixed in choices:
            if fixed==self.peek():
                self.i+=1
                return fixed
        self.error("这里需要 "+ " 或 ".join(choices)+"。")

    def literal(self,*words):
        for word in words:
            self.take(word)

    def count(self):
        var = self.take(*COUNTS)
        if var=="pending":
            self.literal(".","size","(",")")
            return "pending.size()"
        return var

    def atom(self):
        if self.name=="score-fire":
            pin=self.take(*PINS)
            if self.peek() not in CMP:
                return pin
            return pin+" "+self.take(*CMP)+" "+self.take("1'b0","1'b1")
        if self.name=="score-match":
            obj=self.take("want","got")
            other="got" if obj=="want" else "want"
            self.take(".")
            member=self.take("tag","sum")
            op=self.take(*CMP)
            self.literal(other,".",member)
            return f"{obj}.{member} {op} {other}.{member}"
        left=self.count()
        op=self.take(*CMP,">","<")
        right=self.take("0") if self.peek()=="0" else self.count()
        return f"{left} {op} {right}"

    def expr(self,depth=0):
        if depth>10:
            self.error("条件嵌套最多 10 层。")
        parts=[]
        while True:
            if self.peek() in ("!","("):
                negate=self.take("!") if self.peek()=="!" else ""
                self.take("(")
                inner=self.expr(depth+1)
                self.take(")")
                parts.append(negate+"("+inner+")")
            else:
                parts.append(self.atom())
            if self.peek() not in ("&&","||"):
                return " ".join(parts)
            parts.append(self.take("&&","||"))

    def operand(self):
        extended=self.peek()=="{"
        if extended:
            self.literal("{","1'b0",",")
        self.literal("t",".")
        which=self.take("a","b")
        if extended:
            self.take("}")
            return "{1'b0,t."+which+"}"
        return "t."+which

    def predict(self):
        self.literal("pred","=")
        start=self.take("new","scratch")
        if start=="new":
            if self.peek()=="(":
                self.literal("(",")")
            start="new()"
        self.take(";")
        rows=[f"pred = {start};"]
        used=set()
        for _ in range(2):
            self.literal("pred",".")
            field=self.take("tag","sum")
            if field in used:
                self.error("tag 和 sum 各写一次。")
            used.add(field)
            self.take("=")
            if field=="tag":
                self.literal("t",".","tag")
                rows.append("pred.tag = t.tag;")
            else:
                x=self.operand()
                op=self.take("+","^","&")
                y=self.operand()
                rows.append(f"pred.sum = {x} {op} {y};")
            self.take(";")
        self.literal("pending",".")
        method=self.take("push_back","push_front")
        self.literal("(","pred",")",";")
        rows.append(f"pending.{method}(pred);")
        return rows

    def body(self):
        if self.name=="score-predict":
            rows=self.predict()
        else:
            rows=[]
            if self.name=="score-match":
                self.literal("want","=","pending",".")
                method=self.take("pop_front","pop_back")
                self.literal("(",")",";")
                rows.append(f"want = pending.{method}();")
            self.take("return")
            rows.append("return "+self.expr()+";")
            self.take(";")
        if self.peek() is not None:
            self.error("方法主体已结束，请删除多余内容。")
        return "\n".join(rows)


def compile_body(name,code):
    if type(name) is not str or name not in NAMES:
        raise ValueError("未知的记分板题号。")
    return Parser(name,code).body()
