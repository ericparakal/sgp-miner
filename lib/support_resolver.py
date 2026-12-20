# Copyright 2026 Dr. Eric George Parakal
# SPDX-License-Identifier: Apache-2.0
"""Support resolver — the user-facing configuration layer that sits *outside* the mining engine.

    user config (percent or absolute)
        -> resolve_support()          <- population size, ceiling rule, validation
        -> resolved integer min_support
        -> SGP Miner engine           <- unchanged; never sees a percentage

**The engine's `min_support` parameter does not change.** Everything here is upstream of it. Support, thresholds
and caps are supplied by configuration
rather than compiled into the mining core.

Three rules:

1. **Population base** — the percentage applies to the *actual mining population* passed to the miner, not to any
   larger source population. The size and identity of that population are recorded.
2. **Rounding** — **ceiling**, so that "5%" means *at least* 5%.
3. **Cap** — the pattern-enumeration cap is a **separate** safety control and is never conflated with support.
   Exceeding it never changes the resolved support. What happens instead is decided by the engine's threshold
   policy, not here: where the cap boundary separates, the engine raises Δ above the requested value and
   continues; where an equal-Δ tie straddles the boundary, the tie rule applies (fail: the run
   stops; evict-all: every tied pattern is removed). Every outcome is reported with
   the requested percentage and the resolved count.

**Exact arithmetic, not floats.** Binary floating point disagrees with exact arithmetic on roughly **0.9% of
percentage/population combinations** — 628 disagreements in a systematic search over 70,000 pairs. For example
`ceil(0.07 * 100)` returns 8 by float and **7** exactly, because 7% of 100 evaluates to 7.000000000000001 in
binary. A single-unit difference in resolved support is a *different mining run*: it would
make a backward-compatibility test compare two populations and report the difference as a failure. `Decimal` and
`Fraction` are therefore used throughout, with no float anywhere in the resolution path.

**Field naming is deliberately explicit.** A bare `min_support` at this layer would be ambiguous: the name is
commonly used both for percentile-style settings and for the miner's own
integer parameter. Here the user-facing fields are `requested_support_percent` and `resolved_min_support_count`;
`min_support` appears only where the engine receives it.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from fractions import Fraction
from typing import Any, Dict, Optional, Union

RESOLVER_VERSION = "support-resolver-1"
ROUNDING_RULE = "ceil"


class SupportConfigurationError(ValueError):
    """The requested support cannot be resolved. Raised before mining starts; nothing is silently adjusted."""


def resolve_support(
    *,
    population_size: int,
    population_identity: str,
    requested_percent: Optional[Union[str, float, Decimal]] = None,
    requested_absolute: Optional[int] = None,
    pattern_enumeration_cap: int = 100000,
) -> Dict[str, Any]:
    """Resolve a support request into the integer the engine will receive.

    Exactly one of `requested_percent` or `requested_absolute` must be given. Returns the full record — the
    request, the population it was applied to, the rule used and the resolved count — so a run can *declare* what
    it used rather than a reader having to reconstruct it.
    """
    if (requested_percent is None) == (requested_absolute is None):
        raise SupportConfigurationError(
            "supply exactly one of requested_support_percent or requested_min_support_count; "
            f"got percent={requested_percent!r}, absolute={requested_absolute!r}")

    if not isinstance(population_size, int) or population_size < 1:
        raise SupportConfigurationError(
            f"mining population size must be a positive integer, got {population_size!r}. "
            "The percentage is meaningless without the population it applies to.")

    record: Dict[str, Any] = {
        "resolver_version": RESOLVER_VERSION,
        "mining_population_size": population_size,
        "mining_population_identity": population_identity,
        "support_rounding_rule": ROUNDING_RULE,
        "pattern_enumeration_cap": pattern_enumeration_cap,
        "cap_note": ("the enumeration cap is a separate safety control, never a support adjustment. If it is "
                     "exceeded the support is unchanged; the engine either raises Δ above the requested value "
                     "and continues (separable boundary), or applies the tie rule to an equal-Δ tie at the "
                     "boundary (fail: the run stops; evict-all: every tied pattern is removed)"),
    }

    if requested_percent is not None:
        try:
            pct = Decimal(str(requested_percent))
        except (InvalidOperation, TypeError) as exc:
            raise SupportConfigurationError(
                f"requested_support_percent {requested_percent!r} is not a number") from exc
        if not pct.is_finite():
            raise SupportConfigurationError(f"requested_support_percent {pct} is not finite")
        if pct <= 0:
            raise SupportConfigurationError(
                f"requested_support_percent must be greater than 0, got {pct}")
        if pct > 100:
            raise SupportConfigurationError(
                f"requested_support_percent must not exceed 100, got {pct}. "
                "A support above the population size can never be satisfied.")

        # exact: ceil(pct * N / 100) with no binary floating point anywhere
        exact = Fraction(pct) * Fraction(population_size) / Fraction(100)
        resolved = -((-exact.numerator) // exact.denominator)   # integer ceiling

        record.update({
            "request_mode": "percent",
            "requested_support_percent": str(pct),
            "exact_value_before_rounding": f"{exact.numerator}/{exact.denominator}",
            "exact_value_decimal": str(Decimal(exact.numerator) / Decimal(exact.denominator)),
            "resolved_min_support_count": resolved,
            "resolved_percent_of_population": str(
                (Decimal(resolved) / Decimal(population_size) * Decimal(100)).quantize(Decimal("0.0001"))),
        })
    else:
        if not isinstance(requested_absolute, int) or requested_absolute < 1:
            raise SupportConfigurationError(
                f"requested_min_support_count must be a positive integer, got {requested_absolute!r}")
        if requested_absolute > population_size:
            raise SupportConfigurationError(
                f"requested_min_support_count {requested_absolute} exceeds the mining population "
                f"{population_size}; no pattern can satisfy it")
        record.update({
            "request_mode": "absolute",
            "requested_min_support_count": requested_absolute,
            "resolved_min_support_count": requested_absolute,
            "resolved_percent_of_population": str(
                (Decimal(requested_absolute) / Decimal(population_size) * Decimal(100)).quantize(
                    Decimal("0.0001"))),
        })

    resolved = record["resolved_min_support_count"]
    if resolved > population_size:
        raise SupportConfigurationError(
            f"resolved support {resolved} exceeds the mining population {population_size}")
    if resolved < 1:
        raise SupportConfigurationError(f"resolved support {resolved} is below 1")

    # A support of 1 is arithmetically valid and practically extreme: every pattern occurring anywhere is
    # frequent. The run is permitted, but the record warns, so that a subsequent cap event (Δ raised, or a
    # boundary tie handled by the effective tie policy) is attributable.
    if resolved == 1:
        record["warning"] = (
            "resolved support is 1: every pattern occurring in any graph is frequent. The enumeration cap is "
            "very likely to be exceeded; the resulting Δ raise or boundary-tie outcome will be a consequence of the "
            "resolved support, not a defect.")
    return record


def cap_reached_message(record: Dict[str, Any]) -> str:
    """The message when the enumeration cap is exceeded — naming the request as well as the resolved count.

    Exceeding the cap has two engine outcomes (Δ raised and the run continues, or an equal-Δ boundary tie and the
    tie rule stops the run or removes every tied pattern); the support is unchanged
    in every case. Without the requested percentage the operator has to
    work backwards from an integer to find out what they asked for.
    """
    if record.get("request_mode") == "percent":
        req = f"requested support {record['requested_support_percent']}%"
    else:
        req = f"requested support {record['resolved_min_support_count']} (absolute)"
    return (f"{req}; mining population {record['mining_population_size']} "
            f"({record['mining_population_identity']}); resolved support "
            f"{record['resolved_min_support_count']}; enumeration cap "
            f"{record['pattern_enumeration_cap']} exceeded. The support is NOT silently adjusted: the engine "
            "either raises Δ above the requested value and continues, or applies the effective tie policy to an "
            "equal-Δ boundary tie (fail: the run stops; evict-all: every tied pattern is removed). Check effective Δ against "
            "requested Δ before comparing results.")


def percent_interval_for(target_support: int, population_size: int) -> Dict[str, str]:
    """The percentage interval that ceiling-resolves to exactly `target_support`.

    Needed for backward-compatibility testing: a round percentage will usually resolve to a *different* support
    than an earlier run used. For example, on 5,080 objects 5% resolves to 254, not 250 — so testing "5% against the
    a stored S=250 result" would compare two different mining runs and report the difference as a failure.
    """
    lo = Fraction(target_support - 1) * 100 / Fraction(population_size)
    hi = Fraction(target_support) * 100 / Fraction(population_size)
    return {
        "target_support": target_support,
        "population_size": population_size,
        "open_lower_bound_percent": str(Decimal(lo.numerator) / Decimal(lo.denominator)),
        "inclusive_upper_bound_percent": str(Decimal(hi.numerator) / Decimal(hi.denominator)),
        "note": ("any p with lower < p <= upper resolves to the target. Choose a value comfortably inside the "
                 "interval rather than at the endpoint."),
    }
