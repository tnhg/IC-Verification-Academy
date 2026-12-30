"""Pinned Verilog-2005 design, official build and independent probe commands."""
import json
from pathlib import Path
from pixels import check,sha

ROOT=Path(__file__).resolve().parent
VENDOR=ROOT/"vendor/vga"
META=json.loads((ROOT/"source.json").read_bytes())
IV="Icarus Verilog version 12.0 (stable) ()"
VVP="Icarus Verilog runtime version 12.0 (stable) ()"
TOP="rtl/vga_top.v"
RTL="rtl/vga_timing.v rtl/test_pattern.v rtl/vga_top.v"
COMPILE="iverilog -g2005 -Wall -s probe -o probe.vvp probe.v "+RTL
TEST="vvp -N probe.vvp"
VERDICTS={
    "vga":"PASS vga | upstream=1 test, 8 patterns | PPM=2457600/2457600 | pin slots=1260000 | stable=3780000",
    "vga.fault":"DETECTED vga | upstream=991863 RGB errors first=(3,240) | probe tick=4 x=80 y=0 FF instead of FC",
    "language":"CHECKED vga | Icarus 12.0 | -g2005 first=ff | -g2012 first=xx (unsupported)"
}


def boot(mode):
    return f"iverilog -g{mode} -Wall -s startup -o startup.vvp startup.v "+RTL


def sources():
    check(sha((ROOT/"source.json").read_bytes())=="d554dab672429fb7115b94b0b79c772a90903cf1a13bb173104abc206c57e9e7",
          "Source manifest changed")
    files={p.relative_to(VENDOR).as_posix():p.read_bytes() for p in VENDOR.rglob("*") if p.is_file()}
    check(len(files)==12 and {name:sha(raw) for name,raw in files.items()}==META["files"],"Source tree changed")
    check(b"MIT License" in files["LICENSE"] and b"2024 Muhammad Zain Ul Abedeen" in files["LICENSE"],"License")
    return files


def mutate(raw):
    old=b"if (pix_en && !timing_vsync)"
    check(raw.count(old)==1,"Unexpected selection gate")
    return raw.replace(old,b"if (pix_en)")


def evidence(name,folder,make=False):
    from pixels import inspect
    archive=folder/(name+".frames.zip")
    table=folder/(name+".frames.json")
    body,frames=inspect(archive,name=="vga.fault")
    if make:
        table.write_bytes(body)
    check(body==table.read_bytes(),"Measured display rows changed")
    lines=[f"ARCHIVE {archive.name} sha256={sha(archive.read_bytes())}",
           f"ROWS {table.name} sha256={sha(body)}"]
    for record in frames:
        first=record["first"]
        point=f"({first[0]},{first[1]})" if first else "none"
        lines.append(f"PPM k={record['pattern']} changed={record['differences']} first={point} sha256={record['sha256']}")
    return lines
