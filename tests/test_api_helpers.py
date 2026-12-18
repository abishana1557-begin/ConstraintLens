from backend.main import _conflict_explanation, _graph
from constraintlens.requirements_parser import parse_requirements


def test_explicit_numpy_conflict_is_reported():
    lines = parse_requirements("numpy==1.24.4\nnumpy>=1.26.0\npandas==2.1.0")
    conflicts = _conflict_explanation(lines, "")
    assert conflicts
    assert conflicts[0]["package"].lower() == "numpy"


def test_graph_contains_direct_requirements():
    lines = parse_requirements("requests==2.31.0\nrich>=13")
    nodes, edges = _graph(lines)
    assert len([n for n in nodes if n["kind"] == "root"]) == 2
    assert all("id" in edge and "source" in edge and "target" in edge for edge in edges)


def test_graph_marks_confirmed_duplicate_constraint_conflict():
    lines = parse_requirements("numpy==1.24.4\nnumpy>=1.26.0")
    nodes, edges = _graph(lines, conflict_lines=lines)
    assert any(node["kind"] == "conflict" for node in nodes)
    assert any(edge["conflict"] for edge in edges)


def test_analyze_uses_labelled_local_fallback_when_uv_unavailable(monkeypatch):
    from backend import main
    from constraintlens.models import ResolverResult, ResolutionKind

    def unavailable_resolver(text, timeout, python_version):
        return ResolverResult(
            kind=ResolutionKind.ERROR,
            command=["uv", "pip", "compile"],
            returncode=2,
            stderr="network unavailable",
            message="Resolver unavailable",
        )

    monkeypatch.setattr(main, "_resolver", unavailable_resolver)
    result = main.analyze(main.AnalyzeRequest(requirements="numpy==1.24.4\nnumpy>=1.26.0\npandas==2.1.0"))
    assert result["status"] == "error"
    assert result["minimal_conflict_set"]["size"] == 2
    assert result["minimal_conflict_set"]["basis"].startswith("local")
    assert result["repairs"]
    assert result["repairs"][0]["validation_status"] == "Not verified"


def test_resolver_does_not_misclassify_network_failure_as_conflict():
    from constraintlens.resolver import _classify_failure
    from constraintlens.models import ResolutionKind
    assert _classify_failure("error: Request failed after retries; dns lookup failed") == ResolutionKind.ERROR
    assert _classify_failure("error: No solution found when resolving dependencies") == ResolutionKind.CONFLICT
