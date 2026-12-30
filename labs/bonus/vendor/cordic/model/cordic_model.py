"""Bit-exact golden model of the CORDIC core.

Angles use BAM (binary angular measure): the full circle is 2^16, so
pi == 0x8000 and wrap-around is plain 16-bit arithmetic - the reason
CORDIC and BAM fit together so naturally.

The datapath mirrors rtl/cordic.sv exactly: 18-bit signed x/y (two
growth bits over the 16-bit inputs), arithmetic right shifts (Python's
`>>` on ints floors, which is exactly what `>>>` does to signed values),
and the same pre-fold: rotation folds |z| > pi/2 by negating x,y and
subtracting pi; vectoring folds x < 0 the same way.

Outputs carry the CORDIC gain K = prod(sqrt(1+2^-2i)) ~= 1.6468 - the
model exposes K so accuracy tests can compensate.
"""

from __future__ import annotations

import math

W = 16
ITER = 14
BAM_PI = 1 << (W - 1)

ATAN_BAM = [round(math.atan(2.0 ** -i) / math.pi * BAM_PI)
            for i in range(ITER)]

GAIN = math.prod(math.sqrt(1 + 2.0 ** (-2 * i)) for i in range(ITER))


def wrap16(v: int) -> int:
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def cordic(x: int, y: int, z: int, vectoring: bool) -> tuple[int, int, int]:
    """One full pass (pre-fold + ITER iterations), bit-exact vs the RTL."""
    z = wrap16(z)
    if vectoring:
        if x < 0:
            x, y, z = -x, -y, wrap16(z + BAM_PI)
    else:
        if (z > BAM_PI // 2 - 1) or (z < -BAM_PI // 2):   # |z| > pi/2
            x, y, z = -x, -y, wrap16(z + BAM_PI)

    for i in range(ITER):
        d_pos = (y < 0) if vectoring else (z >= 0)
        xs, ys = x >> i, y >> i
        if d_pos:
            x, y, z = x - ys, y + xs, wrap16(z - ATAN_BAM[i])
        else:
            x, y, z = x + ys, y - xs, wrap16(z + ATAN_BAM[i])
    return x, y, z


def sincos(angle_bam: int, amplitude: int = 0x4000) -> tuple[int, int]:
    """Rotation-mode helper: returns (cos, sin) scaled by amplitude.
    The initial x is pre-divided by the gain."""
    x0 = round(amplitude / GAIN)
    return cordic(x0, 0, angle_bam, vectoring=False)[:2]
