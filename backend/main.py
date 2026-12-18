from __future__ import annotations

import re
from datetime import datetime, timezone
import os
from typing import Any

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from packaging.requirements import Requirement

from constraintlens.requirements_parser import parse_requirements, render_requirements, RequirementsParseError
from constraintlens.resolver import resolve_requirements, find_uv
from constraintlens.models import ResolutionKind, ResolverResult
from constraintlens.minimizer import ddmin
from constraintlens.repair import generate_relaxation_candidates

app = FastAPI(title="ConstraintLens API", version="1.0.0", description="Python dependency conflict analysis")
cors_origins = [origin.strip() for origin in os.getenv("CONSTRAINTLENS_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if origin.strip()]
app.add_middleware(CORSMiddleware, allow_origins=cors_origins, allow_credentials=True, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

class AnalyzeRequest(BaseModel):
    requirements: str = Field(min_length=1, max_length=20000)
    python_version: str | None = None
    timeout_seconds: int = Field(default=90, ge=5, le=180)

class RequirementUpload(BaseModel):
    requirements: str


def _package_name(line: str) -> str:
    try:
        return Requirement(line).name
    except Exception:
        return line.split("[", 1)[0].split("<", 1)[0].split(">", 1)[0].split("=", 1)[0].strip()


def _graph(lines: list[Any], compiled: str = "", conflict_lines: list[Any] | None = None) -> tuple[list[dict], list[dict]]:
    """Build only relationships evidenced by uv's annotated compiled output.

    Direct requirements are shown as roots. Transitive nodes are included when
    uv emits them. An edge is added only when a `# via package` annotation names
    a parent that is present in the graph; we never invent dependency edges.
    """
    conflict_numbers = {x.line_number for x in (conflict_lines or [])}
    nodes: list[dict] = []
    edges: list[dict] = []
    name_to_id: dict[str, str] = {}
    for index, line in enumerate(lines):
        name = _package_name(line.requirement)
        key = f"req-{line.line_number}"
        nodes.append({"id": key, "label": name, "detail": line.requirement, "kind": "root", "conflict": line.line_number in conflict_numbers})
        name_to_id.setdefault(name.lower(), key)
    annotations: list[tuple[str, list[str]]] = []
    last_package: str | None = None
    for raw in compiled.splitlines():
        stripped = raw.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            match = re.search(r"\bvia\s+(.+)$", stripped, flags=re.IGNORECASE)
            if match and last_package:
                parents = [part.strip().split()[0] for part in match.group(1).split(",") if part.strip()]
                annotations.append((last_package, parents))
            continue
        if stripped.startswith("-"):
            continue
        try:
            req = Requirement(stripped.split("#", 1)[0].strip())
        except Exception:
            last_package = None
            continue
        name = req.name
        last_package = name.lower()
        if name.lower() not in name_to_id:
            key = f"dep-{len(nodes)}"
            name_to_id[name.lower()] = key
            nodes.append({"id": key, "label": name, "detail": str(req.specifier) or "resolved", "kind": "leaf", "conflict": False})
        # Also support inline annotations, should a resolver version emit them.
        inline = stripped.partition("#")[2]
        match = re.search(r"\bvia\s+(.+)$", inline, flags=re.IGNORECASE)
        if match:
            parents = [part.strip().split()[0] for part in match.group(1).split(",") if part.strip()]
            annotations.append((name.lower(), parents))
    for child, parents in annotations:
        for parent in parents:
            source = name_to_id.get(parent.lower())
            target = name_to_id.get(child)
            if source and target and source != target:
                edges.append({"id": f"e-{source}-{target}", "source": source, "target": target, "conflict": False})
    # A synthetic conflict junction is shown only when multiple supplied lines
    # for the same normalized package are in the resolver-confirmed minimal set.
    grouped: dict[str, list[str]] = {}
    for line in lines:
        if line.line_number in conflict_numbers:
            grouped.setdefault(_package_name(line.requirement).lower(), []).append(f"req-{line.line_number}")
    for package, sources in grouped.items():
        if len(sources) > 1:
            conflict_id = f"conflict-{package}"
            nodes.append({"id": conflict_id, "label": f"Conflict: {package}", "detail": "Incompatible constraints", "kind": "conflict", "conflict": True})
            for source in sources:
                edges.append({"id": f"e-{source}-{conflict_id}", "source": source, "target": conflict_id, "conflict": True})
    return nodes, edges


def _conflict_explanation(lines: list[Any], resolver_text: str) -> list[dict]:
    """Extract explicit same-package specifier contradictions from supplied lines."""
    groups: dict[str, list[dict]] = {}
    for line in lines:
        try:
            req = Requirement(line.requirement)
        except Exception:
            continue
        if str(req.specifier):
            groups.setdefault(req.name.lower(), []).append({"package": req.name, "specifier": str(req.specifier), "source": f"requirements line {line.line_number}", "line_number": line.line_number})
    conflicts = []
    for package, constraints in groups.items():
        if len(constraints) < 2:
            continue
        # Detect pairwise disjoint exact pins / upper-lower bounds using packaging.
        for i, left in enumerate(constraints):
            for right in constraints[i + 1:]:
                try:
                    a = Requirement(f"x{left['specifier']}").specifier
                    b = Requirement(f"x{right['specifier']}").specifier
                    # Exact pins are the most reliable simple contradiction to prove.
                    exact_a = [s.version for s in a if s.operator == "==" and "*" not in s.version]
                    exact_b = [s.version for s in b if s.operator == "==" and "*" not in s.version]
                    incompatible = bool(exact_a and exact_b and not set(exact_a).intersection(exact_b))
                    if exact_a and any(not b.contains(v, prereleases=True) for v in exact_a):
                        incompatible = True
                    if exact_b and any(not a.contains(v, prereleases=True) for v in exact_b):
                        incompatible = True
                    if not incompatible:
                        upper_a = [s.version for s in a if s.operator in ("<", "<=")]
                        lower_a = [s.version for s in a if s.operator in (">", ">=")]
                        upper_b = [s.version for s in b if s.operator in ("<", "<=")]
                        lower_b = [s.version for s in b if s.operator in (">", ">=")]
                        from packaging.version import Version
                        for low in lower_a + lower_b:
                            for high in upper_a + upper_b:
                                if Version(low) > Version(high): incompatible = True
                    if incompatible:
                        conflicts.append({"package": left["package"], "constraints": [left, right], "explanation": f"The constraints {left['specifier']} and {right['specifier']} cannot both be satisfied."})
                except Exception:
                    continue
    return conflicts


def _resolver(text: str, timeout: int, python_version: str | None):
    return resolve_requirements(text, timeout_seconds=timeout, python_version=python_version)

@app.get("/api/health")
def health():
    return {"status": "ok", "uv_available": bool(find_uv()), "timestamp": datetime.now(timezone.utc).isoformat()}

@app.post("/api/upload")
async def upload_requirements(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith((".txt", ".in")):
        raise HTTPException(400, "Upload a .txt or .in requirements file.")
    content = await file.read(20001)
    if len(content) > 20000:
        raise HTTPException(413, "Requirements file is too large (20 KB maximum).")
    try:
        return {"requirements": content.decode("utf-8-sig")}
    except UnicodeDecodeError:
        raise HTTPException(400, "The file must be UTF-8 encoded.")

@app.post("/api/analyze")
def analyze(payload: AnalyzeRequest):
    try:
        lines = parse_requirements(payload.requirements)
    except RequirementsParseError as exc:
        raise HTTPException(422, str(exc))
    initial = _resolver(render_requirements(lines), payload.timeout_seconds, payload.python_version)
    minimal = None
    repairs = []
    conflict_lines = []
    warnings = []
    minimization_basis = None
    if initial.kind == ResolutionKind.CONFLICT:
        try:
            minimal = ddmin(lines, lambda value: _resolver(value, payload.timeout_seconds, payload.python_version))
            minimization_basis = "uv resolver (PubGrub)"
            conflict_lines = minimal.minimal_lines
            repairs = generate_relaxation_candidates(lines, conflict_lines, lambda value: _resolver(value, payload.timeout_seconds, payload.python_version))
        except Exception as exc:
            warnings.append(f"Conflict minimization could not be completed: {exc}")
    elif initial.kind == ResolutionKind.ERROR:
        # When the package index is unreachable, still prove simple direct
        # requirement contradictions locally. This is explicitly labelled as
        # a local specifier analysis, never as a successful uv resolution.
        direct_conflicts = _conflict_explanation(lines, initial.combined_output)
        if direct_conflicts:
            def local_direct_resolver(candidate_text: str) -> ResolverResult:
                try:
                    candidate_lines = parse_requirements(candidate_text)
                    has_conflict = bool(_conflict_explanation(candidate_lines, ""))
                except RequirementsParseError:
                    has_conflict = False
                return ResolverResult(
                    kind=ResolutionKind.CONFLICT if has_conflict else ResolutionKind.SUCCESS,
                    command=["local-direct-specifier-check"], returncode=1 if has_conflict else 0,
                    message="Direct package specifiers are mutually incompatible." if has_conflict else "No direct specifier contradiction detected.",
                )
            try:
                minimal = ddmin(lines, local_direct_resolver)
                minimization_basis = "local direct-specifier analysis (uv unavailable)"
                conflict_lines = minimal.minimal_lines
                repairs = generate_relaxation_candidates(lines, conflict_lines, lambda value: _resolver(value, payload.timeout_seconds, payload.python_version))
                warnings.append("The package resolver could not complete. The displayed minimal set is proven only for direct requirement specifiers; repair candidates remain unverified until uv can access the package index.")
            except Exception as exc:
                warnings.append(f"Local direct-constraint minimization could not be completed: {exc}")
        else:
            warnings.append("The resolver failed for a non-conflict reason. No dependency conflict was inferred from the direct requirement specifiers.")
    explicit_conflicts = _conflict_explanation(lines, initial.combined_output)
    graph_conflict_lines = conflict_lines or [line for line in lines if any(line.line_number in {item["line_number"] for item in conflict["constraints"]} for conflict in explicit_conflicts)]
    nodes, edges = _graph(lines, initial.compiled_requirements, graph_conflict_lines)
    # Mark package nodes participating in directly-provable contradictions.
    conflict_names = {c["package"].lower() for c in explicit_conflicts}
    for node in nodes:
        if node["label"].lower() in conflict_names:
            node["conflict"] = True
    return {
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "status": initial.kind.value,
        "status_message": initial.message,
        "duration_seconds": round(initial.duration_seconds, 3),
        "packages_analyzed": len(nodes),
        "direct_requirements": len(lines),
        "conflicts_found": len(explicit_conflicts) or (1 if initial.kind == ResolutionKind.CONFLICT else 0),
        "resolver_output": initial.combined_output[-12000:],
        "compiled_requirements": initial.compiled_requirements,
        "requirements": [line.requirement for line in lines],
        "graph": {"nodes": nodes, "edges": edges},
        "conflicts": explicit_conflicts,
        "minimal_conflict_set": None if minimal is None else {
            "size": minimal.minimal_count,
            "original_count": minimal.original_count,
            "reduction_percent": round(minimal.reduction_percent, 1),
            "one_minimal": minimal.is_one_minimal,
            "note": ("1-minimal relative to the local direct-specifier contradiction predicate. Transitive dependency metadata is not covered by this offline fallback." if minimization_basis and minimization_basis.startswith("local") else minimal.note),
            "basis": minimization_basis,
            "items": [{"package": _package_name(x.requirement), "constraint": x.requirement, "source": f"Line {x.line_number}", "line_number": x.line_number} for x in minimal.minimal_lines],
            "checks": minimal.resolver_checks,
            "steps": [{"step": s.step_number, "action": s.action, "outcome": s.outcome, "explanation": s.explanation} for s in minimal.steps],
        },
        "repairs": [{"title": r.title, "original_requirement": r.original_requirement, "proposed_requirement": r.proposed_requirement, "changed_package": r.changed_package, "strategy": r.strategy, "verified": r.verified, "validation_status": "Resolution Verified" if r.verified else "Not verified", "explanation": r.explanation, "resolver_output": r.resolver_result.combined_output[-3000:]} for r in repairs],
        "warnings": warnings,
        "methodology": ["Parse requirements and preserve source line numbers.", "Attempt dependency resolution using uv (PubGrub).", "Identify incompatible constraints from resolver evidence and explicit specifier checks.", "Use delta debugging (ddmin) to find a 1-minimal conflict-inducing subset.", "Generate conservative minimal-change repair candidates.", "Re-run the resolver and label only successful candidates Resolution Verified."],
    }
