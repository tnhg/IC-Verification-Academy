"""Offline audit of all ten primary XSim archives, including the interacting pair."""
import json
if __package__:
    from .run import HERE, NAMES, MODES, archive, catalog, require, digest
else:
    from run import HERE, NAMES, MODES, archive, catalog, require, digest

DIFFER = {
    "score-fire":    [3,4,5,6,7,8,22,23,39,40,41,71,72,73,74],
    "score-predict": [5,6,7,8,16,17,18,31,32,33,35,36,37,47,59,60,61,62,63,65,66,67,68],
    "score-match":   [6,7,8,17,18,32,33,36,37,48,49,61,62,63,66,67,68],
    "score-close":   [18,21,23,29,52,57,63],
    "score-all":     [5,6,16,31,35,47,59,60,61,65]
}
CLOSE = [8,10,12,14,18,21,23,25,27,29,33,37,41,49,52,57,63,68,74]
GOOD = [8,10,33,37,41,74]


def model(pins,fault=None):
    """Replay the sampled pins with a list of values, independent of the trial generator."""
    result=[]
    for n,pin in enumerate(pins,1):
        mark,tick,ns,window,opening,closing,control,tag,a,b,respond,oid,total=pin.split()
        require(mark=="PIN" and (int(tick),int(ns))==(n,10*n-5),"引脚时刻。")
        group=sum(n>k for k in CLOSE)
        require(int(window)==group+1 and int(opening)==(n==1 or n-1 in CLOSE)
                and int(closing)==(n in CLOSE),"窗口边界。")
        if opening=="1":
            q=[]
            sent=paired=errors=unwanted=0
        if respond=="1" and control[0]=="1":
            if not q:
                unwanted+=1
            else:
                paired+=1
                expected=q.pop(-1 if fault in ("score-match","score-all") else 0)
                errors+=int((int(oid),total)!=(expected[0],format(expected[1],"09b")))
        fire=(control[:2]=="11") if fault=="score-fire" else (control=="111")
        if fire:
            sent+=1
            item=int(tag),int(a)+int(b)
            if fault=="score-predict":
                q=[item]*(len(q)+1)
            elif fault=="score-all":
                q.insert(0,item)
            else:
                q.append(item)
        row=[str(i) for i in (sent,paired,errors,unwanted,len(q))]
        row.extend(map(str,q[0]) if q else ["-","-"])
        clean=errors==0 if fault=="score-close" else (paired>0 and not q and errors==unwanted==0)
        row.append(("PASS" if clean else "FAIL") if closing=="1" else "-")
        result.append(row)
    return result


def main():
    manifest=json.loads((HERE/"evidence.json").read_bytes())
    files={f"{name}.{mode}.log" for name in NAMES for mode in MODES}
    require(set(manifest)==files=={p.name for p in (HERE/"logs").glob("*.log")},"证据文件清单。")
    require(list(DIFFER)==list(NAMES),"题目清单。")
    meta={c["id"]:c for c in catalog()}
    require(len(meta)==4 and all(c["windows"]==19 and c["total"]==74 and
            c["slot"] in c["context"] for c in meta.values()),"课程元数据。")
    for name in NAMES:
        for mode in MODES:
            data=archive({"id":name,"mode":mode})
            rows=data["rows"]
            pins=[row["pin"] for row in rows]
            require(len(rows)==74 and data["ns"]==736 and data["windows"]==19,"测试长度。")
            require([row["n"] for row in rows if row["closing"]]==CLOSE,"收尾拍。")
            require([row["n"] for row in rows if row["expected"][-1]=="PASS"]==GOOD,"正例窗口。")
            require([row["expected"] for row in rows]==model(pins),name+" 教师期望值。")
            fault=name if mode=="starter" else None
            require([row["actual"] for row in rows]==model(pins,fault),name+" 学生实测值。")
            require([r["n"] for r in rows if not r["ok"]]==DIFFER.get(fault,[]),"反例明细。")
            require(data["first"]==(DIFFER[name][0] if fault else None),"首错。")
            require(data["passed"]==74-len(DIFFER.get(fault,[])),"通过拍数。")
            require("simulatedAt" not in data and data["sha"]==digest(data["source"]),"版本或归档来源。")
            if name=="score-all":
                for key in meta:
                    require(data["source"].count("// BEGIN STUDENT "+key)==1 and
                            data["source"].count("// END STUDENT "+key)==1,"组合方法标识。")
                require(all(r["actual"][:5]+r["actual"][7:]==r["expected"][:5]+r["expected"][7:]
                            for r in rows),"双反向操作只应改变队首。")
            elif not fault:
                require(meta[name]["version"]==data["sha"],"单题参考版本。")
            print("PASS",name,mode,f"{data['passed']}/{len(rows)} first={data['first']}")


if __name__=="__main__":
    main()
