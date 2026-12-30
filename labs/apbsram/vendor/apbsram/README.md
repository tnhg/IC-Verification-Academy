\# APB Register Block and SRAM Controller: Verification



!\[Simulation](https://github.com/avanikumar/apb-uvm-verification/actions/workflows/sim.yml/badge.svg)



A small APB3 slave (control/status registers plus a 1024 x 32 SRAM controller), built as a verification project. The aim is not the design itself but how it is verified: a self-checking testbench, a deliberate bug-injection study of the testbench, and automated regression in continuous integration.



\## Design



\- `rtl/apb\_regs.sv`: APB3 register block (CTRL, STATUS, ADDR, WDATA, RDATA, ID) with write-1-to-clear status bits and PSLVERR on illegal accesses

\- `rtl/sram\_ctrl.sv`: 1024 x 32 memory with a fixed 3-cycle operation latency

\- `rtl/apb\_top.sv`: top level that connects the two



The register map and every behavioural rule are in \[docs/spec.md](docs/spec.md).



\## Verification so far



\- \*\*Directed self-checking testbench\*\* (`tb/apb\_tb.sv`, SystemVerilog, Icarus Verilog). It covers:

&#x20; - reset values and read/write of every register

&#x20; - exact BUSY duration (3 cycles) and operation results

&#x20; - START refused when EN=0 or BUSY=1, including EN and START written together

&#x20; - writes ignored while BUSY

&#x20; - write-1-to-clear behaviour, and set-wins-over-clear in the same cycle

&#x20; - PSLVERR and zero read data on illegal or aliased addresses and on writes to read-only registers

&#x20; - 60 random write operations read back twice against a software model (reads must not change memory)

&#x20; - reset in the middle of an operation

\- \*\*Bug-injection check\*\* (`scripts/break\_apb.sh`): the RTL is broken in 22 different ways, one at a time, and the testbench must fail each time. \*\*All 22 are detected.\*\*

\- \*\*Continuous integration\*\*: both of the above run on every push in GitHub Actions.



\## What the bug injection found



Writing the bug-injection check showed gaps in the first version of the testbench. Several injected bugs initially went undetected:



\- the BUSY bit was never checked as 1

\- DONE set and cleared in the same cycle was untested

\- START written together with EN was untested

\- clearing ERR alone (leaving DONE set) was untested

\- high addresses that alias onto lower registers were untested

\- a read operation that overwrites memory was invisible when each address was read only once



A test was added for each, and all injected bugs are now caught. Two other candidate bugs have no observable effect on the design's behaviour (the register block and the SRAM controller each refuse a second START while busy) and are not counted.



\## How to run



```bash

mkdir -p sim

iverilog -g2012 -o sim/apb\_tb.vvp rtl/\*.sv tb/apb\_tb.sv

vvp sim/apb\_tb.vvp          # prints ALL TESTS PASSED

bash scripts/break\_apb.sh   # prints ALL BUGS CAUGHT

```



Requires Icarus Verilog 12.



\## Planned (not yet implemented)



Nothing below exists in this repository yet. It will be added, and results reported, only once it runs and passes.



\- Constrained-random testing against a reference model, with a Python seed-regression runner and X checks on the outputs

\- Synthesis with Yosys and gate-level simulation of the same testbench

\- SystemVerilog assertions and, optionally, formal checks

\- A Python register-spec generator

\- A UVM environment with functional and code coverage



\## Limitations



\- Simulation only: not synthesised and not run on an FPGA

\- PREADY is always 1 (no wait states); APB3 only, no PSTRB

\- The testbench is directed; there is no coverage measurement yet



\## Author



Avani Kumar, B.Tech Electronics and Communication Engineering, Gujarat Technological University.



\## License



MIT

