"""Challenge the model directly, bypassing archive digests."""
from audit import audit
from checks import ROOT,CASES,validate,verify


def test_evidence():
    audit()
    samples={k:(ROOT/"logs"/(k+".log")).read_text("utf8") for k in CASES}
    n=0
    def reject(mode,text):
        nonlocal n
        try:validate(mode,text)
        except ValueError:
            n+=1
            return
        raise AssertionError("Accepted corruption in "+mode)

    for mode,text in samples.items():
        for key,other in samples.items():
            if key!=mode:reject(mode,other)
        rows=text.splitlines(keepends=True)
        for i,r in enumerate(rows):
            if r.startswith(("PRED_","UVM_ERROR ","UVM_WARNING ","UVM_FATAL ","EXIT ","$ ","[RegModel] ")) or "Field payload" in r:
                reject(mode,"".join(rows[:i]+rows[i+1:]))
                reject(mode,"".join(rows[:i]+[r]+rows[i:]))
    for mode,a,b in [
        ("normal","912776f10","812776f10"),("normal","SOURCE fixture.sv SHA256 7","SOURCE fixture.sv SHA256 5"),
        ("normal","-sv_seed 1","-sv_seed 8"),("normal","EXIT 0","EXIT 1"),
        ("normal","UVM-1.2","UVM-2020"),("normal","43-4468","43-4469"),
        ("normal","n=1 addr=0c","n=1 addr=0f"),("normal","ready=1 err=0","ready=1 err=1"),
        ("normal","ns=125","ns=135"),("normal","busy=1","busy=0"),
        ("normal","keep=1","keep=0"),("normal","n=5 raw=feedface","n=5 raw=11223344"),
        ("normal","n=5 wr=1 value=11223344","n=5 wr=1 value=feedface"),
        ("busy","n=5 published=1 after=feedface","n=5 published=1 after=11223344"),
        ("busy","stale=1","stale=0"),("busy","@ 145000:","@ 145001:"),
        ("busy","UVM_ERROR :    1","UVM_ERROR :    0"),
        ("busy","[RegModel]     2","[RegModel]     1"),
        ("quiet","stale_reads=1","stale_reads=0"),("quiet","check=0","check=1"),
        ("alias","n=1 published=0","n=1 published=1"),("alias","published=6","published=7"),
        ("reset","ns=188","ns=200"),("reset","index=2 sync=0","index=2 sync=1"),
        ("reset","after=55667788\nPRED_PIN ns=225","after=00000000\nPRED_PIN ns=225"),
        ("reset","final=00000000","final=55667788")
    ]:
        verify(a in samples[mode],"Missing test fragment "+a)
        reject(mode,samples[mode].replace(a,b,1))
    rows=samples["busy"].splitlines(keepends=True)
    # Keep the error, count, status and final value, but move the check after pre_predict.
    i=next(i for i,r in enumerate(rows) if r.startswith("UVM_ERROR <"))
    rows[i:i+3]=[rows[i+2],rows[i],rows[i+1]]
    reject("busy","".join(rows))
    print(f"PASS predlab | 5 sealed traces | {n} malformed traces rejected by the semantic checker")


if __name__=="__main__":
    test_evidence()
