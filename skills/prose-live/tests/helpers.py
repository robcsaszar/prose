"""Shared paths and helpers for the prose-live tests."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
PROJECT = FIXTURES / "project"
SAMPLES = FIXTURES / "samples"
VOICE = FIXTURES / "voice"
SCRIPTS = HERE.parent / "scripts"
FIND_COPY = SCRIPTS / "find_copy.py"
MARGIN = SCRIPTS / "margin.py"
VOICE_PY = SCRIPTS / "voice.py"
SCANNER = HERE.parent.parent / "prose" / "scripts" / "slop-scan.py"

sys.path.insert(0, str(SCRIPTS))
sys.dont_write_bytecode = True

HAS_GIT = shutil.which("git") is not None

# Isolate git from the machine's own config: no hooks, no signing, no global
# ignores. The identity is a placeholder for the commits the tests make.
GIT_ENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               GIT_AUTHOR_NAME="test", GIT_AUTHOR_EMAIL="test@example.invalid",
               GIT_COMMITTER_NAME="test", GIT_COMMITTER_EMAIL="test@example.invalid")


def run(script, *args, cwd=None, stdin=""):
    """Run a script; return (stdout, stderr, exit code)."""
    proc = subprocess.run([sys.executable, str(script), *map(str, args)], cwd=cwd,
                          input=stdin, capture_output=True, text=True, env=GIT_ENV)
    return proc.stdout, proc.stderr, proc.returncode


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, env=GIT_ENV, check=True,
                   capture_output=True, text=True)


def in_git_tree(path):
    if not HAS_GIT:
        return False
    proc = subprocess.run(["git", "-C", str(path), "rev-parse", "--is-inside-work-tree"],
                          capture_output=True, text=True, env=GIT_ENV)
    return proc.returncode == 0


class TempProject:
    """A copy of the fixture project in a temp folder, plus ignored folders
    that hold copy-like files which must never be listed."""

    IGNORED = {
        "node_modules/ui-kit/index.html": "<p>Package copy that must not be listed.</p>\n",
        "dist/index.html": "<p>Built copy that must not be listed.</p>\n",
        "build/docs/guide.md": "Built docs that must not be listed.\n",
        "coverage/report.html": "<p>Coverage report text.</p>\n",
        ".venv/lib/README.md": "Library readme that must not be listed.\n",
    }

    def __init__(self, git_init=False):
        self.tmp = tempfile.TemporaryDirectory(prefix="prose-live-test-")
        self.root = Path(self.tmp.name) / "project"
        shutil.copytree(PROJECT, self.root)
        for rel, text in self.IGNORED.items():
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        if git_init:
            git(self.root, "init", "-q")
            git(self.root, "add", "-A")
            git(self.root, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "fixture")

    def __enter__(self):
        return self.root

    def __exit__(self, *exc):
        self.tmp.cleanup()


def snapshot(root):
    """Every file under root with its bytes, for proving nothing was written."""
    out = {}
    for dirpath, _dirs, files in os.walk(root):
        if ".git" in Path(dirpath).parts:
            continue
        for f in files:
            p = Path(dirpath) / f
            out[str(p.relative_to(root))] = p.read_bytes()
    return out
