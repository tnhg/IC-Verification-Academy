# N-Way Set-Associative Cache Controller

[![CI](https://github.com/tcheol/cache-controller/actions/workflows/ci.yml/badge.svg)](https://github.com/tcheol/cache-controller/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![HDL](https://img.shields.io/badge/HDL-Verilog--2001%20%2F%20SystemVerilog-orange.svg)](#)

A synthesizable **write-back, write-allocate cache controller** with
**tree-PLRU replacement**, parameterized from direct-mapped up to 8-way set
associative, plus a self-checking SystemVerilog testbench that proves the
write-back path is actually correct.

The RTL is portable Verilog-2001 with no vendor primitives. The SystemVerilog
lives entirely in the verification environment.

---

## What this project demonstrates

**One parameter changes the whole organization.** `NUM_WAYS` selects 1, 2, 4,
or 8 ways from the same source file. At `NUM_WAYS = 1` the replacement tree
collapses to nothing and the design degenerates cleanly into a direct-mapped
cache — no separate module, no dead logic.

**Write-allocate costs almost no extra RTL.** After a refill, instead of
completing the request with dedicated logic, the controller *replays* it
through the tag-check state. It now hits, and the byte-enable merge happens on
the ordinary hit path. A `retry` flag keeps the miss from being double-counted.

**Reset invalidates the entire cache in one cycle.** Valid and dirty are flat
flop vectors rather than memory arrays, so there is no clear-loop FSM to run
before the cache can serve its first request.

**The testbench proves write-back, not just read-back.** Checking reads against
a golden model is easy and mostly meaningless for a write-back cache — dirty
data can sit in the cache forever and every read still looks right. So the
final phase walks a flush region sized at two full cache capacities, forcing
every way of every set out to memory, and *then* compares all 16 KB of the test
region against the golden model. That is the check that proves dirty lines were
written back with the right data, to the right address.

### Measured: associativity only pays off on the right workload

Total capacity is held constant at 4 KB across all four configurations, so only
the organization changes. Both workloads below run against identical stimulus.

| Ways | Sets | Uniform-random hit rate | 3-stream hit rate |
| ---: | ---: | ---: | ---: |
| 1 (direct-mapped) | 256 | 26.53 % | 0.13 % |
| 2 | 128 | 26.93 % | 0.16 % |
| 4 | 64 | 25.93 % | **75.26 %** |
| 8 | 32 | 25.20 % | **75.36 %** |

The first column is the trap. Under uniform-random access, associativity does
nothing — 8-way even scores marginally *worse* than direct-mapped, which is
noise, not signal. Random access has no locality, so there are no conflict
misses to eliminate, and conflict misses are the only thing associativity
fixes.

The second column uses a workload built to generate them: three sequential
streams placed exactly one cache-capacity apart and walked in lockstep, the
classic `C[i] = A[i] + B[i]` pattern. Because the separation is a full
capacity, all three streams collide on the same index *in every configuration*,
regardless of how `NUM_SETS` changes. With fewer ways than streams the set
thrashes and essentially every access misses. At 4-way all three lines coexist,
only compulsory misses remain, and 3 of every 4 words in a block hit — exactly
the 75 % measured.

Jumping from 4-way to 8-way buys nothing here, because 3 streams already fit in
4 ways. More associativity is not free and it is not always better.

## Quick start

**Prerequisites:** ModelSim, ModelSim Intel FPGA Edition, or Questa. Developed
against ModelSim Intel FPGA Edition 2021.1. CI additionally runs the same
testbench under Icarus Verilog, so no commercial licence is required.

```bash
git clone https://github.com/tcheol/cache-controller.git
cd cache-controller/sim
```

Run the default 4-way configuration:

```bash
./run.bat
```

Open the GUI with a pre-populated waveform:

```bash
./run.bat gui
```

Sweep every associativity and print the comparison table above:

```bash
vsim -c -do sweep.do
```

On Linux/macOS, or with Icarus instead of ModelSim:

```bash
iverilog -g2012 -s tb_cache_controller -Ptb_cache_controller.NUM_WAYS=4 -o cache_tb.vvp rtl/cache_controller.v tb/main_memory.sv tb/tb_cache_controller.sv
```

### Expected output

```
========================================================
 Cache controller testbench
   organization : 64 sets x 4 ways = 256 lines
   capacity     : 4096 B (16 B blocks)
   way stride   : 0x0400
   memory       : 32768 B
========================================================

-- test 1: 4-way associativity on one index
-- test 2: cold miss, then hits within the block
-- test 3: write hit
-- test 4: write miss / write allocate
-- test 5: byte enables
-- test 6: dirty eviction and write-back
-- test 7: 5-tag conflict thrash on one index
-- test 8: 3-stream benchmark, streams 0x1000 apart
-- test 9: 3000 random operations
-- test 10: drain every way, then full memory compare
   all 4096 test-region words match the reference model

========================================================
 config     : 4-way, 64 sets
 checks run : 5616
 hits       : 3315
 misses     : 3707
 writebacks : 1264
 hit rate   : 47.21 %
 SWEEP 4-way RANDOM | hits 778 misses 2222 | hit rate 25.93 %
 SWEEP 4-way STREAM | hits 2312 misses 760 | hit rate 75.26 %
 RESULT     : *** PASS ***
========================================================
```

The aggregate 47.21 % is not a meaningful figure on its own — it mixes
deliberately pathological phases with well-behaved ones. The per-phase `SWEEP`
lines are the numbers worth reading. 22,420 checks pass across the four
configurations.

---

# Reference

## Specification

| Property | Value (default parameters) |
| --- | --- |
| Organization | 4-way set associative (1/2/4/8 selectable) |
| Replacement | Tree-PLRU, invalid ways preferred |
| Write policy | Write-back, write-allocate |
| Capacity | 4 KB — 256 lines × 16 B blocks |
| Block size | 4 words × 32 bits |
| Address / data width | 32-bit / 32-bit, with byte enables |
| Hit latency | 2 cycles (request → `cpu_ready`) |
| Miss latency, clean victim | ~10 cycles |
| Miss latency, dirty victim | ~18 cycles |
| Reset | Whole cache invalidated in a single cycle |

## Repository layout

```
rtl/
  cache_controller.v        synthesizable RTL — Verilog-2001, no vendor IP
tb/
  main_memory.sv            behavioural block-burst memory model
  tb_cache_controller.sv    self-checking testbench + golden-model scoreboard
sim/
  run.do                    compile + run one configuration
  sweep.do                  compile + run all four associativities
  run.bat                   Windows wrapper for ModelSim Intel FPGA Edition
.github/workflows/
  ci.yml                    Icarus simulation, Verilator lint, Yosys synthesis
```

## Architecture

```mermaid
flowchart LR
    CPU["CPU / core"]

    subgraph CTRL["cache_controller"]
        direction TB
        FSM["Control FSM<br/>5 states"]
        CMP["Parallel tag compare<br/>all NUM_WAYS ways"]
        PLRU["Tree-PLRU<br/>NUM_WAYS-1 bits per set"]
        TAG["tag_ram"]
        VD["valid / dirty<br/>flat flop vectors"]
        DATA["data_ram<br/>byte-enable write"]
    end

    MEM["Main memory<br/>block burst"]

    CPU -- "cpu_req, addr, wdata, be" --> FSM
    FSM -- "cpu_rdata, cpu_ready" --> CPU
    FSM --> CMP
    CMP --> TAG
    CMP --> VD
    FSM --> PLRU
    FSM <--> DATA
    FSM -- "mem_req, we, addr, wdata" --> MEM
    MEM -- "mem_rdata, mem_ack" --> FSM
```

### Storage

| Array | Size at 4-way default | Style |
| --- | --- | --- |
| `tag_ram` | 256 × 22 b | combinational read → LUTRAM |
| `data_ram` | 1024 × 32 b | combinational read, byte-enable write |
| `valid_bits` | 256 b | flat flop vector |
| `dirty_bits` | 256 b | flat flop vector |
| `plru_bits` | 64 sets × 3 b | flat flop vector |

## Address decomposition

Defaults: 64 sets, 4 ways, 4 words per block.

```
 31                    10 9          4 3     2 1     0
+------------------------+------------+-------+-------+
|        TAG (22)        | INDEX (6)  | WOFF  | BOFF  |
+------------------------+------------+-------+-------+
      compared against     selects the   word    byte
     all ways in parallel      set     in block  in word
```

All field widths derive from the parameters, so changing `NUM_SETS`,
`NUM_WAYS`, or `BLOCK_WORDS` re-slices the address automatically.

## FSM

```mermaid
stateDiagram-v2
    [*] --> IDLE

    IDLE --> TAG_CHECK: cpu_req pulse, latch the request
    TAG_CHECK --> IDLE: HIT, serve read or merge write, update PLRU
    TAG_CHECK --> WRITEBACK: MISS, victim way is valid and dirty
    TAG_CHECK --> ALLOC_REQ: MISS, victim way is clean or invalid
    WRITEBACK --> ALLOC_REQ: last ack, victim flushed to memory
    ALLOC_REQ --> ALLOCATE: raise mem_req for the refill read
    ALLOCATE --> TAG_CHECK: last ack, write tag, set valid, replay
```

`ALLOC_REQ` exists to insert one dead cycle between a writeback burst and the
refill burst that follows, so memory sees `mem_req` fall and rise again rather
than having to infer a new transaction from a mid-burst change of `mem_we`.

### Replacement

Victim selection prefers any invalid way (lowest-numbered first). Only when all
ways are valid does it walk the PLRU tree: at each node the bit says which
subtree to evict from, and on every completed access the nodes along the
accessed way's path are pointed *away* from it. That is `NUM_WAYS-1` bits per
set instead of the `log2(NUM_WAYS!)` bits true LRU would need.

## Interfaces

### CPU side

`cpu_req` is a **single-cycle pulse**. `cpu_ready` is a single-cycle pulse
marking completion, with `cpu_rdata` valid on that same cycle. Do not issue a
new request while one is outstanding.

```
clk       __|‾‾|__|‾‾|__|‾‾|__|‾‾|__
cpu_req   ___|‾‾‾‾‾|_________________
cpu_addr  ---<  A  >-----------------
cpu_ready _____________|‾‾‾‾‾|_______
cpu_rdata -------------<  D  >-------
```

| Signal | Dir | Width | Description |
| --- | --- | --- | --- |
| `cpu_req` | in | 1 | Request pulse |
| `cpu_we` | in | 1 | 1 = write, 0 = read |
| `cpu_addr` | in | 32 | Byte address |
| `cpu_wdata` | in | 32 | Write data |
| `cpu_be` | in | 4 | Byte enables, bit *n* gates byte *n* |
| `cpu_rdata` | out | 32 | Read data, valid with `cpu_ready` |
| `cpu_ready` | out | 1 | Completion pulse |

### Memory side

The controller raises `mem_req` with `mem_we` and a block-aligned `mem_addr`,
holding them for the whole burst. Memory replies with exactly `BLOCK_WORDS`
`mem_ack` pulses, word 0 first. On reads memory drives `mem_rdata` on every ack
cycle; on writes it captures `mem_wdata` on every ack cycle. The controller
drops `mem_req` on the last ack and holds it low for at least one cycle.

`mem_ack` may have arbitrary gaps. The testbench memory model injects random
bubbles mid-burst (`RANDOM_GAPS = 1`) to prove the controller never assumes
back-to-back transfers.

### Statistics

`stat_hits`, `stat_misses` and `stat_writebacks` are free-running 32-bit
counters, useful for driving performance experiments like the table above.

## Verification

| # | Test | What it proves |
| --- | --- | --- |
| 1 | Associativity | `NUM_WAYS` tags on one index all stay resident; one more thrashes |
| 2 | Cold miss and block hits | A miss is counted once; the rest of the block hits |
| 3 | Write hit | Sets dirty and does **not** update main memory |
| 4 | Write miss | Allocates the *whole* line, not just the written word |
| 5 | Byte enables | Merge works for `0001`, `1100`, `0110` patterns |
| 6 | Dirty eviction | All 4 words of the victim reach memory before the refill |
| 7 | Conflict thrash | 40 rounds over `NUM_WAYS+1` competing tags |
| 8 | 3-stream benchmark | Associativity measurably eliminates conflict misses |
| 9 | Random traffic | 3000 constrained-random ops vs. the golden model |
| 10 | Drain and compare | Full memory equivalence after every way is evicted |

Memory map used by the testbench:

| Range | Purpose |
| --- | --- |
| `0x0000`–`0x3FFF` | Test region, 16 KB, many tags per index |
| `0x4000`–`0x5FFF` | Flush region, 8 KB = 2 × capacity of distinct tags |

## Parameters

### `cache_controller`

| Parameter | Default | Notes |
| --- | --- | --- |
| `ADDR_WIDTH` | 32 | Byte-address width |
| `DATA_WIDTH` | 32 | Word width; must be a multiple of 8 |
| `BLOCK_WORDS` | 4 | Words per block; power of two ≥ 2 |
| `NUM_SETS` | 64 | Sets; power of two ≥ 2 |
| `NUM_WAYS` | 4 | 1, 2, 4 or 8 |

Capacity is `NUM_SETS × NUM_WAYS × BLOCK_WORDS × DATA_WIDTH/8` bytes. Tag width
falls out of the rest automatically.

### `main_memory` (verification only)

`MEM_WORDS`, `READ_LATENCY`, `WRITE_LATENCY`, `RANDOM_GAPS`.

## Known limitations

Deliberate scope choices, not defects:

- **No flush/invalidate port.** Dirty lines can sit in the cache indefinitely.
  Fine for a single master; required if DMA or a second core reads the same
  memory.
- **Blocking.** One outstanding request at a time — no hit-under-miss.
- **Combinational array reads.** Correct and fast at 4 KB, where the arrays map
  to LUTRAM. Scaling to a size that wants block RAM requires registered reads
  and an extra pipeline stage.
- **No cache coherence.** Single-master design.
- **`NUM_WAYS = 1` wastes half the tag/data address space**, since the way
  index is kept at a minimum width of 1 bit to remain legal Verilog. Only
  affects the degenerate direct-mapped configuration.

## Extending it

- **Flush / invalidate port** — a `cpu_flush` input plus a state that walks the
  index space writing back dirty lines.
- **Block RAM timing** — register the tag and data reads, add a pipeline stage
  between address presentation and tag compare.
- **Non-blocking** — add an MSHR so hits to other lines can be served while a
  refill is in flight.
- **AXI4 wrapper** — the block burst maps directly onto an `INCR` burst of
  length `BLOCK_WORDS` on AR/R and AW/W/B.

## License

MIT — see [LICENSE](LICENSE).
