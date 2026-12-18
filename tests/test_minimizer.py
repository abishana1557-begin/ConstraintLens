from constraintlens.minimizer import ddmin
from constraintlens.models import RequirementLine, ResolverResult, ResolutionKind


def fake_resolver(text):
    # The conflict is caused only when both alpha and beta are present.
    names = set()
    for line in text.splitlines():
        names.add(line.split("==")[0].strip())
    conflict = {"alpha", "beta"}.issubset(names)
    return ResolverResult(
        kind=ResolutionKind.CONFLICT if conflict else ResolutionKind.SUCCESS,
        command=["fake-uv"],
        returncode=1 if conflict else 0,
        message="fake conflict" if conflict else "ok",
    )


def test_ddmin_finds_one_minimal_subset():
    lines = [
        RequirementLine("alpha==1", "alpha==1", 1),
        RequirementLine("beta==1", "beta==1", 2),
        RequirementLine("gamma==1", "gamma==1", 3),
        RequirementLine("delta==1", "delta==1", 4),
    ]
    result = ddmin(lines, fake_resolver)
    assert {line.requirement for line in result.minimal_lines} == {"alpha==1", "beta==1"}
    assert result.is_one_minimal
