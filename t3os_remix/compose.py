"""Composes the archive: selected files of upstream, the rules, and the overlay."""

import hashlib
import io
import json
import platform
import subprocess
import tarfile
from importlib.metadata import version
from pathlib import Path

import yaml

from .rules import Refused, apply, load, native, relative

URL = "https://github.com/pingdotgg/t3os.git"


def git(directory: Path, *arguments: str) -> str:
    done = subprocess.run(["git", "-C", str(directory), *arguments], capture_output=True, text=True)
    if done.returncode:
        raise Refused(f"git {arguments[0]}: {done.stderr.strip()}")
    return done.stdout.strip()


def pinned(project: Path) -> str:
    """The commit of the submodule, if its checkout is exactly that."""
    upstream = project / "upstream"
    if not (upstream / ".git").exists():
        raise Refused("the submodule is missing, run `mise run submodule`")
    entry = git(project, "ls-files", "--stage", "upstream").split()
    if len(entry) != 4 or entry[0] != "160000":
        raise Refused("upstream is no submodule")
    top = Path(git(project, "rev-parse", "--show-toplevel"))
    path = git(project, "ls-files", "--full-name", "upstream")
    if (url := git(top, "config", "--file", ".gitmodules", f"submodule.{path}.url")) != URL:
        raise Refused(f"the submodule comes from {url}")
    if (head := git(upstream, "rev-parse", "HEAD")) != entry[1]:
        raise Refused(f"the submodule is at {head}, reviewed is {entry[1]}")
    if git(upstream, "status", "--porcelain", "--ignored"):
        raise Refused("the submodule has local changes")
    return entry[1]


type Files = dict[str, tuple[bytes, bool]]


def read(file: Path) -> tuple[bytes, bool]:
    if file.is_symlink() or not file.is_file():
        raise Refused(f"{file} is no regular file")
    return file.read_bytes(), bool(file.stat().st_mode & 0o100)


def selected(project: Path) -> Files:
    selection = yaml.safe_load((project / "selection.yml").read_text("utf-8"))
    if not isinstance(selection, dict) or set(selection) != {"root", "other"}:
        raise Refused("selection.yml has exactly the keys root and other")
    sources = [(f"stick/root/{path}", path) for path in selection["root"]] + list(selection["other"].items())
    files: Files = {}
    for source, target in sources:
        relative(source), relative(target)
        if target in files:
            raise Refused(f"{target} is selected twice")
        files[target] = read(project / "upstream" / source)
    return files


def compose(project: Path, commit: str) -> Files:
    files = selected(project)
    for rule in load(project / "rules"):
        if rule.path not in files:
            raise Refused(f"{rule.id}: {rule.path} is not selected")
        content, executable = files[rule.path]
        files[rule.path] = apply(rule, content.decode("utf-8")).encode("utf-8"), executable
        print(f"{rule.path}: {rule.id}, 1 match")
    for name, (content, _) in files.items():
        native(name, content)
    files = {f"root/{name}": file for name, file in files.items()}
    overlay = project / "overlay"
    for file in sorted(overlay.rglob("*")):
        if file.is_dir() and not file.is_symlink():
            continue
        name = file.relative_to(overlay).as_posix()
        if name in files:
            raise Refused(f"the overlay would replace {name}")
        files[name] = read(file)
    files["history.jsonl"] = history(project, commit), False
    return files


def history(project: Path, commit: str) -> bytes:
    """What `t3os info` reads. First boot fills in the time."""
    lines = (project / "upstream/VERSION").read_text("utf-8").splitlines()
    release = dict(line.split("=", 1) for line in lines)
    entry = {"time": "1970-01-01T00:00:00Z", "kind": "install", "version": release["version"], "stage": release["stage"],
             "commit": commit, "modified": True, "build": "oci-arm64", "by": "sphr2k/t3os-remix"}
    return (json.dumps(entry, separators=(",", ":")) + "\n").encode()


def pack(files: Files) -> bytes:
    """Uncompressed, because the output of compressors differs between machines. cictl compresses the package."""
    result = io.BytesIO()
    parents = {str(parent) for name in files for parent in relative(name).parents} - {"."}
    with tarfile.open(fileobj=result, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name in sorted(parents | set(files)):
            entry = tarfile.TarInfo(name)  # owner 0:0 and time 0 by default
            if name in parents:
                entry.type, entry.mode = tarfile.DIRTYPE, 0o755
                archive.addfile(entry)
                continue
            content, executable = files[name]
            entry.size, entry.mode = len(content), 0o755 if executable else 0o644
            archive.addfile(entry, io.BytesIO(content))
    return result.getvalue()


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def build(project: Path, output: Path) -> str:
    commit = pinned(project)
    archive = pack(compose(project, commit))
    inputs = [project / name for name in (".python-version", "mise.toml", "pyproject.toml", "selection.yml", "uv.lock")]
    for directory in ("overlay", "rules", "t3os_remix"):
        inputs += [file for file in (project / directory).rglob("*") if file.is_file() and "__pycache__" not in file.parts]
    evidence = {
        "archive": sha256(archive),
        "upstream": {"url": URL, "commit": commit},
        "inputs": {file.relative_to(project).as_posix(): sha256(file.read_bytes()) for file in sorted(inputs)},
        "tools": {"python": platform.python_version(), "ast-grep-py": version("ast-grep-py"), "pyyaml": version("pyyaml")},
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "bootstrap.tar").write_bytes(archive)
    (output / "build.json").write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", "utf-8")
    return evidence["archive"]
