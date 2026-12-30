"""Independent boundary checks for the upstream README's rounding rule.

Run from the scratch copy only. The RTL and Python implementations use
different algorithms. stream_checks.sv probes the same four midpoints.
"""
from model.golden_model import quantize_q88


def probe(observe):
    values = [-129, -128, -127, 127, 128, 129, -384, 384, -385, -383, 383, 385,
              (1 << 33) - 1, -(1 << 33), 8388480, -8388736]
    expected = [-1, -1, 0, 0, 1, 1, -2, 2, -2, -1, 1, 2, 32767, -32768, 32767, -32768]
    if observe:
        expected[1], expected[6] = 0, -1
    actual = [quantize_q88(wide) for wide in values]
    if actual != expected:
        raise ValueError(f"Model boundary check: got={actual} expected={expected}")
    print(f"MODEL boundaries={len(values)} negative_ties={actual[1]},{actual[6]}")


if __name__ == "__main__":
    import sys
    probe("--upstream" in sys.argv)
