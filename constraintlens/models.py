"""Typed data models shared by the ConstraintLens engine.

The models intentionally distinguish a dependency-resolution conflict from any
other resolver failure (network failure, invalid input, unavailable interpreter,
etc.). Treating every non-zero exit code as a dependency conflict would produce
misleading minimisation results.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ResolutionKind(str, Enum):
    SUCCESS = "success"
    CONFLICT = "conflict"
    ERROR = "error"
    UNSUPPORTED = "unsupported"


@dataclass
class ResolverResult:
    kind: ResolutionKind
    command: list[str]
    returncode: int | None
    stdout: str = ""
    stderr: str = ""
    duration_seconds: float = 0.0
    compiled_requirements: str = ""
    message: str = ""

    @property
    def succeeded(self) -> bool:
        return self.kind == ResolutionKind.SUCCESS

    @property
    def is_conflict(self) -> bool:
        return self.kind == ResolutionKind.CONFLICT

    @property
    def combined_output(self) -> str:
        return "\n".join(part for part in (self.stdout, self.stderr) if part).strip()


@dataclass
class RequirementLine:
    """A parsed requirement line while retaining the original source text."""

    original: str
    requirement: str
    line_number: int
    editable: bool = False


@dataclass
class ReductionStep:
    step_number: int
    action: str
    tested_lines: list[int]
    remaining_lines: list[int]
    outcome: str
    explanation: str


@dataclass
class MinimizationResult:
    original_lines: list[RequirementLine]
    minimal_lines: list[RequirementLine]
    steps: list[ReductionStep]
    resolver_checks: int
    is_one_minimal: bool
    note: str = ""

    @property
    def original_count(self) -> int:
        return len(self.original_lines)

    @property
    def minimal_count(self) -> int:
        return len(self.minimal_lines)

    @property
    def reduction_percent(self) -> float:
        if not self.original_count:
            return 0.0
        return (1 - self.minimal_count / self.original_count) * 100


@dataclass
class RepairCandidate:
    title: str
    original_requirement: str
    proposed_requirement: str
    changed_package: str
    strategy: str
    verified: bool
    resolver_result: ResolverResult
    explanation: str = ""


@dataclass
class AnalysisBundle:
    original_text: str
    resolver_result: ResolverResult
    minimization: MinimizationResult | None = None
    repairs: list[RepairCandidate] = field(default_factory=list)
    graph_nodes: list[dict[str, Any]] = field(default_factory=list)
    graph_edges: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
