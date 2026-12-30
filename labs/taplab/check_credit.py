"""Verify the cited creditbridge implementation and reconstruct the reset cancellation offline."""
import argparse
from hashlib import sha256
from pathlib import Path
import re

# Source commit c619dc283a9b6e49dae6d36e19552d06afe3a28b. Normalize CRLF checkout only.
SOURCES={
    "rtl/credit_bridge.sv":"615e48824733a370c1f995961e513e0df113d873e00a98a7c682cf10197798d9",
    "tb/uvm/tests/cb_env_and_tests.sv":"130a6f021181d8128d61827e11bd99556b15ccaccf16758d0d48b0a0a5e812d2",
    "tb/uvm/scoreboard/cb_scoreboard.sv":"67c87f5fdc75aafafbc56132fbfdb5b240606cbdbbf1d962a258046cdf3a0f49",
    "tb/uvm/agents/cb_credit_agent.sv":"1685ae38303c71643e38b6cb8e99f92932d2965f5ead7dbbe5f70772405f084d",
    "tb/uvm/agents/cb_axis_agent.sv":"c417eaea6187644e2d37611a8e666e8c6f43ea658e88677f71fd327916dcfece",
    "tb/uvm/coverage/cb_coverage.sv":"697f167c2e3ea587c01c90feaaa9a382b567ffe3a520db47536ad4a9b450fd54"
}
RESET="ec7f3fec2a71dff631ac0f9039f06b372781acd7756bff298abac645a5cace17"


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def lines(path,digest):
    raw=path.read_bytes().replace(b"\r\n",b"\n")
    check(sha256(raw).hexdigest()==digest,"Credit source or archive changed: "+path.name)
    return [""]+raw.decode("utf8").splitlines()


def inspect(root):
    source={Path(p).name:lines(root/"vendor"/"credit"/p,sha) for p,sha in SOURCES.items()}
    env=source["cb_env_and_tests.sv"]
    paths=[("axis","scoreboard.input_fifo"),("axis","coverage"),
           ("credit","scoreboard.output_fifo"),("credit","credit_responder.observed_fifo")]
    for n,(monitor,endpoint) in enumerate(paths,27):
        link=f"{monitor}_agent.monitor.ap.connect({endpoint}.analysis_export);"
        check(env[n].strip()==link,link)
    board=source["cb_scoreboard.sv"]
    check("expected_q.delete()" in board[34] and "input_fifo.try_get" in board[38] and
          "expected_q.push_back" in board[46] and "expected_q.pop_front" in board[56],"Reference lifecycle")
    check("output_fifo." not in "\n".join(board),"Output FIFO consumer changed")
    check("observed_fifo.get" in source["cb_credit_agent.sv"][79],"Responder consumer")
    coverage=source["cb_coverage.sv"]
    check("write(cb_axis_item t); endfunction" in coverage[53] and
          "protocol_cg.sample();" in coverage[94],"Coverage callback or sampling changed")
    check("(fifo_count != 0)" in source["credit_bridge.sv"][55],"No empty bypass")
    log=lines(root/"logs"/"uvm-reset.log",RESET)
    check("2020.3.2" in log[9] and "Verilator 5.052" in log[65] and
          "cb_uvm_reset_test" in log[17],"Wrong simulator, library, or test")
    queue=[]
    dropped=[]
    accepted=sent=0
    resets=[]
    for n,line in enumerate(log[1:47],1):
        reset=re.search(r"\[SB_RESET\] reset at (\d+)",line)
        if reset:
            t=int(reset[1])
            resets.append(t)
            dropped.extend((t,*entry) for entry in queue)
            queue.clear()
            continue
        event=re.search(r"\[SB_(INPUT|OUTPUT)\] t=(\d+) data=([a-f0-9]{8}) last=([01]) q=(\d+)$",line)
        if not event:
            continue
        kind,t,data,last,depth=event.groups()
        if kind=="INPUT":
            accepted+=1
            queue.append((int(t),data,last))
        # SB_INPUT prints after the insertion. SB_OUTPUT prints before the removal.
        check(len(queue)==int(depth),f"Line {n} queue depth")
        if kind=="OUTPUT":
            sent+=1
            earlier,payload,tail=queue.pop(0)
            check(earlier<int(t) and (payload,tail)==(data,last),f"Line {n} payload or birth time")
        if n in (22,24):
            check(len(queue)==1 and queue[0][1]==("a0000001" if n==22 else "a0000002"),f"Line {n} head")
    check(resets==[5,15,55,65,75] and dropped==[(55,45,"a0000002","0")],"Reset disposition")
    check((accepted,sent,len(queue))==(11,10,0) and
          "accepted_inputs=11 observed_outputs=10 pending=0" in log[46],"Final counters")
    print("PASS creditbridge source paths=4 original reset test accepted=11 sent=10 pending=0")
    print("INFERRED from queue replay cancel=1 data=a0000002 input_t=45 reset_t=55")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",type=Path,default=Path(__file__).resolve().parents[1]/"credit")
    inspect(parser.parse_args().project)
