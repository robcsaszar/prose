#!/usr/bin/env python3
"""Find a project's copy and pull out its user-visible strings.

Lists the files in a project that hold copy a reader sees, classified into
one kind each, and extracts the strings from any one file. Standard library
only; no network; reads files, never writes them.

Usage:
    find_copy.py [ROOT] [--kind ui|docs|marketing|email] [--changed] [--json]
        List copy files under ROOT (default: the current directory) as a
        table of kind, path, strings and approximate words, sorted by kind
        then path. --json prints the same rows as a JSON array.
    find_copy.py extract FILE [--json]
        Print every user-visible string in FILE as '<line>\\t<text>', one
        per line, in file order. --json prints objects with line, text and
        block (heading, paragraph, list, table, quote or string).

File list. In a git work tree: 'git ls-files --cached --others
--exclude-standard', so .gitignore holds. Elsewhere: a directory walk. Both
skip node_modules, .git, dist, build, vendor, .venv, target, coverage and
similar tool folders, test and fixture folders, test/spec/story files,
lockfiles, binaries and files over 1 MB. --changed keeps only files changed
against HEAD plus untracked files, and needs a git work tree.

Kinds, by path and extension (the first rule that matches wins):
    email      a folder named email(s)/mail(s), templates/email*, *.mjml, or
               a template whose name contains 'email'
    ui         message catalogues: .po/.pot, .strings, .stringsdict, .arb,
               .xliff/.xlf, .resx, locale .properties, and .json/.yaml under
               locales/, i18n/, lang/, messages/, translations/ (or named
               like en.json, pt-BR.yaml)
    docs       README*, CHANGELOG*, CONTRIBUTING* and similar
    docs or    the deepest folder that names a kind decides: docs/, doc/,
    marketing  guides/ ... give docs; site/, www/, marketing/, landing/,
               pages/, blog/, posts/, app/(marketing)/ give marketing
    marketing  .html at the root, public/ or static/
    ui         .jsx/.tsx/.vue/.svelte/.html and server templates
    docs       man pages, CLI help text files, and any other
               .md/.mdx/.rst/.adoc file
A file is listed only when it yields at least one string.

Extraction is heuristic: markdown and text as prose blocks (fenced code,
indented code, front matter, HTML comments and link definitions skipped);
JSON and YAML string values (keys, URLs, paths, ids and placeholder-only
values skipped; placeholders inside a string kept as written); .po msgstr,
or msgid when msgstr is empty or fuzzy; .strings and .properties values;
.xliff target, else source; .resx and .stringsdict values; JSX, TSX, Vue,
Svelte and HTML text nodes plus the alt, title, placeholder, aria-label and
label attributes (script, style, pre and code-looking text skipped). Inline
HTML elements (a, strong, em, code...) join the text around them; other
elements split it. A string that spans lines is reported at its first line.

Exit codes: 0 success (including no copy found), 2 usage error or an
unreadable or unsupported file (message on stderr).
"""

import argparse
import bisect
import html
import json
import os
import re
import subprocess
import sys

KINDS = ("ui", "docs", "marketing", "email")
MAX_BYTES = 1_000_000

# --- File listing -----------------------------------------------------------

SKIP_DIRS = frozenset("""
node_modules .git .hg .svn dist build vendor .venv venv env target coverage
.next .nuxt .svelte-kit .turbo .cache .parcel-cache .output out __pycache__
.tox .mypy_cache .pytest_cache .ruff_cache bower_components jspm_packages
.gradle .idea .vscode .terraform .serverless .yarn .pnpm-store .prose
""".split())

# Test code and fixtures hold strings that no user reads.
TEST_DIRS = frozenset("""
test tests __tests__ __mocks__ fixtures __fixtures__ __snapshots__ testdata
""".split())
TEST_FILE = re.compile(r"\.(?:test|spec|stories|story)\.[A-Za-z0-9]+$", re.IGNORECASE)

LOCKFILES = frozenset("""
package-lock.json npm-shrinkwrap.json yarn.lock pnpm-lock.yaml bun.lockb bun.lock
cargo.lock poetry.lock pipfile.lock gemfile.lock composer.lock go.sum uv.lock
mix.lock pubspec.lock podfile.lock packages.lock.json flake.lock
""".split())

BINARY_EXT = frozenset("""
.png .jpg .jpeg .gif .webp .avif .bmp .ico .icns .tif .tiff .psd .ai .sketch
.fig .pdf .zip .gz .tgz .bz2 .xz .7z .rar .jar .war .class .so .dylib .dll
.exe .bin .o .a .wasm .woff .woff2 .ttf .otf .eot .mp3 .mp4 .mov .avi .webm
.wav .ogg .flac .m4a .sqlite .db .pyc .pyo .mo .keystore .p12 .der
""".split())


class UsageError(Exception):
    """Reported by main() on stderr with exit code 2."""


def git(root, *args):
    """Run git in root; return stdout lines, or None if git fails."""
    try:
        proc = subprocess.run(["git", "-C", root, "-c", "core.quotepath=off", *args],
                              capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    return [l for l in proc.stdout.split("\n") if l]


def in_git_tree(root):
    out = git(root, "rev-parse", "--is-inside-work-tree")
    return bool(out) and out[0] == "true"


def git_toplevel(path):
    out = git(path, "rev-parse", "--show-toplevel")
    return out[0] if out else None


def skipped(rel):
    """True when a path (relative, '/'-separated) is never project copy."""
    parts = rel.split("/")
    for d in parts[:-1]:
        dl = d.lower()
        if dl in SKIP_DIRS or dl in TEST_DIRS:
            return True
    name = parts[-1].lower()
    if name in LOCKFILES or name.endswith(".lock"):
        return True
    if TEST_FILE.search(name):
        return True
    ext = os.path.splitext(name)[1]
    if ext in BINARY_EXT or name.endswith((".min.js", ".min.css", ".map")):
        return True
    return False


def walk(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames
                             if d.lower() not in SKIP_DIRS and d.lower() not in TEST_DIRS)
        for f in filenames:
            rel = os.path.relpath(os.path.join(dirpath, f), root).replace(os.sep, "/")
            out.append(rel)
    return out


def list_files(root, changed=False):
    """Candidate paths relative to root, sorted, with skip rules applied."""
    if in_git_tree(root):
        if changed:
            diff = git(root, "diff", "--name-only", "--relative", "HEAD")
            if diff is None:  # no commits yet: everything is new
                diff = git(root, "ls-files", "--cached") or []
            new = git(root, "ls-files", "--others", "--exclude-standard") or []
            files = set(diff) | set(new)
        else:
            files = set(git(root, "ls-files", "--cached", "--others",
                            "--exclude-standard") or [])
    else:
        if changed:
            raise UsageError(f"--changed needs a git work tree; {root} is not in one")
        files = set(walk(root))
    out = []
    for rel in files:
        rel = rel.strip()
        if not rel or skipped(rel):
            continue
        full = os.path.join(root, rel)
        if not os.path.isfile(full) or os.path.islink(full):
            continue
        out.append(rel)
    return sorted(out)


# --- Classification ---------------------------------------------------------

PROSE_EXT = frozenset({".md", ".mdx", ".markdown", ".rst", ".adoc", ".asciidoc", ".txt"})
MARKDOWN_EXT = frozenset({".md", ".mdx", ".markdown"})
CATALOGUE_EXT = frozenset({".po", ".pot", ".strings", ".stringsdict", ".arb",
                           ".xliff", ".xlf", ".resx"})
DATA_EXT = frozenset({".json", ".yaml", ".yml"})
JSX_EXT = frozenset({".jsx", ".tsx"})
TEMPLATE_EXT = frozenset({".html", ".htm", ".hbs", ".handlebars", ".njk", ".liquid", ".mjml"})
MARKUP_EXT = JSX_EXT | TEMPLATE_EXT | {".vue", ".svelte"}

LOCALE_DIRS = frozenset("""
locales locale i18n l10n lang langs languages messages translations
""".split())
LOCALE_NAME = re.compile(r"^[a-z]{2,3}(?:[-_][A-Za-z]{2,4}){0,2}\.(?:json|ya?ml|properties)$")
PROPERTIES_NAME = re.compile(r"(?:^|[_.-])(?:messages|strings|labels|resources?|bundle|text)"
                             r"|_[a-z]{2,3}(?:_[A-Z]{2})?\.properties$", re.IGNORECASE)
EMAIL_DIRS = frozenset({"email", "emails", "mail", "mails", "mailer", "mailers"})
DOCS_DIRS = frozenset("""
docs doc documentation guides guide manual handbook wiki
""".split())
MARKETING_DIRS = frozenset("""
site www marketing landing pages blog posts
""".split())
SITE_ROOTS = frozenset({"", "public", "static"})
DOC_NAMES = re.compile(r"^(?:readme|changelog|changes|history|contributing|code_of_conduct"
                       r"|security|support|faq|authors|upgrading|migration)\b", re.IGNORECASE)
MAN_EXT = re.compile(r"\.[1-9][a-z]{0,3}$")
# Legal texts and tool inputs that share a prose extension.
NOT_COPY_NAME = re.compile(r"^(?:licen[cs]e|copying|notice|third[-_]party|robots\.txt|humans\.txt"
                           r"|ads\.txt|requirements|constraints|cmakelists\.txt)", re.IGNORECASE)
HELP_NAME = re.compile(r"^(?:help|usage)(?:[._-].*)?\.txt$|\.help$", re.IGNORECASE)


def file_format(path):
    """The extractor for a path: a format name, or None if unsupported."""
    name = os.path.basename(path).lower()
    ext = os.path.splitext(name)[1]
    if ext in MARKDOWN_EXT:
        return "markdown"
    if ext == ".rst":
        return "rst"
    if ext in (".adoc", ".asciidoc"):
        return "adoc"
    if ext == ".txt" or name.endswith(".help"):
        return "text"
    if ext in (".json", ".arb"):
        return "arb" if ext == ".arb" else "json"
    if ext in (".yaml", ".yml"):
        return "yaml"
    if ext in (".po", ".pot"):
        return "po"
    if ext == ".strings":
        return "strings"
    if ext == ".stringsdict":
        return "stringsdict"
    if ext in (".xliff", ".xlf"):
        return "xliff"
    if ext == ".properties":
        return "properties"
    if ext == ".resx":
        return "resx"
    if ext in JSX_EXT:
        return "jsx"
    if ext == ".vue":
        return "vue"
    if ext == ".svelte":
        return "svelte"
    if ext in TEMPLATE_EXT:
        return "html"
    if MAN_EXT.search(name) or ext == ".man":
        return "roff"
    return None


def looks_like_man(path):
    try:
        with open(path, "rb") as f:
            head = f.read(4096).decode("utf-8", "replace")
    except OSError:
        return False
    return bool(re.search(r"^\.(?:TH|Dd|SH)\b", head, re.MULTILINE))


def context_dirs(root):
    """Folders between the git top level and root, so that 'find_copy.py
    emails' still knows its files sit in an emails folder."""
    top = git_toplevel(root)
    if not top:
        return []
    rel = os.path.relpath(os.path.realpath(root), os.path.realpath(top))
    if rel == "." or rel.startswith(".."):
        return []
    return rel.replace(os.sep, "/").split("/")


def classify(rel, full=None, context=()):
    """The kind of copy at rel ('/'-separated, relative to the root), or None.

    context: the root's own folders above rel (see context_dirs). They count
    for every folder rule except 'html at a site root', which looks at rel.
    """
    parts = rel.split("/")
    own_dirs = [d.lower() for d in parts[:-1]]
    dirs = [d.lower() for d in context] + own_dirs
    name = parts[-1]
    lname = name.lower()
    ext = os.path.splitext(lname)[1]
    fmt = file_format(lname)
    if fmt is None or NOT_COPY_NAME.match(lname):
        return None
    if fmt == "roff" and not (full and looks_like_man(full)):
        return None

    # email
    if ext == ".mjml":
        return "email"
    if fmt not in ("json", "yaml", "properties", "arb", "po", "strings", "stringsdict",
                   "xliff", "resx"):
        if any(d in EMAIL_DIRS or d.startswith(("email", "mail-")) for d in dirs):
            return "email"
        if "templates" in dirs and (lname.startswith("email") or
                                    any(d.startswith("email") for d in dirs)):
            return "email"
        if ext in TEMPLATE_EXT | {".txt", ".md"} and "email" in lname:
            return "email"

    # ui catalogues
    if ext in CATALOGUE_EXT:
        return "ui"
    if ext in DATA_EXT:
        if any(d in LOCALE_DIRS or d.endswith(".lproj") for d in dirs) or LOCALE_NAME.match(lname):
            return "ui"
        return None
    if ext == ".properties":
        if any(d in LOCALE_DIRS for d in dirs) or PROPERTIES_NAME.search(lname) \
                or LOCALE_NAME.match(lname):
            return "ui"
        return None

    # docs by name
    if fmt in ("markdown", "rst", "adoc", "text") and DOC_NAMES.match(lname):
        return "docs"

    # the deepest folder that names a kind
    for d in reversed(dirs):
        if d in DOCS_DIRS:
            return "docs"
        if (d in MARKETING_DIRS or (d.startswith("(") and "marketing" in d)) and fmt != "text":
            return "marketing"

    if ext in (".html", ".htm") and "/".join(own_dirs) in SITE_ROOTS:
        return "marketing"
    if ext in MARKUP_EXT:
        return "ui"
    if fmt == "roff" or HELP_NAME.search(lname):
        return "docs"
    if fmt in ("markdown", "rst", "adoc"):
        return "docs"
    return None


# --- Reading ----------------------------------------------------------------

def read_text(path):
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise UsageError(f"cannot read {path}: {e.strerror}")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16")
    elif data.startswith(b"\xef\xbb\xbf"):
        text = data[3:].decode("utf-8", "replace")
    else:
        if b"\x00" in data[:8192]:
            raise UsageError(f"{path} looks binary")
        text = data.decode("utf-8", "replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


class LineIndex:
    """Offset to 1-based line number."""

    def __init__(self, text):
        self.starts = [0] + [m.end() for m in re.finditer(r"\n", text)]

    def line(self, pos):
        return bisect.bisect_right(self.starts, pos)


# --- String filters ---------------------------------------------------------

PLACEHOLDER = re.compile(
    r"\{\{.*?\}\}|\{%.*?%\}|\$\{[^}]*\}|%\{[^}]*\}|\{[^{}]*\}"
    r"|%#@\w+@|%(?:\d+\$)?[-+0#]*\d*(?:\.\d+)?(?:hh|h|ll|l|q|L|z|t|j)?[diouxXeEfgGcCsSpaA@]"
    r"|<x\b[^>]*/>")
LETTERS = re.compile(r"[^\W\d_]{2,}|[^\W\d_]\b")
WORD = re.compile(r"[^\W_]*[^\W\d_][^\W_]*(?:['’-][^\W_]+)*")
URLISH = re.compile(r"^(?:[a-z][a-z0-9+.-]*://|mailto:|tel:|www\.|\.{0,2}/|#[0-9a-fA-F]{3,8}$)")
EMAIL_ONLY = re.compile(r"^\S+@\S+\.\S+$")
ID_TOKEN = re.compile(r"^(?:[\w$-]*_[\w$-]*|[\w-]+(?:\.[\w-]+)+|[a-z][a-z0-9]*[A-Z]\w*"
                      r"|[a-z0-9]+(?:-[a-z0-9]+)+|\d[\w.%]*|[\w./-]*/[\w./-]*)$")


def has_words(text):
    return bool(LETTERS.search(PLACEHOLDER.sub(" ", text)))


def is_copy_value(value):
    """True when a catalogue/data value reads as text for a person."""
    v = value.strip()
    if not v or not has_words(v):
        return False
    if URLISH.match(v) or EMAIL_ONLY.match(v):
        return False
    if v in ("true", "false", "null", "~", "none", "None"):
        return False
    if not re.search(r"\s", v) and ID_TOKEN.match(v):
        return False
    return True


def collapse(text):
    return " ".join(text.split())


def word_count(text):
    return len(WORD.findall(PLACEHOLDER.sub(" ", text)))


# --- Prose extractors -------------------------------------------------------

FENCE_OPEN = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
HEADING_ATX = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
SETEXT = re.compile(r"^\s{0,3}(=+|-+)\s*$")
HRULE = re.compile(r"^\s{0,3}(?:(?:\*\s*){3,}|(?:-\s*){3,}|(?:_\s*){3,})$")
LIST_ITEM = re.compile(r"^(\s*)(?:[-*+]|\d{1,9}[.)])\s+(?:\[[ xX]\]\s+)?(.*)$")
LINK_DEF = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*\S+")
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")
HTML_ONLY = re.compile(r"^\s*</?[A-Za-z][^>]*>\s*$")
MDX_STATEMENT = re.compile(r"^(?:import|export)\s")


def _emit(out, line, text, block):
    text = collapse(text)
    if text and has_words(text):
        out.append({"line": line, "text": text, "block": block})


def extract_markdown(text):
    out = []
    lines = text.split("\n")
    i, n = 0, len(lines)
    # front matter
    if lines and lines[0].strip() in ("---", "+++"):
        close = lines[0].strip()
        for j in range(1, n):
            if lines[j].strip() in (close, "..."):
                i = j + 1
                break
    para, para_line, para_block = [], 0, "paragraph"
    in_list = False
    in_comment = False

    def flush():
        nonlocal para
        if para:
            _emit(out, para_line, " ".join(para), para_block)
        para = []

    while i < n:
        raw = lines[i]
        lineno = i + 1
        stripped = raw.strip()
        if in_comment:
            if "-->" in raw:
                in_comment = False
            i += 1
            continue
        m = FENCE_OPEN.match(raw)
        if m:
            flush()
            fence = m.group(1)
            i += 1
            while i < n and not lines[i].strip().startswith(fence[0] * len(fence)):
                i += 1
            i += 1
            continue
        if stripped.startswith("<!--"):
            flush()
            if "-->" not in stripped:
                in_comment = True
            i += 1
            continue
        if not stripped:
            flush()
            i += 1
            continue
        # indented code, unless it continues a list
        if re.match(r"^(?: {4}|\t)", raw) and not in_list and not para:
            i += 1
            continue
        if MDX_STATEMENT.match(raw) or LINK_DEF.match(raw) or HTML_ONLY.match(raw):
            flush()
            i += 1
            continue
        h = HEADING_ATX.match(raw)
        if h:
            flush()
            in_list = False
            _emit(out, lineno, h.group(2), "heading")
            i += 1
            continue
        if para and para_block == "paragraph" and SETEXT.match(raw):
            para_block = "heading"
            flush()
            para_block = "paragraph"
            i += 1
            continue
        if HRULE.match(raw):
            flush()
            i += 1
            continue
        if stripped.startswith("|") or (stripped.count("|") >= 2 and i + 1 < n
                                        and TABLE_SEP.match(lines[i + 1])):
            flush()
            if not TABLE_SEP.match(raw):
                for cell in stripped.strip("|").split("|"):
                    _emit(out, lineno, cell, "table")
            i += 1
            continue
        li = LIST_ITEM.match(raw)
        if li:
            flush()
            in_list = True
            para, para_line, para_block = [li.group(2)], lineno, "list"
            i += 1
            continue
        if stripped.startswith(">"):
            body = re.sub(r"^(?:>\s?)+", "", stripped)
            if para and para_block != "quote":
                flush()
            if not para:
                para_line, para_block = lineno, "quote"
            if body:
                para.append(body)
            else:
                flush()
            i += 1
            continue
        if para:
            para.append(stripped)
        else:
            if not raw.startswith((" ", "\t")):
                in_list = False
            para, para_line, para_block = [stripped], lineno, "paragraph"
        i += 1
    flush()
    return out


RST_ADORN = re.compile(r"""^([=\-~^"'`#*+<>_:.])\1{2,}\s*$""")


def extract_plain(text, flavor):
    """Paragraphs from rst, AsciiDoc or plain text."""
    out = []
    lines = text.split("\n")
    i, n = 0, len(lines)
    para, para_line = [], 0
    skip_indented = False

    def flush(block="paragraph"):
        nonlocal para
        if para:
            joined = " ".join(para)
            if flavor == "rst" and joined.endswith("::"):
                joined = joined[:-1]  # 'Example::' introduces a literal block
            _emit(out, para_line, joined, block)
        para = []

    while i < n:
        raw = lines[i]
        s = raw.strip()
        lineno = i + 1
        if not s:
            if para and para[-1].endswith("::") and flavor == "rst":
                skip_indented = True
            flush()
            i += 1
            continue
        indented = raw[:1] in (" ", "\t")
        if skip_indented:
            if indented:
                i += 1
                continue
            skip_indented = False
        m = FENCE_OPEN.match(raw)
        if m:
            flush()
            fence = m.group(1)
            i += 1
            while i < n and not lines[i].strip().startswith(fence[0] * len(fence)):
                i += 1
            i += 1
            continue
        if flavor == "rst":
            if s.startswith(".. "):
                flush()
                skip_indented = True
                i += 1
                continue
            if RST_ADORN.match(s):
                if para:
                    flush("heading")
                i += 1
                continue
        if flavor == "adoc":
            if re.match(r"^(?:-{4,}|\.{4,}|/{4,}|\+{4,}|_{4,}|={4,})$", s):
                flush()
                delim = s
                i += 1
                while i < n and lines[i].strip() != delim:
                    i += 1
                i += 1
                continue
            if s.startswith("//") or re.match(r"^\[.*\]$", s) or re.match(r"^:[\w-]+:", s):
                flush()
                i += 1
                continue
            h = re.match(r"^=+\s+(.*)$", s)
            if h:
                flush()
                _emit(out, lineno, h.group(1), "heading")
                i += 1
                continue
        li = LIST_ITEM.match(raw)
        if li and flavor != "text":
            flush()
            para, para_line = [li.group(2)], lineno
            i += 1
            continue
        if not para:
            para_line = lineno
        para.append(s)
        i += 1
    flush()
    return out


ROFF_TEXT_MACROS = frozenset("SH SS B I BR RB IR RI BI IB SM SB Nd Sh Ss".split())
ROFF_BREAK = frozenset("PP P LP TP IP HP sp br SH SS RS RE Pp Bl El It".split())


def roff_clean(s):
    s = re.sub(r"\\f(?:\[[^\]]*\]|\(..|.)", "", s)
    s = re.sub(r"\\\(em|\\\[em\]", "—", s)
    s = re.sub(r"\\\(en|\\\[en\]", "–", s)
    s = s.replace("\\-", "-").replace("\\e", "\\").replace("\\&", "").replace("\\ ", " ")
    s = re.sub(r'\\".*$', "", s)
    return s


def extract_roff(text):
    out = []
    para, para_line = [], 0

    def flush():
        nonlocal para
        if para:
            _emit(out, para_line, " ".join(para), "paragraph")
        para = []

    for lineno, raw in enumerate(text.split("\n"), 1):
        if raw.startswith((".", "'")):
            m = re.match(r"^[.']\s*(\w+)\s*(.*)$", raw)
            if not m:
                continue
            macro, args = m.group(1), m.group(2)
            if macro in ROFF_BREAK:
                flush()
            if macro in ROFF_TEXT_MACROS and args:
                words = [w.strip('"') for w in re.findall(r'"[^"]*"|\S+', args)]
                if macro in ("SH", "SS", "Sh", "Ss"):
                    _emit(out, lineno, roff_clean(" ".join(words)), "heading")
                else:
                    if not para:
                        para_line = lineno
                    para.append(roff_clean(" ".join(words)))
            continue
        s = roff_clean(raw).strip()
        if not s:
            flush()
            continue
        if not para:
            para_line = lineno
        para.append(s)
    flush()
    return out


# --- Catalogue extractors ---------------------------------------------------

def _value(out, line, value):
    value = collapse(value)
    if is_copy_value(value):
        out.append({"line": line, "text": value, "block": "string"})


def extract_json(text, skip_meta=False):
    out = []
    idx = LineIndex(text)
    stack = []  # [type, current key]
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "{":
            stack.append(["obj", None])
        elif c == "[":
            stack.append(["arr", None])
        elif c in "}]":
            if stack:
                stack.pop()
        elif c == "/" and text.startswith("//", i):  # JSONC comment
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
            literal = text[i:j + 1]
            try:
                s = json.loads(literal)
            except ValueError:
                s = literal[1:-1]
            k = j + 1
            while k < n and text[k] in " \t\r\n":
                k += 1
            if k < n and text[k] == ":":
                if stack and stack[-1][0] == "obj":
                    stack[-1][1] = s
            else:
                keys = [f[1] for f in stack if f[0] == "obj" and f[1] is not None]
                if not (skip_meta and any(str(key).startswith("@") for key in keys)):
                    _value(out, idx.line(i), s)
            i = j + 1
            continue
        i += 1
    return out


YAML_LINE = re.compile(
    r"""^(?P<indent>\s*)(?P<dash>-\s+)?(?:(?P<key>"(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s#'"\-?:][^#]*?|[^\s#'"?:])\s*:(?=\s|$))?\s*(?P<val>.*)$""")


def yaml_scalar(val):
    """Decode a one-line YAML scalar; None for non-strings and structures."""
    val = val.strip()
    if val.startswith("!!str "):
        val = val[6:].strip()
    if not val or val[0] in "[{&*|>!":
        return None
    if val.startswith('"'):
        m = re.match(r'^"((?:[^"\\]|\\.)*)"', val)
        if not m:
            return val[1:]
        try:
            return json.loads('"' + m.group(1) + '"')
        except ValueError:
            return m.group(1)
    if val.startswith("'"):
        m = re.match(r"^'((?:[^']|'')*)'", val)
        return (m.group(1) if m else val[1:]).replace("''", "'")
    val = re.sub(r"\s+#.*$", "", val)
    if re.fullmatch(r"[-+]?(?:\d[\d_]*\.?\d*(?:e[-+]?\d+)?|\.inf|\.nan)", val, re.IGNORECASE):
        return None
    return val


def extract_yaml(text):
    out = []
    lines = text.split("\n")
    i, n = 0, len(lines)
    while i < n:
        raw = lines[i]
        s = raw.strip()
        if not s or s.startswith("#") or s in ("---", "...") or s.startswith("%"):
            i += 1
            continue
        m = YAML_LINE.match(raw)
        if not m:
            i += 1
            continue
        indent = len(m.group("indent")) + (len(m.group("dash")) if m.group("dash") else 0)
        val = m.group("val")
        lineno = i + 1
        if re.match(r"^[|>][-+0-9]*\s*(?:#.*)?$", val):
            # block scalar: the following deeper-indented lines
            body, j = [], i + 1
            while j < n and (not lines[j].strip() or
                             len(lines[j]) - len(lines[j].lstrip()) > indent):
                body.append(lines[j].strip())
                j += 1
            _value(out, lineno + 1 if body else lineno, " ".join(body))
            i = j
            continue
        if not val:
            i += 1
            continue
        if not m.group("key") and not m.group("dash"):
            i += 1  # a continuation we could not attach; skip it
            continue
        scalar = yaml_scalar(val)
        # plain scalar continued on deeper lines
        j = i + 1
        if scalar is not None and not val.lstrip().startswith(("'", '"')):
            while j < n and lines[j].strip() and not lines[j].strip().startswith("#") \
                    and len(lines[j]) - len(lines[j].lstrip()) > indent \
                    and not YAML_LINE.match(lines[j]).group("key") \
                    and not lines[j].strip().startswith("- "):
                scalar += " " + lines[j].strip()
                j += 1
        if scalar is not None:
            _value(out, lineno, scalar)
        i = j
    return out


PO_KEYWORD = re.compile(r'^(msgctxt|msgid_plural|msgid|msgstr(?:\[\d+\])?)\s+"(.*)"\s*$')
PO_CONT = re.compile(r'^"(.*)"\s*$')


def po_unescape(s):
    return re.sub(r'\\(.)', lambda m: {"n": " ", "t": " ", "r": ""}.get(m.group(1), m.group(1)), s)


def extract_po(text):
    out = []
    entries, cur, field = [], {}, None
    fuzzy = False

    def end():
        nonlocal cur, field, fuzzy
        if cur:
            cur["_fuzzy"] = fuzzy
            entries.append(cur)
        cur, field, fuzzy = {}, None, False

    for lineno, raw in enumerate(text.split("\n"), 1):
        s = raw.strip()
        if not s:
            end()
            continue
        if s.startswith("#~"):
            continue
        if s.startswith("#"):
            if cur and "msgid" in cur:
                end()
            if s.startswith("#,") and "fuzzy" in s:
                fuzzy = True
            continue
        m = PO_KEYWORD.match(s)
        if m:
            field = m.group(1)
            if field in ("msgctxt", "msgid") and "msgid" in cur and field != "msgid_plural" \
                    and any(k.startswith("msgstr") for k in cur):
                end()
            cur[field] = [lineno, m.group(2)]
            continue
        m = PO_CONT.match(s)
        if m and field:
            cur[field][1] += m.group(1)
    end()
    for e in entries:
        if "msgid" not in e or e["msgid"][1] == "":
            continue  # header
        strs = sorted((k, v) for k, v in e.items() if k.startswith("msgstr"))
        if not e["_fuzzy"] and any(v[1] for _, v in strs):
            for _, (line, s) in strs:
                if s:
                    _value(out, line, po_unescape(s))
        else:
            for k in ("msgid", "msgid_plural"):
                if k in e:
                    _value(out, e[k][0], po_unescape(e[k][1]))
    return sorted(out, key=lambda r: r["line"])


def strip_c_comments(text):
    """Blank /* */ and // comments outside strings, keeping offsets."""
    out, i, n = list(text), 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            i += 1
            while i < n and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
            i += 1
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            for k in range(i, j):
                if out[k] != "\n":
                    out[k] = " "
            i = j
        elif text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            for k in range(i, j):
                out[k] = " "
            i = j
        else:
            i += 1
    return "".join(out)


STRINGS_PAIR = re.compile(r'"((?:[^"\\]|\\.)*)"\s*=\s*"((?:[^"\\]|\\.)*)"\s*;')


def extract_strings(text):
    out = []
    idx = LineIndex(text)
    clean = strip_c_comments(text)
    for m in STRINGS_PAIR.finditer(clean):
        _value(out, idx.line(m.start(2)), po_unescape(m.group(2)))
    return out


def extract_properties(text):
    out = []
    lines = text.split("\n")
    i, n = 0, len(lines)
    while i < n:
        raw = lines[i].lstrip()
        lineno = i + 1
        i += 1
        if not raw or raw.startswith(("#", "!")):
            continue
        logical = raw
        while logical.endswith("\\") and not logical.endswith("\\\\") and i < n:
            logical = logical[:-1] + lines[i].lstrip()
            i += 1
        m = re.match(r"^((?:[^\s=:\\]|\\.)+)\s*[=:\s]\s*(.*)$", logical)
        if not m:
            continue
        val = m.group(2)
        val = re.sub(r"\\u([0-9a-fA-F]{4})", lambda u: chr(int(u.group(1), 16)), val)
        val = re.sub(r"\\(.)", lambda e: {"n": " ", "t": " "}.get(e.group(1), e.group(1)), val)
        _value(out, lineno, val)
    return out


def xml_text(fragment):
    fragment = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", fragment, flags=re.DOTALL)
    fragment = re.sub(r"<x\b[^>]*\bequiv-text=\"([^\"]*)\"[^>]*/>", r"\1", fragment)
    fragment = re.sub(r"<x\b[^>]*\bid=\"([^\"]*)\"[^>]*/>", r"{\1}", fragment)
    fragment = re.sub(r"<[^>]+>", "", fragment)
    return html.unescape(fragment)


def extract_xliff(text):
    out = []
    idx = LineIndex(text)
    for unit in re.finditer(r"<(trans-unit|segment)\b[^>]*>(.*?)</\1>", text, re.DOTALL):
        body_start = unit.start(2)
        chosen = None
        for tag in ("target", "source"):
            m = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", unit.group(2), re.DOTALL)
            if m and xml_text(m.group(1)).strip():
                chosen = (body_start + m.start(1), xml_text(m.group(1)))
                break
        if chosen:
            _value(out, idx.line(chosen[0]), chosen[1])
    return out


def extract_resx(text):
    out = []
    idx = LineIndex(text)
    for m in re.finditer(r"<data\b([^>]*)>(.*?)</data>", text, re.DOTALL):
        attrs = m.group(1)
        if re.search(r"\b(?:type|mimetype)\s*=", attrs):
            continue
        name = re.search(r'\bname\s*=\s*"([^"]*)"', attrs)
        if name and name.group(1).startswith((">>", "$this")):
            continue
        v = re.search(r"<value>(.*?)</value>", m.group(2), re.DOTALL)
        if v:
            _value(out, idx.line(m.start(2) + v.start(1)), xml_text(v.group(1)))
    return out


def extract_stringsdict(text):
    out = []
    idx = LineIndex(text)
    for m in re.finditer(r"<key>([^<]*)</key>\s*<string>([^<]*)</string>", text):
        if m.group(1).strip() in ("NSStringFormatSpecTypeKey", "NSStringFormatValueTypeKey"):
            continue
        _value(out, idx.line(m.start(2)), html.unescape(m.group(2)))
    return out


# --- Markup extractor (JSX, Vue, Svelte, HTML templates) --------------------

TEXT_ATTRS = frozenset({"alt", "title", "placeholder", "aria-label", "label"})
INLINE_TAGS = frozenset("""
a abbr b bdi bdo cite code data dfn em i kbd mark q s samp small span strong
sub sup time u var wbr br
""".split())
CODE_INLINE = frozenset({"code", "kbd", "samp", "var"})
SKIP_CONTENT = frozenset({"script", "style", "pre", "textarea", "svg", "math",
                          "mj-style", "mj-raw"})
ATTR_NAME = re.compile(r"[A-Za-z_:@#.$-][\w:.@#$-]*$")
TAG_NAME = re.compile(r"[A-Za-z][\w.:-]*")
# Characters that do not occur in UI copy but fill the code between JSX
# blocks. Raw text with any of them (outside {...} placeholders) is code.
CODE_CHARS = re.compile(r"[;=`\\]|=>|&&|\|\||^\s*[)\]]|[(\[]\s*$|^\s*(?:return|export|import|"
                        r"const|let|var|function|type|interface|if|else)\b")


def blank(text, start, end):
    return text[:start] + re.sub(r"[^\n]", " ", text[start:end]) + text[end:]


def blank_regions(text, pattern):
    for m in list(re.finditer(pattern, text, re.DOTALL | re.IGNORECASE)):
        text = blank(text, m.start(), m.end())
    return text


def skip_balanced(text, i):
    """Index just past the brace group opening at text[i] == '{'."""
    depth, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in "\"'`":
            q = c
            i += 1
            while i < n and text[i] != q:
                if text[i] == "\\":
                    i += 1
                elif q != "`" and text[i] == "\n":
                    break
                i += 1
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def parse_tag(text, i):
    """Parse a tag at text[i] == '<'. Returns (end, name, closing, selfclose, attrs)."""
    n = len(text)
    j = i + 1
    closing = False
    if j < n and text[j] == "/":
        closing = True
        j += 1
    if j < n and text[j] == ">":
        return j + 1, "", closing, False, []  # fragment
    m = TAG_NAME.match(text, j)
    if not m:
        return None
    name = m.group(0)
    j = m.end()
    attrs = []
    while j < n:
        while j < n and text[j].isspace():
            j += 1
        if j >= n:
            return None
        if text.startswith("/>", j):
            return j + 2, name, closing, True, attrs
        if text[j] == ">":
            return j + 1, name, closing, False, attrs
        if text[j] == "<":
            return None
        if text[j] == "{":
            j = skip_balanced(text, j)
            continue
        am = re.match(r"[^\s=/>{]+", text[j:])
        if not am:
            j += 1
            continue
        aname = am.group(0)
        if not ATTR_NAME.match(aname):
            return None  # not markup: a TypeScript generic or a comparison
        j += len(aname)
        k = j
        while k < n and text[k].isspace():
            k += 1
        if k < n and text[k] == "=":
            k += 1
            while k < n and text[k].isspace():
                k += 1
            if k < n and text[k] in "\"'":
                q = text[k]
                e = text.find(q, k + 1)
                if e < 0:
                    return None
                attrs.append((aname, text[k + 1:e], k + 1, "literal"))
                j = e + 1
            elif k < n and text[k] == "{":
                e = skip_balanced(text, k)
                inner = text[k + 1:e - 1].strip()
                lit = re.fullmatch(r"([\"'`])(.*)\1", inner, re.DOTALL)
                if lit and "${" not in lit.group(2):
                    attrs.append((aname, lit.group(2), k + 1, "literal"))
                j = e
            else:
                um = re.match(r"[^\s>]+", text[k:])
                if um:
                    attrs.append((aname, um.group(0), k, "literal"))
                    j = k + len(um.group(0))
                else:
                    j = k
        else:
            j = k if k > j else j
    return None


def extract_markup(text, mode):
    """Text nodes and text attributes. mode: jsx, vue, svelte or html."""
    if mode == "vue":
        start = re.search(r"<template\b[^>]*>", text)
        end = text.rfind("</template>")
        if not start or end < start.end():
            return []
        text = blank(text, 0, start.end())
        text = blank(text, end, len(text))
    if mode in ("html", "vue", "svelte"):
        text = blank_regions(text, r"<!--.*?-->")
        text = blank_regions(text, r"\{\{!--.*?--\}\}|\{\{![^}]*\}\}|\{#.*?#\}")
    if mode == "jsx":
        text = blank_regions(text, r"/\*.*?\*/")
        text = blank_regions(text, r"(?<![:\"'\w])//[^\n]*")
    idx = LineIndex(text)
    out = []
    buf = []  # (pos, piece, is_raw)

    def flush():
        nonlocal buf
        pieces = buf
        buf = []
        raw = "".join(p for _, p, r in pieces if r)
        joined = collapse("".join(p for _, p, _r in pieces))
        if not joined or not has_words(joined):
            return
        if mode == "jsx" and CODE_CHARS.search(raw.strip()):
            return
        if mode == "jsx" and re.search(r"[{}]", raw):
            return
        first = next((pos for pos, p, _r in pieces if p.strip()), pieces[0][0])
        out.append({"line": idx.line(first), "text": html.unescape(joined),
                    "block": "string"})

    n = len(text)
    i = 0
    depth = 0  # open JSX elements; at 0 we are in plain code
    while i < n:
        c = text[i]
        if c == "<" and text.startswith(("<!", "<?"), i):
            flush()
            e = text.find(">", i)
            i = n if e < 0 else e + 1
            continue
        if c == "<":
            prev = text[i - 1] if i else "\n"
            nxt = text[i + 1] if i + 1 < n else ""
            starts = bool(nxt) and (nxt.isalpha() or nxt in "/>")
            # In code, 'Array<string>' is a generic, not an element.
            if mode == "jsx" and depth == 0 and nxt != "/" and re.match(r"[\w$)\].]", prev):
                starts = False
            tag = parse_tag(text, i) if starts else None
            if tag is None:
                buf.append((i, c, True))
                i += 1
                continue
            end, name, closing, selfclose, attrs = tag
            lname = name.lower()
            if closing:
                depth = max(0, depth - 1)
            elif not selfclose:
                depth += 1
            for aname, value, pos, _k in attrs:
                if aname.lower() in TEXT_ATTRS and is_copy_value(value):
                    out.append({"line": idx.line(pos), "text": html.unescape(collapse(value)),
                                "block": "string"})
            if lname in SKIP_CONTENT and not closing and not selfclose:
                flush()
                close = re.compile(rf"</{re.escape(name)}\s*>", re.IGNORECASE)
                m = close.search(text, end)
                i = m.end() if m else n
                depth = max(0, depth - 1)
                continue
            if lname in INLINE_TAGS and name == lname:
                if lname in CODE_INLINE:
                    buf.append((i, "`", False))
                elif lname in ("br", "wbr"):
                    buf.append((i, " ", False))
                i = end
                continue
            flush()
            i = end
            continue
        if c == "{" and mode in ("jsx", "svelte") or (c == "{" and text.startswith("{{", i)):
            e = skip_balanced(text, i)
            inner = text[i + 1:e - 1]
            inner_tag = re.search(r"(?<![\w$)\].])<[A-Za-z/>]", inner)
            if inner_tag and mode == "jsx":
                # JSX inside an expression ('{open && <p>...</p>}'): skip the
                # code before the first element and scan from there.
                flush()
                i = i + 1 + inner_tag.start()
                continue
            stripped = inner.strip()
            if mode == "svelte" and stripped[:1] in "#:/@":
                flush()
            elif re.fullmatch(r"/\*.*\*/", stripped, re.DOTALL) or not stripped:
                pass
            else:
                lit = re.fullmatch(r"([\"'`])(.*)\1", stripped, re.DOTALL)
                if lit and mode == "jsx":
                    buf.append((i, lit.group(2), False))
                else:
                    buf.append((i, text[i:e], False))
            i = e
            continue
        if c == "}" and mode == "jsx":
            flush()
            i += 1
            continue
        buf.append((i, c, True))
        i += 1
    flush()
    return sorted(out, key=lambda r: r["line"])


# --- Dispatch ---------------------------------------------------------------

def extract(path):
    """User-visible strings in path: a list of {line, text, block}, in line order."""
    fmt = file_format(path)
    if fmt is None:
        raise UsageError(f"no extractor for {path}: unsupported file type")
    text = read_text(path)
    if fmt == "markdown":
        rows = extract_markdown(text)
    elif fmt in ("rst", "adoc", "text"):
        rows = extract_plain(text, fmt)
    elif fmt == "roff":
        rows = extract_roff(text)
    elif fmt == "json":
        rows = extract_json(text)
    elif fmt == "arb":
        rows = extract_json(text, skip_meta=True)
    elif fmt == "yaml":
        rows = extract_yaml(text)
    elif fmt == "po":
        rows = extract_po(text)
    elif fmt == "strings":
        rows = extract_strings(text)
    elif fmt == "stringsdict":
        rows = extract_stringsdict(text)
    elif fmt == "xliff":
        rows = extract_xliff(text)
    elif fmt == "properties":
        rows = extract_properties(text)
    elif fmt == "resx":
        rows = extract_resx(text)
    else:
        rows = extract_markup(text, fmt)
    return rows


def find_copy(root, kind=None, changed=False):
    """Rows {kind, path, strings, words} for every copy file under root."""
    if not os.path.isdir(root):
        raise UsageError(f"not a directory: {root}")
    rows = []
    context = context_dirs(root)
    for rel in list_files(root, changed=changed):
        full = os.path.join(root, rel)
        try:
            if os.path.getsize(full) > MAX_BYTES:
                continue
        except OSError:
            continue
        k = classify(rel, full, context)
        if k is None or (kind and k != kind):
            continue
        try:
            strings = extract(full)
        except UsageError:
            continue  # binary or unreadable: not copy
        if not strings:
            continue
        rows.append({"kind": k, "path": rel, "strings": len(strings),
                     "words": sum(word_count(s["text"]) for s in strings)})
    rows.sort(key=lambda r: (KINDS.index(r["kind"]), r["path"]))
    return rows


def format_table(rows):
    if not rows:
        return "no copy found\n"
    head = ("KIND", "PATH", "STRINGS", "WORDS")
    body = [(r["kind"], r["path"], str(r["strings"]), str(r["words"])) for r in rows]
    w = [max(len(x[c]) for x in [head] + body) for c in range(4)]
    lines = []
    for x in [head] + body:
        lines.append(f"{x[0]:<{w[0]}}  {x[1]:<{w[1]}}  {x[2]:>{w[2]}}  {x[3]:>{w[3]}}".rstrip())
    total_s = sum(r["strings"] for r in rows)
    total_w = sum(r["words"] for r in rows)
    lines.append(f"{len(rows)} files, {total_s} strings, about {total_w} words")
    return "\n".join(lines) + "\n"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "extract":
        ap = argparse.ArgumentParser(prog="find_copy.py extract",
                                     description="Print every user-visible string in FILE "
                                                 "as '<line>\\t<text>'.")
        ap.add_argument("file", metavar="FILE")
        ap.add_argument("--json", action="store_true", help="print JSON objects instead")
        args = ap.parse_args(argv[1:])
        try:
            rows = extract(args.file)
        except UsageError as e:
            print(f"find_copy.py: error: {e}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(rows, ensure_ascii=False, indent=1))
        else:
            for r in rows:
                print(f"{r['line']}\t{r['text']}")
        return 0

    ap = argparse.ArgumentParser(
        prog="find_copy.py", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", nargs="?", default=".", metavar="ROOT",
                    help="project folder to search (default: .)")
    ap.add_argument("--kind", choices=KINDS, help="list only this kind")
    ap.add_argument("--changed", action="store_true",
                    help="only files changed against HEAD, plus untracked files")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = ap.parse_args(argv)
    try:
        rows = find_copy(args.root, kind=args.kind, changed=args.changed)
    except UsageError as e:
        print(f"find_copy.py: error: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        sys.stdout.write(format_table(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
