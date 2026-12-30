"""A two-pass mini assembler over the RV32I encoders.

Programs are lists of tuples: ("label", name) defines a label, any
other tuple is (mnemonic, *operands) where a branch/jump offset operand
may be a label string - resolved to a PC-relative offset in pass two.

Just enough assembler to write real test programs without a toolchain;
the encoders themselves live in rv32i_model.py next to the ISS that
executes them, so the encoding and the semantics stay in one place.
"""

from rv32i_model import encode

_LABEL_ARG = {"jal": 1, "beq": 2, "bne": 2, "blt": 2, "bge": 2,
              "bltu": 2, "bgeu": 2}


def assemble(src):
    labels, pc = {}, 0
    for item in src:
        if item[0] == "label":
            labels[item[1]] = pc
        else:
            pc += 4

    words, pc = [], 0
    for item in src:
        if item[0] == "label":
            continue
        mn, args = item[0], list(item[1:])
        if mn in _LABEL_ARG and isinstance(args[_LABEL_ARG[mn]], str):
            args[_LABEL_ARG[mn]] = labels[args[_LABEL_ARG[mn]]] - pc
        words.append(encode(mn, *args))
        pc += 4
    return words


# --------------------------------------------------------- test programs
def fibonacci(n=10, out=0x100):
    """Iterative fib(n); result in x10 and at dmem[out]."""
    return assemble([
        ("addi", 10, 0, 0),          # a = 0
        ("addi", 11, 0, 1),          # b = 1
        ("addi", 12, 0, n),          # i = n
        ("addi", 13, 0, out),
        ("label", "loop"),
        ("beq", 12, 0, "done"),
        ("add", 14, 10, 11),         # t = a + b
        ("addi", 10, 11, 0),         # a = b
        ("addi", 11, 14, 0),         # b = t
        ("addi", 12, 12, -1),
        ("jal", 0, "loop"),
        ("label", "done"),
        ("sw", 10, 13, 0),
        ("ecall",),
    ])


def bubble_sort(values, base=0x200):
    """Store the values, sort them in place, halt."""
    src = [("addi", 5, 0, base)]
    for i, v in enumerate(values):                 # x6 = value (built
        src += [("addi", 6, 0, v & 0x7FF),         # from 11-bit pieces)
                ("sw", 6, 5, 4 * i)]
    n = len(values)
    src += [
        ("addi", 7, 0, n - 1),                     # outer counter
        ("label", "outer"),
        ("beq", 7, 0, "end"),
        ("addi", 5, 0, base),                      # p = base
        ("addi", 8, 7, 0),                         # inner counter
        ("label", "inner"),
        ("lw", 9, 5, 0),
        ("lw", 10, 5, 4),
        ("bge", 10, 9, "noswap"),
        ("sw", 10, 5, 0),
        ("sw", 9, 5, 4),
        ("label", "noswap"),
        ("addi", 5, 5, 4),
        ("addi", 8, 8, -1),
        ("bne", 8, 0, "inner"),
        ("addi", 7, 7, -1),
        ("jal", 0, "outer"),
        ("label", "end"),
        ("ecall",),
    ]
    return assemble(src)
