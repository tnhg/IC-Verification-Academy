"""Audit eight XSim records and the exact teaching snippets without invoking Vivado."""
from run import HERE, CASES, archive, catalog, require, digest
import json

EXPECTED = {
    "write-copy": (8,[2,6,7,8]),
    "write-compare": (12,[2,7,8,10]),
    "write-keep": (6,[1,2,3,4,5,6]),
    "write-reply": (6,[1,2,3,4,5,6])
}
manifest=json.loads((HERE/"evidence.json").read_text("utf8"))
require(set(CASES)==set(EXPECTED) and len(manifest)==8,"归档目录不完整。")
for case in catalog():
    name=case["id"]
    n,missing=EXPECTED[name]
    require(n==case["total"],name+" 数量")
    for mode in ("starter","solution"):
        data=archive({"id":name,"mode":mode})
        rows=data["rows"]
        require([row["n"] for row in rows if not row["ok"]]==(missing if mode=="starter" else []),
                name+" 反例不符")
        if mode=="solution":
            require(case["version"]==digest(data["source"]),name+" 版本")
        print("PASS",name,mode,data["passed"],"/",n,"first",data["first"])
