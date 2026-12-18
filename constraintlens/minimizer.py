"""Delta-debugging minimiser for reproducible dependency conflicts.

The result is 1-minimal relative to the supplied requirement lines and the
resolver's classification: removing any one remaining line no longer produces
a classified conflict. This is not necessarily a globally smallest subset.
"""
from __future__ import annotations

from collections.abc import Callable

from .models import (
    RequirementLine, ReductionStep, MinimizationResult,
    ResolverResult, ResolutionKind,
)
from .requirements_parser import render_requirements


ResolverFunction = Callable[[str], ResolverResult]


def ddmin(
    lines: list[RequirementLine],
    resolver: ResolverFunction,
) -> MinimizationResult:
    """Apply classic chunk-based ddmin to a set of requirement lines."""
    original = list(lines)
    current = list(lines)
    steps: list[ReductionStep] = []
    checks = 0

    def still_conflicts(candidate: list[RequirementLine]) -> bool:
        nonlocal checks
        checks += 1
        if not candidate:
            return False
        result = resolver(render_requirements(candidate))
        return result.kind == ResolutionKind.CONFLICT

    # Confirm the initial set still reproduces a conflict.
    if not still_conflicts(current):
        raise ValueError(
            "The supplied requirements did not reproduce a dependency conflict. "
            "Minimisation has been stopped."
        )

    granularity = 2
    step_number = 0

    while len(current) >= 2:
        chunk_size = (len(current) + granularity - 1) // granularity
        reduced = False

        chunks = [
            current[index:index + chunk_size]
            for index in range(0, len(current), chunk_size)
        ]

        # First test each chunk's complement. If it still conflicts, the
        # removed chunk was unnecessary and can be discarded.
        for chunk_index, chunk in enumerate(chunks):
            candidate = [item for item in current if item not in chunk]
            if not candidate:
                continue
            if still_conflicts(candidate):
                step_number += 1
                removed = {item.line_number for item in chunk}
                current = candidate
                steps.append(
                    ReductionStep(
                        step_number=step_number,
                        action="remove_chunk",
                        tested_lines=sorted(removed),
                        remaining_lines=[item.line_number for item in current],
                        outcome="conflict_preserved",
                        explanation=(
                            f"Removed {len(chunk)} requirement(s); the conflict "
                            "was still reproduced."
                        ),
                    )
                )
                granularity = max(granularity - 1, 2)
                reduced = True
                break

        if reduced:
            continue

        # If no complement works, increase granularity and test smaller chunks.
        if granularity >= len(current):
            break
        granularity = min(len(current), granularity * 2)

    # Verify 1-minimality explicitly: remove each remaining line individually.
    one_minimal = True
    for item in list(current):
        candidate = [entry for entry in current if entry.line_number != item.line_number]
        if candidate and still_conflicts(candidate):
            one_minimal = False
            step_number += 1
            current = candidate
            steps.append(
                ReductionStep(
                    step_number=step_number,
                    action="single_line_check",
                    tested_lines=[item.line_number],
                    remaining_lines=[entry.line_number for entry in current],
                    outcome="conflict_preserved",
                    explanation=(
                        f"Removing line {item.line_number} still reproduces the "
                        "conflict; the subset was reduced further."
                    ),
                )
            )

    # A final verification makes the result reproducible and guards against
    # accidental state mistakes in the reduction loop.
    final_check = resolver(render_requirements(current))
    checks += 1
    if final_check.kind != ResolutionKind.CONFLICT:
        raise RuntimeError(
            "Final minimised subset did not reproduce the original conflict. "
            "The resolver may be nondeterministic or the network/index changed."
        )

    # Explicit one-at-a-time proof for the final subset.
    for item in current:
        candidate = [entry for entry in current if entry.line_number != item.line_number]
        if candidate:
            result = resolver(render_requirements(candidate))
            checks += 1
            if result.kind == ResolutionKind.CONFLICT:
                one_minimal = False

    return MinimizationResult(
        original_lines=original,
        minimal_lines=current,
        steps=steps,
        resolver_checks=checks,
        is_one_minimal=one_minimal,
        note=(
            "1-minimality is relative to these input lines and the resolver's "
            "observed result. It is not a guarantee of globally smallest cardinality."
        ),
    )
