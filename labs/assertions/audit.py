"""Check archived SVA runs and challenge the log verifier without Vivado."""
import re

from run import ROOT, cases, require, verify


def challenge(e, fault, log):
    changes = [
        ("missing sample", r"^SAMPLE .*$", ""),
        ("incorrect action", r"^HIT ", "VIOLATION "),
        ("wrong assertion", r"^HIT \w+", "HIT ap_other"),
        ("incorrect start time", r"Started: \d+", "Started: 0"),
        ("unexpected warning", r"^MODE ", "WARNING: Unsupported property\nMODE "),
        ("failed tools", r"^EXIT 0$", "EXIT 1"),
        ("stale source", r"^SHA256 [0-9a-f]+", "SHA256 0"),
        ("no normal finish", r"^\$finish .*$", ""),
    ]
    if fault:
        changes.extend([
            ("fault not enabled", r"-testplusarg FAULT ", ""),
            ("missing failure", r"^VIOLATION .*$", ""),
            ("wrong failure edge", r"^VIOLATION \w+ cycle=\d+", f"VIOLATION {e['label']} cycle=0"),
        ])
    for reason, pattern, replacement in changes:
        modified, edits = re.subn(pattern, replacement, log, count=1, flags=re.M)
        require(edits == 1 and modified != log, "Challenge did not apply: " + reason)
        try:
            verify(e, fault, modified)
        except ValueError:
            continue
        raise ValueError("Accepted bad evidence: " + reason)
    return len(changes)


def main():
    runs = checks = violations = rejected = 0
    for e in cases():
        for fault in (False, True):
            path = ROOT / e["faultLog" if fault else "log"]
            log = path.read_text(encoding="utf-8")
            actions = verify(e, fault, log)
            checks += len(actions)
            violations += sum(a.startswith("VIOLATION ") for a in actions)
            runs += 1
            rejected += challenge(e, fault, log)
        print(f"PASS {e['id']} {e['label']} first violation at cycle {e['failCycle']}")
    print(f"PASS assertions: {runs} logs, {checks} completed checks, {violations} intended "
          f"violations, {rejected} invalid transcripts rejected")


if __name__ == "__main__":
    main()
