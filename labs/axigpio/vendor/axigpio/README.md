# AXI4-Lite GPIO / Timer Peripheral + Testbench

Synthesizable, parameterizable AMBA AXI4-Lite slave peripheral combining a **GPIO controller** and a **32-bit prescaled Timer/PWM core**, paired with a self-checking SystemVerilog testbench and runtime AXI4-Lite protocol checker.

**Result:** 856 checks pass, with 0 failures and 0 AXI4-Lite protocol errors.

## Repository Structure

```text
.
├── Makefile
├── README.md
├── rtl/
│   ├── axi4l_gpio_timer.v        # Top-level AXI4-Lite slave wrapper & address decoder
│   ├── gpio_core.v               # Parameterizable GPIO (2-FF sync, SET/CLR/TGL, edge/level IRQ)
│   └── timer_core.v              # 32-bit prescaled up/down timer, one-shot/periodic, PWM, IRQ
└── tb/
    ├── axi4l_protocol_checker.sv # Runtime AMBA AXI4-Lite stability/validity/X-Z checker
    └── tb_axi4l_gpio_timer.sv    # Self-checking directed + randomized testbench
```

## Parameters (`axi4l_gpio_timer`)

| Parameter | Default | Description |
|-----------|---------|-------------|
| `ADDR_WIDTH` | `8` | AXI4-Lite address bus width (must be `>= 8`) |
| `GPIO_WIDTH` | `16` | Number of GPIO pins (`1` to `32`) |

## AXI4-Lite Compliance Highlights

- **Independent AW and W latching**: handles simultaneous arrival, AW-before-W, and W-before-AW with arbitrary skew.
- **No combinational `VALID -> READY` path**: `awready`, `wready`, `arready`, `bvalid`, and `rvalid` are driven solely from internal registers to eliminate bus deadlocks.
- **Concurrent read and write channels**: read and write FSMs operate independently.
- **Full byte-strobe (`s_axi_wstrb`) support**: honored across RW registers as well as W1C, W1S, W1T, and W1P control actions.
- **Response stability & error handling**: holds `bresp`/`rdata`/`rresp` steady under `bready`/`rready` backpressure; returns `SLVERR` (`2'b10`) on unaligned or unmapped accesses without mutating register state.
- **Split tri-state GPIO ports** (`gpio_in`, `gpio_out`, `gpio_oe`) for FPGA/ASIC portability.

## Register Map

All registers are 32-bit, word-aligned.

| Offset | Name | Access | Reset | Description |
|--------|------|--------|-------|-------------|
| `0x00` | `ID` | RO | `0x4754_0100` | Peripheral ID (`"GT"` v1.0.0) |
| `0x04` | `GPIO_DATA_OUT` | RW | `0` | GPIO output data (`[GPIO_WIDTH-1:0]`) |
| `0x08` | `GPIO_DATA_IN` | RO | live | 2-FF synchronized GPIO input state |
| `0x0C` | `GPIO_DIR` | RW | `0` | Pin direction (`1` = output, `0` = input) |
| `0x10` | `GPIO_OUT_SET` | WO | `0` | Atomic write-1-to-set `GPIO_DATA_OUT` |
| `0x14` | `GPIO_OUT_CLR` | WO | `0` | Atomic write-1-to-clear `GPIO_DATA_OUT` |
| `0x18` | `GPIO_OUT_TGL` | WO | `0` | Atomic write-1-to-toggle `GPIO_DATA_OUT` |
| `0x1C` | `GPIO_INT_EN` | RW | `0` | Per-pin GPIO interrupt enable |
| `0x20` | `GPIO_INT_TYPE` | RW | `0` | Trigger type (`1` = edge, `0` = level) |
| `0x24` | `GPIO_INT_POL` | RW | `0` | Polarity (`1` = rising/high, `0` = falling/low) |
| `0x28` | `GPIO_INT_BOTH` | RW | `0` | Both-edge trigger when `INT_TYPE=1` |
| `0x2C` | `GPIO_INT_STS` | W1C / RO | raw | Raw status: W1C edge latch or live level (`INT_TYPE=0, INT_POL=0` active-low by default; masked on `gpio_irq` by `GPIO_INT_EN`) |
| `0x30` | `TMR_CTRL` | RW | `0` | `[0]` EN, `[1]` AUTO_RELOAD, `[2]` PWM_EN, `[3]` IRQ_EN, `[4]` COUNT_DIR (`0`=down, `1`=up), `[5]` SOFT_LOAD (W1P, reads `0`) |
| `0x34` | `TMR_PRESCALE` | RW | `0` | 16-bit prescaler (`tick` every `PRESCALE + 1` cycles) |
| `0x38` | `TMR_LOAD` | RW | `0` | 32-bit reload / period register |
| `0x3C` | `TMR_COUNT` | RW | `0` | 32-bit timer counter |
| `0x40` | `TMR_CMP` | RW | `0` | 32-bit compare / PWM match value (`timer_pwm = count < cmp` when `PWM_EN=1`) |
| `0x44` | `TMR_INT_STS` | W1C | `0` | `[0]` OVF/timeout flag, `[1]` CMP/match flag (HW event wins over same-cycle W1C) |
| `0x48` | `TMR_INT_EN` | RW | `0` | `[0]` OVF IRQ enable, `[1]` CMP IRQ enable |
| `0x4C` | `IRQ_SUMMARY` | RO | `0` | `[0]` GPIO IRQ pending, `[1]` Timer OVF pending, `[2]` Timer CMP pending |

## Build & Verification

Requires Icarus Verilog (`iverilog`/`vvp`), Verilator, and Yosys.

```bash
make lint    # Verilator --lint-only -Wall across (ADDR_WIDTH, GPIO_WIDTH) = (8,16), (12,32), (8,8)
make sim     # Compile and run self-checking testbench + AXI4-Lite protocol checker
make wave    # Same as sim, plus dumps build/tb_axi4l_gpio_timer.vcd for GTKWave
make synth   # Yosys elaboration, check -assert, and cell statistics
make all     # Run lint, sim, and synth
make clean   # Remove build/
```

### Verification Coverage (`tb/tb_axi4l_gpio_timer.sv`)

1. Reset values across all registers and I/O ports, plus `ID` and active-low raw `GPIO_INT_STS` behavior
2. AXI4-Lite channel timing: simultaneous AW+W, AW-before-W, W-before-AW, `bready`/`rready` backpressure, concurrent read/write
3. `SLVERR` decoding on unaligned and unmapped addresses (verifying no state corruption) and RO write protection
4. Byte-strobe (`wstrb`) masking on RW and atomic registers
5. GPIO direction/output control, atomic `SET`/`CLR`/`TGL`, 2-FF input synchronizer latency, and rising/falling/both-edge + high/low-level interrupts
6. Timer down/up auto-reload, one-shot self-clearing `EN`, prescaling, `SOFT_LOAD`, compare & overflow IRQs, global `IRQ_EN` gating, and PWM duty cycle (0%, 30%, 70%, 100%, disabled)
7. Same-cycle hardware interrupt event vs. software W1C priority
8. 200-iteration randomized AXI4-Lite stress test against a golden register model
9. Mid-operation synchronous reset recovery

Latest run: **856 checks passed, 0 failed, 0 AXI4-Lite protocol errors**; **0 warnings** from Verilator `-Wall` (3 parameter configurations) and Yosys `check -assert`.
