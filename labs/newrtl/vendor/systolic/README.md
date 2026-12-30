![systolic-mm-accelerator](diagrams/banner.svg)

![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)
![HDL: Verilog](https://img.shields.io/badge/HDL-Verilog-blue.svg)
![Format: Q8.8](https://img.shields.io/badge/format-Q8.8-6f42c1.svg)
![Bus: AXI4-Stream](https://img.shields.io/badge/bus-AXI4--Stream-555.svg)

# systolic-mm-accelerator

A 4x4 weight-stationary systolic array in Verilog: sixteen processing elements,
each one MAC unit holding a fixed weight, with activations streaming west to east
while partial sums accumulate north to south. Fixed point rather than floating
point, so every PE is a plain multiply-add with no exponent handling.

## At a glance

| | |
|---|---|
| Tests | 3/3 directed Verilog testbenches, 54 checks, plus 3/3 cocotb suites |
| Methodology | directed Verilog, then cocotb over the real AXI4-Stream interfaces |
| Checking | bit-exact against `model/golden_model.py` |
| Stimulus | directed plus 30 seeded random trials, one suite biased toward saturation |
| Bugs found | 2, both in test code rather than the RTL |
| Format | Q8.8 fixed point, 16-bit signed |
| Latency | 11 cycles: 4 weight load plus 2N-1 = 7 fill and drain |
| Coverage | none collected; no assertions, no covergroups |
| Toolchain | Icarus Verilog 13.0, Python 3.12.14, cocotb 2.0.1 |

```
$ make -C sim sim
cd .. && iverilog -o sim/tb_pe.vvp rtl/pe.v tb/tb_pe.v && vvp sim/tb_pe.vvp
PE TB: PASS (9 checks)
tb/tb_pe.v:102: $finish called at 71000 (1ps)
cd .. && iverilog -o sim/tb_pe_array.vvp rtl/pe.v rtl/pe_array.v tb/tb_pe_array.v && vvp sim/tb_pe_array.vvp
PE_ARRAY TB: PASS (11 checks)
tb/tb_pe_array.v:143: $finish called at 131000 (1ps)
cd .. && iverilog -o sim/tb_systolic_array.vvp rtl/pe.v rtl/pe_array.v rtl/systolic_array.v tb/tb_systolic_array.v && vvp sim/tb_systolic_array.vvp
SYSTOLIC_ARRAY TB: PASS (34 checks)
tb/tb_systolic_array.v:244: $finish called at 300000 (1ps)
```

```
$ .venv/bin/python cocotb/run_tests.py
...
  5610.00ns INFO     cocotb.systolic_array              randomized_saturating: PASS (10/10 trials, all bit-exact)
** TEST                                            STATUS  SIM TIME (ns)  REAL TIME (s)  RATIO (ns/s) **
** test_systolic_array.directed_identity_adjacent   PASS         160.00           0.00      58092.85  **
** test_systolic_array.randomized_matmul            PASS        3750.00           0.07      55698.29  **
** test_systolic_array.randomized_saturating        PASS        1700.00           0.02      89108.91  **
** TESTS=3 PASS=3 FAIL=0 SKIP=0                                 5610.00           0.09      61540.13  **
```

## Why this is hard

A systolic array is a machine built out of timing. Sixteen PEs each hold one number
and do one multiply-add, and none of them knows anything about the matrix being
computed. Correctness comes entirely from data arriving at the right PE on the
right cycle.

Which means the interesting failure mode is not a wrong multiply. It is a value
arriving one cycle early. The N terms that make up a single output element are
computed by N different PEs at N different times, and they have to meet at the same
accumulation point already correctly summed. Skew the inputs wrong and every answer
is wrong in a way that still looks like arithmetic.

Two more things have to be true and neither is obvious. Intermediate sums must not
overflow, in an array where nothing checks for overflow. And a full pipeline has to
be able to stop, mid-computation, without losing a cycle's worth of in-flight data,
because AXI4-Stream lets the consumer say no at any moment.

## How it works

```mermaid
flowchart LR
  wt["s_axis_weight<br/>AXI4-Stream"] --> fsm["control FSM<br/>S_LOAD then S_STREAM"]
  act["s_axis_act<br/>AXI4-Stream"] --> skew["skew buffers<br/>row i delayed i cycles"]
  fsm --> arr["pe_array<br/>4x4 PEs"]
  skew --> arr
  arr --> desk["deskew buffers<br/>column j delayed N-1-j"]
  desk --> q["quantize<br/>round then saturate"]
  q --> res["m_axis_result"]
  res -->|"tready low"| pe_en["pipe_en = 0<br/>whole design holds"]
  pe_en --> arr

  classDef input fill:#bfdbfe,stroke:#64748b,stroke-width:1px,color:#1a1a1a
  classDef process fill:#c7d2fe,stroke:#64748b,stroke-width:1px,color:#1a1a1a
  classDef storage fill:#99f6e4,stroke:#64748b,stroke-width:1px,color:#1a1a1a
  classDef risk fill:#fecaca,stroke:#64748b,stroke-width:1px,color:#1a1a1a
  classDef external fill:#fde68a,stroke:#64748b,stroke-width:1px,color:#1a1a1a

  class wt,act external
  class fsm,skew,desk input
  class arr process
  class q risk
  class res storage
  class pe_en risk

  linkStyle 6 stroke:#d97706,stroke-width:2px
```

Yellow is the AXI boundary, blue is timing alignment, indigo is the array itself,
red is where a value can be lost -- quantization, and the backpressure path in
orange that freezes everything at once.

![Systolic array data flow](diagrams/array_dataflow.svg)

Weight-stationary, because the alternative means reloading a 4x4 grid of weights
for every activation row, when reusing a loaded weight across many activations is
the entire point. Fixed point, because that makes every PE a plain multiply-add
with no exponent logic, which is most of why a systolic array is cheap per PE.

### The PE

`rtl/pe.v` is one weight register and one MAC, with two phases selected by
`weight_load`.

With `weight_load=1` it captures `weight_shift_in` into the local register every
cycle and forwards the same value south to `weight_shift_out`, acting as a one-deep
stage in a vertical shift register.

With `weight_load=0` it streams: `psum_out <= psum_in + (act_in * weight_reg)` and
`act_out <= act_in`, both registered, one cycle of latency in either direction.

`pipe_en` is a clock enable rather than clock gating. When it is low every register
in the PE, and at the top level every register in the design, holds its value.

### Weight load, and why the rows go in backwards

Every PE re-latches `weight_shift_in` every cycle the chain runs, for exactly N
cycles, then stops. So PE row 0 ends up holding whatever was on the input line on
the *last* load cycle, row 1 holds what was there one cycle before that, and row `i`
holds the value from `N-1-i` cycles before the end.

```text
 load cycle:      0        1        2        3
 presented:    W[3][*]  W[2][*]  W[1][*]  W[0][*]

 after the last cycle, each row holds:
   PE row 0  <- W[0][*]   (latched on cycle 3, the last one)
   PE row 1  <- W[1][*]   (one shift stage behind)
   PE row 2  <- W[2][*]
   PE row 3  <- W[3][*]
```

For row `i` to end up with `W[i][col]`, the controller has to present row `N-1`
first and row 0 last. Backwards from what you would guess, and worth getting right
in isolation: `tb_pe_array.v` presents a diagonal weight matrix in reverse row order
and checks every PE's captured weight individually before anything streams.

## Numeric format

Q8.8: 16-bit signed two's complement, 8 integer bits including the sign, 8
fractional. `value = raw16 / 256`, range `[-128.0, 127.99609375]`, resolution
`2^-8`, about 0.0039. Used for activations, weights and the final output.

Three stages, three widths, each chosen for a reason:

```text
 stage          width   format    why
 ------------   -----   -------   ---------------------------------
 operands        16     Q8.8      the interface format
 multiply        32     Q16.16    exact; nothing to round yet
 accumulate      34     Q18.16    2 extra integer bits for depth 4
 quantize        16     Q8.8      round once, saturate once, at the
                                  array's south edge
```

**Multiply** is an exact 16x16 signed product. No rounding, because there is nothing
to round.

**Accumulate** widens to 34 bits. Two extra integer bits, because the worst case is
four full-magnitude products and `ceil(log2(4)) = 2`. No saturation is needed inside
the array: the extra bits make overflow impossible for this depth by construction
rather than by checking.

**Quantize** happens once, at the south edge, not per PE: round half away from zero
back to Q8.8, then saturate to `[-128, 127.996]` if the true sum is out of range.
Saturating rather than wrapping, because wraparound turns a too-large result into an
essentially random small one. Quantizing at the boundary keeps interior partial sums
exact the whole way down a column.

`quantize()` in `rtl/systolic_array.v` carries a comment about a narrow-literal trap
that shaped how the thresholds are written: `16'sd32768` does not fit a 16-bit
signed literal, silently wraps to -32768, and would have flipped the low saturation
threshold to +32768. The constants are declared at full 34-bit width specifically to
avoid it.

## Pipeline timing

![Pipeline fill, cycle by cycle](diagrams/pipeline_timing.svg)

For an N x N array, activation row `m`'s element `A[m][i]` enters PE row `i` at
cycle `m+i`, which is the skew. It reaches PE `[i][j]` `j` hops later at `m+i+j`,
gets folded into the partial sum, and that sum is visible one cycle later at
`m+i+j+1`. It then has `N-1-i` more rows to travel down column `j`, landing at the
bottom at `m+i+j+1+(N-1-i) = m+j+N`.

The `i` term cancels. Every row's contribution to column `j` arrives at the same
cycle regardless of which row produced it, and that cancellation is the entire point
of the skew.

Column `j`'s raw output is at `m+j+N`, and deskew adds `N-1-j` more so every column
lines up at the slowest column's timing: `m + (N-1) + N = m + 2N - 1`. For this 4x4
array that is **7 cycles** from an activation row being consumed to its deskewed
result being valid, plus the 4-cycle weight load, so **11 cycles** from reset to the
first valid output.

That is not left on paper. `tb_systolic_array.v` records the cycle a beat is
actually consumed and the cycle its output becomes valid, and asserts the difference
is exactly `2N-1`, rather than checking a hand-typed constant that could drift from
the RTL.

## Backpressure

One `pipe_en` gates every register in the design: skew buffers, the PE array,
deskew buffers, and a shift register tracking which cycles carried real data through
to `m_axis_result_tvalid` and `tlast`. It is 1 every cycle except when a valid
result is waiting on `m_axis_result_tready`.

A cycle with no new activation data pushes a bubble through, marked invalid by the
tracking shift register and producing no output beat. A cycle with output
backpressure freezes the entire pipe in place.

That trades throughput -- the whole array stalls when only the output stage is
blocked -- for a much simpler correctness argument than per-stage skid buffers would
need. `tb_systolic_array.v` holds `tready` low for three cycles mid-stream and
checks the held beat does not change and the next one arrives undamaged.

## Verification

```mermaid
flowchart LR
  pe["tb_pe.v<br/>9 checks"] --> arr["tb_pe_array.v<br/>11 checks"]
  arr --> top["tb_systolic_array.v<br/>34 checks"]
  top --> co["cocotb over real AXI4-Stream<br/>1 directed, 30 random trials"]
  gm["model/golden_model.py<br/>NumPy reference"] --> cmp["bit-exact compare"]
  co --> cmp

  classDef input fill:#bfdbfe,stroke:#64748b,stroke-width:1px,color:#1a1a1a
  classDef process fill:#c7d2fe,stroke:#64748b,stroke-width:1px,color:#1a1a1a
  classDef risk fill:#fecaca,stroke:#64748b,stroke-width:1px,color:#1a1a1a

  class pe,arr,top,gm input
  class co process
  class cmp risk
```

**Stimulus.** Every module gets a self-checking Verilog testbench before the
top-level integration test. 54 checks across the three cover the identity-matrix
sanity case, both saturation directions, exact `tlast` propagation, the measured
`2N-1` latency and the backpressure stall. On top, `cocotb/test_systolic_array.py`
drives the real AXI4-Stream interfaces rather than internal signals: one directed
test with a hand-computable matrix, identity except `W[1][2]=0.5`, plus 30
randomized trials across two suites, one deliberately biased toward large magnitudes
so saturation is exercised rather than hoped for.

**Checking** is bit-exact against `model/golden_model.py`, element by element.

**Coverage** is not collected. No assertions, no covergroups.

### Two bugs this found, both in test code

**AXI beat packing, backwards.** The first draft of `tb_systolic_array.v` packed
weight beats in natural column order, col0 first in the concatenation, while its
activation beats packed them reversed to put column 0 at the LSB. The symptom was
specific enough to be useful: every output came back with columns 0 and 3 swapped,
and 1 and 2 swapped. A consistent transposition rather than corruption points at
lane ordering, not arithmetic. Fixed with a `pack4()` helper in the Verilog
testbench and `pack_lanes()` in `cocotb/axi_helpers.py`, both taking lanes in
natural order and handling the reversal exactly once.

**Writing during cocotb's ReadOnly phase.** The AXI driver read `tready` via
`await ReadOnly()` and then tried to write the next beat while still in that phase,
which cocotb correctly rejects. Fixed by reading `tready` immediately after
`RisingEdge` with no `ReadOnly()` between, which is safe here specifically because
`tready` has a single combinational driver with nothing racing it.

Both were in the testbench rather than the design. Worth saying plainly: this repo
has not yet found a bug in its own RTL, and the honest reason is that the RTL was
written against a golden model from the start.

## Design decisions

**Weight-stationary over weight-streaming.** Rejected alternative: streaming weights
alongside activations, which reloads the grid per activation row and gives up the
reuse a systolic array exists to provide.

**Fixed point over floating point.** Rejected alternative: IEEE-754 PEs, which need
exponent alignment and normalisation per MAC and cost most of the density advantage.

**34-bit accumulation rather than saturating inside the array.** Rejected
alternative: saturating at each PE, which makes results depend on accumulation order
and destroys the bit-exact comparison against a reference model.

**One global `pipe_en` rather than per-stage skid buffers.** Rejected alternative:
skid buffers at each stage, which keeps throughput up under partial backpressure and
brings a much harder correctness argument. For a 4x4 portfolio piece the simple
version is the right trade, and it is stated rather than hidden.

**No weight reload.** The FSM goes `S_LOAD -> S_STREAM` once on reset and stays
there. A design needing new weights mid-run would return to `S_LOAD`. Deliberately
out of scope; every cocotb trial that needs different weights resets the DUT.

## Interface reference

| Module | Interface | What it does |
|---|---|---|
| `pe.v` | `weight_shift_in/out`, `west_act_in`/`east_act_out`, `north_psum_in`/`south_psum_out`, `pipe_en`, `weight_load` | One MAC, one weight register |
| `pe_array.v` | Flat `weight_col_in`, `act_row_in`, `psum_col_out`, `pipe_en`, `weight_load` | Raw NxN grid wiring, no FSM, no AXI |
| `systolic_array.v` | `s_axis_weight_*`, `s_axis_act_*`, `m_axis_result_*`, `weights_loaded` | Control FSM, skew and deskew, quantization, AXI wrapper |

## Build and run

The Verilog suite needs only
[Icarus Verilog](https://steveicarus.github.io/iverilog/) 13.0:

```sh
make -C sim sim
```

The cocotb suite additionally needs Python 3.9 to 3.13, since cocotb 2.x does not
support 3.14:

```sh
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r cocotb/requirements.txt
python cocotb/run_tests.py
```

## Repository layout

```text
.
|-- rtl/          pe.v, pe_array.v, systolic_array.v
|-- tb/           plain-Verilog self-checking testbenches
|-- sim/          Makefile for the tb/ suite
|-- model/        NumPy golden model, bit-exact with the RTL
|-- cocotb/       directed and randomized tests over AXI4-Stream
|-- diagrams/     banner, dataflow, pipeline timing, and generators
|-- LICENSE
'-- README.md
```

## Limitations and next steps

- No assertions and no functional coverage, so nothing measures which timing and
  saturation corners the 30 random trials actually reach.
- No weight reload. `S_LOAD` runs once on reset.
- One global `pipe_en` stalls the whole array when only the output is blocked.
- 4x4 only. The parameterisation exists but nothing larger has been simulated, and
  the 34-bit accumulator width is sized for depth 4 specifically -- a deeper array
  needs `ceil(log2(N))` bits, which is arithmetic the RTL does not currently do for
  itself.
- Both bugs found so far were in test code. The RTL was written against the golden
  model from the start, which is good practice and also means the environment has
  not yet had to catch a design error.

## References

- [Systolic array](https://en.wikipedia.org/wiki/Systolic_array) -- the pattern, its origin in Kung and Leiserson's 1979 work, and the weight-stationary variant used here
- [AMBA AXI-Stream Protocol Specification](https://developer.arm.com/documentation/ihi0051/latest/)
- [IEEE 1364-2005, Verilog Hardware Description Language](https://standards.ieee.org/ieee/1364/3641/)
- [cocotb documentation](https://docs.cocotb.org/en/stable/)
- [systolic-mnist-inference](https://github.com/smitarekar/systolic-mnist-inference) -- real MNIST inference running on this array

## License

MIT -- see [LICENSE](LICENSE).
