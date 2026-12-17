"""Number helpers used at query time (no dependencies)."""
from __future__ import annotations

UNITS = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
         "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def int_to_words(n: int) -> str:
    if n <= 0 or n >= 1_000_000:
        return str(n)
    if n >= 1000:
        th, rest = divmod(n, 1000)
        return f"{int_to_words(th)} thousand" + (f" {int_to_words(rest)}" if rest else "")
    parts = []
    h, rest = divmod(n, 100)
    if h:
        parts.append(f"{UNITS[h]} hundred")
    if rest:
        if parts:
            parts.append("and")
        if rest < 20:
            parts.append(UNITS[rest])
        else:
            t, u = divmod(rest, 10)
            parts.append(TENS[t] + (f"-{UNITS[u]}" if u else ""))
    return " ".join(parts)


def prime_factors(n: int) -> list[int]:
    out, d = [], 2
    while d * d <= n:
        while n % d == 0:
            out.append(d)
            n //= d
        d += 1
    if n > 1:
        out.append(n)
    return out


def factor_string(n: int) -> str:
    from collections import Counter
    if n < 2:
        return str(n)
    c = Counter(prime_factors(n))
    return " × ".join(f"{p}^{e}" if e > 1 else str(p) for p, e in sorted(c.items()))


def properties(n: int) -> list[str]:
    """Plain arithmetic facts about n (calculated, not interpretations)."""
    facts = []
    if n < 2:
        return facts
    pf = prime_factors(n)
    facts.append(f"{n} is prime" if len(pf) == 1 else f"{n} = {factor_string(n)}")
    r = int(round(n ** 0.5))
    if r * r == n:
        facts.append(f"{n} is the square of {r} ({r} × {r})")
    c = int(round(n ** (1 / 3)))
    if c ** 3 == n and n > 1:
        facts.append(f"{n} is the cube of {c}")
    k = int(((8 * n + 1) ** 0.5 - 1) / 2)
    if k * (k + 1) // 2 == n and k > 1:
        facts.append(f"{n} is the triangular number of {k} (1 + 2 + … + {k})")
    return facts
