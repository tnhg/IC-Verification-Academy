"""Translate a small, closed set of classroom statements to canonical SV."""
import re

NAMES = ("lane", "data", "last", "stamp")
OPERATORS = {"==","===","!=","!=="}
TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\$cast|\"snap\"|'[01]|===|!==|==|!=|&&|\|\||[.();,!=]")


def lexical(code):
    if type(code) is not str or not code.strip() or len(code)>640:
        raise ValueError("请填写 1 到 640 个字符的方法主体。")
    result = []
    for n,line in enumerate(code.replace("\r\n","\n").replace("\r","\n").split("\n"),1):
        line = line.partition("//")[0]
        i=0
        while i<len(line):
            if line[i] in " \t":
                i+=1
                continue
            m=TOKEN.match(line,i)
            if not m:
                raise ValueError(f"第 {n} 行第 {i+1} 列有本题未开放的字符。请查看语法范围。")
            result.append(m[0])
            i=m.end()
    if not result or len(result)>144:
        raise ValueError("请填写有效语句，最多 144 个词法单元。")
    return result


class Body:
    def __init__(self,code):
        self.tokens=lexical(code)
        self.i=0

    def peek(self):
        return self.tokens[self.i] if self.i<len(self.tokens) else ""

    def take(self,*names):
        found=self.peek()
        if found not in names:
            hint="、".join(names)
            raise ValueError(f"第 {self.i+1} 个词应为 {hint}，目前是 {found or '末尾'}。")
        self.i+=1
        return found

    def accept(self,name):
        if self.peek()!=name:
            return False
        self.i+=1
        return True

    def field(self):
        if self.accept("this"):
            self.take(".")
        return self.take(*NAMES)

    def done(self):
        if self.peek():
            raise ValueError("方法已经结束，请删除末尾多余的语句。")

    def assignment(self,target,source,names):
        if target:
            self.take(target)
            self.take(".")
        elif self.accept("this"):
            self.take(".")
        field=self.take(*names)
        self.take("=")
        if self.peek() in ("'0","'1"):
            right=self.take("'0","'1")
        else:
            self.take(source)
            self.take(".")
            right=source+"."+self.take(field)
        self.take(";")
        return (target+"." if target else "")+field+" = "+right+";"

    def expression(self, depth=0):
        if depth>12:
            raise ValueError("条件嵌套最多 12 层。")
        if self.accept("!"):
            # In SV ! binds more tightly than equality. Keep grouping explicit.
            self.take("(")
            left="!("+self.expression(depth+1)+")"
            self.take(")")
        elif self.accept("("):
            left="("+self.expression(depth+1)+")"
            self.take(")")
        else:
            field=self.field()
            op=self.take(*sorted(OPERATORS))
            self.take("other")
            self.take(".")
            left=f"{field} {op} other."+self.take(field)
        while self.peek() in ("&&","||"):
            op=self.take("&&","||")
            left+=f" {op} "+self.expression(depth+1)
        return left

    def save_history(self):
        statements=[]
        initialized=False
        owned=False
        while len(statements)<10:
            if self.accept("history"):
                self.take(".")
                self.take("push_back")
                self.take("(")
                value=self.take("t","snap")
                self.take(")")
                self.take(";")
                if value=="snap" and not initialized:
                    raise ValueError("入队前先为 snap 创建对象或赋值。")
                statements.append("history.push_back("+value+");")
                return statements
            if self.accept("$cast"):
                for tok in ("(","snap",",","t",".","clone","(",")",")",";"):
                    self.take(tok)
                statements.append("$cast(snap, t.clone());")
                initialized=owned=True
            elif self.peek()=="snap" and self.tokens[self.i+1:self.i+2]==["="]:
                self.take("snap")
                self.take("=")
                if self.accept("t"):
                    owned=False
                    statements.append("snap = t;")
                else:
                    self.take("new")
                    named=False
                    if self.accept("("):
                        named=self.accept('"snap"')
                        self.take(")")
                    statements.append('snap = new("snap");' if named else "snap = new();")
                    owned=True
                self.take(";")
                initialized=True
            elif self.peek()=="snap":
                if not owned:
                    raise ValueError("写入 snap 前请先 new 或 clone，避免改动正在广播的对象。")
                if self.tokens[self.i+1:self.i+3]==[".","copy"]:
                    for tok in ("snap",".","copy","(","t",")",";"):
                        self.take(tok)
                    statements.append("snap.copy(t);")
                else:
                    statements.append(self.assignment("snap","t",NAMES))
            else:
                raise ValueError("请补充 snap 的创建、复制语句，最后用 history.push_back 入队一次。")
        raise ValueError("本题最多 10 条语句，最后一条需要入队。")

    def reply(self):
        setters=("set_transaction_id","set_sequence_id","set_id_info")
        if self.tokens[self.i+2:self.i+3] and self.tokens[self.i+2] in setters:
            self.take("rsp")
            self.take(".")
            name=self.take(*setters)
            self.take("(")
            self.take("req")
            getter=""
            if name!="set_id_info":
                self.take(".")
                getter="."+self.take("get_transaction_id","get_sequence_id")+"()"
                self.take("(")
                self.take(")")
            self.take(")")
            self.take(";")
            return f"rsp.{name}(req{getter});"
        return self.assignment("rsp","req",NAMES[:3])


def compile_body(name,code):
    parser=Body(code)
    if name=="write-compare":
        parser.take("return")
        rows=["return "+parser.expression()+";"]
        parser.take(";")
    elif name=="write-keep":
        rows=parser.save_history()
    elif name in ("write-copy","write-reply"):
        rows=[]
        while parser.peek():
            if len(rows)>=10:
                raise ValueError("本题最多填写 10 条语句。")
            rows.append(parser.assignment("","src",NAMES) if name=="write-copy" else parser.reply())
    else:
        raise ValueError("未知的 UVM 练习。")
    parser.done()
    return "\n".join(rows)
