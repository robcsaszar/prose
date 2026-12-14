#!/usr/bin/env python3
"""Run prose's scanner over a project's copy and report hits at file:line.

For each file, the user-visible strings are extracted (find_copy.py), written
to a temporary markdown file one string per paragraph, and scanned with
prose's slop-scan.py. Every hit is mapped back to the line in the source file
where its string starts. Markdown files (.md, .mdx, .markdown) are scanned
directly. Never writes to project files; the only write is the temporary
file, which is removed afterwards.

Usage:
    margin.py [--profile FILE] [--channel auto|MEDIUM] [--changed] PATH...
        PATH is a file or a folder (default: the current folder). A folder
        stands for every copy file find_copy.py lists under it. --changed
        keeps only files changed against HEAD plus untracked files.

Channel. With --channel auto (the default) each file is scanned with the
channel for its kind: ui -> docs, docs -> docs, marketing -> blog,
email -> email. A named file that find_copy.py does not classify is scanned
as docs. --channel MEDIUM uses that channel for every file.

--profile FILE is passed through to slop-scan.py, which suppresses every rule
listed under the profile's '## Scanner allowances'. DEBRIS is never
suppressed.

For extracted (non-markdown) files the structure notes that depend on
sentence order and paragraph breaks (length-band, no-short, para-sameness,
punch-close, opener-run) are dropped: there the order and the breaks come
from the temporary file, not from the writer.

Output, grouped by file (sorted by path):
    path:line: [SEV/category:rule] 'match' - hint
    path: [NOTE/category:rule] note           (whole-file structure notes)
    path: summary - KIND, channel C: D debris, F flags, N notes
and a last line with the totals.

The scanner is prose's scripts/slop-scan.py, found at
<this script's folder>/../../prose/scripts/slop-scan.py; prose must be
installed alongside prose-live.

Exit codes, as slop-scan.py, worst across files: 0 clean (structure notes
only), 1 phrase or typography hits, 2 debris present or usage error
(message on stderr).
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True  # leave no __pycache__ in the skill folder
import find_copy  # noqa: E402

SCANNER = os.path.normpath(os.path.join(HERE, "..", "..", "prose", "scripts", "slop-scan.py"))
MEDIA = ("blog", "social", "email", "im", "docs", "creative")
KIND_CHANNEL = {"ui": "docs", "docs": "docs", "marketing": "blog", "email": "email"}
DIRECT = find_copy.MARKDOWN_EXT

# Structure notes about sentence and paragraph order. For extracted strings
# the order and the paragraph breaks are the temp file's, not the writer's,
# so these notes would describe the extraction rather than the copy.
LAYOUT_NOTES = frozenset({"length-band", "no-short", "para-sameness", "punch-close",
                          "opener-run"})

HIT = re.compile(r"^:(\d+): \[([A-Z]+)/([a-z]+:[a-z-]+)\] (.*)$")
FILE_HIT = re.compile(r"^: \[([A-Z]+)/([a-z]+:[a-z-]+)\] (.*)$")
SUMMARY = re.compile(r"^: summary\b")


class UsageError(Exception):
    pass


def scanner_path():
    if not os.path.isfile(SCANNER):
        raise UsageError(f"prose's scanner not found at {SCANNER}; install the prose skill "
                         "alongside prose-live")
    return SCANNER


def run_scanner(path, channel, profile):
    cmd = [sys.executable, scanner_path(), "--channel", channel]
    if profile:
        cmd += ["--profile", profile]
    cmd.append(path)
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")


def check_profile(profile):
    """Fail early, with the scanner's own message, on a bad profile."""
    if not os.path.isfile(profile):
        raise UsageError(f"no profile at {profile}")
    proc = subprocess.run([sys.executable, scanner_path(), "--profile", profile],
                          input="", capture_output=True, text=True, encoding="utf-8")
    if proc.returncode == 2:
        msg = proc.stderr.strip().splitlines()
        raise UsageError(msg[-1] if msg else f"slop-scan.py rejected {profile}")


def build_temp(strings):
    """Text of the temp file and a map from its line numbers to source lines."""
    lines, line_map = [], [None]  # line_map[temp_line] = source line
    for s in strings:
        text = s["text"]
        # A leading marker would make the scanner read the string as a
        # heading, table, quote, indented code or fence; a backslash keeps it
        # an ordinary prose line.
        if text.startswith(("#", "|", ">", "```", "~~~")):
            text = "\\" + text
        if lines:
            lines.append("")
            line_map.append(None)
        lines.append(text)
        line_map.append(s["line"])
    return "\n".join(lines) + "\n", line_map


def parse_output(stdout, name, line_map):
    """Scanner lines for one input, with temp lines mapped to source lines."""
    hits, notes = [], []
    for raw in stdout.splitlines():
        if not raw.startswith(name):
            continue
        rest = raw[len(name):]
        m = HIT.match(rest)
        if m:
            tline, sev, rule, body = int(m.group(1)), m.group(2), m.group(3), m.group(4)
            line = line_map[tline] if line_map is not None else tline
            match, _, hint = body.rpartition(" — ")
            if not match:
                match, hint = body, ""
            hits.append((line, sev, rule, match, hint))
            continue
        if SUMMARY.match(rest):
            continue
        m = FILE_HIT.match(rest)
        if m:
            sev, rule, body = m.groups()
            if sev == "NOTE":
                notes.append((rule, body))
            else:
                match, _, hint = body.rpartition(" — ")
                hits.append((0, sev, rule, match or body, hint))
    return hits, notes


def scan_file(path, kind, channel, profile):
    """Scan one file. Returns (hits, notes, exit code)."""
    ext = os.path.splitext(path)[1].lower()
    if ext in DIRECT:
        proc = run_scanner(path, channel, profile)
        name, line_map = path, None
    else:
        strings = find_copy.extract(path)
        if not strings:
            return [], [], 0
        text, line_map = build_temp(strings)
        with tempfile.TemporaryDirectory(prefix="prose-live-") as tmp:
            name = os.path.join(tmp, "strings.md")
            with open(name, "w", encoding="utf-8") as f:
                f.write(text)
            proc = run_scanner(name, channel, profile)
    if proc.returncode == 2 and "DEBRIS/" not in proc.stdout:
        msg = proc.stderr.strip().splitlines()
        raise UsageError(f"slop-scan.py failed on {path}: " + (msg[-1] if msg else "no message"))
    hits, notes = parse_output(proc.stdout, name, line_map)
    if line_map is not None:
        notes = [(r, m) for r, m in notes if r.split(":", 1)[1] not in LAYOUT_NOTES]
    hits.sort(key=lambda h: (h[0], h[2], h[3]))
    return hits, notes, proc.returncode


def is_changed(path):
    """True when git reports path as modified, staged or untracked."""
    folder = os.path.dirname(path) or "."
    if not find_copy.in_git_tree(folder):
        raise UsageError(f"--changed needs a git work tree; {path} is not in one")
    out = find_copy.git(folder, "status", "--porcelain", "--untracked-files=all", "--",
                        os.path.basename(path))
    return bool(out)


def project_rel(path):
    """path relative to its git top level, else to the current folder."""
    top = find_copy.git_toplevel(os.path.dirname(os.path.abspath(path)))
    base = os.path.realpath(top) if top else os.getcwd()
    rel = os.path.relpath(os.path.realpath(path), base)
    if rel.startswith(".."):
        rel = os.path.abspath(path).lstrip(os.sep)
    return rel.replace(os.sep, "/")


def collect(paths, changed):
    """(display path, kind) for every file to scan, sorted by path."""
    found = {}
    for p in paths:
        if os.path.isdir(p):
            for row in find_copy.find_copy(p, changed=changed):
                full = os.path.normpath(os.path.join(p, row["path"]))
                found[full] = row["kind"]
        elif os.path.isfile(p):
            full = os.path.normpath(p)
            if find_copy.file_format(full) is None:
                raise UsageError(f"no extractor for {p}: unsupported file type")
            if changed and not is_changed(full):
                continue
            kind = find_copy.classify(project_rel(full), full)
            found[full] = kind
        else:
            raise UsageError(f"no such file or folder: {p}")
    return sorted(found.items())


def main(argv=None):
    ap = argparse.ArgumentParser(prog="margin.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*", metavar="PATH",
                    help="files or folders to scan (default: .)")
    ap.add_argument("--profile", metavar="FILE",
                    help="voice profile passed to slop-scan.py --profile")
    ap.add_argument("--channel", default="auto", choices=("auto",) + MEDIA,
                    help="scanner channel; auto picks one per file from its kind")
    ap.add_argument("--changed", action="store_true",
                    help="only files changed against HEAD, plus untracked files")
    args = ap.parse_args(argv)
    paths = args.paths or ["."]

    try:
        scanner_path()
        if args.profile:
            check_profile(args.profile)
        files = collect(paths, args.changed)
        if not files:
            print("no copy files to scan", file=sys.stderr)
            return 0
        worst = 0
        totals = [0, 0, 0]
        blocks = []
        for path, kind in files:
            channel = args.channel if args.channel != "auto" else KIND_CHANNEL.get(kind, "docs")
            hits, notes, code = scan_file(path, kind, channel, args.profile)
            worst = max(worst, code)
            lines = []
            for line, sev, rule, match, hint in hits:
                loc = f"{path}:{line}" if line else path
                lines.append(f"{loc}: [{sev}/{rule}] {match}" + (f" - {hint}" if hint else ""))
            for rule, msg in notes:
                lines.append(f"{path}: [NOTE/{rule}] {msg}")
            d = sum(1 for h in hits if h[1] == "DEBRIS")
            fl = sum(1 for h in hits if h[1] != "DEBRIS")
            totals[0] += d
            totals[1] += fl
            totals[2] += len(notes)
            lines.append(f"{path}: summary - {kind or 'unclassified'}, channel {channel}: "
                         f"{d} debris, {fl} flags, {len(notes)} notes")
            blocks.append("\n".join(lines))
        print("\n\n".join(blocks))
        print(f"\ntotal: {len(files)} files, {totals[0]} debris, {totals[1]} flags, "
              f"{totals[2]} notes")
        return worst
    except (UsageError, find_copy.UsageError) as e:
        print(f"margin.py: error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
