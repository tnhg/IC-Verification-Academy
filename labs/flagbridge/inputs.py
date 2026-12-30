"""Produce a single, version-independent SV source set from the pinned fieldlab and SPI examples."""
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = next(p for p in BASE.parents if (p/"labs/fieldlab/src/fixture.sv").is_file())
UVM = ROOT/"content/uvm"
MODES = ("x12", "a31", "a31-legacy", "v32", "a31-readme")
SCENES = ("fld-compare", "fld-print", "fld-pack")
REVISIONS = {"a31": "78c06547a2a0a29b3dc9dcafae62b75b2ff61544",
             "v32": "1eab10a7995c7846dcad7305b995ddb265880433",
             "irq": "0a69f6e33df5a910764c06a2ea206d08a050562b"}
PINS = {
 "fixture.sv": "1a7f8f5391542184e246359d90bdf3e69ff6acdc47a9270779901d94674bdc32",
 "fld-compare.sv": "b4439d7190fc18dfda086700b188a72002a55f640912eeb02424d66cf33f8b98",
 "fld-print.sv": "7f19149eac417f8d4b9d49f3ac8d7621a83da9d0e9d907d608f7b6474eea7bea",
 "fld-pack.sv": "73e8582520615e9150810149edcbc7a79c4dfda1de328fd41c1751236b1473a0",
 "irq_if.sv": "d9b1a6bf8e528beb521683feb0dec1a95a519227cbac12b9f2778acd36cb683f",
 "irq_item.sv": "ca73fe052a1e2120c811baf94d5c167b20645c6578186a8a12667c3b227da78d",
 "irq_monitor.sv": "dc159b7cff6991b466bc48135a8588eac0e84662c62ed1aada209de6db77e441",
 "irq_pkg.svh": "ecbab052f1fd12bc27dfe0f45a4f90e34e2f84090924f99dcb025cf363c4e3d7",
}


def check(test, msg):
    if not test:
        raise ValueError(msg)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def pinned_sources():
    spi = ROOT/"labs/uvm/spi"
    check((spi/"commit").read_text().strip()==REVISIONS["irq"], "SPI revision")
    check(sha((spi/"LICENSE").read_bytes())=="fc1ed439ee4cea64bc46bc51abe1420284d1e5a1dd4b1623f63dc983dd51588b","SPI license")
    out = {}
    for name, digest in PINS.items():
        path = spi/"TB/irq" if name.startswith("irq_") else ROOT/"labs/fieldlab/src"
        data = (path/name).read_bytes()
        check(sha(data)==digest, "Upstream input changed: "+name)
        out[name] = data
    return out


def core31():
    manifest = (UVM/"manifest.json").read_bytes().replace(b"\r\n", b"\n")
    check(sha(manifest)== "f6c501c17a69882c2e918358e6decb20a70ebc69ecbbeedd43e70d961ec7f73e", "UVM manifest")
    meta = json.loads(manifest)
    check(meta["tag"]=="2020.3.1" and meta["sha"]==REVISIONS["a31"], "Accellera revision")
    for name, digest in meta["blobs"].items():
        data = (UVM/"core"/name).read_bytes()
        blob = b"blob "+str(len(data)).encode()+b"\0"+data
        check(hashlib.sha1(blob).hexdigest()==digest,"UVM source changed: "+name)
        yield name, data


def sources():
    s = pinned_sources()
    raw = s["fixture.sv"].decode().replace("\r\n","\n")
    # Keep all upstream case statements, assignments, field macros, data operations and checks.
    # Replace the two UVM 1.2 layout assumptions and export all quantities separately.
    substitutions = (
        ("  import uvm_pkg::*;", "  import uvm_pkg::*;\n  import irq_pkg::*;\n  import explicit_pkg::*;"),
        ("  class field_test extends uvm_test;", '  `include "flags.svh"\n\n  class field_test extends uvm_test;'),
        ('      if (a.stamp != b.stamp || !equal || bits != 8)\n'
         '        `uvm_fatal("VERSION","unexpected field macro semantics")',
         "      migration_probe();"),
        ("      packer.big_endian=1;", "      // Use each library's default bit layout."),
        ("if (bits.size()!=width || count!=width)", "if (bits.size()!=reference_bits.size() || count!=width)"),
        ("if (mismatches || width!=12)", "if (mismatches)"),
    )
    for before, after in substitutions:
        check(raw.count(before)==1,"Unexpected fieldlab source")
        raw = raw.replace(before,after)
    s["bridge.sv"] = raw.encode()
    s["flags.svh"] = (BASE/"flags.svh").read_bytes()
    irq = s["irq_item.sv"].decode().replace("\r\n","\n")
    irq = irq.replace("irq_item","explicit_irq")
    old = '`uvm_field_int(time_val, UVM_NOCOMPARE)'
    check(irq.count(old)==1,"Missing SPI macro site")
    irq = irq.replace(old, '`uvm_field_int(time_val, (UVM_DEFAULT | UVM_NOCOMPARE))')
    stub = ('// Classroom variant of VladimirB5 irq_item. See labs/uvm/spi/LICENSE (MIT).\n'
            'package explicit_pkg;\n  timeunit 1ps;\n  timeprecision 1ps;\n'
            '  import uvm_pkg::*;\n  `include "uvm_macros.svh"\n')
    s["explicit_pkg.sv"] = (stub+irq+"\nendpackage\n").encode()
    return s


def header(mode):
    return ("FLAGBRIDGE "+mode+"\n" +
            "".join(f"SOURCE {key} {sha(value)}\n" for key, value in sources().items()))
