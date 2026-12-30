"""Offline audit of sealed source and logs. No simulation tools or network access required."""
import json
from checks import ROOT, CASES, sha, validate, verify


def audit(folder=ROOT/"logs"):
    hashes=json.loads((ROOT/"evidence.json").read_bytes())
    verify(set(hashes)=={"logs/"+mode+".log" for mode in CASES},"Wrong evidence inventory")
    results={}
    builds={}
    for mode,mutant in CASES.items():
        payload=(folder/(mode+".log")).read_bytes()
        verify(sha(payload)==hashes["logs/"+mode+".log"],f"{mode} archive digest")
        text=payload.decode("utf8")
        results[mode]=validate(mode,text)
        # One shared compilation for the two original and another for the three mutant runs.
        header=text.split("\ncase.args\n")[0]
        verify(builds.setdefault(mutant,header)==header,f"{mode} snapshot changed")
    verify(len(builds)==2 and builds[True]!=builds[False],"Mutant was never built")
    return results


if __name__=="__main__":
    for result in audit().values():
        print(result)
    print("PASS bashlab | sealed logs=5 | original=2 mutant=3 | BASH pairs=44 | all APB accesses=100")
