"""Structural edits. A rule names one file and has to match exactly one node there."""

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import yaml
from ast_grep_py import SgRoot


class Refused(Exception):
    """The archive must not be built."""


@dataclass(frozen=True)
class Rule:
    id: str
    language: str
    path: str
    rule: dict
    fix: str  # literal text, without the variables of ast-grep


LANGUAGES = ("bash", "json")


def load(directory: Path) -> list[Rule]:
    """The rules in the order of the files, and of the documents in them."""
    rules = []
    for file in sorted(directory.glob("*.yml")):
        for data in yaml.safe_load_all(file.read_text("utf-8")):
            rules.append(parse(data, file.name))
    ids = [rule.id for rule in rules]
    if not rules or len(ids) != len(set(ids)):
        raise Refused(f"{directory}: no rules, or an ID occurs twice")
    return rules


def parse(data: object, origin: str) -> Rule:
    fields = {"id": str, "language": str, "path": str, "rule": dict, "fix": str}
    if not isinstance(data, dict) or set(data) != set(fields):
        raise Refused(f"{origin}: a rule has exactly the keys {', '.join(fields)}")
    for name, kind in fields.items():
        if not isinstance(data[name], kind):
            raise Refused(f"{origin}: {name} has to be a {kind.__name__}")
    rule = Rule(**data)
    if rule.language not in LANGUAGES or not rule.id or not rule.rule:
        raise Refused(f"{origin}: {rule.id!r} is no valid rule")
    relative(rule.path)
    return rule


def relative(path: str) -> PurePosixPath:
    result = PurePosixPath(path)
    if result.is_absolute() or ".." in result.parts or not result.parts or str(result) != path:
        raise Refused(f"{path!r} is no path inside the archive")
    return result


def tree(text: str, language: str, what: str):
    node = SgRoot(text, language).root()
    if node.find_all({"rule": {"kind": "ERROR"}}):
        raise Refused(f"{what} does not parse as {language}")
    return node


def apply(rule: Rule, text: str) -> str:
    what = f"{rule.id} in {rule.path}"
    root = tree(text, rule.language, what)
    try:
        found = root.find_all({"rule": rule.rule})
    except (RuntimeError, ValueError, TypeError) as reason:
        raise Refused(f"{what}: invalid selector: {reason}") from reason
    if len(found) != 1:
        raise Refused(f"{what}: expected one match, found {len(found)}")
    node = found[0]
    edit = node.replace(rule.fix)
    if not 0 <= edit.start_pos < edit.end_pos <= len(text) or text[edit.start_pos : edit.end_pos] != node.text():
        raise Refused(f"{what}: the edit does not cover the match")
    result = root.commit_edits([edit])
    if result != text[: edit.start_pos] + rule.fix + text[edit.end_pos :]:
        raise Refused(f"{what}: the edit changed something else")
    tree(result, rule.language, f"{what}, after the edit,")
    return result


FOREIGN = re.compile(rb"x86[_-]64|amd64|linux64")


def native(name: str, content: bytes) -> None:
    """Nothing for another architecture may be left."""
    if match := FOREIGN.search(content):
        raise Refused(f"{name} still contains {match[0].decode()}")
