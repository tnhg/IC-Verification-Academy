"""Challenge the semantic checker without using archive hashes or writing archives."""
from audit import audit
from checks import CASES, ROOT, verify, validate


def reject(mode,text,tag):
    try:
        validate(mode,text)
    except ValueError:
        return
    raise AssertionError(f"{mode}: undetected {tag}")


def test_evidence():
    audit()
    samples={k:(ROOT/"logs"/(k+".log")).read_text("utf8") for k in CASES}
    n=0
    for mode,text in samples.items():
        for other,wrong in samples.items():
            if other==mode: continue
            reject(mode,wrong,"wrong case "+other)
            n+=1
        rows=text.splitlines(keepends=True)
        for i,line in enumerate(rows):
            if not line.startswith(("BASH_", "UVM_ERROR ", "UVM_FATAL ", "[uvm_reg_bit_bash_seq] ")):continue
            reject(mode,"".join(rows[:i]+rows[i+1:]),"missing "+line[:26])
            reject(mode,"".join(rows[:i]+[line]+rows[i:]),"duplicate "+line[:26])
            n+=2
    for mode,old,new in [
        ("normal","6ec96869c094f9","6ec96869c094f0"),
        ("normal","SOURCE fixture.sv SHA256 e3","SOURCE fixture.sv SHA256 e4"),
        ("normal","$ xvlog -sv","$ xvlog"),
        ("normal","Compiling module work.bitlab","ERROR: simulated compile failure"),
        ("normal","EXIT 0","EXIT 1"),
        ("normal","UVM-1.2","UVM-2020"),
        ("normal","43-4468","43-4469"),
        ("normal","case.args\n-testplusarg CASE=normal","case.args\n-testplusarg CASE=resource"),
        ("normal","-sv_seed 1","-sv_seed 9"),
        ("normal","ns=95","ns=94"),
        ("normal","n=13 source=BASH","n=12 source=BASH"),
        ("normal","addr=14","addr=10"),
        ("normal","strb=f","strb=1"),
        ("normal","strb=0","strb=f"),
        ("normal","UVM_FATAL :    0","UVM_FATAL :    1"),
        ("stuck","STUCK0_BIT2","STUCK0_BIT1"),
        ("stuck","@ 370000","@ 370001"),
        ("stuck","Writing a 1","Writing a 0"),
        ("stuck","bit #2","bit #1"),
        ("stuck","instead of 'h0000000000000004","instead of 'h0000000000000000"),
        ("stuck","errors=2","errors=0"),
        ("stuck","UVM_ERROR :    2","UVM_ERROR :    0"),
        ("masked","mask_bit2=1","mask_bit2=0"),
        ("masked","write_or=0000003b","write_or=0000003f"),
        ("masked","source=DIRECT","source=BASH"),
        ("masked","actual=00000000 match=0","actual=00000004 match=1"),
        ("preload","source=SETUP","source=BASH"),
        ("preload","initial=00000004","initial=00000000"),
        ("preload","strb=f data=00000005","strb=f data=00000001"),
        ("preload","desired=00000004","desired=00000000"),
        ("resource","resource_zero=1","resource_zero=0"),
        ("resource","writes=0 reads=0","writes=12 reads=12"),
        ("resource","total=2","total=26"),
        ("resource","match=0","match=1"),
        ("resource","Time resolution is 1 ps","Time resolution is 1 ns"),
    ]:
        raw=samples[mode]
        verify(old in raw,"Test input missing "+old)
        reject(mode,raw.replace(old,new,1),old)
        n+=1
    print(f"PASS bashlab | 5 valid | {n} corrupted logs rejected by semantic checks")


if __name__=="__main__":
    test_evidence()
