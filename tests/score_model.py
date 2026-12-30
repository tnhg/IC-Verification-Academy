"""Recompute the guide cards from the teaching stimulus. No simulator or site writes."""
from pathlib import Path
import argparse
import json
import sys
import re

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
DEFAULT = BASE / "labs" / "scorecode"

args = argparse.ArgumentParser()
args.add_argument("--lab", type=Path, default=DEFAULT)
args.add_argument("reports", type=Path, nargs="*", help="reference solution or starter XSim logs")
opts = args.parse_args()
sys.path.insert(0, str(opts.lab))
from vectors import trials, CASES

cards = json.loads((BASE / "content" / "scoreguide.json").read_bytes())
assert [x["id"] for x in cards] == list(CASES)
assert [x["pick"] for x in cards] == [3, 5, 6, 18]
rows = trials()[1]
ref = {}
inputs = {}
control = set()
for i, row in enumerate(rows, 1):
    pin = row["pin"].split()
    assert pin[:3] == ["PIN", str(i), str(10*i - 5)]
    group, begin, end = map(int, pin[3:6])
    if begin:
        collected = []
        pairs = wrong = extra = 0
    gate = pin[6]
    control.add(gate)
    tag, a, b, rsp, actual_id = map(int, pin[7:12])
    actual_bitstring = pin[12].lower()
    if rsp:
        if pairs == len(collected):
            extra += 1
        else:
            target_tag, target_sum = collected[pairs]
            wrong += int((actual_id, actual_bitstring) != (target_tag, f"{target_sum:09b}"))
            pairs += 1
    if all(bit == "1" for bit in gate):
        collected.append((tag, a+b))
    pending = collected[pairs:]
    front = pending[0] if pending else (-1, -1)
    clean = int(pairs > 0 and not (wrong or extra or pending)) if end else -1
    obs = [len(collected), pairs, wrong, extra, len(pending), *front, clean]
    shown = ["-" if n == -1 else str(n) for n in obs[:-1]] + [{-1:"-",0:"FAIL",1:"PASS"}[clean]]
    assert row["expected"] == shown, (i, row["expected"], shown)
    ref[i] = obs
    inputs[i] = row["pin"]
assert {f"{n:03b}" for n in range(8)} <= control
for card, field in zip(cards, (0, 6, 6, 4)):
    i = card["pick"]
    assert card["result"] == ref[i][field], card["id"]
    print(card["id"], "n", i, "guide value", card["result"], "model", ref[i])
for n, want in {4:[1,0,0,0,1,1,300,-1],12:[1,1,1,0,0,-1,-1,0],
                17:[2,1,0,0,1,1,24,-1],18:[2,1,0,0,1,1,24,0],
                21:[1,1,0,1,0,-1,-1,0],23:[0,0,0,0,0,-1,-1,0]}.items():
    assert ref[n] == want, (n, ref[n])
windows = sum(obs[-1] != -1 for obs in ref.values())
print("Stimulus model verified", len(ref), "observations and", windows, "windows")
for point, fn in (
    (49, lambda c, m, u, p: c > m and not u and not p),
    (63, lambda c, m, u, p: c > p and not m and not u),
    (68, lambda c, m, u, p: c > 0 and m == u and not p),
):
    places = [n for n, obs in ref.items() if obs[-1] != -1 and fn(*obs[1:5]) != obs[-1]]
    assert places[0] == point, (point, places)
    print("Model only, first counterexample", point, ref[point])
for f in opts.reports or sorted((opts.lab/"logs").glob("*.log")) + sorted((opts.lab/"review").glob("*.log")):
    raw = f.read_text(encoding="utf8")
    text = raw.splitlines()
    pin = [s for s in text if s.startswith("PIN ")]
    obs = [s for s in text if s.startswith("OBS ")]
    assert pin == list(inputs.values()) and len(obs) == len(rows), "Evidence from a different version"
    errors = []
    for n, line in enumerate(obs, 1):
        k, ns, *got = [int(t) for t in line.split()[1:]]
        assert k == n and ns == 10*n - 4
        if f.name == "score-all.starter.log":
            assert got[:5] == ref[k][:5] and got[-1] == ref[k][-1]
        if got != ref[k]:
            errors.append(k)
    summary = re.findall(r"^SUMMARY ([-a-z]+) checks=(\d+) windows=(\d+) mismatches=(\d+) ns=(\d+)$",raw,re.M)
    assert len(summary) == 1
    label, *data = summary[0]
    assert list(map(int, data)) == [len(rows),windows,len(errors),10*len(rows)-4]
    if "partial" in f.name:
        assert label == "score-all" and errors == [49]
    elif "starter" in f.name and label == "score-all":
        assert errors[0] == 5 and len(errors) == 10
    elif "starter" in f.name:
        assert errors[0] == next(card["pick"] for card in cards if card["id"] == label)
    else:
        assert not errors, (f.name, errors)
    print(f.name, "different observations", len(errors), "first", errors[:1])
