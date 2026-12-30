#!/usr/bin/env python3
"""Run the constrained-random testbench for many seeds and summarise the results.

Usage: python3 scripts/run_random.py [--seeds 200] [--n 3000] [--rtl-dir rtl] [--stop-on-fail] [--quiet]
Exit status is 0 only if every seed passes.
"""
import argparse
import glob
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=200, help="number of seeds (1..N)")
    ap.add_argument("--n", type=int, default=3000, help="APB transfers per seed")
    ap.add_argument("--rtl-dir", default="rtl", help="folder holding the .sv design files")
    ap.add_argument("--stop-on-fail", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    rtl_dir = args.rtl_dir if os.path.isabs(args.rtl_dir) else os.path.join(ROOT, args.rtl_dir)
    sim_dir = os.path.join(ROOT, "sim")
    os.makedirs(sim_dir, exist_ok=True)
    rtl = sorted(glob.glob(os.path.join(rtl_dir, "*.sv")))
    out = os.path.join(sim_dir, "apb_rand_%d.vvp" % os.getpid())
    tb = os.path.join(ROOT, "tb", "apb_rand_tb.sv")

    comp = subprocess.run(["iverilog", "-g2012", "-o", out] + rtl + [tb],
                          capture_output=True, text=True)
    if comp.returncode != 0:
        print("COMPILE ERROR")
        print(comp.stderr)
        return 2

    passed = 0
    failed = []
    checks = 0
    totals = {}
    try:
        for seed in range(1, args.seeds + 1):
            run = subprocess.run(["vvp", out, "+seed=%d" % seed, "+n=%d" % args.n],
                                 capture_output=True, text=True, timeout=300)
            text = run.stdout
            m = re.search(r"RESULT: PASS seed=\d+ checks=(\d+)", text)
            if m:
                passed += 1
                checks += int(m.group(1))
                ev = re.search(r"EVENTS (.*)", text)
                if ev:
                    for kv in ev.group(1).split():
                        k, v = kv.split("=")
                        totals[k] = totals.get(k, 0) + int(v)
            else:
                failed.append(seed)
                if not args.quiet:
                    fails = [l for l in text.splitlines() if l.startswith("FAIL") or "RESULT" in l]
                    print("seed %d FAILED: %s" % (seed, "; ".join(fails[:3])))
                if args.stop_on_fail:
                    break
    finally:
        if os.path.exists(out):
            os.remove(out)

    if not args.quiet:
        print("%d of %d seeds passed, %d checks" % (passed, args.seeds, checks))
        if totals:
            print("events (summed over passing seeds): " +
                  ", ".join("%s=%d" % kv for kv in totals.items()))
    if failed:
        if not args.quiet:
            print("RANDOM REGRESSION FAILED (seeds: %s)" % ", ".join(map(str, failed[:10])))
        return 1
    if not args.quiet:
        print("RANDOM REGRESSION PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
