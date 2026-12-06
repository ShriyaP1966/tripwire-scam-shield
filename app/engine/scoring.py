"""Weighted log-odds scoring with a ledger that sums exactly to the logit.

logit = prior + sum(category totals) + guard + positive context - counter-evidence
score = 100 * sigmoid(logit)

Within a category, signals are sorted by weight and the i-th one counts weight * decay**i, then the
category total is capped (diminishing returns, so repeated wording cannot inflate the score). Totals
are rounded first and the rounding remainder is given to the largest line, so the displayed lines add
up to the displayed logit exactly. Each category total is a non-decreasing function of its members,
which makes the score monotonic: adding a risk signal never lowers it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class Line:
    """One ledger line: a weight, its value after decay, and the spans behind it."""

    id: str
    kind: str  # prior | signal | url | email | guard | context | counter
    category: str
    key: str
    weight: float
    params: dict[str, str] = field(default_factory=dict)
    spans: list[tuple[int, int]] = field(default_factory=list)
    value: float = 0.0
    suppressed: str | None = None


def sigmoid(x: float) -> float:
    """Logistic function, safe for large inputs."""
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    z = math.exp(x)
    return z / (1.0 + z)


def to_score(logit: float) -> int:
    """Turn a logit into a 1-99 score. Never 0 or 100: Tripwire gives no guarantees."""
    return int(round(100 * sigmoid(logit)))


def _distribute(lines: list[Line], total: float, decimals: int) -> None:
    """Set line values (already proportional) so the rounded lines sum to the rounded total."""
    if not lines:
        return
    for ln in lines:
        ln.value = round(ln.value, decimals)
    diff = round(round(total, decimals) - sum(ln.value for ln in lines), decimals)
    if diff:
        biggest = max(lines, key=lambda ln: abs(ln.value))
        biggest.value = round(biggest.value + diff, decimals)


def aggregate(lines: list[Line], cap: float | None, decay: float, decimals: int) -> float:
    """Apply decay and cap to one category; returns the rounded category total."""
    if not lines:
        return 0.0
    lines.sort(key=lambda ln: (-ln.weight, ln.id))
    raw = [ln.weight * decay**i for i, ln in enumerate(lines)]
    total = sum(raw)
    scale = cap / total if cap is not None and total > cap else 1.0
    for ln, r in zip(lines, raw, strict=True):
        ln.value = r * scale
    final = round(total * scale, decimals)
    _distribute(lines, final, decimals)
    return final


def aggregate_counter(lines: list[Line], cap: float, decimals: int) -> float:
    """Counter-evidence lines are negative; their total magnitude is capped."""
    if not lines:
        return 0.0
    total = sum(ln.weight for ln in lines)
    scale = cap / total if total > cap else 1.0
    for ln in lines:
        ln.value = -ln.weight * scale
    final = -round(min(total, cap), decimals)
    _distribute(lines, final, decimals)
    return final
