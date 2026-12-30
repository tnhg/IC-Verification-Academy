"""Check the actual ROM initialization and wiring behind the xc7 width warnings."""
import json
from hashlib import sha256
from pathlib import Path

RTL = Path(__file__).resolve().parent / "vendor/fir4"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def snapshot(netlist):
    modules = json.loads(netlist.read_bytes())["modules"]
    name, = [key for key in modules if key.endswith("\\fir_bist4096")]
    unit = modules[name]
    cells = unit["cells"]
    used = {bit for c in cells.values() for pin, bits in c["connections"].items()
            if c["port_directions"][pin] == "input" for bit in bits}
    used.update(b for port in unit["ports"].values() if port["direction"] == "output" for b in port["bits"])
    banks = {}
    for key, cell in cells.items():
        if cell["type"] != "RAMB36E1":
            continue
        p = cell["parameters"]
        c = cell["connections"]
        banks[key] = dict(
            width=[int(p["READ_WIDTH_" + port], 2) for port in "AB"],
            init=[p["INIT_%02X" % k] for k in range(128)],
            parity=[p["INITP_%02X" % k] for k in range(16)],
            pins={n:c[n] for n in ("ADDRARDADDR","DOADO","DOBDO","DOPADOP","DOPBDOP","WEA","WEBWE")})
    return dict(module=name, banks=banks, used=sorted(b for b in used if type(b) == int),
                wires={n:unit["netnames"][n]["bits"] for n in ("word","retired","sample","weight")})


def verify(data):
    names = data["wires"]
    word = names["word"]
    require(len(word) == len(set(word)) == 35 and word == names["weight"] + names["sample"], "wire order")
    require(len(names["weight"]) == 19 and len(names["retired"]) == 13, "BIST widths")
    require(len(data["banks"]) == 4, "ROM count")
    restored = [0] * 4096
    used = set(data["used"])
    for k in range(4):
        bank = data["banks"]["rom.0.%d" % k]
        c = bank["pins"]
        require(bank["width"] == [9,0] and set(c["WEA"] + c["WEBWE"]) == {"0"}, "ROM ports")
        require(c["ADDRARDADDR"] == ["0"] * 3 + names["retired"][:12] + ["1"], "address")
        require([len(c[p]) for p in ("DOADO","DOBDO","DOPADOP","DOPBDOP")] == [32,32,4,4], "width")
        wires = c["DOADO"][:8] + c["DOPADOP"][:1]
        keep = 9 if k != 3 else 8
        require(wires[:keep] == word[9*k:9*k+keep], "mapped payload")
        require(set(wires[:keep]) <= used and used.isdisjoint(
            c["DOADO"][8:] + c["DOPADOP"][keep-8:] + c["DOBDO"] + c["DOPBDOP"]), "fanout")
        # Yosys emits 256-bit parameter strings, MSB first. Address 0 occupies the low byte.
        packed = "".join(chunk[::-1] for chunk in bank["init"])
        parity = "".join(chunk[::-1] for chunk in bank["parity"])
        require(len(packed) == 32768 and len(parity) == 4096, "bank size")
        for a in range(4096):
            val = int(packed[8*a:8*a+8][::-1], 2)
            if keep == 9:
                val += int(parity[a]) << 8
            restored[a] |= val << (9*k)
    raw = (RTL / "fpga/vectors/golden4096.hex").read_bytes()
    require(restored == [int(s, 16) for s in raw.splitlines()], "ROM data")
    x = [0,0,0]
    for row in restored:
        x.append((row >> 19) - (65536 if row >> 34 else 0))
        weight = x[-1] + 3*x[-2] + 3*x[-3] + x[-4]
        require(row & 0x7ffff == weight & 0x7ffff, "ROM expected weight")
    return "MAP PASS RAMB36E1=4 addr_bits=12 data_bits=35 rows=4096 used_bits=143360 sha256=" + sha256(raw).hexdigest()
