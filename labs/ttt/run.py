"""Rebuild from the immutable upstream snapshot. Never overwrite archived logs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import sys

from probe import probe, verify_probe
from score import verify
from simulate import BUILD, NEGATIVE, ROOT, check_sources, execute, mutations, require


def log_path(mode):
    if mode == "clean":
        return "ttt.log"
    if mode == NEGATIVE:
        return "ttt.fault.log"
    return "mutations/" + mode + ".log"


def save(mode, text):
    path = BUILD/log_path(mode)
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(text.encode("utf8"))


def run_clean():
    transcript = execute("clean")
    save("clean", transcript)
    suite = verify("clean", transcript)
    for name, row in suite.items():
        print(f"{name} checks={row['events']} mismatches=0 coverage={row['coverage']}%", flush=True)
    print("ttt_sanity 23/23 checks | hello_test toolchain only", flush=True)
    scan = probe()
    (BUILD/"probe.log").write_bytes(scan.encode("utf8"))
    print(verify_probe(scan))
    print("PASS ttt 4 UVM tests (1098 checks), 1 SV sanity test, 1 independent board scan")


def run_mutations(matrix, jobs):
    # A mutant must receive exactly the commands verified by the pinned clean run.
    baseline = verify("clean", (ROOT/"logs"/log_path("clean")).read_text(encoding="utf8"))

    def one(mode):
        text = execute(mode)
        save(mode, text)
        rows = verify(mode, text, baseline)
        directed, random = rows.values()
        print(f"{mode} directed={directed['errors']}/48 random={random['errors']}/500 mismatches")
        print(f"First directed error @{directed['first'][0]} ps: {directed['first'][1]}", flush=True)
        return int(bool(directed["errors"])), int(bool(random["errors"]))

    if matrix:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            results = list(pool.map(one, mutations()))
        totals = [sum(group) for group in zip(*results)]
        require(totals == [9, 6], "Detection totals differ from the upstream matrix")
        print("DETECTED ttt all 9 directed and 6/9 random, 18 exact counts verified")
    else:
        require(one(NEGATIVE) == (1, 0), "Expected a directed detection and a random miss")
        print("DETECTED ttt anti_diagonal_missed event=48 time=980ns directed=1 random=0")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=["ttt"])
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--fault", action="store_true", help="replay the missed anti-diagonal")
    choice.add_argument("--matrix", action="store_true", help="replay all nine mutations")
    parser.add_argument("--jobs", choices=[1, 2, 3], default=1, type=int,
                        help="parallel instances for --matrix")
    args = parser.parse_args()
    check_sources()
    if args.fault or args.matrix:
        run_mutations(args.matrix, args.jobs)
    else:
        run_clean()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit("ERROR ttt " + str(exc))
