"""Build an evidence-conscious graph from explicit requirements.

A requirements.txt file alone does not contain the transitive dependency graph.
This module therefore only draws direct user-specified constraints. It does not
invent transitive edges. A future resolver-metadata adapter can add proven
transitive edges when reliable structured evidence is available.
"""
from __future__ import annotations

from collections import defaultdict
from packaging.requirements import Requirement

from .models import RequirementLine


def build_direct_constraint_graph(
    all_lines: list[RequirementLine],
    conflict_lines: list[RequirementLine],
) -> tuple[list[dict], list[dict]]:
    conflict_numbers = {line.line_number for line in conflict_lines}
    nodes = []
    edges = []
    seen = set()

    for line in all_lines:
        try:
            req = Requirement(line.requirement)
        except Exception:
            continue
        key = req.name.lower().replace("_", "-")
        if key in seen:
            continue
        seen.add(key)
        nodes.append({
            "id": key,
            "label": req.name,
            "title": f"{req.name}\nConstraint: {req.specifier or 'any version'}",
            "color": "#E36D6D" if line.line_number in conflict_numbers else "#6E91D9",
            "shape": "dot",
            "size": 24 if line.line_number in conflict_numbers else 17,
        })

    # The source manifest does not specify package-to-package relationships.
    # Display direct requirement nodes only until dependency metadata is
    # independently retrieved and validated.
    return nodes, edges
