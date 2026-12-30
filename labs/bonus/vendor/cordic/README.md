# cordic-core

A pipelined CORDIC in SystemVerilog - rotation (sin/cos) and vectoring
(magnitude/atan2) in one core, one result per clock, using only shifts
and adds: **zero DSP blocks, zero multipliers**.

[![CI](https://github.com/Tomer-Harari/cordic-core/actions/workflows/ci.yml/badge.svg)](https://github.com/Tomer-Harari/cordic-core/actions/workflows/ci.yml)
![License](https://img.shields.io/badge/license-MIT-blue)
![Language](https://img.shields.io/badge/RTL-SystemVerilog-orange)

![Accuracy vs iterations](docs/images/accuracy.png)

The curve above is generated from the bit-exact model: error halves per
added iteration until the truncating-shift bias floor (~ITER/2 LSB)
takes over around 12-14 iterations - which is why this core defaults to
14 and the regression asserts an 8 LSB bound at Q1.14 amplitude.

## Design

- **BAM angles**: the full circle is 2^16, so pi == 0x8000 and all angle
  arithmetic wraps for free in 16-bit registers - including the quadrant
  pre-fold (negate x,y and add pi), which maps any input angle into the
  +-pi/2 convergence range with no comparators beyond two bits.
- One pipeline stage per iteration; valid and mode travel through the
  same registers as the data, and the whole pipe advances only when the
  sink is ready - outputs stable under backpressure by construction.
- Outputs carry the CORDIC gain K ~= 1.6468 (documented; compensate by
  seeding rotation with K^-1, as the model's `sincos()` helper shows).

## Verification

```
mixed ops   300 random rotation+vectoring ops interleaved in one stream,
            bit-exact vs the golden model
sin/cos     full-circle sweep, worst error <= 8 LSB @ Q1.14 vs math.*
vectoring   magnitude within max(4 LSB, 0.1%) K-compensated, angle within 6 BAM LSB
            (~0.03 deg) vs atan2

TESTS=3 PASS=3   (icarus, cocotb 2.0, three seeds)
lint: verilator -Wall clean
```

The golden model (`model/cordic_model.py`) mirrors the datapath exactly
- same pre-fold, same atan table, same floor-rounding shifts - so the
bit-exact comparison covers every operand combination the stream throws.

## Synthesis

Vivado out-of-context, Zynq-7020, 156.25 MHz, ITER=14:

| LUTs | FFs | DSPs | WNS @156.25 MHz |
|---|---|---|---|
| 827 | 809 | **0** | **+2.790 ns** |

## Usage

```bash
python tb/run.py                      # regression
python tools/gen_accuracy_plot.py     # regenerate the accuracy figure
```

## License

MIT
