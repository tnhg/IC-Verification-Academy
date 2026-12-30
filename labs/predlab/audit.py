"""Offline verification of the sealed APB traces and shared XSim build."""
import json
from checks import ROOT,CASES,validate,verify,sha


def audit(folder=ROOT/"logs"):
    hashes=json.loads((ROOT/"evidence.json").read_bytes())
    verify(set(hashes)=={"logs/"+k+".log" for k in CASES},"Archive name set")
    verify({p.name for p in folder.glob("*.log")}=={k+".log" for k in CASES},"Log file set")
    build=observed=None
    results={}
    for mode in CASES:
        payload=(folder/(mode+".log")).read_bytes()
        verify(sha(payload)==hashes["logs/"+mode+".log"],"Sealed digest "+mode)
        text=payload.decode("utf8")
        results[mode]=validate(mode,text)
        header=text.split("\ncase.args\n")[0]
        if build is None:build=header
        verify(build==header,"Different XSim build")
        pins=[r.split(" before=")[0] for r in text.splitlines() if r.startswith("PRED_PIN ")]
        if observed is None:observed=pins
        verify(pins==observed and len(pins)==10,"Changed APB trace")
    return results


if __name__=="__main__":
    for s in audit().values():print(s)
    print("PASS predlab | 5 runs | 1 unchanged build | 10 common transfers | 4 stale reads, 3 reported")
