"""Python/NumPy reference model for the 4x4 weight-stationary systolic
array, computing bit-exact the same thing rtl/systolic_array.v does --
not "close enough" floating point, the exact raw Q8.8 integers the
hardware would produce, including its rounding and saturation.

Everything here operates on raw fixed-point integers (Q8.8 = real value
times 256), the same domain the RTL works in, rather than on floats
converted back and forth -- that's what makes bit-exact comparison
possible: NumPy's int64 accumulation and this module's quantize_q88()
mirror the RTL's Q16.16 product / Q18.16 accumulate / round-then-
saturate-to-Q8.8 output path exactly, operation for operation.
"""
import numpy as np

Q_FRAC_BITS = 8
N = 4  # array size (and reduction depth K, since this is a 4x4 array)

Q88_MIN_RAW = -32768  # -128.0
Q88_MAX_RAW = 32767   # +127.99609375


def to_q88(x):
    """float -> Q8.8 raw int (round to nearest). Caller's responsibility
    to keep x in [-128, 127.996] -- this does not saturate; it's for
    building test inputs, not modeling the hardware's output stage."""
    return int(round(x * 256))


def from_q88(raw):
    """Q8.8 raw int -> float, for printing/debugging."""
    return raw / 256.0


def quantize_q88(wide):
    """Mirrors systolic_array.v's quantize() bit for bit: round-half-
    away-from-zero from Q18.16 down to Q8.8, then saturate. `wide` is a
    Q18.16 raw int (i.e. already scaled by 65536)."""
    rounded = (wide + (1 << (Q_FRAC_BITS - 1))) >> Q_FRAC_BITS
    if rounded > Q88_MAX_RAW:
        return Q88_MAX_RAW
    if rounded < Q88_MIN_RAW:
        return Q88_MIN_RAW
    return rounded


def systolic_matmul(a_raw, w_raw):
    """
    a_raw: (M, N) int array-like, Q8.8 raw -- activation matrix, N columns
           matching the array's reduction depth.
    w_raw: (N, N) int array-like, Q8.8 raw -- weight matrix, stationary
           in the array as W[i][j] at PE[i][j].
    Returns: (M, N) numpy int64 array, Q8.8 raw, quantized and saturated
    exactly as the RTL's output boundary does.

    The matmul itself uses exact integer accumulation (no intermediate
    rounding) -- this is what the RTL's wide Q18.16 partial-sum path
    does too; quantization happens once, here, not per term.
    """
    a = np.asarray(a_raw, dtype=np.int64)
    w = np.asarray(w_raw, dtype=np.int64)
    assert a.shape[1] == w.shape[0] == w.shape[1] == N, (
        f"expected activation columns and weight matrix to be {N}x{N}-shaped, "
        f"got a={a.shape} w={w.shape}"
    )

    wide = a @ w  # (M, N) in Q18.16 raw terms, exact (no overflow for N=4, see docs)

    m = a.shape[0]
    out = np.empty((m, N), dtype=np.int64)
    for i in range(m):
        for j in range(N):
            out[i, j] = quantize_q88(int(wide[i, j]))
    return out


def weight_load_beats(w_raw):
    """w_raw: (N, N) Q8.8 raw weight matrix, W[row][col].
    Returns a list of N beats (each a list of N Q8.8 raw values, one per
    column) in the order the AXI weight-load interface needs them:
    REVERSE row order (row N-1 first, row 0 last). See docs/architecture.md
    for why the shift-chain load mechanism requires this -- getting it
    backwards is an easy, quiet mistake (it was, once, in this repo's own
    Verilog testbench)."""
    w = np.asarray(w_raw, dtype=np.int64)
    assert w.shape == (N, N)
    return [list(w[row, :]) for row in range(N - 1, -1, -1)]


if __name__ == "__main__":
    # Self-check: same diagonal-matrix case tb_systolic_array.v uses,
    # by hand, so a bug in this model can't hide behind "the RTL matches
    # itself" circularity.
    w = np.diag([to_q88(1.0), to_q88(1.0), to_q88(2.0), to_q88(100.0)])
    a = np.array([
        [to_q88(1), to_q88(2), to_q88(3), to_q88(4)],
        [to_q88(5), to_q88(6), to_q88(7), to_q88(8)],
        [0, 0, 0, to_q88(100)],
        [0, 0, 0, to_q88(-100)],
    ])
    c = systolic_matmul(a, w)
    expected = np.array([
        [256, 512, 1536, Q88_MAX_RAW],
        [1280, 1536, 3584, Q88_MAX_RAW],
        [0, 0, 0, Q88_MAX_RAW],
        [0, 0, 0, Q88_MIN_RAW],
    ])
    assert np.array_equal(c, expected), f"golden model self-check failed:\n{c}\nvs\n{expected}"
    print("golden_model.py self-check: PASS")
    print(f"C (Q8.8 raw) =\n{c}")
    print(f"C (float)    =\n{np.vectorize(from_q88)(c)}")
