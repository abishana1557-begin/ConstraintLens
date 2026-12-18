import pytest

from constraintlens.requirements_parser import (
    parse_requirements, render_requirements, RequirementsParseError,
)


def test_parse_ignores_comments_and_blank_lines():
    parsed = parse_requirements("# header\n\nrequests==2.31.0\nurllib3>=1.0\n")
    assert [item.requirement for item in parsed] == ["requests==2.31.0", "urllib3>=1.0"]
    assert [item.line_number for item in parsed] == [3, 4]


def test_rejects_nested_requirements():
    with pytest.raises(RequirementsParseError):
        parse_requirements("-r other.txt\nrequests")


def test_render_requirements():
    parsed = parse_requirements("requests==2.31.0\nurllib3>=1.0\n")
    assert render_requirements(parsed) == "requests==2.31.0\nurllib3>=1.0\n"
