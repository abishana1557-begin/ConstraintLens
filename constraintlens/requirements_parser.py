"""Conservative requirements-file parsing.

ConstraintLens v0.1 intentionally supports ordinary registry requirements.
It preserves source lines and rejects directives that would require executing
or recursively fetching arbitrary inputs. This is safer and makes the ddmin
unit of reduction explicit.
"""
from __future__ import annotations

from packaging.requirements import Requirement, InvalidRequirement

from .models import RequirementLine


UNSUPPORTED_PREFIXES = (
    "-r ", "--requirement ",
    "-c ", "--constraint ",
    "-e ", "--editable ",
    "--index-url", "--extra-index-url",
    "--find-links", "--trusted-host",
)


class RequirementsParseError(ValueError):
    """Raised when a requirements file contains unsupported syntax."""


def parse_requirements(text: str) -> list[RequirementLine]:
    """Parse active requirement lines, preserving their original line numbers.

    Comments and blank lines are ignored. Include directives, editable installs,
    local paths and VCS URLs are rejected in this first version rather than
    silently mishandled.
    """
    parsed: list[RequirementLine] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if stripped.startswith(UNSUPPORTED_PREFIXES):
            raise RequirementsParseError(
                f"Line {number}: '{stripped.split()[0]}' is not supported in this MVP. "
                "Use simple package requirements from the Python package index."
            )

        # Requirements files allow inline comments. Preserve URL fragments and
        # environment markers; only strip a comment introduced by whitespace.
        content = stripped.split(" #", 1)[0].strip()
        if not content:
            continue

        if content.startswith(("-", "./", "../", "/", "git+", "https://", "http://")):
            raise RequirementsParseError(
                f"Line {number}: direct URLs, local paths and option lines are not "
                "supported in this MVP."
            )

        try:
            Requirement(content)
        except InvalidRequirement as exc:
            raise RequirementsParseError(
                f"Line {number}: cannot parse '{content}': {exc}"
            ) from exc

        parsed.append(
            RequirementLine(
                original=raw,
                requirement=content,
                line_number=number,
            )
        )

    if not parsed:
        raise RequirementsParseError("No package requirements were found.")
    return parsed


def render_requirements(lines: list[RequirementLine]) -> str:
    """Render selected source lines as a clean requirements file."""
    return "\n".join(line.requirement for line in lines) + "\n"
