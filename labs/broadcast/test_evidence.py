"""Reject broken topology, order, ownership, timing and verdict claims without consulting the archive hash."""
from pathlib import Path
import tempfile
from audit import BASE,audit,check


def main():
    audit()
    with tempfile.TemporaryDirectory(prefix="fanout-audit-") as temp:
        dest=Path(temp)
        logs=[]
        for name in ("normal","fault"):
            original=BASE/"logs"/(name+".log")
            path=dest/original.name
            path.write_bytes(original.read_bytes())
            logs.append(path)
        total=0

        def mutate(track,before,after):
            nonlocal total
            path=logs[track]
            old=path.read_bytes()
            check(before.encode() in old,"Missing mutation target "+before)
            path.write_bytes(old.replace(before.encode(),after.encode(),1))
            try:
                audit(dest)
            except ValueError:
                total+=1
            else:
                raise AssertionError("Accepted "+before+" => "+after)
            finally:
                path.write_bytes(old)

        for track in (0,1):
            for before,after in (
                ("SHA256 ","SHA256 7"),
                ("$ xvlog -sv -L uvm","$ xvlog -sv -L work"),
                ("Built simulation snapshot fanout_lab","Built simulation snapshot wrong"),
                ("UVM-1.2","UVM-1.1"),
                ("SW Build 4029153","SW Build 0"),
                ("# xsim {fanout_lab}","# xsim {wrong}"),
                ("-sv_seed 1","-sv_seed 2"),
                ("-testplusarg READ_WIRE","-testplusarg READ_NAME"),
                ("Running test fanout_test","Running test another_test"),
                ("read_name=0 read_wire=1","read_name=0 read_wire=0"),
                ("size=2 if0","size=1 if0"),
                ("if0=uvm_test_top.aa.sink","if0=uvm_test_top.zz.sink"),
                ("edit=zz read=aa","edit=aa read=zz"),
                ("FAN_IN ns=5 n=1 call=2","FAN_IN ns=5 n=1 call=1"),
                ("call=1 role=read tap=aa","call=1 role=edit tap=aa"),
                ("same=1 data=a5","same=0 data=a5"),
                ("FAN_OUT ns=5","FAN_OUT ns=6"),
                ("FAN_IN ns=10","FAN_IN fake\nFAN_IN ns=10"),
                ("FAN_RETURN ns=5","RETURN ns=5"),
                ("FAN_SAVE ns=6","FAN_SAVE ns=5"),
                ("same_raw=1","same_raw=0"),
                ("same_child=1","same_child=0"),
                ("same_snap=0","same_snap=1"),
                ("calls=2 data=","calls=1 data="),
                ("want=a5 got=","want=5a got="),
                ("RESULT sent=2","RESULT sent=1"),
                ("UVM_WARNING :    0","UVM_WARNING :    1"),
                ("UVM_FATAL :    0","UVM_FATAL :    1"),
                ("end_ns=11","end_ns=10"),
                ("$finish called at time : 11 ns","$finish called at time : 10 ns"),
                ("EXIT 0\n$ xsim","EXIT 1\n$ xsim"),
            ):
                mutate(track,before,after)
        for before,after in (
            ("action=rebind","action=mutate"),
            ("same=0 local=e7 published=a5","same=0 local=e7 published=e7"),
            ("same=0 local=c3 published=3c","same=0 local=c3 published=c3"),
            ("changed=0 first=0","changed=1 first=1"),
            ("UVM_ERROR :    0","UVM_ERROR :    1"),
        ):
            mutate(0,before,after)
        for before,after in (
            ("role=read tap=zz same=1 data=5a","role=read tap=zz same=1 data=a5"),
            ("raw=5a child=5a snap=a5","raw=5a child=a5 snap=a5"),
            ("raw=5a child=5a snap=5a","raw=5a child=5a snap=a5"),
            ("raw=c3 child=c3 snap=3c","raw=c3 child=c3 snap=c3"),
            ("same=0 local=e7 published=c3","same=0 local=e7 published=3c"),
            ("UVM_ERROR fanout.sv(152)","UVM_INFO fanout.sv(152)"),
            ("@ 6000: uvm_test_top","@ 5000: uvm_test_top"),
            ("[READ_ONLY] packet 1","[READ_ONLY] packet 2"),
            ("[READ_ONLY]     2","[READ_ONLY]     1"),
            ("UVM_ERROR :    2","UVM_ERROR :    1"),
            ("changed=2 first=1","changed=1 first=2"),
        ):
            mutate(1,before,after)
        audit(dest)
    print("PASS broadcast-alias: rejected",total,"damaged records independently of the archive digests.")


if __name__=="__main__":
    main()
