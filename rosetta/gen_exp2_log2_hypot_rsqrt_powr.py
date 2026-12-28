#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 MiguelDecimal128
# SPDX-License-Identifier: MIT

"""Generates native/transcendental_exp2_log2_hypot_rsqrt_powr.txt: exp2, exp2m1, log2, rSqrt,
hypot and powr (IEEE 754-2019 9.2) in all five rounding directions, from Python decimal alone.

Expected results:
- An exact result (the value is a decimal of at most 34 digits) takes the preferred exponent
  of IEEE 754-2019 9.2.2, or as near to it as 34 digits and the format allow: 0 for exp2,
  exp2m1 and log2; min(Q(x), Q(y)) for hypot; -floor(Q(x)/2) for rSqrt; floor(y Q(x)) for powr.
- Any other result is the value at two working precisions, rounded into decimal128 in the
  rounding direction; the two must agree, or the case is dropped.
- The special cases are written from 9.2.1's rules directly.
Flags: x inexact, u underflow, o overflow, i invalid, z divideByZero.

Usage: gen_exp2_log2_hypot_rsqrt_powr.py > native/transcendental_exp2_log2_hypot_rsqrt_powr.txt
"""

import random
import sys
from decimal import (ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_EVEN, ROUND_HALF_UP, Context, Decimal,
                     Inexact, Overflow, Underflow)
from fractions import Fraction

SEED = 20261216
MODES = {"TIES_TO_EVEN": ROUND_HALF_EVEN, "TIES_TO_AWAY": ROUND_HALF_UP, "TOWARD_ZERO": ROUND_DOWN,
         "TOWARD_POSITIVE": ROUND_CEILING, "TOWARD_NEGATIVE": ROUND_FLOOR}
BIG = dict(Emax=999999999, Emin=-999999999, traps=[])
NATIVE = {"exp2": "d128_exp2_ctx", "exp2m1": "d128_exp2m1_ctx", "log2": "d128_log2_ctx",
          "rsqrt": "d128_rSqrt_ctx", "hypot": "d128_hypot_ctx", "powr": "d128_powr_ctx"}
QMIN, QMAX = -6176, 6111
D = Decimal


def d128(mode):
    return Context(prec=34, rounding=MODES[mode], Emax=6144, Emin=-6143, clamp=1, traps=[])


def parse(s):
    """The decimal128 value the parser gives for s (ties to even)."""
    return d128("TIES_TO_EVEN").plus(D(s)) if D(s).is_finite() else D(s)


def ctx(prec):
    return Context(prec=prec, **BIG)


# MARK: - values


def value(op, x, y, prec):
    """op at about prec correct digits."""
    g = prec + 20
    if op in ("exp2", "exp2m1"):
        c = ctx(g + 10 + max(0, x.adjusted()) + max(0, -x.adjusted()))
        t = c.multiply(x, c.ln(D(2)))
        if op == "exp2":
            return c.exp(t)
        if x < -300:  # -1 and less than 10^-90: rounds as -1 + 10^-80 does
            return ctx(100).add(D(-1), D("1E-80"))
        if x.adjusted() < -200:
            return c.add(t, c.divide(c.multiply(t, t), 2))
        return c.subtract(c.exp(t), D(1))
    if op == "log2":
        c = ctx(g)
        return c.divide(c.ln(x), c.ln(D(2)))
    if op == "rsqrt":
        c = ctx(g + 10)
        return c.divide(D(1), c.sqrt(x))
    if op == "hypot":
        # The root r at g digits, then a quarter of its last unit toward the true value, from the exact
        # sum of squares: no rounding boundary of 34 digits lies between r and either neighbor at g digits,
        # so this rounds as the true value does, however deep its tail (hypot(max, 1) rounds up).
        e = ctx(14000)
        sq = e.add(e.multiply(x, x), e.multiply(y, y))
        c = ctx(g)
        r = c.sqrt(sq)
        side = e.compare(e.multiply(r, r), sq)
        if side == 0:
            return r
        quarter = D((0, (2, 5), r.adjusted() - g + 1 - 2))
        return ctx(g + 10).add(r, -quarter if side > 0 else quarter)
    if op == "powr":
        lx = ctx(g + 10).ln(x)
        u = ctx(g + 10).multiply(y, lx)
        return ctx(g + 10 + max(0, u.adjusted())).exp(u)
    raise ValueError(op)


def exact_value(op, x, y):
    """The value as an exact decimal (of any length) when it is one, else None."""
    big = ctx(12000)
    big.clear_flags()
    v = None
    if op in ("exp2", "exp2m1") and x == x.to_integral_value() and -2000 <= x <= 20000:
        v = big.power(D(2), int(x))
        if op == "exp2m1":
            v = big.subtract(v, D(1))
    elif op == "log2":
        k = round(float(value(op, x, y, 30)))
        if -25000 < k < 25000 and Fraction(x) == Fraction(2) ** k:
            return D(k)
        return None
    elif op == "rsqrt":
        v = big.divide(D(1), big.sqrt(x))
    elif op == "hypot":
        v = big.sqrt(big.add(big.multiply(x, x), big.multiply(y, y)))
    elif op == "powr":
        if x == 1:
            return D(1)
        fy = Fraction(y)
        if fy.denominator == 1 and abs(fy) <= 400:
            v = big.power(x, int(fy))
        elif fy.denominator <= 64:
            approx = d128("TIES_TO_EVEN").plus(value(op, x, y, 120))
            if not approx.is_finite():
                return None
            r = Fraction(approx)
            p = fy.numerator
            if r > 0 and (r ** fy.denominator == Fraction(x) ** p if p >= 0
                          else r ** fy.denominator * Fraction(x) ** (-p) == 1):
                return D(r.numerator) / D(r.denominator) if r.denominator == 1 else ctx(200).divide(
                    D(r.numerator), D(r.denominator))
            return None
    if v is None or big.flags[Inexact]:
        return None
    return v


def preferred(op, x, y):
    if op == "hypot":
        return min(x.as_tuple().exponent, y.as_tuple().exponent)
    if op == "rsqrt":
        return -(x.as_tuple().exponent // 2)
    if op == "powr":
        f = Fraction(y) * x.as_tuple().exponent
        return f.numerator // f.denominator
    return 0


def with_exponent(v, pref):
    """The exact v, of at most 34 digits, with the exponent nearest pref."""
    sign, digits, q = v.normalize(ctx(40)).as_tuple() if v != 0 else (v.as_tuple()[0], (0,), pref)
    if v == 0:
        return D((sign, (0,), max(QMIN, min(QMAX, pref))))
    lo, hi = q - (34 - len(digits)), q
    lo, hi = max(lo, QMIN), min(hi, QMAX)
    e = max(lo, min(hi, pref))
    return D((sign, tuple(digits) + (0,) * (q - e), e))


def flags_of(v, mode):
    c = d128(mode)
    c.clear_flags()
    r = c.plus(v)
    f = ("x" if c.flags[Inexact] else "") + ("u" if c.flags[Underflow] else "") + ("o" if c.flags[Overflow] else "")
    return r, f


def expected(op, x, y):
    """{mode: (result, flags)}, or None when the two precisions disagree."""
    v = exact_value(op, x, y)
    if v is not None:
        out = {}
        for m in MODES:
            r, f = flags_of(v, m)
            out[m] = (with_exponent(v, preferred(op, x, y)), "") if f == "" else (r, f)
        return out
    def wide(v):
        # beyond even the working range: past every decimal128 bound, on the same side
        if v.is_infinite():
            return D("1E+999999").copy_sign(v)
        return D("1E-999999") if v == 0 else v

    out = {}
    lo, hi = wide(value(op, x, y, 60)), wide(value(op, x, y, 140))
    for m in MODES:
        a = flags_of(lo, m)
        b = flags_of(hi, m)
        if str(a[0]) != str(b[0]) or a[1] != b[1]:
            return None
        out[m] = (a[0], a[1] if "x" in a[1] else a[1] + "x")
    return out


# MARK: - special cases (IEEE 754-2019 9.2.1)

INF, NINF, NAN, SNAN = D("Infinity"), D("-Infinity"), "NaN", "sNaN"


def special_unary(op):
    nan = [(NAN, "NaN", ""), (SNAN, "NaN", "i")]
    if op == "exp2":
        return nan + [("Infinity", "Infinity", ""), ("-Infinity", "0", ""), ("0", "1", ""), ("-0", "1", ""),
                      ("0E-5", "1", "")]
    if op == "exp2m1":
        return nan + [("Infinity", "Infinity", ""), ("-Infinity", "-1", ""), ("0", "0", ""), ("-0", "-0", ""),
                      ("0E-5", "0E-5", ""), ("-0E+3", "-0E+3", "")]
    if op == "log2":
        return nan + [("Infinity", "Infinity", ""), ("-Infinity", "NaN", "i"), ("0", "-Infinity", "z"),
                      ("-0", "-Infinity", "z"), ("-1", "NaN", "i"), ("-1E-6176", "NaN", "i"), ("1", "0", ""),
                      ("1.000", "0", "")]
    if op == "rsqrt":
        return nan + [("Infinity", "0", ""), ("-Infinity", "NaN", "i"), ("0", "Infinity", "z"),
                      ("-0", "-Infinity", "z"), ("0E+7", "Infinity", "z"), ("-4", "NaN", "i"),
                      ("-1E-6176", "NaN", "i")]
    raise ValueError(op)


def is_nan(s):
    return s in (NAN, SNAN)


def special_hypot(xs, ys):
    """Expected hypot for operands where either is a NaN, an infinity or a zero."""
    if SNAN in (xs, ys):
        return "NaN", "i"
    x, y = (None if is_nan(xs) else D(xs)), (None if is_nan(ys) else D(ys))
    if (x is not None and x.is_infinite()) or (y is not None and y.is_infinite()):
        return "Infinity", ""
    if x is None or y is None:
        return "NaN", ""
    if x == 0 and y == 0:
        return str(D((0, (0,), min(x.as_tuple().exponent, y.as_tuple().exponent)))), ""
    o = abs(y if x == 0 else x)
    return str(with_exponent(o, min(x.as_tuple().exponent, y.as_tuple().exponent))), ""


def special_powr(xs, ys):
    """Expected powr when a rule of 9.2.1 decides it, else None."""
    if SNAN in (xs, ys):
        return "NaN", "i"
    if is_nan(xs) or is_nan(ys):
        return "NaN", ""
    x, y = D(xs), D(ys)
    if x < 0 or (x.is_signed() and x != 0 and x.is_infinite()):
        return "NaN", "i"
    if y == 0:
        return ("NaN", "i") if (x == 0 or x.is_infinite()) else ("1", "")
    if x == 0:
        if y < 0:
            return ("Infinity", "") if y.is_infinite() else ("Infinity", "z")
        if y.is_infinite():
            return "0", ""
        return str(with_exponent(D(0), preferred("powr", x, y))), ""
    if x.is_infinite():
        return ("0", "") if y < 0 else ("Infinity", "")
    if y.is_infinite():
        if x == 1:
            return "NaN", "i"
        return ("Infinity", "") if (x < 1) == (y < 0) else ("0", "")
    return None


# MARK: - inputs

rng = random.Random(SEED)


def coeff(n):
    return str(rng.randint(10 ** (n - 1), 10 ** n - 1))


def num(lo, hi, neg=False):
    """A random decimal128 value of 1 to 34 digits with its first digit at 10^lo .. 10^hi."""
    n = rng.randint(1, 34)
    s = parse(f"{coeff(n)}E{rng.randint(lo, hi) - n + 1}")
    return -s if neg else s


def sgn():
    return rng.random() < .5


def inputs(op):
    out = []
    if op == "exp2":
        out += [D(k) for k in rng.sample(range(-60, 125), 60)]
        out += [D(s) for s in ("0.5", "-0.5", "1.5", "1E-40", "-1E-40", "1E-6176", "-1E-6176", "20414", "20414.5",
                               "20415", "-20514", "-20516", "-20518", "-20600", "999999", "-999999", "1E+6",
                               "-1E+6", "1E+100", "-1E+100", "113", "-49", "-50", "112", "-48")]
        out += [num(-3, 4, sgn()) for _ in range(260)] + [num(-40, -4, sgn()) for _ in range(40)]
    elif op == "exp2m1":
        out += [D(k) for k in rng.sample(range(-60, 125), 60)]
        out += [D(s) for s in ("0.5", "-0.5", "1E-40", "-1E-40", "1E-6176", "-1E-6176", "-200", "-120", "21000",
                               "21001", "20414", "20415", "-1E+6", "1E+6", "-1E+100", "112", "113", "-34", "-35")]
        out += [num(-3, 4, sgn()) for _ in range(260)] + [num(-200, -4, sgn()) for _ in range(40)]
    elif op == "log2":
        out += [parse(str(Fraction(2) ** k)) if k >= 0 else parse(str(ctx(100).power(D(2), k)))
                for k in rng.sample(range(-48, 113), 60)]
        out += [D(s) for s in ("0.5", "2", "3", "1E-6176", "9.999999999999999999999999999999999E+6144", "10",
                               "1E+100", "1E-100", "1.000000000000000000000000000000001",
                               "0.9999999999999999999999999999999999")]
        out += [num(-6170, 6140) for _ in range(200)]
        out += [ctx(200).add(D(1), num(-34, -2, sgn())) for _ in range(60)] + [num(-3, 3) for _ in range(40)]
    elif op == "rsqrt":
        for _ in range(60):
            u = D(rng.randint(1, 10 ** 8)).scaleb(-rng.randint(0, 12))
            sq = ctx(200).multiply(u, u)
            out.append(parse(str(sq)) if sgn() else parse(str(ctx(200).divide(D(1), sq))))
        out += [D(s) for s in ("4", "0.25", "1E+2", "1E+1", "1E-6176", "1E-6175", "4E-6176",
                               "9.999999999999999999999999999999999E+6144", "1E+6144", "2", "0.04", "400E-2")]
        out += [num(-6170, 6140) for _ in range(240)] + [num(-3, 3) for _ in range(60)]
    return out


def inputs2(op):
    out = []
    if op == "hypot":
        for _ in range(60):  # Pythagorean triples, scaled
            m, n = rng.randint(2, 10 ** 8), rng.randint(1, 10 ** 8)
            if m <= n:
                m, n = n + 1, m
            s = rng.randint(-20, 5)
            out.append((parse(str(D(m * m - n * n).scaleb(s))), parse(str(D(2 * m * n).scaleb(s)))))
        for gap in (17, 18, 19, 20, 21, 22, 40):
            x = num(-30, 30)
            out.append((x, parse(f"{coeff(rng.randint(1, 34))}E{x.adjusted() - gap - 33}")))
        out += [(D(a), D(b)) for a, b in (("3", "4"), ("3E+2", "4E+1"), ("1", "1"), ("-3", "-4"), ("5E-6176", "1E-6176"),
                                           ("9E+6144", "9E+6144"), ("7E+6144", "7E+6144"), ("1E-6176", "1E-6176"),
                                           ("9.999999999999999999999999999999999E+6144", "1"))]
        out += [(num(-50, 50, sgn()), num(-50, 50, sgn())) for _ in range(200)]
        out += [(num(6100, 6144, sgn()), num(6100, 6144, sgn())) for _ in range(30)]
        out += [(num(-6170, -6100, sgn()), num(-6170, -6100, sgn())) for _ in range(30)]
        out += [(num(-3, 3, sgn()), num(-3, 3, sgn())) for _ in range(60)]
    elif op == "powr":
        for _ in range(50):  # exact candidates
            b = rng.randint(2, 50)
            y = rng.choice(["0.5", "-0.5", "1.5", "0.25", "2.5", "0.2", "-0.2", "0.125", "3.5", "-1.5", "2", "3", "-2"])
            q = Fraction(D(y)).denominator
            out.append((parse(str(D(b) ** q * (D(10) ** (q * rng.randint(-3, 3))))), D(y)))
        out += [(D(a), D(b)) for a, b in (("2", "0.5"), ("1.00", "2"), ("1.00", "1.234567"), ("4", "0.5"),
                                           ("1E+2", "0.5"), ("10", "6145"), ("10", "-6177"), ("10", "-6200"),
                                           ("0.1", "6200"), ("2", "20415"), ("1.5", "3"), ("1.05", "40"))]
        out += [(num(-50, 50), num(-6, 2, sgn())) for _ in range(120)]
        out += [(parse("1.0" + coeff(rng.randint(1, 30))), D("0.08333333333333333333333333333333333"))
                for _ in range(40)]
        for _ in range(60):
            d = num(-34, -3)
            out.append((parse(str(ctx(200).add(D(1), d if sgn() else -d))), num(-12, 3, sgn())))
        out += [(num(-6, 6), D(rng.randint(-40, 40) or 3)) for _ in range(40)]
        out += [(num(-6, 6), num(-1, 4, sgn())) for _ in range(40)]
    return out


def main():
    lines, counts = [], {}
    for op in ("exp2", "exp2m1", "log2", "rsqrt", "hypot", "powr"):
        body, special, active, dropped = [], 0, 0, 0
        if op in ("hypot", "powr"):
            vals = ["NaN", "sNaN", "Infinity", "-Infinity", "0", "-0", "0E-5", "1", "1.00", "2", "0.5", "-2",
                    "3E-2", "-0E+4"]
            for a in vals:
                for b in vals:
                    want = special_hypot(a, b) if op == "hypot" else special_powr(a, b)
                    if op == "hypot" and not (is_nan(a) or is_nan(b) or D(a).is_infinite() or D(b).is_infinite()
                                              or D(a) == 0 or D(b) == 0):
                        continue
                    if want is None:
                        continue
                    for m in MODES:
                        body.append(f"{NATIVE[op]} {m} {a} {b} -> {want[0]}" + (f" {want[1]}" if want[1] else ""))
                        special += 1
            cases = inputs2(op)
        else:
            for a, r, f in special_unary(op):
                for m in MODES:
                    body.append(f"{NATIVE[op]} {m} {a} -> {r}" + (f" {f}" if f else ""))
                    special += 1
            cases = [(x, None) for x in inputs(op)]
        seen = set()
        for x, y in cases:
            x, y = parse(str(x)), (None if y is None else parse(str(y)))  # as the port's parser reads them
            key = (str(x), str(y))
            if key in seen:
                continue
            seen.add(key)
            if op == "powr" and special_powr(str(x), str(y)) is not None:
                continue
            want = expected(op, x, y)
            if want is None:
                dropped += 1
                continue
            args = f"{x}" if y is None else f"{x} {y}"
            for m in MODES:
                r, f = want[m]
                body.append(f"{NATIVE[op]} {m} {args} -> {r}" + (f" {f}" if f else ""))
                active += 1
        counts[op] = (special, active, dropped)
        lines.append(f"// --- {op}: {special} special, {active} active ({dropped} inputs dropped: precisions disagreed)")
        lines += body
    total_s = sum(c[0] for c in counts.values())
    total_a = sum(c[1] for c in counts.values())
    head = [
        "// transcendental_exp2_log2_hypot_rsqrt_powr -- exp2(x) = 2^x, exp2m1(x) = 2^x - 1, log2(x),",
        "// rSqrt(x) = 1/sqrt(x), hypot(x, y) = sqrt(x^2 + y^2) and powr(x, y) = e^(y log x) (IEEE 754-2019",
        "// 9.2), all five rounding directions. Generated by rosetta/gen_exp2_log2_hypot_rsqrt_powr.py",
        f"// (seed {SEED}). Native dialect: <op> <MODE> <args> -> <result> [flags]; flags x inexact,",
        "// u underflow, o overflow, i invalid, z divideByZero. Results are Python decimal's, not a",
        "// port's: an exact result with the preferred exponent of 9.2.2 (0; min(Q(x), Q(y)) for hypot;",
        "// -floor(Q(x)/2) for rSqrt; floor(y Q(x)) for powr), or as near as 34 digits allow; any other",
        "// the value at two working precisions, which must agree, rounded once. Special cases from 9.2.1.",
        f"// {total_s} special, {total_a} active.",
    ]
    sys.stdout.write("\n".join(head + lines) + "\n")


if __name__ == "__main__":
    main()
