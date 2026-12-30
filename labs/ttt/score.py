"""Independent, log-driven board model and coverage calculator."""
from collections import Counter
from itertools import chain
import re

from simulate import DUT_TESTS, PIN, VENDOR, digest, mutations, require, rtl_bytes


EXPECTED = dict(zip(DUT_TESTS, [2, 48, 500, 548]))
CLEAN_COVERAGE = dict(zip(DUT_TESTS, ["28.0", "95.6", "91.7", "100.0"]))
DIRECTED = list(chain.from_iterable([(0, 1), *((pos, 0) for pos in episode)] for episode in (
    (0, 3, 1, 4, 2, 5), (0, 3, 1, 4, 8, 5, 6), (0, 1, 4, 2, 8),
    (0, 1, 2, 4, 3, 5, 7, 6, 8, 0), (4, 4, 9, 15, 0), (4,), (4,), (2, 0, 4, 1, 6)
)))
FIELDS = ("board_x", "board_o", "turn", "winner", "game_over", "illegal")
MON = re.compile(r"^UVM_INFO .*? @ (\d+): uvm_test_top\.env\.agt\.mon \[MON\] "
                 r"(pos=(\d+) new_game=([01]) \| x=([01]{9}) o=([01]{9}) "
                 r"turn=([01]) over=([01]) illegal=([01]) winner=([0-3]))$", re.M)
DRV = re.compile(r"^UVM_INFO .*? @ (\d+): uvm_test_top\.env\.agt\.drv \[DRV\] "
                 r"move (\d+) new_game=([01])$", re.M)


class Board:
    """Numbers 0..8 map to rows and columns. Piece 1 is X and 2 is O."""
    def __init__(self):
        self.cells = [0] * 9
        self.piece = 1
        self.winner = 0

    def step(self, pos, restart):
        illegal = False
        if restart:
            self.__init__()
        elif self.winner or pos > 8 or self.cells[pos]:
            illegal = True
        else:
            self.cells[pos] = self.piece
            rows = [self.cells[i:i+3] for i in range(0, 9, 3)]
            lines = [*rows, *zip(*rows), self.cells[::4], self.cells[2:7:2]]
            if any(all(mark == self.piece for mark in line) for line in lines):
                self.winner = self.piece
            elif all(self.cells):
                self.winner = 3
            else:
                self.piece = 3 - self.piece

        def bitmap(piece):
            return "".join("1" if x == piece else "0" for x in reversed(self.cells))
        return (bitmap(1), bitmap(2), str(self.piece - 1), str(self.winner),
                str(int(bool(self.winner))), str(int(illegal)))


def upstream_counts():
    """The original table counts mismatched events, not individual fields."""
    doc = (VENDOR / "docs/MUTATION.md").read_text(encoding="utf8")
    result = {}
    for row in doc.splitlines():
        if not row.startswith("| "):
            continue
        name, a, b = [s.strip() for s in row.strip("|").split("|")]
        if name in mutations():
            result[name] = [0 if x == "MISSED" else int(re.fullmatch(r"caught \((\d+)\)", x)[1])
                            for x in (a, b)]
    require(list(result) == list(mutations()), "Missing upstream outcomes")
    return result


def verify_case(label, name, body, errors):
    def exactly(pattern, values, why):
        require(re.findall(pattern, body, re.M) == values, f"{label} {why}")

    exactly(r"^EXIT xsim (\d+)$", ["0"], "bad simulator exit")
    require(body.count("$finish called at time") == 1, f"{label} missing finish")
    if name == "ttt_sanity":
        exactly(r"^sanity: (.+)$", ["23/23 checks passed"], "sanity test incomplete")
        require("FAIL:" not in body, "Sanity failure")
        return
    exactly(r"^\S+ @ 0: reporter \[RNTST\] Running test (\w+)\.\.\.$", [name], "wrong test")
    exactly(r"^test.args -testplusarg UVM_TESTNAME=(\w+)$", [name], "missing plusarg")
    exactly(r"^UVM_(WARNING|ERROR|FATAL)\s*:\s*(\d+)$",
            [("WARNING", "0"), ("ERROR", str(errors)), ("FATAL", "0")], "UVM severity mismatch")
    require(len(re.findall(r"^UVM_(?:WARNING|ERROR|FATAL)\s", body, re.M)) == errors + 3,
            f"{label} unexpected failure")
    require(body.count("[TEST_DONE] 'run' phase is ready") == 1, f"{label} absent end phase")
    if name == "hello_test":
        require(body.count("[HELLO] UVM is running") == 1, "Missing toolchain sentinel")
        return
    n = EXPECTED[name]
    exactly(r"^\[DRV\]\s+(\d+)$", [str(n)], "DRV count")
    exactly(r"^\[MON\]\s+(\d+)$", [str(n)], "MON count")
    exactly(r"^\[SCB\]\s+(\d+)$", [str(errors + 1)], "SCB count")
    exactly(r"\[SCB\] (.+ checks, .+ mismatches)$", [f"{n} checks, {errors} mismatches"], "SCB totals")
    exactly(r"^\$finish called at time : (\d+) ns", [str(n*20 + 120)], "wrong end time")
    inputs, events = DRV.findall(body), MON.findall(body)
    require(len(inputs) == len(events) == n == body.count(" [MON] ") == body.count(" [DRV] "),
            f"{label} missing or malformed transaction")
    board, stimulus, expected_errors = Board(), [], []
    bins = [set() for _ in range(6)]
    tally = Counter()
    for i, ((start, driven_pos, driven_ng), event) in enumerate(zip(inputs, events)):
        time, desc, pos, ng, x, o, turn, over, illegal, winner = event
        require((driven_pos, driven_ng) == (pos, ng) and int(pos) < 16, f"{label} command {i+1}")
        require(int(start) == (25000 if not i else 20000 * (i + 1)) and int(time) == 20000 * (i + 2),
                f"{label} transaction timing {i+1}")
        stimulus.append((int(pos), int(ng)))
        wanted = board.step(int(pos), int(ng))
        got = x, o, turn, winner, over, illegal
        differences = "".join(f" {field} got {value} exp {want};"
                              for field, value, want in zip(FIELDS, got, wanted) if value != want)
        if differences:
            expected_errors.append((time, "mismatch on " + desc + " ->" + differences))
        # Recreate the six equally weighted coverage points from monitor output.
        bins[1].add(ng)
        bins[2].add(winner)
        bins[3].add(illegal)
        if ng == "0":
            p = min(int(pos), 9)
            bins[0].add(p)
            if p != 9 or illegal != "0":
                bins[4].add((p, illegal))
            bins[5].add((winner, illegal))
            tally[(int(winner), int(illegal))] += 1

    require(len(expected_errors) == errors, f"{label} model found {len(expected_errors)} mismatches")
    exactly(r"^UVM_ERROR .*? @ (\d+): uvm_test_top\.env\.scb \[SCB\] (.*)$", expected_errors,
            "diagnostics differ from independent model")
    if name in ("ttt_directed_test", "ttt_all_test"):
        require(stimulus[:48] == DIRECTED, "Wrong directed input order")
    if name == "ttt_one_move_test":
        require(stimulus == [(4, 0), (0, 0)], "Wrong first two moves")
    exactly(r"\[COV\] winner=(\d)  ok=(\d+)  illegal=(\d+)$",
            [(str(i), str(tally[(i, 0)]), str(tally[(i, 1)])) for i in range(4)], "coverage tally")
    ratio = sum(len(values)/size for values, size in zip(bins, (10, 2, 4, 2, 19, 8))) / 6
    coverage = f"{100*ratio:.1f}"
    # The upstream x_pos_ill cross has no explicit restart guard. XSim reports
    # one more hit than a moves-only recount when square 8 is rejected. Keep
    # BOTH observations and verify the discrepancy, never replace the tool value.
    tool = coverage
    if label.startswith("square_8_rejected/"):
        moves, tool = {"ttt_directed_test": ("78.1", "78.9"),
                       "ttt_random_test": ("90.8", "91.7")}[name]
        require(coverage == moves, "Unexpected cross coverage in the negative control")
    exactly(r"\[COV\] functional coverage (\d+\.\d)%$", [tool], "wrong functional coverage")
    return dict(test=name, events=n, errors=errors, coverage=coverage, tool=tool, stimulus=stimulus,
                first=expected_errors[0] if expected_errors else None)


def verify(mode, text, baseline=None):
    require(text.startswith(f"COMMIT {PIN['commit']}\nMODE {mode}\nRTL SHA256 {digest(rtl_bytes(mode))}\n"),
            "Wrong source or mutation")
    require(not re.search(r"(?mi)^(?:ERROR|FATAL|Error|Fatal|FAIL|CRITICAL WARNING):|^WARNING:(?! \[XSIM 43-4468\])", text),
            "Unexpected tool diagnostic")
    groups = ["ttt_top", "ttt_sanity", "tb_top"] if mode == "clean" else ["ttt_top"]
    require("WARNIN<" not in text, "Truncated warning")
    tests = list(DUT_TESTS) + ["ttt_sanity", "hello_test"] if mode == "clean" else list(DUT_TESTS[1:3])
    require(re.findall(r"^EXIT xvlog (\d+)$", text, re.M) == ["0"] and
            re.findall(r"^EXIT xelab (\d+)$", text, re.M) == ["0"] * len(groups) and
            text.count("Built simulation snapshot sim_snap") == len(groups) and
            re.findall(r"^\$ xelab -L uvm (\w+) ", text, re.M) == groups, "Compile/elaboration missing")
    chunks = re.findall(r"^### CASE (\w+)\n(.*?)^### END \1$", text, re.S | re.M)
    require([name for name, _ in chunks] == tests and text.count("### CASE ") == text.count("### END ") == len(tests),
            "Wrong case matrix")
    need = [0] * len(tests) if mode == "clean" else upstream_counts()[mode]
    result = {}
    for (name, body), errors in zip(chunks, need):
        row = verify_case(f"{mode}/{name}", name, body, errors)
        if not row:
            continue
        if mode == "clean":
            require(row["coverage"] == CLEAN_COVERAGE[name], f"Unexpected clean coverage for {name}")
        elif baseline:
            require(baseline[name]["stimulus"] == row["stimulus"], f"Different stimulus: {mode}/{name}")
        result[name] = row
    return result


def monitor_log(text, name):
    body = text.split("### CASE " + name + "\n")[1].split("### END " + name)[0]
    return "".join(match.group(0) + "\n" for match in MON.finditer(body))
