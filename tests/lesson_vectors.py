"""Reproduce the stim-vectors lesson and its one-value edit with the unmodified RAM."""
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RUN = ROOT / '.runs' / 'lesson-vectors'
RUN.mkdir(parents=True, exist_ok=True)
RTL = ROOT / "labs/peripheral/vendor/ram/rtl/simple_dual_port_ram.sv"
SHA = "782356e75f0ec6aa3ef43ec052f0a7868310ecc6fbd78e41c652f434247ae2c1"
assert hashlib.sha256(RTL.read_bytes()).hexdigest() == SHA
lessons = json.loads((ROOT/"content/lessons.json").read_text("utf-8"))
snippet, = [l["code"] for ch in lessons for l in ch["lessons"] if l["id"] == "stim-vectors"]

header = """`timescale 1ns/1ps
module snippet_tb;
  logic clk, we;
  logic [2:0] wa, ra;
  logic [7:0] wd;
  wire [7:0] rd, alias_rd, forced_rd, mask_rd;
  int cycles = 0;
  localparam bit [7:0] SECOND = @SECOND@;

  // Four unchanged RTL instances. Only the three control paths alter their pin inputs.
  simple_dual_port_ram dut(clk, we, wa, wd, ra, rd);
  simple_dual_port_ram alias_dut(clk, we, {1'b0,wa[1:0]}, wd, {1'b0,ra[1:0]}, alias_rd);
  simple_dual_port_ram forced_dut(clk, 1'b1, wa, wd, ra, forced_rd);
  simple_dual_port_ram mask_dut(clk, we, wa, wd & 8'hfe, ra, mask_rd);

  task automatic clear_ram();
    clk = 0; we = 1; wd = 0; ra = 0;
    for (int address=0; address<8; address++) begin
      wa = address;
      #5 clk = 1;
      #1 if (dut.memory[address] !== 8'd0) $fatal(1, "clear failed");
      #4 clk = 0;
    end
    if ($time != 80 || clk !== 0) $fatal(1, "initial timing");
    $display("CLEAR t=%0d addresses=0..7 verified clk=%b", $time, clk);
  endtask

  // The check is independent of the queue being tested.
  always @(posedge clk) begin
    cycles++;
    #1;
    if (cycles >= 9) begin
      $display("CHECK t=%0d we=%0d wa=%0d wd=%0d ra=%0d normal=%0d alias=%0d forced=%0d masked=%0d",
               $time, we, wa, wd, ra, rd, alias_rd, forced_rd, mask_rd);
      if (cycles == 9) begin
        if ($time != 86 || {we,wa,wd,ra} !== {1'b1,3'd4,8'd3,3'd0} ||
            {rd,alias_rd,forced_rd,mask_rd} !== {8'd0,8'd3,8'd0,8'd0})
          $fatal(1, "beat 1 mismatch");
      end else if (cycles == 10) begin
        if ($time != 96 || {we,wa,wd,ra} !== {1'b0,3'd4,SECOND,3'd4} ||
            {rd,alias_rd,forced_rd,mask_rd} !== {8'd3,8'd3,SECOND,8'd2})
          $fatal(1, "beat 2 mismatch");
      end else $fatal(1, "unexpected cycle");
    end
  end

  // The only insertion inside the original snippet is the call to clear_ram().
"""
footer = """

  initial begin
    #101;
    if (cycles != 10 || clk !== 0 || dut.memory[4] !== 8'd3)
      $fatal(1, "final contents/timing");
    $display("PASS stim-vectors second_wd=%0d total_edges=%0d", SECOND, cycles);
    $finish;
  end
endmodule
"""


def verify(second):
    title = "lesson" if second == 2 else "exercise"
    assert snippet.count("initial begin") == 1
    code = snippet.replace("initial begin", "initial begin\n  clear_ram();")
    if second != 2:
        assert code.count("wd:2") == 1
        code = code.replace("wd:2", "wd:3")
    source = header.replace("@SECOND@", str(second)) + code + footer
    path = RUN / (title+".sv")
    path.write_bytes(source.encode("utf-8"))
    env = os.environ.copy()
    env.setdefault("PROCESSOR_ARCHITECTURE", "AMD64")
    with tempfile.TemporaryDirectory(dir=RUN) as tmp, (RUN/(title+".log")).open("w", encoding="utf-8") as log:
        print("source", RTL, SHA, file=log)
        print("snippet_sha256", hashlib.sha256(snippet.encode("utf-8")).hexdigest(), file=log)
        for tool, *args in (("xvlog", "-sv", str(RTL), str(path)),
                            ("xelab", "-timescale", "1ns/1ps", "-mt", "off", "snippet_tb", "-s", "sim"),
                            ("xsim", "sim", "-runall")):
            print("$", tool, *args, file=log)
            p = subprocess.run([shutil.which(tool), *args], env=env, cwd=tmp, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=90)
            output = p.stdout.decode("utf-8", "backslashreplace").replace("\r", "")
            print(output, file=log, flush=True)
            assert p.returncode == 0 and not re.search(r"^(?:ERROR|CRITICAL WARNING|Fatal):", output, re.M), output
        lines = [s for s in output.splitlines() if s.startswith(("CLEAR ", "beat=", "CHECK ", "PASS "))]
        print("\n".join(lines), flush=True)
        assert [s for s in lines if s.startswith("beat=")] == ["beat=1 rd=0", "beat=2 rd=3"]
        assert len(lines) == 6 and lines[-1] == f"PASS stim-vectors second_wd={second} total_edges=10"


if __name__ == "__main__":
    verify(2)
    verify(3)
