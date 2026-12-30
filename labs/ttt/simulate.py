"""Run the pinned tic-tac-toe source files without invoking upstream shell scripts."""
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parent
VENDOR = ROOT / "vendor" / "ttt"
PIN = json.loads((ROOT / "source.json").read_bytes())
BUILD = ROOT / ".build"
RTL = "rtl/ttt_engine.sv"
DUT_TESTS = ("ttt_one_move_test", "ttt_directed_test", "ttt_random_test", "ttt_all_test")
NEGATIVE = "anti_diagonal_missed"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_sources():
    require(PIN["commit"] == "9ece07f4ea9d29547b73c478fb0d2c473f242120" and
            PIN["repo"] == "https://github.com/NnennaN123/uvm-tictactoe-verification"
            and PIN["license"] == "MIT" and len(PIN["files"]) == 18, "Source identity differs")
    for rel, sha in PIN["files"].items():
        path = (VENDOR / rel).resolve()
        require(VENDOR in path.parents and digest(path.read_bytes()) == sha, f"Modified source {rel}")


def mutations():
    # Read only the upstream table. Do not execute the script or edit the vendor tree.
    tree = ast.parse((VENDOR / "tools/mutate.py").read_text(encoding="utf8"))
    table, = [ast.literal_eval(s.value) for s in tree.body if isinstance(s, ast.Assign)
              and getattr(s.targets[0], "id", None) == "MUTANTS"]
    require(len(table) == len(set(r[0] for r in table)) == 9, "Expected 9 mutations")
    return {name: (old, new, nth) for name, old, new, nth in table}


def rtl_bytes(mode):
    original = (VENDOR / RTL).read_bytes()
    if mode == "clean":
        return original
    old, new, nth = mutations()[mode]
    old, new = old.encode(), new.encode()
    parts = original.split(old)
    require(0 < nth < len(parts) and old != new, f"Invalid mutation {mode}")
    return old.join(parts[:nth]) + new + old.join(parts[nth:])


def clean_paths(s, local):
    s = s.replace("\r", "")
    for path in (str(local), local.as_posix()):
        s = s.replace(path + "/", "").replace(path + "\\", "")
    # XSim sometimes renders paths with backslash escapes in UVM messages.
    s = re.sub(r'(?m)(^UVM_\w+ )\S*:.*?[/\\]xlnx_uvm_package\.sv\(', r'\1<uvm>/xlnx_uvm_package.sv(', s)
    s = re.sub(r'(?m)(^UVM_\w+ )\S*:.*?[/\\](ttt_pkg|hello_test)\.sv\(', r'\1tb/\2.sv(', s)
    s = re.sub(r'(?m)(?:[A-Za-z]:[/\\]|/proj/)[^"\r\n]*?[/\\]xlnx_uvm_package\.sv', r'<uvm>/xlnx_uvm_package.sv', s)
    s = re.sub(r'(?m)^Running: .+?[/\\]xelab\.exe ', 'Running: xelab ', s)
    return s.rstrip() + "\n"


def execute(mode):
    check_sources()
    BUILD.mkdir(exist_ok=True)
    rtl = rtl_bytes(mode)
    chunks = [f"COMMIT {PIN['commit']}\nMODE {mode}\nRTL SHA256 {digest(rtl)}\n"]
    env = os.environ.copy()
    env.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")
    with tempfile.TemporaryDirectory(dir=BUILD, prefix="sim-") as directory:
        temp = Path(directory)
        sources = (VENDOR / "filelist.f").read_text(encoding="ascii").splitlines()
        require(len(sources) == 6 and RTL in sources, "Unexpected file list")
        for rel in ["filelist.f", *sources]:
            require(rel in PIN["files"] and (temp / rel).resolve().is_relative_to(temp), "Unknown source")
            (temp / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(VENDOR / rel, temp / rel)
        if mode != "clean":
            (temp / RTL).write_bytes(rtl)
        for rel in ["filelist.f", *sources]:
            expected = digest(rtl) if rel == RTL else PIN["files"][rel]
            require(digest((temp / rel).read_bytes()) == expected, f"Copy differs: {rel}")

        def command(tool, *args):
            binary = shutil.which(tool)
            require(binary, f"Missing {tool}. Add Vivado bin to PATH.")
            p = subprocess.run([binary, *args], cwd=temp, env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=160)
            text = clean_paths(p.stdout.decode("utf8", "backslashreplace"), temp)
            chunks.extend(["$ " + " ".join((tool, *args)) + "\n", text, f"EXIT {tool} {p.returncode}\n"])
            require(p.returncode == 0, f"{tool} failed: {text[-1300:]}")

        command("xvlog", "-sv", "-L", "uvm", "-f", "filelist.f")
        groups = [("ttt_top", DUT_TESTS if mode == "clean" else DUT_TESTS[1:3])]
        if mode == "clean":
            groups += [("ttt_sanity", ("ttt_sanity",)), ("tb_top", ("hello_test",))]
        for top, tests in groups:
            command("xelab", "-L", "uvm", top, "-s", "sim_snap", "-mt", "4")
            for test in tests:
                chunks.append(f"### CASE {test}\n")
                if test == "ttt_sanity":
                    command("xsim", "sim_snap", "-R")
                else:
                    # Preserve the literal '=' through the Windows .bat layer.
                    args = f"-testplusarg UVM_TESTNAME={test}\n"
                    (temp / "test.args").write_bytes(args.encode("ascii"))
                    chunks.append("test.args " + args)
                    command("xsim", "sim_snap", "-R", "-f", "test.args")
                chunks.append(f"### END {test}\n")
    return "".join(chunks)
