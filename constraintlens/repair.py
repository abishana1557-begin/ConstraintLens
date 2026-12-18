"""Conservative repair candidate generation and resolver verification.

This first implementation proposes a small, transparent class of repairs:
relax exact `==` pins on the 1-minimal conflicting requirements to `>=`.
It does not silently choose arbitrary package versions. A candidate is shown as
Resolution Verified only when uv successfully resolves the complete candidate
manifest.
"""
from __future__ import annotations

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet

from .models import RequirementLine, RepairCandidate, ResolutionKind, ResolverResult
from .requirements_parser import render_requirements


def generate_relaxation_candidates(
    all_lines: list[RequirementLine],
    conflict_lines: list[RequirementLine],
    resolver,
    *,
    max_candidates: int = 6,
) -> list[RepairCandidate]:
    candidates: list[RepairCandidate] = []
    conflict_numbers = {line.line_number for line in conflict_lines}

    for line in conflict_lines:
        if len(candidates) >= max_candidates:
            break
        try:
            requirement = Requirement(line.requirement)
        except Exception:
            continue

        exact_pins = [
            spec for spec in requirement.specifier
            if spec.operator == "==" and "*" not in spec.version
        ]
        if not exact_pins:
            continue

        # Replace exact pins with a lower-bound candidate. This is a hypothesis,
        # not a claim that the newer release is API-compatible.
        pinned_version = exact_pins[0].version
        new_specifiers = [
            spec for spec in requirement.specifier
            if not (spec.operator == "==" and spec.version == pinned_version)
        ]
        new_specifiers.append(f">={pinned_version}")
        proposed = f"{requirement.name}{requirement.extras and '[' + ','.join(sorted(requirement.extras)) + ']' or ''}{','.join(str(s) for s in new_specifiers)}"
        if requirement.marker:
            proposed += f"; {requirement.marker}"

        changed = []
        for existing in all_lines:
            if existing.line_number == line.line_number:
                changed.append(
                    RequirementLine(
                        original=proposed,
                        requirement=proposed,
                        line_number=existing.line_number,
                    )
                )
            else:
                changed.append(existing)

        result: ResolverResult = resolver(render_requirements(changed))
        verified = result.kind == ResolutionKind.SUCCESS
        candidates.append(
            RepairCandidate(
                title=f"Relax exact pin for {requirement.name}",
                original_requirement=line.requirement,
                proposed_requirement=proposed,
                changed_package=requirement.name,
                strategy="Exact pin relaxation",
                verified=verified,
                resolver_result=result,
                explanation=(
                    "The complete modified manifest resolved successfully."
                    if verified
                    else "This candidate did not resolve successfully."
                ),
            )
        )

    return candidates
