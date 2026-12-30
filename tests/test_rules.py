from pathlib import Path

import pytest

from t3os_remix.rules import Refused, apply, load, native, parse

PROJECT = Path(__file__).parent.parent
RULE = {"id": "chrome", "language": "bash", "path": "setup", "fix": "https://example.test/chrome_arm64.deb",
        "rule": {"kind": "word", "regex": r"chrome_amd64\.deb$"}}
SOURCE = "if ! have chrome; then\n  curl -fsSL -o /tmp/é.deb https://example.test/chrome_amd64.deb\nfi\n"


def rule(**changes):
    return parse(RULE | changes, "test")


def test_rewrites_only_the_match():
    assert apply(rule(), SOURCE) == SOURCE.replace("amd64", "arm64")


def test_formatting_does_not_matter():
    changed = SOURCE.replace("curl -fsSL -o /tmp/é.deb ", "curl -fsSL \\\n      -o /tmp/é.deb \\\n      # x\n").replace("# x\n", "")
    assert "chrome_arm64.deb" in apply(rule(), changed)


@pytest.mark.parametrize("source", ["true\n", SOURCE + SOURCE])
def test_refuses_a_missing_or_second_match(source):
    with pytest.raises(Refused, match="expected one match, found (0|2)"):
        apply(rule(), source)


def test_refuses_what_does_not_parse():
    with pytest.raises(Refused, match="does not parse"):
        apply(rule(), "if true; then (\n" + SOURCE)
    with pytest.raises(Refused, match="after the edit, does not parse"):
        apply(rule(fix="$( ("), SOURCE)


def test_refuses_an_invalid_selector():
    with pytest.raises(Refused, match="invalid selector"):
        apply(rule(rule={"kind": "no_such_kind"}), SOURCE)


@pytest.mark.parametrize("change", [{"language": "python"}, {"path": "../x"}, {"path": "/x"}, {"fix": None}, {"rule": {}}, {"note": "x"}])
def test_refuses_an_invalid_rule(change):
    with pytest.raises(Refused):
        rule(**change)


def test_every_rule_refuses_an_empty_file():
    texts = {"bash": "true\n", "json": "{}"}
    for item in load(PROJECT / "rules"):
        with pytest.raises(Refused, match="found 0"):
            apply(item, texts[item.language])


def test_refuses_programs_for_another_architecture():
    with pytest.raises(Refused, match="x86_64"):
        native("x", b"tool-x86_64.tar.gz")
