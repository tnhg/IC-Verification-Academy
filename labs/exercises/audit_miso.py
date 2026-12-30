"""Offline checks for the two SPI predictions. Do not write to the archive."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("prediction_runner",ROOT/"run.py")
suite=importlib.util.module_from_spec(spec)
spec.loader.exec_module(suite)


def negative(entry,log,needle,other):
    name=entry["id"]
    suite.require(log.count(needle)==1,f"Missing mutation point in {name}: {needle!r}")
    changed=log.replace(needle,other)
    try:
        suite.check(entry,changed)
    except ValueError:
        return
    raise RuntimeError("Accepted altered measurement "+name+" "+repr(needle))


def main():
    entries={e["id"]:e for e in json.loads((ROOT/"index.json").read_bytes())}
    total=0
    for name in ("miso-release","miso-share"):
        entry=entries[name]
        for key,field in [("file","sourceSha"),("log","logSha")]:
            expected=entry[field]
            value=hashlib.sha256((ROOT/entry[key]).read_bytes()).hexdigest()
            suite.require(value==expected,"Unexpected SHA-256 for "+entry[key])
        log=(ROOT/entry["log"]).read_text("utf8")
        suite.check(entry,log)
        row,=re.findall(r"^OBS ns=1411 .+$" if name=="miso-release" else r"^BIT ns=921 .+$",log,re.M)
        changes=[
            ("DUT https://","DUT other://"),
            ("RTL 27d047f5","RTL c7d047f5"),
            ("analyzing module baby_spi_top","analyzing module other_top"),
            ("Compiling module work.spi_regs","Compiling module work.other_regs"),
            ("Built simulation snapshot sim",""),
            ("Time resolution is 1 ps","Time resolution is 1 ns"),
            ("run -all\n","run -all\nWARNING: altered input\n"),
            (row+"\n",""),(row+"\n",(row+"\n")*2),
            (entry["result"],entry["result"]+"0"),
            ("$finish called at time : 14","$finish called at time : 15"),
            ("Exiting xsim at","Interrupted xsim at"),
        ]
        if name=="miso-release":
            changes.extend([("seen=0 want=z","seen=z want=z"),
                            ("bits=10 neq=x","bits=00 neq=x"),
                            ("ns=1431 cs_n=1","ns=1431 cs_n=0")])
        else:
            changes.extend([("pos=5 pin=1 peer=0 bus=x","pos=5 pin=1 peer=0 bus=0"),
                            ("pos=6 pin=0 peer=0","pos=6 pin=0 peer=z"),
                            ("pin=z peer=1 bus=1","pin=z peer=1 bus=z")])
        for old,new in changes:
            negative(entry,log,old,new)
        print(f"OK {name} | source, RTL, trace and answer | rejected {len(changes)} corruptions")
        total+=len(changes)
    print("OK SPI monitor predictions | 2 archives |",total,"negative checks")


if __name__=="__main__":
    main()
