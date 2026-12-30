# Smart Vending Machine Controller (Verilog)

A synthesizable, self-checking FPGA design of a vending machine controller written in
**Verilog-2001**. The machine accepts coins in **1 / 5 / 10 / 50 bani**, validates the
purchase against a price ROM and a stock RAM, dispenses the product, and computes exact
change using a greedy algorithm. All amounts are shown on a **binary-to-BCD (Double
Dabble)** converter for seven-segment displays.

The project ships with a self-checking testbench that runs **56 assertions across 5
scenarios** (all passing) and builds with a single `make sim`.

---

## Features

- **Finite State Machine controller** (`IDLE → COIN_INSERT → CHECK → DISPENSE →
  RETURN_CHANGE`) with one-cycle result flags (`dispense`, `out_of_stock`,
  `insufficient_funds`, `change_valid`).
- **Mechanical switch debouncing** — two-stage synchronizer plus a stable-period
  counter; every button input generates a single-cycle, edge-detected pulse.
- **Saturated coin accumulation** — the inserted-amount accumulator saturates at
  `16'hFFFF`, so a 16-bit overflow can never corrupt the purchase logic.
- **Greedy exact-change calculator** — returns change as exact counts of 50 / 10 / 5 / 1
  bani coins (constant-divisor arithmetic, fully synthesizable).
- **Double Dabble BCD conversion** — combinational, fully unrolled binary→BCD for
  seven-segment display of the inserted amount and the change.
- **Parameterized, synthesizable** — widths, stock levels, prices and debounce windows
  are all module parameters.
- **Self-checking testbench** — automated PASS/FAIL assertions with a summary count.

## Architecture

```
                        ┌────────────────────────────────────────────┐
 btn_1/5/10/50 ───────► │  debouncer ×4   ─► coin pulses            │
 product_sel[3:0] ────► │  debouncer ×4   ─► product selection      │
 btn_confirm ─────────► │  debouncer      ─► confirm pulse          │
                        │                                            │
                        │        ┌────────────────────────────┐      │
                        │        │      main_controller       │      │
                        │        │        (FSM)               │      │
                        │        │                            │      │
                        │  ┌────►│ sel_addr  ────────────────┐│      │
                        │  │     │ stock_dec / dispense      ││      │
                        │  │     │ inserted_amount / change  ││      │
                        │  │     └────────────────────────────│      │
                        │  │                                 │      │
                        │  │  ┌──────────┐   ┌────────────┐  │      │
                        │  └──┤price_rom ├───┤ stock_ram  │◄─┘      │
                        │     └──────────┘   └────────────┘         │
                        │                                            │
                        │  ┌───────────────────┐  ┌───────────────┐  │
                        │  │ change_calculator │  │ bcd_converter │  │
                        │  └───────────────────┘  └───────────────┘  │
                        └────────────────────────────────────────────┘
```

## Repository layout

```
.
├── src/                        # Synthesizable RTL
│   ├── vending_machine_top.v   #   top-level instantiation
│   ├── main_controller.v       #   FSM: money handling + purchase flow
│   ├── change_calculator.v     #   greedy exact-change (50/10/5/1)
│   ├── bcd_converter.v         #   Double Dabble binary→BCD
│   ├── debouncer.v             #   debounce + edge detection
│   ├── price_rom.v             #   product price lookup (16 products)
│   └── stock_ram.v             #   per-product stock, decremented on sale
├── sim/
│   └── tb_vending_machine.v    # self-checking testbench (56 assertions)
├── Makefile                    # build / lint / wave / clean
└── .gitignore
```

## Getting started

**Requirements:** [Icarus Verilog](https://iverilog.github.io/) (v12+); `make`
(or `mingw32-make` on Windows). [GTKWave](https://gtkwave.github.io/) is optional for
waveform viewing.

```bash
make sim      # compile + run all tests
make lint     # compile with -Wall (no run)
make wave     # run and open the waveform in GTKWave
make clean    # remove generated artifacts
```

Run manually with iverilog:

```bash
iverilog -g2012 -o sim/tb.out \
    src/vending_machine_top.v src/main_controller.v src/change_calculator.v \
    src/bcd_converter.v src/debouncer.v src/price_rom.v src/stock_ram.v \
    sim/tb_vending_machine.v
cd sim && vvp tb.out
```

Expected output:

```
RESULT: 56 tests, 0 errors
ALL TESTS PASSED
```

## Test scenarios

| # | Scenario | Verifies |
|---|----------|----------|
| 1  | Product 13 (65 bani), 150 inserted | change 85 = 1×50 + 3×10 + 1×5, stock decremented, BCD display |
| 1b | Repeated purchase | stock decremented again, correct change |
| 2  | Insufficient funds, then more coins | transaction resumes, exact change returned |
| 3  | Out-of-stock product (id 3) | full amount returned as change |
| 4  | Exact payment | zero change, nothing dispensed incorrectly |
| 5  | BCD unit tests | 12 Double-Dabble corner cases (0 … 65535) |

## Synthesis notes

The design is written in standard Verilog-2001 and is free of blocking-assignment
pitfalls; each module is fully synthesizable:

- `change_calculator` uses only **constant-divisor** `/` and `%`, which tools infer as
  shifts/adders.
- `bcd_converter` is a **fully unrolled** generate loop (no dynamic iteration).
- `debouncer` window is set by `CNT_WIDTH` (default `20` → ~20 ms at 50 MHz).
- `stock_ram` initializes to `DEFAULT_STOCK` for all products except
  `OUT_OF_STOCK_IDX` (demonstrates a sold-out slot).

## License

Distributed under the **MIT License**. See [LICENSE](LICENSE).
