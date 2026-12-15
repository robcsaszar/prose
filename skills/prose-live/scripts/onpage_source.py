#!/usr/bin/env python3
"""Source side of prose-live's on-page mode.

Locates picked page text in the project's files, builds one exact edit with
its diff and digest, lists the related copies an edit leaves out of sync,
checks bench rows (names, fixed strings, scan), and runs voice-profile trials
on a copy of the profile. Imported by onpage.py and onpage_server.py.

Reads project files only. The one function that writes a project file is
apply_proposal, which onpage.py calls after the server has recorded the
user's yes for that exact diff; the voice functions write the profile only
through voice.py.
"""

import ast
import collections
import datetime
import difflib
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import find_copy  # noqa: E402
import margin  # noqa: E402
import voice  # noqa: E402

VOICE_PY = os.path.join(HERE, "voice.py")
MAX_BYTES = 1_048_576
KIND_MEDIUM = {"ui": "docs", "docs": "docs", "marketing": "blog", "email": "email"}


class Refusal(Exception):
    """A rule stopped the step; nothing was written."""

    def __init__(self, code, message, **extra):
        super().__init__(message)
        self.code = code
        self.message = message
        self.extra = extra

    def as_json(self):
        return dict({"error": self.code, "message": self.message}, **self.extra)


# --- Text normalisation -----------------------------------------------------

TOKEN = re.compile(r"⟦(/?)(\d+)(/?)⟧")
QUOTES = str.maketrans({"‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
                        "“": '"', "”": '"', "„": '"', "‟": '"', "″": '"',
                        "\u00a0": " ", "\u202f": " ", "\u2007": " "})


def strip_tokens(text):
    return TOKEN.sub("", text or "")


def norm(text):
    """NFC, entities decoded, quotes equated, tokens removed, whitespace collapsed."""
    text = html.unescape(strip_tokens(text))
    text = unicodedata.normalize("NFC", text).translate(QUOTES)
    return " ".join(text.split())


def flex_pattern(target):
    """A regex for normalised target text inside raw decoded text."""
    out = []
    for c in target:
        if c == " ":
            out.append(r"\s+")
        elif c == "'":
            out.append("['‘’‚‛′]")
        elif c == '"':
            out.append('["“”„‟″]')
        else:
            out.append(re.escape(c))
    return "".join(out)


def split_tokens(text):
    """(segments, markers): text between token markers, and the markers."""
    segs, marks, last = [], [], 0
    for m in TOKEN.finditer(text):
        segs.append(text[last:m.start()])
        marks.append(m.group(0))
        last = m.end()
    segs.append(text[last:])
    return segs, marks


# --- Placeholders and templates ---------------------------------------------

ICU_HEAD = re.compile(r"\{\s*[\w.]+\s*,\s*(?:plural|select|selectordinal)\s*,", re.IGNORECASE)
PH_SIMPLE = re.compile(r"\{\{[^{}]*\}\}|\$\{[^}]*\}|%\{[^}]*\}|\{[^{}]*\}"
                       r"|%(?:\d+\$)?[-+0#]*\d*(?:\.\d+)?(?:hh|h|ll|l|q|L|z|t|j)?"
                       r"[diouxXeEfgGcCsSpaA@]|%#@\w+@")
WILD = ".{1,80}?"
_template_cache = {}
_cache_lock = threading.Lock()


def balanced(s, i):
    """Index just past the brace group that opens at s[i]; -1 if unclosed."""
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return j + 1
    return -1


def icu_branches(block):
    m = ICU_HEAD.match(block)
    body = block[m.end():-1] if m else ""
    out, i = [], 0
    while i < len(body):
        j = body.find("{", i)
        if j < 0:
            break
        e = balanced(body, j)
        if e < 0:
            break
        out.append(body[j + 1:e - 1])
        i = e
    return out


def template_regex(src, in_icu=False):
    """(regex source, has placeholders) for src with each placeholder as a wildcard."""
    parts, i, found = [], 0, False
    while i < len(src):
        c = src[i]
        if c == "{" and ICU_HEAD.match(src, i):
            e = balanced(src, i)
            if e > 0:
                alts = [template_regex(b, True)[0] for b in icu_branches(src[i:e])] or [WILD]
                parts.append("(?:" + "|".join(alts) + ")")
                i, found = e, True
                continue
        if in_icu and c == "#":
            parts.append(WILD)
            i, found = i + 1, True
            continue
        m = PH_SIMPLE.match(src, i)
        if m:
            parts.append(WILD)
            i, found = m.end(), True
            continue
        if c.isspace():
            while i < len(src) and src[i].isspace():
                i += 1
            parts.append(r"\s+")
            continue
        parts.append(re.escape(c))
        i += 1
    return "".join(parts), found


def template_of(src_norm):
    with _cache_lock:
        hit = _template_cache.get(src_norm)
    if hit is None:
        rx, found = template_regex(src_norm)
        hit = (re.compile(rx, re.DOTALL) if found else None)
        with _cache_lock:
            if len(_template_cache) > 20000:
                _template_cache.clear()
            _template_cache[src_norm] = hit
    return hit


def js_pattern(text):
    """A JavaScript-safe regex source for expected text, placeholders as wildcards."""
    out, i = [], 0
    src = norm(text)
    while i < len(src):
        c = src[i]
        if c == "{" and ICU_HEAD.match(src, i) and balanced(src, i) > 0:
            out.append("[\\s\\S]{1,80}?")
            i = balanced(src, i)
            continue
        m = PH_SIMPLE.match(src, i)
        if m:
            out.append("[\\s\\S]{1,80}?")
            i = m.end()
            continue
        if c == " ":
            out.append("\\s+")
        elif c in "\\^$.|?*+()[]{}/-":
            out.append("\\" + c)
        else:
            out.append(c)
        i += 1
    return "^" + "".join(out) + "$"


def is_sentence_of(t, s):
    """True when t is one or more whole sentences of the longer string s."""
    if len(t) >= len(s):
        return False
    start = 0
    while True:
        i = s.find(t, start)
        if i < 0:
            return False
        before_ok = i == 0 or (s[i - 1] == " " and s[:i].rstrip()[-1:] in ".!?:;")
        end = i + len(t)
        after_ok = end == len(s) or (t[-1:] in ".!?:;" and s[end] == " ")
        if before_ok and after_ok:
            return True
        start = i + 1


def match_string(src_norm, pick_norm, sel_norm=None):
    """'exact', 'template', 'substring' or None."""
    if not src_norm:
        return None
    if sel_norm:
        if src_norm == sel_norm:
            return "exact"
        if sel_norm in src_norm:
            return "substring"
        return None
    if src_norm == pick_norm:
        return "exact"
    rx = template_of(src_norm)
    if rx is not None and rx.fullmatch(pick_norm):
        return "template"
    if is_sentence_of(pick_norm, src_norm):
        return "substring"
    return None


# --- Fixed strings ----------------------------------------------------------

FIXED_RX = re.compile(r"\{\{[^{}]*\}\}|\{[^{}]*\}"
                      r"|%(?:\d+\$)?[-+0#]*\d*(?:\.\d+)?(?:hh|h|ll|l|q|L|z|t|j)?"
                      r"[diouxXeEfgGcCsSpaA@]"
                      r"|(?<![\w:/]):[A-Za-z_]\w*"
                      r"|</?[A-Za-z][^<>]*>"
                      r"|&(?:#\d+|#x[0-9a-fA-F]+|[A-Za-z]\w*);")


def fixed_items(text):
    """(Counter of fixed strings, token markers in order) in text."""
    items = []
    rest = text or ""
    i = 0
    while True:
        m = ICU_HEAD.search(rest, i)
        if not m:
            break
        e = balanced(rest, m.start())
        if e < 0:
            break
        items.append(rest[m.start():e])
        rest = rest[:m.start()] + " " * (e - m.start()) + rest[e:]
        i = e
    marks = [m.group(0) for m in TOKEN.finditer(rest)]
    rest = TOKEN.sub(" ", rest)
    items += [m.group(0) for m in FIXED_RX.finditer(rest)]
    return collections.Counter(items), marks


def check_fixed(current, new):
    """None when new keeps every fixed string of current; else (missing, extra, order_ok)."""
    a, ta = fixed_items(current)
    b, tb = fixed_items(new)
    missing = sorted((a - b).elements())
    extra = sorted((b - a).elements())
    if missing or extra or ta != tb:
        return missing, extra, ta == tb
    return None


# --- Files --------------------------------------------------------------------

_file_cache = {}
_list_cache = {}
CATALOGUE_FORMATS = frozenset({"json", "arb", "yaml", "po", "strings", "stringsdict",
                               "properties", "xliff", "resx"})
CODE_EXT = frozenset("""
.js .jsx .ts .tsx .mjs .cjs .vue .svelte .astro .html .htm .py .rb .php .erb .hbs
.go .swift .kt .java .dart .cs .ex .exs .lua .rs .scala
""".split())
GENERATED_DIRS = frozenset("""
dist build out .next .nuxt .svelte-kit .output coverage target .turbo .cache
""".split())
NEVER_WALK = frozenset({".git", "node_modules", ".venv", "venv", "__pycache__", ".prose",
                        ".hg", ".svn"})


def read_cached(full):
    """Decoded text of a file (None for binary or unreadable), cached by mtime."""
    try:
        st = os.stat(full)
    except OSError:
        return None
    key = (st.st_mtime_ns, st.st_size)
    with _cache_lock:
        hit = _file_cache.get(("text", full))
    if hit and hit[0] == key:
        return hit[1]
    text = None
    if st.st_size <= MAX_BYTES:
        try:
            with open(full, "rb") as f:
                data = f.read()
            if b"\x00" not in data[:8192]:
                text = data.decode("utf-8-sig", "replace")
        except OSError:
            text = None
    with _cache_lock:
        _file_cache[("text", full)] = (key, text)
    return text


def strings_of(full):
    """find_copy.extract rows for a file, each with a 'norm' field; cached."""
    try:
        st = os.stat(full)
    except OSError:
        return []
    key = (st.st_mtime_ns, st.st_size)
    with _cache_lock:
        hit = _file_cache.get(("rows", full))
    if hit and hit[0] == key:
        return hit[1]
    try:
        rows = find_copy.extract(full)
    except find_copy.UsageError:
        rows = []
    for r in rows:
        r["norm"] = norm(r["text"])
    with _cache_lock:
        _file_cache[("rows", full)] = (key, rows)
    return rows


def copy_files(root):
    """(rel, full, kind, format) for every copy file find_copy lists under root."""
    now = time.monotonic()
    with _cache_lock:
        hit = _list_cache.get(("copy", root))
    if hit and now - hit[0] < 2.0:
        return hit[1]
    ctx = find_copy.context_dirs(root)
    out = []
    for rel in find_copy.list_files(root):
        full = os.path.join(root, rel)
        try:
            if os.path.getsize(full) > find_copy.MAX_BYTES:
                continue
        except OSError:
            continue
        kind = find_copy.classify(rel, full, ctx)
        if kind is None:
            continue
        out.append((rel, full, kind, find_copy.file_format(full)))
    with _cache_lock:
        _list_cache[("copy", root)] = (now, out)
    return out


def tree_files(root):
    """(rel, full) for every text-like file in the work tree, tests included."""
    now = time.monotonic()
    with _cache_lock:
        hit = _list_cache.get(("tree", root))
    if hit and now - hit[0] < 2.0:
        return hit[1]
    if find_copy.in_git_tree(root):
        rels = find_copy.git(root, "ls-files", "--cached", "--others",
                             "--exclude-standard") or []
    else:
        rels = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d.lower() not in find_copy.SKIP_DIRS)
            for f in filenames:
                rels.append(os.path.relpath(os.path.join(dirpath, f), root).replace(os.sep, "/"))
    out = []
    for rel in sorted(set(rels)):
        parts = rel.split("/")
        if any(p.lower() in find_copy.SKIP_DIRS for p in parts[:-1]):
            continue
        name = parts[-1].lower()
        if os.path.splitext(name)[1] in find_copy.BINARY_EXT or name in find_copy.LOCKFILES:
            continue
        full = os.path.join(root, rel)
        if os.path.islink(full) or not os.path.isfile(full):
            continue
        out.append((rel, full))
    with _cache_lock:
        _list_cache[("tree", root)] = (now, out)
    return out


def generated_files(root, limit=3000):
    """(rel, full) for files in build folders or ignored by git: never edit targets."""
    out = []
    ignored = set()
    if find_copy.in_git_tree(root):
        for rel in find_copy.git(root, "ls-files", "--others", "--ignored",
                                 "--exclude-standard", "--directory") or []:
            ignored.add(rel.rstrip("/"))
    for dirpath, dirnames, filenames in os.walk(root):
        reld = os.path.relpath(dirpath, root).replace(os.sep, "/")
        reld = "" if reld == "." else reld
        dirnames[:] = sorted(d for d in dirnames if d not in NEVER_WALK)
        inside = any(p.lower() in GENERATED_DIRS for p in reld.split("/") if p) or \
            any(reld == g or reld.startswith(g + "/") for g in ignored)
        for f in filenames:
            rel = (reld + "/" + f) if reld else f
            if inside or rel in ignored:
                out.append((rel, os.path.join(dirpath, f)))
                if len(out) >= limit:
                    return out
    return out


def is_test_path(rel):
    parts = rel.split("/")
    if any(p.lower() in find_copy.TEST_DIRS for p in parts[:-1]):
        return True
    name = parts[-1].lower()
    return bool(find_copy.TEST_FILE.search(name)) or name.endswith(".snap")


LANG_RX = re.compile(r"^([a-z]{2,3})(?:[-_][A-Za-z]{2,4}){0,2}$")


def file_lang(rel, full=None):
    """Primary language subtag of a catalogue file, or None."""
    parts = rel.split("/")
    stem = parts[-1].split(".")[0]
    m = LANG_RX.match(stem)
    if m:
        return m.group(1).lower()
    m = re.search(r"[._-]([a-z]{2,3})(?:[-_][A-Z]{2})?$", stem)
    if m and m.group(1) not in ("ui", "app", "web", "api"):
        return m.group(1)
    for d in reversed(parts[:-1]):
        d = d[:-6] if d.endswith(".lproj") else d
        m = LANG_RX.match(d)
        if m and d.lower() not in find_copy.LOCALE_DIRS:
            return m.group(1).lower()
    if full and rel.endswith((".po", ".pot")):
        text = read_cached(full) or ""
        m = re.search(r'"Language:\s*([A-Za-z]{2,3})', text[:4000])
        if m:
            return m.group(1).lower()
    return None


# --- Keys in catalogues -------------------------------------------------------

def json_tokens(text):
    """(content start, content end, key path, is key) for every string token."""
    stack = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "{":
            stack.append(["obj", None])
        elif c == "[":
            stack.append(["arr", 0])
        elif c in "}]":
            if stack:
                stack.pop()
        elif c == "," and stack and stack[-1][0] == "arr":
            stack[-1][1] += 1
        elif c == "/" and text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        elif c == "/" and text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        elif c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            k = j + 1
            while k < n and text[k] in " \t\r\n":
                k += 1
            is_key = k < n and text[k] == ":" and bool(stack) and stack[-1][0] == "obj"
            if is_key:
                try:
                    stack[-1][1] = json.loads(text[i:j + 1])
                except ValueError:
                    stack[-1][1] = text[i + 1:j]
            path = [str(f[1]) for f in stack if f[1] is not None]
            yield i + 1, j, path, is_key
            i = j + 1
            continue
        i += 1


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def line_start(text, line):
    pos = 0
    for _ in range(line - 1):
        j = text.find("\n", pos)
        if j < 0:
            return None
        pos = j + 1
    return pos


def yaml_key_lines(text):
    out = {}
    stack = []
    lines = text.split("\n")
    for lineno, raw in enumerate(lines, 1):
        s = raw.strip()
        if not s or s.startswith("#") or s in ("---", "..."):
            continue
        m = find_copy.YAML_LINE.match(raw)
        if not m or not m.group("key"):
            continue
        indent = len(m.group("indent"))
        key = m.group("key").strip()
        if key[:1] in "\"'":
            key = key[1:-1]
        while stack and stack[-1][0] >= indent:
            stack.pop()
        stack.append((indent, key))
        path = ".".join(k for _, k in stack)
        val = m.group("val").strip()
        if val:
            out[lineno] = path
            if val[:1] in "|>":
                out[lineno + 1] = path
    return out


def po_entries(text):
    """[{field: (first line, last line, value)}] for each .po entry."""
    entries, cur, field = [], {}, None
    for lineno, raw in enumerate(text.split("\n"), 1):
        s = raw.strip()
        if not s or s.startswith("#"):
            if cur and (not s or "msgid" in cur):
                entries.append(cur)
                cur, field = {}, None
            continue
        m = find_copy.PO_KEYWORD.match(s)
        if m:
            field = m.group(1)
            if field in ("msgctxt", "msgid") and any(k.startswith("msgstr") for k in cur):
                entries.append(cur)
                cur = {}
            cur[field] = [lineno, lineno, m.group(2)]
            continue
        m = find_copy.PO_CONT.match(s)
        if m and field:
            cur[field][1] = lineno
            cur[field][2] += m.group(1)
    if cur:
        entries.append(cur)
    return entries


def po_key(entry):
    if "msgid" not in entry:
        return None
    msgid = find_copy.po_unescape(entry["msgid"][2])
    if "msgctxt" in entry:
        return find_copy.po_unescape(entry["msgctxt"][2]) + "|" + msgid
    return msgid


def key_at(full, fmt, line):
    """The catalogue key of the string at line, or None."""
    text = read_cached(full)
    if text is None:
        return None
    text = text.replace("\r\n", "\n")
    if fmt in ("json", "arb"):
        for s, _e, path, is_key in json_tokens(text):
            if not is_key and line_of(text, s) == line and path:
                return ".".join(path)
        return None
    if fmt == "yaml":
        return yaml_key_lines(text).get(line)
    if fmt == "po":
        for e in po_entries(text):
            for f, (a, b, _v) in e.items():
                if a <= line <= b:
                    return po_key(e)
        return None
    raw = text.split("\n")[line - 1] if 0 < line <= text.count("\n") + 1 else ""
    if fmt == "strings":
        m = find_copy.STRINGS_PAIR.search(raw)
        return m.group(1) if m else None
    if fmt == "properties":
        m = re.match(r"^\s*((?:[^\s=:\\]|\\.)+)", raw)
        return m.group(1) if m and not raw.lstrip().startswith(("#", "!")) else None
    if fmt in ("xliff", "resx"):
        head = text[:sum(len(x) + 1 for x in text.split("\n")[:line])]
        rx = r'<trans-unit\b[^>]*\bid="([^"]*)"' if fmt == "xliff" else r'<data\b[^>]*\bname="([^"]*)"'
        found = re.findall(rx, head)
        return found[-1] if found else None
    return None


def catalogue_keys(full, fmt):
    """{key: line} for every value in a catalogue file."""
    text = read_cached(full)
    if text is None:
        return {}
    text = text.replace("\r\n", "\n")
    out = {}
    if fmt in ("json", "arb"):
        for s, _e, path, is_key in json_tokens(text):
            if not is_key and path:
                out.setdefault(".".join(path), line_of(text, s))
    elif fmt == "yaml":
        for line, path in yaml_key_lines(text).items():
            out.setdefault(path, line)
    elif fmt == "po":
        for e in po_entries(text):
            k = po_key(e)
            strs = sorted(f for f in e if f.startswith("msgstr"))
            if k and strs:
                out.setdefault(k, e[strs[0]][0])
    elif fmt in ("strings", "properties"):
        for i, raw in enumerate(text.split("\n"), 1):
            k = key_at(full, fmt, i)
            if k:
                out.setdefault(k, i)
    return out


def key_usages(root, key, limit=20):
    """(rel, line) of code files that name key in quotes."""
    if not key or len(key) < 2:
        return []
    rx = re.compile(r"[\"'`]" + re.escape(key) + r"[\"'`]")
    out = []
    for rel, full in tree_files(root):
        if os.path.splitext(rel)[1].lower() not in CODE_EXT:
            continue
        text = read_cached(full)
        if not text or key not in text:
            continue
        for m in rx.finditer(text):
            out.append((rel, line_of(text, m.start())))
            if len(out) >= limit:
                return out
    return out


# --- Locate -------------------------------------------------------------------

BASE_SCORE = {"exact": 0.5, "template": 0.45, "substring": 0.35, "literal": 0.3}
MATCH_RANK = {"exact": 0, "template": 1, "substring": 2, "literal": 3}
DATA_LIKE = re.compile(r"\d|[$€£¥₹]|\S+@\S+\.\w+")


def page_segments(url):
    if not url:
        return []
    path = re.sub(r"^[a-z]+://[^/]+", "", url).split("?")[0].split("#")[0]
    return [s.lower() for s in re.split(r"[/._-]+", path)
            if len(s) >= 3 and not s.isdigit()]


def pick_selection(pick):
    sel = pick.get("selection")
    if isinstance(sel, dict) and isinstance(sel.get("start"), int) and isinstance(sel.get("end"), int):
        text = pick.get("text") or ""
        if 0 <= sel["start"] < sel["end"] <= len(text):
            return text[sel["start"]:sel["end"]]
    return None


def literal_search(root, target, deadline=None):
    """Quoted string literals equal to target in work-tree files find_copy does not cover."""
    covered = {rel for rel, _f, _k, _fmt in copy_files(root)}
    body = flex_pattern(target)
    rx = re.compile(r"([\"'`])(" + body + r")\1")
    out = []
    for rel, full in tree_files(root):
        if deadline and time.monotonic() > deadline:
            break
        if rel in covered or find_copy.skipped(rel):
            continue
        text = read_cached(full)
        if not text or target.split(" ")[0] not in text:
            continue
        for m in rx.finditer(text):
            if m.group(1) == "`" and "${" in m.group(2):
                continue
            line = line_of(text, m.start())
            out.append({"file": rel, "line": line, "kind": "code", "format": "code",
                        "source_text": m.group(2), "match": "literal",
                        "col": m.start() - text.rfind("\n", 0, m.start())})
    return out


def neighbor_hits(rows, line, neighbors, skip_norm=None):
    found = []
    for nb in neighbors:
        for r in rows:
            if abs(r["line"] - line) > 40 or r["line"] == line and r["norm"] == skip_norm:
                continue
            if match_string(r["norm"], nb) in ("exact", "template"):
                found.append((nb, r["line"]))
                break
    return found


def locate(root, text, selection_text=None, neighbors=(), url=None, lang=None,
           all_=False, deadline=None):
    """Find where picked text lives. Returns {status, candidates, reasons}."""
    root = os.path.abspath(root)
    t = norm(text)
    sel = norm(selection_text) if selection_text else None
    target = sel or t
    nbs = [norm(n.get("text") if isinstance(n, dict) else n) for n in (neighbors or [])]
    nbs = [n for n in nbs if n and n != t][:6]
    lang = (lang or "").split("-")[0].lower() or None
    segs = page_segments(url)
    reasons = []
    if not target:
        return {"status": "not_found", "candidates": [], "reasons": ["the picked text is empty"]}

    cands = []
    rows_by_file = {}
    for rel, full, kind, fmt in copy_files(root):
        if deadline and time.monotonic() > deadline:
            reasons.append("search stopped at its time budget; results may be partial")
            break
        rows = strings_of(full)
        rows_by_file[rel] = rows
        for r in rows:
            m = match_string(r["norm"], t, sel)
            if m:
                cands.append({"file": rel, "line": r["line"], "kind": kind, "format": fmt,
                              "source_text": r["text"], "match": m, "_full": full,
                              "_norm": r["norm"]})
            elif not sel and fmt in MARKUP_FORMATS and t in r["norm"]:
                # a row of sibling inline elements (buttons, links) extracts as one string;
                # the picked text may be one whole element of it
                for line, run_text in element_hits(full, fmt, r["line"], t):
                    if not any(c["file"] == rel and c["line"] == line for c in cands):
                        cands.append({"file": rel, "line": line, "kind": kind, "format": fmt,
                                      "source_text": run_text, "match": "exact",
                                      "_full": full, "_norm": norm(run_text),
                                      "_evidence": ["its own element among siblings in "
                                                    f"\"{r['text'][:60]}\""]})
    if not cands:
        cands = literal_search(root, target, deadline)

    catalogue_langs = set()
    for rel, full, kind, fmt in copy_files(root):
        if fmt in CATALOGUE_FORMATS and kind == "ui":
            fl = file_lang(rel, full)
            if fl:
                catalogue_langs.add(fl)

    for c in cands:
        full = c.pop("_full", None) or os.path.join(root, c["file"])
        own_norm = c.pop("_norm", None)
        ev = c.pop("_evidence", [])
        score = BASE_SCORE[c["match"]]
        if sel and own_norm == t:
            score += 0.05
            ev.append("the string holds the whole picked block")
        fmt = c["format"]
        key = key_at(full, fmt, c["line"]) if fmt in CATALOGUE_FORMATS else None
        c["key"] = key
        usages = key_usages(root, key) if key and fmt != "po" else []
        if nbs:
            rows = rows_by_file.get(c["file"]) or strings_of(full)
            found = neighbor_hits(rows, c["line"], nbs, own_norm)
            seen = {n for n, _l in found}
            for ufile, uline in usages:
                urows = strings_of(os.path.join(root, ufile))
                for n, l in neighbor_hits(urows, uline, [x for x in nbs if x not in seen]):
                    found.append((n, l))
                    seen.add(n)
                    ev.append(f'neighbor "{n[:60]}" near {ufile}:{l}, which uses the key')
            for n, l in found:
                if not any(n[:60] in e for e in ev):
                    ev.append(f'neighbor "{n[:60]}" on line {l}')
            score += 0.5 * len(found) / len(nbs)
        hay = " ".join([c["file"].lower(), (key or "").lower()] +
                       [u[0].lower() for u in usages])
        hits = [s for s in segs if s in hay]
        if hits:
            score += 0.05
            ev.append(f'URL segment "{hits[0]}" in the path')
        if fmt in CATALOGUE_FORMATS and c["kind"] == "ui" and lang:
            fl = file_lang(c["file"], full)
            if fl == lang:
                score += 0.05
                ev.append(f"catalogue language {fl} matches the page")
            elif fl:
                score -= 0.2
                ev.append(f"catalogue language {fl} differs from the page ({lang})")
        for ufile, uline in usages[:3]:
            ev.append(f"key used in {ufile}:{uline}")
        if "col" not in c:
            c["col"] = column_of(full, c["line"], c["source_text"])
        c["score"] = round(max(0.0, min(1.0, score)), 3)
        c["evidence"] = ev
        c["generated"] = False

    cands.sort(key=lambda c: (-c["score"], MATCH_RANK[c["match"]], c["file"], c["line"]))
    if not cands:
        reasons += not_found_reasons(root, target, rows_by_file, lang, catalogue_langs)
        return {"status": "not_found", "candidates": [], "reasons": reasons}
    if len(cands) == 1 or cands[0]["score"] - cands[1]["score"] >= 0.25:
        status = "found"
    else:
        status = "ambiguous"
    shown = cands if all_ else cands[:12]
    out = [{k: c[k] for k in ("file", "line", "col", "kind", "format", "key", "source_text",
                              "match", "score", "evidence", "generated")} for c in shown]
    if not all_ and len(cands) > 12:
        reasons.append(f"{len(cands) - 12} more candidates not listed; use --all")
    return {"status": status, "candidates": out, "reasons": reasons}


def column_of(full, line, source_text):
    text = read_cached(full) or ""
    lines = text.split("\n")
    if not 0 < line <= len(lines):
        return 1
    raw = lines[line - 1]
    words = (source_text or "").split()
    if words:
        i = raw.find(words[0])
        if i >= 0:
            return i + 1
    return len(raw) - len(raw.lstrip()) + 1


def not_found_reasons(root, target, rows_by_file, lang, catalogue_langs):
    reasons = []
    partial = None
    for rel, rows in rows_by_file.items():
        for r in rows:
            rx = template_of(r["norm"])
            if rx is not None and rx.search(target) and len(r["norm"]) > 3:
                partial = (rel, r["line"])
                break
            if len(r["norm"].split()) >= 3 and r["norm"] in target:
                partial = (rel, r["line"])
                break
        if partial:
            break
    if DATA_LIKE.search(target) and not partial:
        reasons.append("looks like data")
    if partial:
        reasons.append(f"partly matches {partial[0]}:{partial[1]}; the rest is built at runtime")
    gen = []
    for rel, full in generated_files(root):
        text = read_cached(full)
        if text and target.split(" ")[0] in text:
            flat = norm(re.sub(r"<[^>]+>", " ", text))
            if target in flat:
                gen.append(rel)
    if gen:
        reasons.append("only in generated files: " + ", ".join(sorted(gen)[:5]))
    if lang and catalogue_langs and lang not in catalogue_langs:
        reasons.append(f"no catalogue for lang {lang}")
    if not reasons:
        reasons.append("not in tracked source (may come from a CMS, an API or a package)")
    return reasons


def pick_kind(pick):
    place = pick.get("place") or {}
    cands = place.get("candidates") or []
    if place.get("status") == "found" and cands:
        return cands[0].get("kind")
    return None


# --- Regions: the raw spans that hold a string --------------------------------

class Run:
    __slots__ = ("start", "end", "text", "offs")

    def __init__(self, start, end, text, offs):
        self.start, self.end, self.text, self.offs = start, end, text, offs


class Region:
    def __init__(self, fmt, runs, seps, style):
        self.fmt, self.runs, self.seps, self.style = fmt, runs, seps, style

    def joined(self):
        return "".join(r.text for r in self.runs)


ENTITY = re.compile(r"&(?:#\d+|#x[0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);")
BACKSLASH_MAP = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "0": "\0"}


def dec_plain(raw, s, e):
    return Run(s, e, raw[s:e], list(range(s, e + 1)))


def dec_entities(raw, s, e, jsx=False):
    out, offs, i = [], [], s
    while i < e:
        c = raw[i]
        if c == "&":
            m = ENTITY.match(raw, i, e)
            if m:
                ch = html.unescape(m.group(0))
                if ch != m.group(0):
                    for x in ch:
                        out.append(x)
                        offs.append(i)
                    i = m.end()
                    continue
        if jsx and c == "{":
            j = find_copy.skip_balanced(raw, i)
            inner = raw[i + 1:j - 1].strip()
            lit = re.fullmatch(r"([\"'`])(.*)\1", inner, re.DOTALL)
            if re.fullmatch(r"/\*.*\*/", inner, re.DOTALL) or not inner:
                i = j
                continue
            if lit and "${" not in lit.group(2):
                for x in lit.group(2):
                    out.append(x)
                    offs.append(i)
                i = j
                continue
            for k in range(i, j):
                out.append(raw[k])
                offs.append(k)
            i = j
            continue
        out.append(c)
        offs.append(i)
        i += 1
    offs.append(e)
    return Run(s, e, "".join(out), offs)


def dec_backslash(raw, s, e, unicode_escapes=True, extra=None):
    out, offs, i = [], [], s
    while i < e:
        c = raw[i]
        if c == "\\" and i + 1 < e:
            n = raw[i + 1]
            if n == "u" and unicode_escapes and re.fullmatch(r"[0-9a-fA-F]{4}", raw[i + 2:i + 6]):
                code, j = int(raw[i + 2:i + 6], 16), i + 6
                if 0xD800 <= code < 0xDC00 and raw[j:j + 2] == "\\u" and \
                        re.fullmatch(r"[0-9a-fA-F]{4}", raw[j + 2:j + 6]):
                    low = int(raw[j + 2:j + 6], 16)
                    code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00)
                    j += 6
                out.append(chr(code))
                offs.append(i)
                i = j
                continue
            out.append((extra or {}).get(n, BACKSLASH_MAP.get(n, n)))
            offs.append(i)
            i += 2
            continue
        out.append(c)
        offs.append(i)
        i += 1
    offs.append(e)
    return Run(s, e, "".join(out), offs)


def dec_yaml_single(raw, s, e):
    out, offs, i = [], [], s
    while i < e:
        if raw.startswith("''", i):
            out.append("'")
            offs.append(i)
            i += 2
            continue
        out.append(raw[i])
        offs.append(i)
        i += 1
    offs.append(e)
    return Run(s, e, "".join(out), offs)


def join_runs(parts):
    """One Run made of several raw pieces (a .po string split over lines)."""
    text = "".join(p.text for p in parts)
    offs = []
    for p in parts:
        offs.extend(p.offs[:-1])
    offs.append(parts[-1].offs[-1])
    return Run(parts[0].start, parts[-1].end, text, offs)


def end_of_quoted(raw, i, q):
    """Index of the closing quote for the literal opening at raw[i]."""
    j = i + 1
    while j < len(raw) and raw[j] != q:
        if raw[j] == "\\":
            j += 1
        elif raw[j] == "\n" and q != "`":
            return -1
        j += 1
    return j if j < len(raw) else -1


def regions_at(text, line, fmt, target_attr=None):
    """Candidate regions for the string starting at line, most specific first."""
    ls = line_start(text, line)
    if ls is None:
        return []
    le = text.find("\n", ls)
    le = len(text) if le < 0 else le
    raw_line = text[ls:le]
    out = []
    if fmt in ("json", "arb"):
        for s, e, _path, is_key in json_tokens(text):
            if s - 1 < ls:
                continue
            if s - 1 > le:
                break
            if not is_key:
                out.append(Region(fmt, [dec_backslash(text, s, e)], [],
                                  {"fmt": "json", "ascii": uses_u_escapes(text)}))
    elif fmt == "yaml":
        r = region_yaml(text, ls, le)
        if r:
            out.append(r)
    elif fmt == "po":
        r = region_po(text, ls)
        if r:
            out.append(r)
    elif fmt == "strings":
        m = find_copy.STRINGS_PAIR.search(raw_line)
        if m:
            out.append(Region(fmt, [dec_backslash(text, ls + m.start(2), ls + m.end(2))], [],
                              {"fmt": "strings"}))
    elif fmt == "properties":
        m = re.match(r"^(\s*(?:[^\s=:\\]|\\.)+\s*[=:\s]\s*)(.*?)\s*$", raw_line)
        if m and not raw_line.lstrip().startswith(("#", "!")) and not raw_line.endswith("\\"):
            s = ls + m.end(1)
            out.append(Region(fmt, [dec_backslash(text, s, s + len(m.group(2)),
                                                  extra={"n": "\n", "t": "\t"})], [],
                              {"fmt": "properties", "ascii": bool(re.search(r"\\u[0-9a-fA-F]{4}", text))}))
    elif fmt in ("xliff", "resx", "stringsdict"):
        tags = {"xliff": ("target", "source"), "resx": ("value",), "stringsdict": ("string",)}[fmt]
        for tag in tags:
            for m in re.finditer(rf"<{tag}\b[^>]*>(.*?)</{tag}>", text, re.DOTALL):
                if line_of(text, m.start(1)) == line or line_of(text, m.start()) == line:
                    out.append(region_xml(text, m.start(1), m.end(1), fmt))
    elif fmt in ("html", "vue", "svelte", "jsx"):
        if target_attr is None:
            r = region_markup(text, ls, le, fmt)
            if r:
                out.append(r)
        out.extend(regions_attr(text, ls, le, fmt, target_attr))
    elif fmt in ("markdown", "rst", "adoc", "text"):
        r = region_markdown(text, ls)
        if r:
            out.append(r)
    out.extend(regions_literal(text, ls, le))
    return out


def uses_u_escapes(text):
    return any(int(h, 16) > 0x7F for h in re.findall(r"\\u([0-9a-fA-F]{4})", text))


def region_yaml(text, ls, le):
    raw = text[ls:le]
    m = find_copy.YAML_LINE.match(raw)
    if not m or not (m.group("key") or m.group("dash")):
        return None
    val = m.group("val")
    if not val.strip():
        return None
    vs = ls + m.start("val")
    c = val[0]
    if c == '"':
        j = end_of_quoted(text, vs, '"')
        if j < 0:
            return None
        return Region("yaml", [dec_backslash(text, vs + 1, j)], [], {"fmt": "yaml", "quote": '"'})
    if c == "'":
        j = vs + 1
        while j < le:
            if text[j] == "'" and text[j + 1:j + 2] == "'":
                j += 2
                continue
            if text[j] == "'":
                break
            j += 1
        if j >= le:
            return None
        return Region("yaml", [dec_yaml_single(text, vs + 1, j)], [], {"fmt": "yaml", "quote": "'"})
    if c in "|>[{&*!":
        return None
    nxt = text[le + 1:text.find("\n", le + 1) if text.find("\n", le + 1) >= 0 else len(text)]
    indent = len(m.group("indent")) + (len(m.group("dash")) if m.group("dash") else 0)
    if nxt.strip() and len(nxt) - len(nxt.lstrip()) > indent and not \
            find_copy.YAML_LINE.match(nxt).group("key"):
        return None  # a plain scalar continued on the next line
    body = re.sub(r"\s+#.*$", "", val).rstrip()
    return Region("yaml", [dec_plain(text, vs, vs + len(body))], [], {"fmt": "yaml", "quote": ""})


def region_po(text, ls):
    m = re.match(r'[ \t]*(msgctxt|msgid_plural|msgid|msgstr(?:\[\d+\])?)[ \t]+"', text[ls:])
    if not m:
        return None
    parts = []
    i = ls + m.end() - 1
    while True:
        j = end_of_quoted(text, i, '"')
        if j < 0:
            return None
        parts.append(dec_backslash(text, i + 1, j, unicode_escapes=False))
        k = text.find("\n", j)
        if k < 0:
            break
        m2 = re.match(r'[ \t]*"', text[k + 1:])
        if not m2:
            break
        i = k + 1 + m2.end() - 1
    parts = [p for p in parts if p.text] or parts[:1]
    return Region("po", [join_runs(parts)], [], {"fmt": "po", "field": m.group(1)})


def region_xml(text, s, e, fmt):
    runs, seps, cur, i = [], [], s, s
    while i < e:
        if text[i] == "<":
            j = text.find(">", i, e)
            if j < 0:
                break
            runs.append(dec_entities(text, cur, i))
            seps.append(text[i:j + 1])
            cur = i = j + 1
            continue
        i += 1
    runs.append(dec_entities(text, cur, e))
    return Region(fmt, runs, seps, {"fmt": "xml"})


def region_markup(text, ls, le, fmt):
    n = len(text)
    i = ls
    while i < n:
        c = text[i]
        if c == "\n":
            return None
        if c.isspace():
            i += 1
            continue
        if c == "<":
            if text.startswith("<!--", i):
                j = text.find("-->", i)
                i = n if j < 0 else j + 3
                continue
            tag = find_copy.parse_tag(text, i)
            if tag is None:
                break
            end, name, _closing, _self, _attrs = tag
            if name.lower() in find_copy.INLINE_TAGS and name == name.lower():
                break
            i = end
            continue
        if c == "{" and fmt == "jsx":
            j = find_copy.skip_balanced(text, i)
            if re.fullmatch(r"\{\s*/\*.*\*/\s*\}", text[i:j], re.DOTALL):
                i = j
                continue
        break
    if i >= n:
        return None
    cur = i
    runs, seps = [], []
    jsx = fmt == "jsx"
    while i < n:
        c = text[i]
        if c == "<":
            nxt = text[i + 1:i + 2]
            if text.startswith("<!--", i):
                break
            tag = find_copy.parse_tag(text, i) if nxt and (nxt.isalpha() or nxt == "/") else None
            if tag is None:
                i += 1
                continue
            end, name, _closing, _self, _attrs = tag
            lname = name.lower()
            if lname in find_copy.INLINE_TAGS and name == lname:
                runs.append(dec_entities(text, cur, i, jsx))
                seps.append(text[i:end])
                cur = i = end
                continue
            break
        if c == "{" and fmt in ("jsx", "svelte"):
            j = find_copy.skip_balanced(text, i)
            inner = text[i + 1:j - 1]
            if re.search(r"(?<![\w$)\].])<[A-Za-z/>]", inner):
                break
            if fmt == "svelte" and inner.strip()[:1] in "#:/@":
                break
            i = j
            continue
        if c == "}" and jsx:
            break
        i += 1
    runs.append(dec_entities(text, cur, i, jsx))
    if not norm("".join(r.text for r in runs)):
        return None
    return Region(fmt, runs, seps, {"fmt": "jsx" if jsx else "html"})


def regions_attr(text, ls, le, fmt, only=None):
    out = []
    names = [only] if only else sorted(find_copy.TEXT_ATTRS)
    seg_end = min(len(text), le + 400)
    for name in names:
        rx = re.compile(r"(?<![\w-])" + re.escape(name) +
                        r"""\s*=\s*(?:(")([^"]*)"|(')([^']*)'|\{\s*(["'`])((?:[^\\]|\\.)*?)\6\s*\})""")
        for m in rx.finditer(text, ls, seg_end):
            if line_of(text, m.start()) != line_of(text, ls):
                continue
            if m.group(1) or m.group(3):
                q = m.group(1) or m.group(3)
                g = 2 if m.group(1) else 4
                run = dec_entities(text, m.start(g), m.end(g))
                out.append(Region(fmt, [run], [], {"fmt": "attr", "quote": q,
                                                   "jsx": fmt == "jsx"}))
            else:
                q = m.group(5)
                run = dec_backslash(text, m.start(6), m.end(6))
                out.append(Region(fmt, [run], [], {"fmt": "code", "quote": q}))
    return out


def regions_literal(text, ls, le):
    out = []
    i = ls
    while i < le:
        c = text[i]
        if c in "\"'`":
            j = end_of_quoted(text, i, c)
            if j < 0 or j > le and c != "`":
                i += 1
                continue
            body = text[i + 1:j]
            if not (c == "`" and "${" in body) and re.search(r"[^\W\d_]", body):
                out.append(Region("code", [dec_backslash(text, i + 1, j)], [],
                                  {"fmt": "code", "quote": c}))
            i = j + 1
            continue
        i += 1
    return out


MD_INLINE = re.compile(r"\[(?=[^\]\n]*\]\([^)\n]*\))|\]\([^)\n]*\)|\*\*|__|`"
                       r"|(?<![\w*])\*(?=\S)|(?<=\S)\*(?![\w*])")
MD_BLOCK = re.compile(r"^(\s{0,3}(?:#{1,6}\s+|[-*+]\s+(?:\[[ xX]\]\s+)?|\d{1,9}[.)]\s+|>\s?))")


def region_markdown(text, ls):
    n = len(text)
    m = MD_BLOCK.match(text, ls)
    s = ls + (len(m.group(1)) if m else len(text[ls:]) - len(text[ls:].lstrip(" \t")))
    e = s
    while e < n:
        j = text.find("\n", e)
        j = n if j < 0 else j
        e = j
        if j >= n:
            break
        nxt = text[j + 1:text.find("\n", j + 1) if text.find("\n", j + 1) >= 0 else n]
        if not nxt.strip() or MD_BLOCK.match(nxt) or nxt.lstrip().startswith(("```", "~~~", "|")):
            break
        e = j + 1
    while e > s and text[e - 1] in " \t\r\n":
        e -= 1
    if text.startswith("#", ls):
        e = re.sub(r"\s+#+\s*$", "", text[s:e])
        e = s + len(e)
    runs, seps, cur = [], [], s
    for mm in MD_INLINE.finditer(text, s, e):
        runs.append(dec_plain(text, cur, mm.start()))
        seps.append(mm.group(0))
        cur = mm.end()
    runs.append(dec_plain(text, cur, e))
    return Region("markdown", runs, seps, {"fmt": "markdown"})


MARKUP_FORMATS = ("html", "vue", "svelte", "jsx")


def element_runs(region, target_norm):
    """Runs of a markup region that are one whole inline element's text equal to target."""
    if region.style.get("fmt") not in ("html", "jsx") or not region.seps:
        return []
    return [r for r in region.runs if norm(r.text) == target_norm]


def element_hits(full, fmt, line, target_norm):
    """(line, text) of each sibling inline element from line on whose text is target."""
    text = read_cached(full)
    if not text:
        return []
    out = []
    for region in regions_at(text, line, fmt):
        for run in element_runs(region, target_norm):
            lead = len(run.text) - len(run.text.lstrip())
            out.append((line_of(text, run.offs[lead]), run.text.strip()))
        break  # the first region is the text one; the rest are attributes
    return out


def region_match(region, old_norm, sel_norm):
    joined = norm(region.joined())
    if not joined:
        return None
    if sel_norm:
        return "selection" if sel_norm in joined else None
    if joined == old_norm:
        return "exact"
    rx = template_of(joined)
    if rx is not None and rx.fullmatch(old_norm):
        return "template"
    if element_runs(region, old_norm):
        return "element"
    if old_norm and old_norm in joined:
        return "substring"
    return None


# --- Encoding -----------------------------------------------------------------

YAML_SPECIAL_START = tuple("-?:,[]{}#&*!|>'\"%@`")
YAML_WORDS = re.compile(r"^(?:true|false|yes|no|on|off|null|~|[-+]?\d[\d._]*(?:e[-+]?\d+)?)$",
                        re.IGNORECASE)


def encode(s, style, keep=()):
    """s written for the region's format; strings in keep are left as they are."""
    fmt = style["fmt"]
    if keep:
        pieces = re.split("(" + "|".join(re.escape(k) for k in sorted(set(keep), key=len,
                                                                      reverse=True)) + ")", s)
        return "".join(p if i % 2 else encode(p, style) for i, p in enumerate(pieces))
    if fmt == "json":
        return json.dumps(s, ensure_ascii=style.get("ascii", False))[1:-1]
    if fmt == "yaml":
        q = style.get("quote")
        if q == '"':
            return json.dumps(s, ensure_ascii=False)[1:-1]
        if q == "'":
            return s.replace("'", "''")
        if (s.startswith(YAML_SPECIAL_START) or ": " in s or " #" in s or s.endswith(":")
                or s != s.strip() or YAML_WORDS.match(s) or not s):
            return '"' + json.dumps(s, ensure_ascii=False)[1:-1] + '"'
        return s
    if fmt in ("po", "strings"):
        return (s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
                .replace("\t", "\\t"))
    if fmt == "properties":
        out = s.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t")
        if out.startswith(" "):
            out = "\\" + out
        if style.get("ascii"):
            out = "".join(c if ord(c) < 0x80 else "\\u%04x" % ord(c) for c in out)
        return out
    if fmt == "xml":
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    if fmt == "html":
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    if fmt == "attr":
        out = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return out.replace(style["quote"], "&quot;" if style["quote"] == '"' else "&#39;")
    if fmt == "jsx":
        out = re.sub(r"&(?=#?\w+;)", "&amp;", s)
        out = out.replace("<", "&lt;").replace(">", "&gt;")
        return "".join({"{": "{'{'}", "}": "{'}'}"}.get(c, c) for c in out)
    if fmt == "code":
        q = style["quote"]
        out = s.replace("\\", "\\\\").replace(q, "\\" + q)
        if q == "`":
            return out.replace("${", "\\${")
        return out.replace("\n", "\\n")
    if fmt == "markdown":
        if re.match(r"(?:#{1,6}\s|[-+*>]\s|\d+[.)]\s)", s):
            return "\\" + s
        return s
    return s


# --- Safety checks on a target file -------------------------------------------

INSTRUCTION_FILES = frozenset({"agents.md", "agent.md", "claude.md", "gemini.md",
                               ".cursorrules", ".windsurfrules", ".clinerules",
                               "copilot-instructions.md", ".aider.conf.yml", "conventions.md"})
INSTRUCTION_DIRS = (".cursor/rules/", ".github/instructions/", ".clinerules/",
                    ".windsurf/rules/", ".claude/", ".prose-instructions/")
GENERATED_HEAD = re.compile(r"generated|do not edit|auto-generated", re.IGNORECASE)


def project_path(root, rel):
    """(rel, full) for a path inside root; Refusal outside_project otherwise."""
    root_real = os.path.realpath(root)
    full = os.path.realpath(os.path.join(root, rel))
    if full != root_real and not full.startswith(root_real + os.sep):
        raise Refusal("outside_project", f"{rel} is outside the project; only files under "
                                         "the project root can be edited")
    return os.path.relpath(full, root_real).replace(os.sep, "/"), full


def git_ignored(root, rel):
    if not find_copy.in_git_tree(root):
        return False
    try:
        proc = subprocess.run(["git", "-C", root, "check-ignore", "-q", "--", rel],
                              capture_output=True)
    except OSError:
        return False
    return proc.returncode == 0


def check_target(root, rel):
    """Refuse files that must never be edited from a pick. Returns (rel, full, bytes)."""
    rel, full = project_path(root, rel)
    low = rel.lower()
    name = low.split("/")[-1]
    if name in INSTRUCTION_FILES or any(low.startswith(d) or ("/" + d) in "/" + low
                                        for d in INSTRUCTION_DIRS):
        raise Refusal("instruction_file", f"{rel} is an agent instruction file; it is never "
                                          "edited from the page")
    if low.startswith(".prose/") or low == ".prose":
        raise Refusal("profile_file", f"{rel} belongs to prose's own state; the profile "
                                      "changes only through voice-write")
    if any(p in find_copy.SKIP_DIRS for p in low.split("/")[:-1]) or git_ignored(root, rel):
        raise Refusal("generated", f"{rel} is ignored by git or sits in a build folder; edit "
                                   "the file it is generated from")
    try:
        with open(full, "rb") as f:
            data = f.read()
    except OSError as e:
        raise Refusal("unreadable", f"cannot read {rel}: {e.strerror}")
    body = data[3:] if data.startswith(b"\xef\xbb\xbf") else data
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise Refusal("not_utf8", f"{rel} is not valid UTF-8; edit it by hand")
    if GENERATED_HEAD.search("\n".join(text.split("\n")[:5])):
        raise Refusal("generated", f"{rel} says in its first lines that it is generated; edit "
                                   "the file it is generated from")
    return rel, full, data


# --- Building an edit ---------------------------------------------------------

def sha256(*parts):
    h = hashlib.sha256()
    for p in parts:
        h.update(p if isinstance(p, bytes) else str(p).encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()


def unified(rel, old_text, new_text):
    lines = difflib.unified_diff(old_text.splitlines(), new_text.splitlines(),
                                 f"a/{rel}", f"b/{rel}", lineterm="", n=3)
    return "\n".join(lines) + "\n"


def placeholders_in(text):
    out = []
    rest = text
    for m in list(ICU_HEAD.finditer(text)):
        e = balanced(text, m.start())
        if e > 0:
            out.append(text[m.start():e])
    for blk in out:
        rest = rest.replace(blk, " ")
    out += [m.group(0) for m in PH_SIMPLE.finditer(rest)]
    return out


def replace_core(run, new_seg, old_seg, style, keep):
    """(raw start, raw end, raw text) that puts new_seg in place of the run's text."""
    dec = run.text
    a = len(dec) - len(dec.lstrip())
    b = len(dec.rstrip())
    if b < a:
        a = b = len(dec)
    core = new_seg.strip()
    lead = new_seg[:1].isspace()
    trail = new_seg[-1:].isspace() and bool(new_seg.strip())
    if lead and a == 0:
        core = " " + core
    elif not lead and old_seg[:1].isspace() and a > 0:
        a = 0
    if trail and b == len(dec):
        core = core + " "
    elif not trail and old_seg[-1:].isspace() and b < len(dec):
        b = len(dec)
    return run.offs[a], run.offs[b], encode(core, style, keep)


def find_in_run(run, target_norm):
    m = re.search(flex_pattern(target_norm), run.text)
    return (m.start(), m.end()) if m else None


def build_edit(text, region, old_pick, new_text, sel_text=None):
    """[(raw start, raw end, raw replacement)] for one region; Refusal on mismatch."""
    old_norm = norm(old_pick)
    sel_norm = norm(sel_text) if sel_text else None
    how = region_match(region, old_norm, sel_norm)
    if how is None:
        raise Refusal("not_at_location", "the picked text is not in the string at that line")
    src = region.joined()
    keep = placeholders_in(src) if region.style["fmt"] != "markdown" else []
    els = element_runs(region, old_norm) if not sel_norm and not TOKEN.search(old_pick) else []
    if els and (how == "element" or len(split_tokens(old_pick)[0]) != len(region.runs)):
        # one element among siblings (a button in a row, a link in a footer): its own
        # text run changes; the tags and the siblings stay byte-identical
        if TOKEN.search(new_text):
            raise Refusal("structure_mismatch", "the new text adds inline elements; that is a "
                                                "code change (use --patch)")
        run = els[0]
        bad = check_fixed(run.text, new_text)
        if bad:
            raise_fixed(bad)
        return [replace_core(run, new_text, run.text, region.style, keep)], "element"
    if how in ("selection", "substring"):
        if TOKEN.search(new_text) or (how == "substring" and TOKEN.search(old_pick)):
            raise Refusal("structure_mismatch", "a part of a string cannot change inline "
                                                "elements; propose with --patch")
        target = sel_norm or old_norm
        for run in region.runs:
            span = find_in_run(run, target)
            if span:
                bad = check_fixed(run.text[span[0]:span[1]], new_text)
                if bad:
                    raise_fixed(bad)
                return [(run.offs[span[0]], run.offs[span[1]],
                         encode(new_text, region.style, keep))], how
        raise Refusal("structure_mismatch", "the text spans inline elements in the source; "
                                            "propose with --patch")
    old_segs, old_marks = split_tokens(old_pick)
    new_segs, new_marks = split_tokens(new_text)
    if old_marks != new_marks:
        raise Refusal("structure_mismatch", "the new text reorders, drops or adds inline "
                                            "elements; that is a code change (use --patch)")
    if len(old_segs) != len(region.runs):
        raise Refusal("structure_mismatch",
                      f"the source has {len(region.runs) - 1} inline elements here and the "
                      f"page text {len(old_segs) - 1}; propose with --patch")
    base = src if how == "template" or fixed_items(src)[0] else old_pick
    bad = check_fixed(strip_tokens(base), strip_tokens(new_text))
    if bad:
        raise_fixed(bad)
    edits = []
    for run, o, nw in zip(region.runs, old_segs, new_segs):
        if norm(o) == norm(nw) and how == "exact":
            continue
        if norm(run.text) == norm(nw):
            continue
        edits.append(replace_core(run, nw, o, region.style, keep))
    return edits, how


def raise_fixed(bad):
    missing, extra, order_ok = bad
    raise Refusal("fixed_strings", "the new text changes fixed strings (placeholders, ICU "
                                   "blocks, tags, entities or inline elements)",
                  missing=missing, extra=extra, token_order_kept=order_ok)


def apply_edits(text, edits):
    out = text
    for s, e, rep in sorted(edits, key=lambda x: x[0], reverse=True):
        out = out[:s] + rep + out[e:]
    return out


def file_text(data):
    bom = data.startswith(b"\xef\xbb\xbf")
    return (data[3:] if bom else data).decode("utf-8"), bom


def proposal_from_texts(rel, data, text, bom, new_full, line):
    """The span, diff and digests for a whole-file change."""
    if new_full == text:
        raise Refusal("duplicate", "the new text is the same as the current text")
    s = 0
    while s < min(len(text), len(new_full)) and text[s] == new_full[s]:
        s += 1
    e_old, e_new = len(text), len(new_full)
    while e_old > s and e_new > s and text[e_old - 1] == new_full[e_new - 1]:
        e_old -= 1
        e_new -= 1
    off = 3 if bom else 0
    sb = off + len(text[:s].encode("utf-8"))
    eb = off + len(text[:e_old].encode("utf-8"))
    diff = unified(rel, text, new_full)
    return {"file": rel, "line": line, "span": [sb, eb], "old_span": text[s:e_old],
            "new_span": new_full[s:e_new], "file_digest": sha256(data), "diff": diff,
            "digest": sha256(rel, data, diff)}


def candidate_at(root, rel, line, pick_text, sel_text=None, target_attr=None):
    """The region at file:line that holds the picked text, with its file data."""
    rel, full, data = check_target(root, rel)
    text, bom = file_text(data)
    fmt = find_copy.file_format(full) or ("code" if os.path.splitext(rel)[1] in CODE_EXT
                                          else "text")
    old_norm = norm(pick_text)
    sel_norm = norm(sel_text) if sel_text else None
    for region in regions_at(text, line, fmt, target_attr):
        how = region_match(region, old_norm, sel_norm)
        if how:
            return rel, full, data, text, bom, fmt, region
    raise Refusal("not_at_location", f"the picked text is not in a string at {rel}:{line}")


def parse_patch(patch_text):
    """(file, hunks) of a one-file unified diff; hunks are (old start, lines)."""
    files = re.findall(r"^\+\+\+ (?:b/)?(\S+)", patch_text, re.MULTILINE)
    olds = re.findall(r"^--- (?:a/)?(\S+)", patch_text, re.MULTILINE)
    if len(files) != 1 or len(olds) != 1:
        raise Refusal("patch_out_of_bounds", "the patch must change exactly one file")
    hunks = []
    cur = None
    for raw in patch_text.split("\n"):
        m = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", raw)
        if m:
            cur = [int(m.group(1)), []]
            hunks.append(cur)
            continue
        if cur is not None and raw[:1] in (" ", "-", "+"):
            cur[1].append(raw)
        elif cur is not None and raw == "":
            cur[1].append(" ")
    while hunks and hunks[-1][1] and hunks[-1][1][-1] == " ":
        hunks[-1][1].pop()
    return files[0], hunks


def apply_patch(text, hunks, center, old_norm):
    lines = text.split("\n")
    removed = []
    out, pos = [], 0
    for start, body in hunks:
        old = [l[1:] for l in body if l[:1] in (" ", "-")]
        new = [l[1:] for l in body if l[:1] in (" ", "+")]
        removed += [l[1:] for l in body if l[:1] == "-"]
        idx = start - 1 if old else start
        lo, hi = idx + 1, idx + max(len(old), 1)
        if abs(lo - center) > 30 or abs(hi - center) > 30:
            raise Refusal("patch_out_of_bounds", "the patch changes lines more than 30 lines "
                                                 "from the located string")
        if lines[idx:idx + len(old)] != old:
            raise Refusal("patch_out_of_bounds", f"the patch context does not match the file "
                                                 f"at line {start}")
        out += lines[pos:idx] + new
        pos = idx + len(old)
    out += lines[pos:]
    if old_norm not in norm(" ".join(removed)):
        raise Refusal("patch_out_of_bounds", "the patch's removed lines do not contain the "
                                             "current text")
    return "\n".join(out)


def build_proposal(root, rel, line, pick, new_text, patch_text=None, why=None,
                   chosen_row=None, page_lang=None, related_items=True):
    """Everything a proposal needs, before the server gives it an id."""
    sel = pick_selection(pick)
    target = pick.get("target") if pick.get("target") not in (None, "text") else None
    old = pick.get("text") or ""
    if patch_text is not None:
        prel, hunks = parse_patch(patch_text)
        rel_c, full, data = check_target(root, rel)
        prel2, _ = project_path(root, prel)
        if prel2 != rel_c:
            raise Refusal("patch_out_of_bounds", f"the patch changes {prel}, not the located "
                                                 f"file {rel_c}")
        text, bom = file_text(data)
        new_full = apply_patch(text, hunks, line, norm(sel or old))
        rel, fmt, how = rel_c, find_copy.file_format(full) or "code", "patch"
    else:
        rel, full, data, text, bom, fmt, region = candidate_at(root, rel, line, old, sel, target)
        if len(new_text) > 4000 or not new_text.strip():
            raise Refusal("bad_text", "the new text must be 1 to 4000 characters")
        edits, how = build_edit(text, region, old, new_text, sel)
        if not edits:
            raise Refusal("duplicate", "the new text is the same as the current text")
        new_full = apply_edits(text, edits)
    prop = proposal_from_texts(rel, data, text, bom, new_full, line)
    expect_text = new_text
    if sel and pick.get("selection"):
        s, e = pick["selection"]["start"], pick["selection"]["end"]
        expect_text = old[:s] + new_text + old[e:]
    prop.update({"format": fmt, "match": how, "old_text": sel or old, "new_text": new_text,
                 "expect": {"text": expect_text, "pattern": js_pattern(expect_text)}})
    warnings = []
    if find_copy.in_git_tree(root):
        try:
            proc = subprocess.run(["git", "-C", root, "diff", "--quiet", "--", rel],
                                  capture_output=True)
            if proc.returncode == 1:
                warnings.append(f"{rel} has other uncommitted changes")
        except OSError:
            pass
    key = key_at(full, fmt, line) if fmt in CATALOGUE_FORMATS else None
    rel_list = {"items": [], "beyond": 0}
    if related_items:
        rel_list = related(root, rel, line, sel or old, key, page_lang,
                           (pick.get("element") or {}).get("attrs"))
    uses = [i for i in rel_list["items"] if i["kind"] == "key-usage"]
    if key and len(uses) > 1:
        warnings.append(f"the key {key} renders in {len(uses)} places: " +
                        ", ".join(f"{u['file']}:{u['line']}" for u in uses[:5]))
    elif uses:
        warnings.append(f"the key {key} also renders at {uses[0]['file']}:{uses[0]['line']}")
    if why:
        warnings.append(f"location chosen by the agent: {why}")
    if chosen_row:
        warnings.append(f"the chosen row failed a fit check: {chosen_row}")
    if fmt in CATALOGUE_FORMATS and page_lang:
        fl = file_lang(rel, full)
        if fl and fl != page_lang.split("-")[0].lower():
            warnings.append(f"this catalogue is for {fl}, but the page is in {page_lang}")
    prop["warnings"] = warnings
    prop["related"] = rel_list["items"]
    prop["related_beyond"] = rel_list["beyond"]
    prop["key"] = key
    return prop


def build_revert(root, applied):
    """A proposal that puts back the text an applied proposal replaced."""
    rel, full, data = check_target(root, applied["file"])
    text, bom = file_text(data)
    new_b = applied["new_span"].encode("utf-8")
    old_s = applied["span"][0]
    hits = [m.start() for m in re.finditer(re.escape(new_b), data)]
    if not hits:
        raise Refusal("stale", f"the written text is no longer in {rel}; read the file and "
                               "propose by hand")
    at = min(hits, key=lambda h: abs(h - old_s))
    new_data = data[:at] + applied["old_span"].encode("utf-8") + data[at + len(new_b):]
    new_full, _ = file_text(new_data)
    prop = proposal_from_texts(rel, data, text, bom, new_full, applied["line"])
    prop.update({"format": applied.get("format"), "match": "revert",
                 "old_text": applied.get("new_text"), "new_text": applied.get("old_text"),
                 "expect": {"text": applied.get("old_text") or "",
                            "pattern": js_pattern(applied.get("old_text") or "")},
                 "warnings": [f"reverts {applied.get('proposal')}"], "related": [],
                 "related_beyond": 0, "key": applied.get("key")})
    return prop


def apply_proposal(root, prop):
    """Write one approved proposal. Refusal('stale') when the file changed."""
    rel, full, data = check_target(root, prop["file"])
    if sha256(data) != prop["file_digest"]:
        raise Refusal("stale", f"{rel} changed after the proposal was made; propose again")
    s, e = prop["span"]
    if data[s:e] != prop["old_span"].encode("utf-8"):
        raise Refusal("stale", f"{rel} no longer holds the proposed span; propose again")
    new = data[:s] + prop["new_span"].encode("utf-8") + data[e:]
    folder = os.path.dirname(full)
    fd, tmp = tempfile.mkstemp(prefix=".prose-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(new)
        shutil.copymode(full, tmp)
        os.replace(tmp, full)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return rel


# --- Related copies -------------------------------------------------------------

def related(root, rel, line, old_text, key=None, page_lang=None, attrs=None, limit=50):
    """Copies an edit at rel:line leaves out of sync. {items, beyond}."""
    root = os.path.abspath(root)
    old = norm(old_text)
    items = []
    seen = {(rel, line)}
    src_full = os.path.join(root, rel)
    src_lang = file_lang(rel, src_full) or (page_lang or "").split("-")[0].lower() or None

    def add(kind, f, l, snippet, action, **extra):
        if (f, l) in seen:
            return
        seen.add((f, l))
        items.append(dict({"kind": kind, "file": f, "line": l,
                           "snippet": snippet.strip()[:160], "action": action}, **extra))

    if key:
        for crel, cfull, kind, fmt in copy_files(root):
            if crel == rel or fmt not in CATALOGUE_FORMATS:
                continue
            ln = catalogue_keys(cfull, fmt).get(key)
            if ln is None:
                continue
            snippet = (read_cached(cfull) or "").split("\n")[ln - 1]
            fl = file_lang(crel, cfull)
            if fl and src_lang and fl != src_lang:
                add("other-language", crel, ln, snippet, "none",
                    note=f"will be out of date ({fl}); translations are not written unasked")
            else:
                add("same-key", crel, ln, snippet, "propose")
    if old and len(old) >= 2:
        for frel, ffull in tree_files(root):
            text = read_cached(ffull)
            if not text:
                continue
            first = old.split(" ")[0]
            if first not in text and html.escape(first) not in text:
                continue
            for i, raw in enumerate(text.split("\n"), 1):
                if first not in raw and html.escape(first) not in raw:
                    continue
                if old not in norm(raw):
                    continue
                low = frel.lower()
                ext = os.path.splitext(low)[1]
                s = raw.strip()
                if is_test_path(frel) or "__snapshots__" in low:
                    add("test", frel, i, raw, "propose")
                elif ext in (".po", ".pot") and s.startswith("msgid") or \
                        ext in (".xliff", ".xlf") and "<source" in s:
                    add("source-text", frel, i, raw, "propose",
                        warning="the translation stops matching until the catalogue is "
                                "re-extracted")
                elif find_copy.classify(frel, ffull) == "docs" or ext in find_copy.PROSE_EXT:
                    add("docs", frel, i, raw, "propose")
                else:
                    add("same-text", frel, i, raw, "none",
                        note="same text elsewhere, not changed")
                if len(items) > limit * 4:
                    break
    if key:
        for ufile, uline in key_usages(root, key, limit=limit):
            snippet = (read_cached(os.path.join(root, ufile)) or "").split("\n")[uline - 1]
            add("key-usage", ufile, uline, snippet, "none", note="this key also renders here")
    for name in ("aria-label", "title"):
        val = (attrs or {}).get(name) if isinstance(attrs, dict) else None
        if val and old and old in norm(val):
            text = read_cached(src_full) or ""
            lines = text.split("\n")
            for i in range(max(1, line - 5), min(len(lines), line + 5) + 1):
                if name in lines[i - 1] and old in norm(lines[i - 1]):
                    seen.discard((rel, i))
                    add("attribute", rel, i, lines[i - 1], "propose", attribute=name)
                    break
    beyond = max(0, len(items) - limit)
    items = items[:limit]
    for n, it in enumerate(items, 1):
        it["id"] = f"r{n}"
    return {"items": items, "beyond": beyond}


# --- Bench checks ---------------------------------------------------------------

NAME_RX = re.compile(r"^\S+(?: \S+){0,3}$")


def unquote_match(m):
    try:
        v = ast.literal_eval(m)
        return v if isinstance(v, str) else m
    except (ValueError, SyntaxError):
        return m


def scan_texts(texts, medium, profile=None):
    """Scanner hits per text: [[{severity, rule, match, hint}]]. Temp file outside the project."""
    strings = [{"line": i + 1, "text": " ".join(strip_tokens(t).split())}
               for i, t in enumerate(texts)]
    body, line_map = margin.build_temp(strings)
    tmp = tempfile.mkdtemp(prefix="prose-live-bench-")
    try:
        path = os.path.join(tmp, "rows.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(body)
        proc = margin.run_scanner(path, medium, profile)
        if proc.returncode == 2 and "DEBRIS/" not in proc.stdout:
            msg = proc.stderr.strip().splitlines()
            raise Refusal("scan_failed", "the scanner refused the rows: " +
                          (msg[-1] if msg else "no message"))
        hits, _notes = margin.parse_output(proc.stdout, path, line_map)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out = [[] for _ in texts]
    for row_line, sev, rule, match, hint in hits:
        if row_line and 1 <= row_line <= len(texts):
            out[row_line - 1].append({"severity": sev, "rule": rule,
                                      "match": unquote_match(match), "hint": hint})
    return out


def check_bench(current, rows, count, rejected=(), medium="docs", profile=None,
                others=(), refine_n=None):
    """Validate bench rows in the order bench documents; returns rows with scans.

    rows: [{name, text, changed, flags_kept}]. others: texts of rows kept from
    an earlier bench (for a refine), which a new row must differ from.
    """
    if refine_n is None and count is not None and len(rows) != count:
        raise Refusal("count", f"the pick asked for {count} rows; {len(rows)} given")
    names = set()
    rejected_l = {r.lower(): r for r in rejected}
    for i, r in enumerate(rows, 1):
        n = r.get("n", i)
        name = (r.get("name") or "").strip()
        if not NAME_RX.match(name) or len(name) > 32:
            raise Refusal("name", f"row {n}: a direction name is 1 to 4 words, at most 32 "
                                  "characters", row=n)
        if name.lower() in names:
            raise Refusal("name", f"row {n}: the name {name!r} is used twice", row=n)
        names.add(name.lower())
        if name.lower() in rejected_l:
            raise Refusal("rejected_direction", f"row {n}: {name!r} is a rejected direction "
                                                "in the profile", row=n)
    seen = {norm(current)}
    seen.update(norm(o) for o in others)
    for i, r in enumerate(rows, 1):
        n = r.get("n", i)
        t = r.get("text")
        if not isinstance(t, str) or not t.strip() or len(t) > 4000:
            raise Refusal("duplicate", f"row {n}: text must be 1 to 4000 characters", row=n)
        if norm(t) in seen:
            raise Refusal("duplicate", f"row {n}: the text repeats the current text or "
                                       "another row", row=n)
        seen.add(norm(t))
    for i, r in enumerate(rows, 1):
        n = r.get("n", i)
        bad = check_fixed(current, r["text"])
        if bad:
            raise Refusal("fixed_strings", f"row {n} changes fixed strings", row=n,
                          missing=bad[0], extra=bad[1], token_order_kept=bad[2])
    scans = scan_texts([r["text"] for r in rows], medium, profile)
    out = []
    for i, (r, hits) in enumerate(zip(rows, scans), 1):
        n = r.get("n", i)
        kept = [str(k) for k in (r.get("flags_kept") or [])]
        changed = r.get("changed") or ""
        for h in hits:
            if h["severity"] == "DEBRIS":
                raise Refusal("debris", f"row {n}: DEBRIS {h['rule']} ({h['match']!r})",
                              row=n, rule=h["rule"])
        for h in hits:
            if h["rule"] not in kept and h["rule"].split(":")[-1] not in kept:
                raise Refusal("unnamed_flag", f"row {n}: FLAG {h['rule']} ({h['match']!r}) is "
                                              "not listed in flags_kept", row=n, rule=h["rule"])
        for k in kept:
            if k.lower() not in changed.lower() and k.split(":")[-1].lower() not in changed.lower():
                raise Refusal("flag_not_named", f"row {n}: kept flag {k} must be named in "
                                                "its what-changed line", row=n, rule=k)
        out.append({"n": n, "name": r["name"].strip(), "text": r["text"], "changed": changed,
                    "flags_kept": kept, "scan": hits})
    return out


# --- Voice trials ---------------------------------------------------------------

TRIAL_CALLS = ("add-evidence", "allow", "reject-direction", "instruct", "samples")


def check_calls(calls):
    if not isinstance(calls, list) or not calls:
        raise Refusal("bad_calls", "calls must be a non-empty JSON array of argument lists")
    for i, c in enumerate(calls, 1):
        if not isinstance(c, list) or not c or not all(isinstance(a, str) for a in c):
            raise Refusal("bad_calls", f"call {i} must be a list of strings")
        if c[0] not in TRIAL_CALLS:
            raise Refusal("call_refused", f"call {i}: {c[0]!r} is not one of "
                                          + ", ".join(TRIAL_CALLS), call=i)
        for a in c[1:]:
            if a in ("--file", "--dry-run") or a.startswith(("--file=", "--dry-run=")):
                raise Refusal("call_refused", f"call {i}: {a.split('=')[0]} is set by "
                                              "onpage.py, not by the call", call=i)
    return calls


def run_voice(root, call, path):
    cmd = [sys.executable, VOICE_PY, call[0], "--file", path] + call[1:]
    return subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding="utf-8")


def profile_path(root):
    return os.path.join(root, ".prose", "voice.md")


def read_lines(path):
    try:
        with open(path, "rb") as f:
            return f.read().decode("utf-8-sig").replace("\r\n", "\n").splitlines()
    except FileNotFoundError:
        return []


def voice_show(root, path=None):
    proc = subprocess.run([sys.executable, VOICE_PY, "show", "--json", "--file",
                           path or profile_path(root)], cwd=root, capture_output=True,
                          text=True, encoding="utf-8")
    try:
        return json.loads(proc.stdout)
    except ValueError:
        return {"exists": False, "error": proc.stderr.strip()}


def line_note(text, profile):
    """Plain words for one added profile line."""
    s = text.strip()
    if s.startswith("## "):
        h = s[3:]
        for t in profile.get("traits", []):
            if t["rule"] == h:
                rec = t.get("record") or {"for": 0, "against": 0}
                media = ", ".join(t.get("applies_to") or ["all"])
                settled = rec["for"] >= 2 and rec["for"] > rec["against"]
                return (f"New trait. Rests on {rec['for']} for, {rec['against']} against. "
                        f"prose follows it in {media} from the next job" +
                        ("." if settled else "; the bench holds it fixed once it has at "
                                             "least 2 for and more for than against."))
        return f"New section: {h}."
    if s.startswith("Record:"):
        return f"The trait's count becomes: {s[7:].strip()}."
    if s.startswith("Applies to:"):
        return f"The trait applies to: {s[11:].strip()}."
    if s.startswith("Samples:"):
        return "Records what writing samples the profile rests on."
    if s.startswith("Calibrated:"):
        return "Records the date of the samples."
    m = re.match(r"^- (\d{4}-\d{2}-\d{2}) (\w+): (.+) \(([^()]+)\)$", s)
    if m:
        return f"Evidence ({m.group(2)}, {m.group(4)}): {m.group(3)}."
    m = re.match(r"^- ([a-z]+:[a-z-]+):", s)
    if m:
        return (f"Stops the scanner flagging {m.group(1)} in every scan of every file.")
    m = re.match(r"^- (\d{4}-\d{2}-\d{2}): (.+) \(([^()]+)\)$", s)
    if m:
        return f"Rejected direction: prose and the bench will not offer {m.group(2)!r} again."
    m = re.match(r'^- (".+") \((\d{4}-\d{2}-\d{2})\)$', s)
    if m:
        return f"Your instruction, kept word for word: {m.group(1)}."
    return "A profile line."


def run_trial(root, calls, build_dir):
    """Run calls on a copy of the profile in build_dir. Returns (diff, items).

    One item per call: what the user keeps or leaves out is a whole voice.py call (a
    trait's evidence, an allowance, a rejected direction, an instruction), never one diff
    line, so leaving something out always leaves a profile voice.py can write."""
    check_calls(calls)
    os.makedirs(build_dir, exist_ok=True)
    trial = os.path.join(build_dir, "voice.md")
    prof = profile_path(root)
    if os.path.isfile(prof):
        shutil.copyfile(prof, trial)
    # blank lines, the skeleton of a new profile and the special-section headings are
    # structure: they are not shown as lines an item adds
    skeleton = set(voice.new_profile()) if not os.path.isfile(prof) else set()
    structure = {f"## {h}" for h in voice.SPECIAL}
    steps = []
    for i, c in enumerate(calls, 1):
        before = read_lines(trial)
        proc = run_voice(root, c, trial)
        if proc.returncode != 0:
            raise Refusal("voice_refused", f"call {i} ({c[0]}) was refused by voice.py; "
                                           "the trial is discarded", call=i,
                          stderr=proc.stderr.strip(), exit=proc.returncode)
        added, removed = [], []
        for l in difflib.unified_diff(before, read_lines(trial), lineterm="", n=0):
            if l.startswith(("+++", "---", "@@")):
                continue
            text = l[1:]
            if not text.strip() or text in skeleton or text.strip() in structure:
                continue
            (added if l.startswith("+") else removed).append(text)
        steps.append((c, added, removed))
    diff = trial_diff(root, trial)
    prof_data = voice_show(root, trial)
    items = []
    for n, (c, added, removed) in enumerate(steps, 1):
        items.append({"n": n, "call": c[0], "summary": call_summary(c),
                      "lines": [{"text": t, "note": line_note(t, prof_data)} for t in added],
                      "removed": removed})
    return diff, items


def call_arg(call, name):
    """The value of --name in a voice.py call, or None."""
    for i, a in enumerate(call):
        if a == name and i + 1 < len(call):
            return call[i + 1]
        if a.startswith(name + "="):
            return a[len(name) + 1:]
    return None


def call_summary(call):
    """Plain words for one voice.py call, as the user sees it in the Voice tab."""
    kind = call[0]
    g = lambda n: call_arg(call, n)  # noqa: E731
    if kind == "add-evidence":
        what = g("--what")
        side = "against" if "--against" in call else "for"
        return (f'Evidence {side} "{g("--trait") or "?"}"' + (f": {what}" if what else ""))
    if kind == "allow":
        return f'Scanner allowance for {g("--rule") or "a rule"}' + \
            (f': {g("--evidence")}' if g("--evidence") else "")
    if kind == "reject-direction":
        return f'Rejected direction: {g("--direction") or "?"}'
    if kind == "instruct":
        return f'Instruction: {g("--text") or "?"}'
    if kind == "samples":
        return "Writing samples the profile rests on"
    return kind


def without_items(calls, drop):
    """calls with the dropped item numbers (1-based) left out."""
    gone = set(drop)
    return [c for n, c in enumerate(calls, 1) if n not in gone]


def trial_diff(root, trial):
    old = read_lines(profile_path(root))
    new = read_lines(trial)
    diff = difflib.unified_diff(old, new, ".prose/voice.md", ".prose/voice.md (trial)",
                                lineterm="", n=3)
    return "\n".join(diff) + "\n"


def read_bytes(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None


def keep_format(before, data):
    """data with the BOM and line endings of before (None: a new file, as voice.py wrote it)."""
    if before is None:
        return data
    text = data.decode("utf-8-sig").replace("\r\n", "\n")
    if b"\r\n" in before:
        text = text.replace("\n", "\r\n")
    out = text.encode("utf-8")
    return (b"\xef\xbb\xbf" + out) if before.startswith(b"\xef\xbb\xbf") else out


def write_trial(root, calls, trial_dir):
    """All or nothing: run the calls on a fresh copy of the profile, compare the result with
    the trial, and only when they are equal put it in place of .prose/voice.md in one
    os.replace. Every Refusal leaves the profile as it was."""
    prof = profile_path(root)
    before = read_bytes(prof)
    work = tempfile.mkdtemp(prefix="prose-voice-write-")
    try:
        copy = os.path.join(work, "voice.md")
        if before is not None:
            with open(copy, "wb") as f:
                f.write(before)
        for i, c in enumerate(calls, 1):
            proc = run_voice(root, c, copy)
            if proc.returncode != 0:
                raise Refusal("voice_refused", f"call {i} ({c[0]}) was refused by voice.py; "
                                               "nothing was written", call=i,
                              stderr=proc.stderr.strip(), exit=proc.returncode)
        a = read_lines(copy)
        b = read_lines(os.path.join(trial_dir, "voice.md"))
        if a != b:
            diff = "\n".join(difflib.unified_diff(b, a, ".prose/voice.md (trial)",
                                                  ".prose/voice.md", lineterm="", n=3)) + "\n"
            raise Refusal("diverged", "the profile changed underneath the trial; nothing was "
                                      "written; show the user this diff", diff=diff)
        if read_bytes(prof) != before:
            old = (before or b"").decode("utf-8-sig").replace("\r\n", "\n").splitlines()
            diff = "\n".join(difflib.unified_diff(old, read_lines(prof), ".prose/voice.md",
                                                  ".prose/voice.md (now)", lineterm="",
                                                  n=3)) + "\n"
            raise Refusal("diverged", "the profile changed while writing; nothing was written; "
                                      "show the user this diff", diff=diff)
        data = keep_format(before, read_bytes(copy) or b"")
        folder = os.path.dirname(prof)
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".voice-", suffix=".tmp", dir=folder)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            if before is not None:
                shutil.copymode(prof, tmp)
            os.replace(tmp, prof)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return trial_diff_text(trial_dir)


def trial_diff_text(trial_dir):
    try:
        with open(os.path.join(trial_dir, "diff.txt"), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def today():
    return datetime.date.today().isoformat()
