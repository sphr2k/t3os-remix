import io
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

from t3os_remix import compose
from t3os_remix.rules import Refused, load

PROJECT = Path(__file__).parent.parent


def test_builds_the_same_bytes_and_leaves_the_submodule_alone(tmp_path):
    first, second = (compose.build(PROJECT, tmp_path / name) for name in "ab")
    assert first == second
    for name in ("bootstrap.tar", "build.json"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    assert compose.pinned(PROJECT)  # checks that the submodule is clean


def test_archive(tmp_path):
    files = compose.compose(PROJECT, compose.pinned(PROJECT))
    with tarfile.open(fileobj=io.BytesIO(compose.pack(files))) as archive:
        members = archive.getmembers()
    assert [m.name for m in members] == sorted(m.name for m in members)
    assert {(m.uid, m.gid, m.mtime) for m in members} == {(0, 0, 0)}
    modes = {m.name: m.mode for m in members}
    assert modes["install"] == modes["root/usr/local/sbin/t3os-firstboot"] == 0o755
    assert modes["root/etc/t3os/settings"] == 0o644
    # What Oracle's image owns.
    for name in files:
        assert not name.startswith(("root/etc/netplan", "root/etc/ssh", "root/etc/cloud", "root/etc/apt/sources", "root/etc/apt/preferences"))
    for name, (content, _) in files.items():
        if content.startswith((b"#!/bin/bash", b"#!/usr/bin/env bash")):
            subprocess.run(["bash", "-n"], input=content, check=True)


def test_every_rule_refuses_a_second_target():
    """Each file twice in a row has every target twice."""
    from t3os_remix.rules import apply
    files = compose.selected(PROJECT)
    for rule in load(PROJECT / "rules"):
        if rule.language == "bash":
            text = files[rule.path][0].decode()
            with pytest.raises(Refused, match="found 2"):
                apply(rule, text + "\n" + text)


@pytest.fixture
def copy(tmp_path):
    """A repository of its own with the project and a submodule."""
    def git(directory, *arguments):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "protocol.file.allow=always",
                        "-c", "commit.gpgsign=false", *arguments], cwd=directory, check=True, capture_output=True)
    source = tmp_path / "source"
    shutil.copytree(PROJECT / "upstream", source, ignore=shutil.ignore_patterns(".git"))
    git(source, "init", "-q")
    git(source, "add", "-A")
    git(source, "commit", "-qm", "x")
    project = tmp_path / "repository"
    shutil.copytree(PROJECT, project, ignore=shutil.ignore_patterns("upstream", ".venv", "dist", "__pycache__", ".git"))
    git(project, "init", "-q")
    git(project, "submodule", "add", "-q", str(source), "upstream")
    git(project, "config", "--file", ".gitmodules", "submodule.upstream.url", compose.URL)
    return project, git


def test_refuses_another_state_of_the_submodule(copy):
    project, git = copy
    assert compose.pinned(project)
    (project / "upstream/new").write_text("x")
    with pytest.raises(Refused, match="local changes"):
        compose.pinned(project)
    git(project / "upstream", "add", "-A")
    git(project / "upstream", "commit", "-qm", "y")
    with pytest.raises(Refused, match="reviewed is"):
        compose.pinned(project)
    git(project, "config", "--file", ".gitmodules", "submodule.upstream.url", "https://example.test/t3os.git")
    with pytest.raises(Refused, match="comes from"):
        compose.pinned(project)
    shutil.rmtree(project / "upstream")
    with pytest.raises(Refused, match="missing"):
        compose.pinned(project)


def test_refuses_an_overlay_file_that_exists_upstream(copy):
    project, _ = copy
    file = project / "overlay/root/etc/t3os/AGENTS.md"
    file.write_text("x")
    with pytest.raises(Refused, match="would replace"):
        compose.compose(project, "0" * 40)


@pytest.mark.parametrize("name", ["overlay/install", "rules/30-desktop.yml", "selection.yml", "uv.lock"])
def test_evidence_changes_with_every_input(copy, tmp_path, name):
    project, _ = copy
    compose.build(project, tmp_path / "a")
    with (project / name).open("a") as file:
        file.write("\n# changed\n")
    compose.build(project, tmp_path / "b")
    assert (tmp_path / "a/build.json").read_bytes() != (tmp_path / "b/build.json").read_bytes()


def test_a_stale_lockfile_fails(copy):
    project, _ = copy
    file = project / "pyproject.toml"
    text, count = re.subn(r"(?<=pyyaml==)[\d.]+", "6.0.2", file.read_text())
    assert count == 1
    file.write_text(text)
    done = subprocess.run(["uv", "lock", "--check"], cwd=project, capture_output=True, text=True)
    assert done.returncode and "needs to be updated" in done.stderr
