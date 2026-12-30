"""Exercise semantic checks in memory only. Never overwrite an archived file."""
import json
import re

from audit import BASE, MODES, NAMES, STATES, TESTS, audit, check, digest, need, original, plans, read, verify


def rejects(call, label):
    try:
        call()
    except ValueError:
        return 1
    raise AssertionError("Accepted damaged ALU evidence: " + label)


def changes(data):
    """Corrupt a single record, including every field of recorded transactions."""
    rows = data.splitlines(keepends=True)
    for i, line in enumerate(rows):
        if not line.strip():
            continue
        start = "".join(rows[:i])
        end = "".join(rows[i+1:])
        yield start + end, "deleted line " + str(i+1)
        yield start + line + line + end, "repeated line " + str(i+1)
        if line.startswith(("ALU_","AT_","PIN_","Fatal: ","Time: ","$finish","UVM_INFO ",
                            "UVM_ERROR :","UVM_FATAL :","UVM_WARNING :","SHA256 ","-testplusarg ")):
            for m in re.finditer(r"(?<![A-Za-z0-9_])(?:[0-9a-f]{64}|[0-9a-f]{4}|\d+)(?![A-Za-z0-9_])",line):
                # Archive-local tool and temporary directory prefixes are intentionally normalized.
                if any(p.start() <= m.start() < p.end() for p in re.finditer(r"[A-Z]:\S+?/(?:xlnx_uvm_package|lab_probe)\.sv",line)):
                    continue
                t = m.group()
                other = ("0" if t[0]!="0" else "1") + t[1:]
                yield start + line[:m.start()] + other + line[m.end():] + end, f"changed {t} on line {i+1}"
        if i+1<len(rows) and rows[i+1].strip() and line!=rows[i+1]:
            yield start + rows[i+1] + line + "".join(rows[i+2:]), f"swapped lines {i+1} and {i+2}"
    for entry in ("WARNING: new warning","UVM_ERROR @ 1 [EXTRA] unexpected","$ xsim other",
                  "ALU_TRACE sample=6 a=0 b=0 result=0","AT_REQ ns=45 id=1 op=0 a=0 b=0",
                  "PIN_TOTAL accepted=0 returned=0","Fatal: PROBE_FAIL unknown command"):
        yield data + "\n" + entry + "\n", "unexpected "+entry


def main():
    folder = BASE/"logs"
    pins = json.loads((BASE/"evidence.json").read_bytes())
    paths = {"logs/"+name for name in NAMES} | {"trace.sv","inline.sv"}
    need(set(pins)==paths and all(digest((BASE/path).read_bytes()) == pins[path] for path in paths),
         "Expected complete 20-file archive")
    audit(folder)
    logs, history = read(folder)
    expected = plans(original())
    count = 0
    for old, records, reference in ((False,logs,expected[0]),(True,history,expected[1])):
        for key, transcript in sorted(records.items()):
            for corrupt, label in changes(transcript):
                need(corrupt!=transcript, "Bad mutation: "+label)
                count += rejects(lambda:check(key,corrupt,reference[key],old=old), key+" "+label)

    def reject_set(records,label):
        return rejects(lambda:verify(records,history,expected),label)

    for name in sorted(NAMES):
        omitted = dict(logs)
        del omitted[name]
        count += reject_set(omitted, "omitted "+name)
    count += reject_set(dict(logs,unexpected=""),"unexpected run")
    for mode in MODES:
        for state in STATES:
            a,b = (f"{mode}.{state}.{t}.log" for t in TESTS)
            count += reject_set({**logs,a:logs[b],b:logs[a]},"test identity swap")
        for item in ("build",*TESTS):
            a,b = (f"{mode}.{state}.{item}.log" for state in STATES)
            count += reject_set({**logs,a:logs[b],b:logs[a]},"normal/fault swap")
    # Keep headers and counters plausible. Mutate properties whose absence a
    # pure PASS/EXIT or aggregate-only parser would not notice.
    probes = [
        ("base.normal.add_test", {"a=206 b=198 result=404":"a=205 b=199 result=404"}),
        ("base.normal.random_test", {"add=2442 and=2759":"add=2443 and=2758"}),
        ("base.fault.random_test", {"n=1 add=1 and=0 xor=1 mul=0 pending=1":"n=2 add=1 and=0 xor=1 mul=0 pending=0"}),
        ("inline.normal.random_test", {"ns=165 id=4":"ns=145 id=4", "ns=185 id=5":"ns=165 id=5"}),
        ("inline.fault.add_test", {"ns=55 id=1":"ns=50 id=1"}),
        ("inline.fault.random_test", {"expected 0174 got 0052":"expected 0174 got 0174","result=0052":"result=0174"}),
        ("side.fault.add_test", {"ns=50 id=1":"ns=55 id=1"}),
        ("side.fault.random_test", {"accepted=1 returned=1":"accepted=1 returned=0"}),
        ("side.normal.add_test", {"op=0 a=109 b=107":"op=0 a=108 b=108", "a=109 b=107 result=216":"a=108 b=108 result=216"}),
        ("side.normal.random_test", {"95.50%":"94.17%"}),
        ("side.normal.random_test", {"op=1 a=32 b=161":"op=2 a=32 b=161"}),
        ("side.normal.random_test", {"353755":"345995"}),
        ("side.normal.build", {"first_commands":"lab_probe"}),
        ("inline.normal.build", {"-mt 4":"-mt 1"}),
        ("base.fault.build", {"fc509253":"461fa995"}),
        ("base.normal.random_test", {"-sv_seed 1":"-sv_seed 2"}),
    ]
    for name, edits in probes:
        name += ".log"
        body = logs[name]
        for old,new in edits.items():
            need(old in body,"Missing mutation target: "+old)
            body = body.replace(old,new)
        count += reject_set({**logs,name:body},name+" "+str(edits))
    print(f"PASS aluprobe evidence: 18 new transcripts, 2 historical ALU logs, {count} damaged records or pairings rejected")


if __name__=="__main__":
    main()
