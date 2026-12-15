#!/usr/bin/env python3
"""Read and write a voice profile (.prose/voice.md) in prose's format.

Every change to the profile goes through this script, so the file keeps the
format in prose's references/voice-profile.md and stays diffable. It only
appends: it never deletes or rewrites an evidence line, a rejected direction
or an instruction. The lines it does update are a trait's 'Record:', a
trait's 'Applies to:' (only when --applies-to asks), the preamble's
'Samples:' and 'Calibrated:', and a scanner allowance it extends.

Record. An evidence line does not say which way it points, so the count
cannot be read back from the lines alone. add-evidence checks that the
current 'Record: N for, M against' adds up to the trait's evidence lines,
then adds one for (or, with --against, one against). A Record that does not
add up is refused until it is fixed by hand.

Location: .prose/voice.md at the git root, else in the current folder;
--file overrides. The folder and the file (with its preamble) are created on
the first write.

Usage:
    voice.py show [--json]
    voice.py add-evidence --trait RULE --kind KIND --what TEXT --where WHERE
                          [--against] [--applies-to MEDIA] [--date YYYY-MM-DD]
        KIND: pick, blend, reject, correction or sample. WHERE: file:line or
        'pasted'. Appends one evidence line under the trait, creating the
        section (Applies to: all unless --applies-to) if it is new. Lines
        stay oldest first. The line counts for the trait unless --against.
    voice.py allow --rule CATEGORY:RULE --evidence TEXT
        Adds '- CATEGORY:RULE: TEXT' under '## Scanner allowances', or
        extends the rule's existing line with '; TEXT'. The id is checked by
        running prose's slop-scan.py --allow on empty input.
    voice.py reject-direction --direction TEXT --where WHERE [--date YYYY-MM-DD]
    voice.py instruct --text TEXT [--date YYYY-MM-DD]
        TEXT is the user's own words, kept verbatim inside double quotes.
    voice.py samples --text TEXT [--date YYYY-MM-DD]
        Sets the preamble's 'Samples:' line and its 'Calibrated:' date.
    voice.py measure FILE... [--json]
        Counts mechanical habits in writing samples (FILE '-' reads stdin as
        pasted text) and prints candidate traits with the --what and --where
        to record them. Never writes anything.

Every command except measure takes --file PATH (after the command name).
Every write command takes --dry-run and prints the change as a unified diff. The --date default is today. Recording a line that is
already there changes nothing. The same calls on the same file produce the
same bytes.

Exit codes: 0 success; 1 refused (no profile for show, or a profile problem
such as a Record line that does not match its evidence, a malformed or
duplicated section, or a change that would drop a line; the file is left
untouched); 2 usage error. Messages go to stderr.
"""

import argparse
import datetime
import difflib
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True  # leave no __pycache__ in the skill folder
import find_copy  # noqa: E402

SCANNER = os.path.normpath(os.path.join(HERE, "..", "..", "prose", "scripts", "slop-scan.py"))
MEDIA = ("blog", "social", "email", "im", "docs", "creative")
KINDS = ("sample", "pick", "blend", "reject", "correction")
TITLE = "# Voice profile"
SPECIAL = ("Scanner allowances", "Rejected directions", "Instructions")

HEADING = re.compile(r"^##\s+(.*?)\s*$")
APPLIES = re.compile(r"^Applies to:\s*(.*?)\s*$")
RECORD = re.compile(r"^Record:\s*(\d+) for, (\d+) against\s*$")
EVIDENCE = re.compile(r"^- (\d{4}-\d{2}-\d{2}) (sample|pick|blend|reject|correction): (.+) "
                      r"\(([^()]+)\)\s*$")
DATED = re.compile(r"^- (\d{4}-\d{2}-\d{2})\b")
ALLOWANCE = re.compile(r"^\s*[-*]\s+(\S+?):(?:\s+(.*))?$")
REJECTED = re.compile(r"^- (\d{4}-\d{2}-\d{2}): (.+) \(([^()]+)\)\s*$")
INSTRUCTION = re.compile(r"^- (.+) \((\d{4}-\d{2}-\d{2})\)\s*$")
WHERE = re.compile(r"^(?:pasted|[^()\s][^()]*:\d+(?:-\d+)?)$")
RULE_ID = re.compile(r"^[a-z]+:[a-z][a-z-]*$")


class UsageError(Exception):
    """Bad arguments. Exit 2."""


class Refused(Exception):
    """The profile cannot take this change safely. Exit 1; nothing written."""


# --- Locating and reading ---------------------------------------------------

def default_path():
    top = find_copy.git_toplevel(os.getcwd())
    return os.path.join(top or os.getcwd(), ".prose", "voice.md")


def read_lines(path):
    """(lines, crlf). Missing file: (None, False)."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return None, False
    except OSError as e:
        raise UsageError(f"cannot read {path}: {e.strerror}")
    text = data.decode("utf-8-sig")
    crlf = "\r\n" in text
    lines = text.replace("\r\n", "\n").split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    return lines, crlf


def new_profile(date_text="none yet"):
    return [TITLE, "", "Samples: none yet", f"Calibrated: {date_text}"]


# --- Parsing ----------------------------------------------------------------

def special_name(heading):
    for s in SPECIAL:
        if heading.lower() == s.lower():
            return s
    return None


def sections(lines):
    """[(heading, start, end)] for every '## ' section; end is exclusive."""
    starts = [(i, HEADING.match(l).group(1)) for i, l in enumerate(lines) if HEADING.match(l)]
    out = []
    for k, (i, h) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        out.append((h, i, end))
    return out


def last_content(lines, start, end):
    """Index of the last non-blank line in lines[start:end], or start - 1."""
    for i in range(end - 1, start - 1, -1):
        if lines[i].strip():
            return i
    return start - 1


def parse_trait(lines, start, end):
    t = {"rule": HEADING.match(lines[start]).group(1), "line": start + 1, "applies": None,
         "record": None, "evidence": [], "other": [], "problems": []}
    for i in range(start + 1, end):
        l = lines[i]
        if not l.strip():
            continue
        m = APPLIES.match(l)
        if m and t["applies"] is None:
            t["applies"] = (i, m.group(1))
            continue
        m = RECORD.match(l)
        if m and t["record"] is None:
            t["record"] = (i, int(m.group(1)), int(m.group(2)))
            continue
        m = EVIDENCE.match(l)
        if m:
            t["evidence"].append((i, {"date": m.group(1), "kind": m.group(2),
                                      "what": m.group(3), "where": m.group(4)}))
            continue
        if l.lstrip().startswith(("- ", "* ")):
            t["problems"].append(f"line {i + 1}: not an evidence line "
                                 f"('- YYYY-MM-DD kind: what (file:line)'): {l.strip()}")
        else:
            t["other"].append((i, l))
    if t["applies"] is None:
        t["problems"].append(f"line {start + 1}: trait has no 'Applies to:' line")
    if t["record"] is None:
        if t["evidence"]:
            t["problems"].append(f"line {start + 1}: trait has no 'Record:' line")
    elif t["record"][1] + t["record"][2] != len(t["evidence"]):
        _, f, a = t["record"]
        t["problems"].append(f"line {t['record'][0] + 1}: Record says {f} for, {a} against, "
                             f"but the section has {len(t['evidence'])} evidence lines")
    if not t["evidence"]:
        t["problems"].append(f"line {start + 1}: trait has no evidence")
    return t


def parse(lines):
    """The profile as data, with a list of problems found."""
    p = {"samples": None, "calibrated": None, "traits": [], "allowances": [],
         "rejected": [], "instructions": [], "problems": []}
    secs = sections(lines)
    pre_end = secs[0][1] if secs else len(lines)
    for i in range(pre_end):
        if lines[i].startswith("Samples:"):
            p["samples"] = lines[i][len("Samples:"):].strip()
        elif lines[i].startswith("Calibrated:"):
            p["calibrated"] = lines[i][len("Calibrated:"):].strip()
    seen = {}
    for h, s, e in secs:
        key = h.lower()
        if key in seen:
            p["problems"].append(f"line {s + 1}: section '## {h}' appears twice "
                                 f"(first at line {seen[key] + 1})")
        else:
            seen[key] = s
        sp = special_name(h)
        if sp is None:
            t = parse_trait(lines, s, e)
            p["traits"].append(t)
            p["problems"].extend(f"{h}: {x}" for x in t["problems"])
            continue
        for i in range(s + 1, e):
            l = lines[i]
            if not l.strip():
                continue
            if sp == "Scanner allowances":
                m = ALLOWANCE.match(l)
                if m:
                    p["allowances"].append({"rule": m.group(1), "evidence": m.group(2) or "",
                                            "line": i + 1})
                elif l.lstrip().startswith(("-", "*")):
                    p["problems"].append(f"line {i + 1}: expected '- <rule-id>: <evidence>'")
            elif sp == "Rejected directions":
                m = REJECTED.match(l)
                if m:
                    p["rejected"].append({"date": m.group(1), "direction": m.group(2),
                                          "where": m.group(3), "line": i + 1})
                else:
                    p["problems"].append(f"line {i + 1}: expected "
                                         "'- YYYY-MM-DD: <direction> (<file>:<line>)'")
            else:
                m = INSTRUCTION.match(l)
                if m:
                    p["instructions"].append({"text": m.group(1), "date": m.group(2),
                                              "line": i + 1})
                else:
                    p["problems"].append(f"line {i + 1}: expected '- \"<words>\" (YYYY-MM-DD)'")
    return p


# --- Safe editing -----------------------------------------------------------

def mutable(line, in_preamble, in_allowances):
    if RECORD.match(line) or APPLIES.match(line):
        return True
    if in_preamble and line.startswith(("Samples:", "Calibrated:")):
        return True
    return in_allowances and bool(ALLOWANCE.match(line))


def check_preserved(old, new):
    """Raise Refused if new drops or reorders a line that must be kept.

    Every non-blank line survives verbatim, except Record and Applies to
    lines, the preamble's Samples and Calibrated lines, and scanner
    allowances, which may only grow. Dated lines keep their order.
    """
    secs = sections(old)
    pre_end = secs[0][1] if secs else len(old)
    allow_ranges = [(s, e) for h, s, e in secs if special_name(h) == "Scanner allowances"]
    counts = {}
    for l in new:
        counts[l] = counts.get(l, 0) + 1
    for i, l in enumerate(old):
        if not l.strip():
            continue
        in_allow = any(s < i < e for s, e in allow_ranges)
        if mutable(l, i < pre_end, in_allow):
            if in_allow and not any(n.startswith(l) for n in new):
                raise Refused(f"the change would shorten the allowance at line {i + 1}: {l}")
            continue
        if counts.get(l, 0) <= 0:
            raise Refused(f"the change would drop line {i + 1}: {l}")
        counts[l] -= 1
    dated_old = [l for l in old if DATED.match(l)]
    it = iter(l for l in new if DATED.match(l))
    if not all(any(l == n for n in it) for l in dated_old):
        raise Refused("the change would reorder existing dated lines")


def insert_block(lines, after, block):
    """Insert block after index `after`, separated by blank lines."""
    ins = [""] + block if after >= 0 and lines[after].strip() else list(block)
    pos = after + 1
    if pos < len(lines) and lines[pos].strip():
        ins = ins + [""]
    lines[pos:pos] = ins


def special_section(lines, name):
    """Index range of a special section, creating it in canonical order."""
    secs = sections(lines)
    for h, s, e in secs:
        if special_name(h) == name:
            return s, e
    order = SPECIAL.index(name)
    later = [s for h, s, e in secs if special_name(h) and SPECIAL.index(special_name(h)) > order]
    if later:
        anchor = last_content(lines, 0, later[0])
    else:
        anchor = last_content(lines, 0, len(lines))
    insert_block(lines, anchor, [f"## {name}"])
    for h, s, e in sections(lines):
        if special_name(h) == name:
            return s, e
    raise AssertionError("section not created")


def dated_insert_index(lines, idxs, date):
    """Where a line dated `date` goes among existing dated lines at idxs."""
    before = [i for i in idxs if DATED.match(lines[i]).group(1) <= date]
    if before:
        return max(before) + 1
    return min(idxs) if idxs else None


# --- Commands that write ----------------------------------------------------

def need_one_line(value, flag):
    v = (value or "").strip()
    if not v:
        raise UsageError(f"{flag} must not be empty")
    if "\n" in v or "\r" in v:
        raise UsageError(f"{flag} must be a single line")
    return v


def check_date(value):
    if value is None:
        return datetime.date.today().isoformat()
    try:
        return datetime.datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except ValueError:
        raise UsageError(f"--date must be YYYY-MM-DD, got {value!r}")


def check_where(value):
    v = need_one_line(value, "--where")
    if not WHERE.match(v):
        raise UsageError(f"--where must be file:line or 'pasted', got {v!r}")
    return v


def check_media(value):
    parts = [p.strip().lower() for p in re.split(r"[,\s]+", value or "") if p.strip()]
    if not parts:
        raise UsageError("--applies-to must name at least one medium or 'all'")
    bad = [p for p in parts if p not in MEDIA and p != "all"]
    if bad:
        raise UsageError(f"--applies-to: unknown medium {bad[0]!r}; use {', '.join(MEDIA)} or all")
    if "all" in parts:
        if len(set(parts)) > 1:
            raise UsageError("--applies-to: 'all' cannot be combined with other media")
        return "all"
    return ", ".join(m for m in MEDIA if m in parts)


def refuse_problems(problems, where):
    if problems:
        raise Refused(f"{where} needs fixing by hand first: " + "; ".join(problems))


def cmd_add_evidence(lines, args, note):
    rule = need_one_line(args.trait, "--trait")
    if rule.startswith("#"):
        raise UsageError("--trait is the rule itself, without '#'")
    if special_name(rule):
        raise UsageError(f"--trait cannot be '{rule}': that is a reserved section")
    if args.kind not in KINDS:
        raise UsageError(f"--kind must be one of {', '.join(KINDS)}")
    what = need_one_line(args.what, "--what")
    where = check_where(args.where)
    date = check_date(args.date)
    applies = check_media(args.applies_to) if args.applies_to is not None else None
    entry = f"- {date} {args.kind}: {what} ({where})"
    if not EVIDENCE.match(entry):
        raise UsageError(f"--what and --where do not make a valid evidence line: {entry}")

    secs = sections(lines)
    matches = [(h, s, e) for h, s, e in secs if h == rule]
    if len(matches) > 1:
        raise Refused(f"'## {rule}' appears {len(matches)} times; merge the sections by hand")
    if not matches:
        traits = [(s, e) for h, s, e in secs if special_name(h) is None]
        specials = [s for h, s, e in secs if special_name(h)]
        if traits:
            anchor = last_content(lines, traits[-1][0], traits[-1][1])
        elif specials:
            anchor = last_content(lines, 0, specials[0])
        else:
            anchor = last_content(lines, 0, len(lines))
        f, a = (0, 1) if args.against else (1, 0)
        insert_block(lines, anchor, [f"## {rule}", f"Applies to: {applies or 'all'}",
                                     f"Record: {f} for, {a} against", entry])
        return
    h, s, e = matches[0]
    t = parse_trait(lines, s, e)
    problems = [p for p in t["problems"] if "has no evidence" not in p]
    refuse_problems(problems, f"'## {rule}'")
    if any(lines[i] == entry for i, _ in t["evidence"]):
        note("already recorded; nothing to add")
        return
    f, a = (t["record"][1], t["record"][2]) if t["record"] else (0, 0)
    f, a = (f, a + 1) if args.against else (f + 1, a)
    if applies and applies != t["applies"][1]:
        note(f"Applies to changes from '{t['applies'][1]}' to '{applies}'")
        lines[t["applies"][0]] = f"Applies to: {applies}"
    record = f"Record: {f} for, {a} against"
    idxs = [i for i, _ in t["evidence"]]
    pos = dated_insert_index(lines, idxs, date)
    if t["record"]:
        lines[t["record"][0]] = record
        if pos is None:
            pos = t["record"][0] + 1
        lines.insert(pos, entry)
    else:
        pos = t["applies"][0] + 1
        lines[pos:pos] = [record, entry]


def validate_rule_id(rule):
    if not RULE_ID.match(rule):
        raise UsageError(f"--rule must be the id as the scanner prints it, category:rule "
                         f"(for example heard:em-dash), got {rule!r}")
    if not os.path.isfile(SCANNER):
        raise UsageError(f"prose's scanner not found at {SCANNER}; install the prose skill "
                         "alongside prose-live")
    proc = subprocess.run([sys.executable, SCANNER, "--allow", rule], input="",
                          capture_output=True, text=True, encoding="utf-8")
    if proc.returncode == 2:
        msg = proc.stderr.strip().splitlines()
        raise UsageError(f"slop-scan.py rejects --allow {rule}: "
                         + (msg[-1] if msg else "unknown rule id"))


def cmd_allow(lines, args, note):
    rule = need_one_line(args.rule, "--rule")
    evidence = need_one_line(args.evidence, "--evidence")
    validate_rule_id(rule)
    s, e = special_section(lines, "Scanner allowances")
    bare = rule.split(":", 1)[1]
    for i in range(s + 1, e):
        m = ALLOWANCE.match(lines[i])
        if m and m.group(1).split(":")[-1] == bare:
            if evidence in (m.group(2) or ""):
                note("already recorded; nothing to add")
                return
            lines[i] = lines[i].rstrip() + ("; " if m.group(2) else " ") + evidence
            return
    lines.insert(last_content(lines, s, e) + 1, f"- {rule}: {evidence}")


def cmd_reject_direction(lines, args, note):
    direction = need_one_line(args.direction, "--direction")
    where = check_where(args.where)
    date = check_date(args.date)
    entry = f"- {date}: {direction} ({where})"
    if not REJECTED.match(entry):
        raise UsageError(f"--direction and --where do not make a valid line: {entry}")
    s, e = special_section(lines, "Rejected directions")
    body = [i for i in range(s + 1, e) if lines[i].strip()]
    if any(lines[i] == entry for i in body):
        note("already recorded; nothing to add")
        return
    dated = [i for i in body if DATED.match(lines[i])]
    pos = dated_insert_index(lines, dated, date)
    lines.insert(pos if pos is not None else last_content(lines, s, e) + 1, entry)


def cmd_instruct(lines, args, note):
    text = need_one_line(args.text, "--text")
    date = check_date(args.date)
    quoted = text if re.match(r'^(["“]).*(["”])$', text) else f'"{text}"'
    entry = f"- {quoted} ({date})"
    s, e = special_section(lines, "Instructions")
    for i in range(s + 1, e):
        m = INSTRUCTION.match(lines[i])
        if m and m.group(1) == quoted:
            note("this instruction is already recorded; nothing to add")
            return
    lines.insert(last_content(lines, s, e) + 1, entry)


def cmd_samples(lines, args, note):
    text = need_one_line(args.text, "--text")
    if text.startswith("Samples:"):
        text = text[len("Samples:"):].strip()
    date = check_date(args.date)
    secs = sections(lines)
    pre_end = secs[0][1] if secs else len(lines)
    s_idx = next((i for i in range(pre_end) if lines[i].startswith("Samples:")), None)
    c_idx = next((i for i in range(pre_end) if lines[i].startswith("Calibrated:")), None)
    if s_idx is None:
        t_idx = next((i for i in range(pre_end) if lines[i].startswith("# ")), None)
        at = 0 if t_idx is None else t_idx + 1
        block = [f"Samples: {text}"]
        if t_idx is not None:
            if at < len(lines) and not lines[at].strip():
                at += 1
            else:
                block = [""] + block
        lines[at:at] = block
        s_idx = at + len(block) - 1
        if c_idx is not None and c_idx >= at:
            c_idx += len(block)
    else:
        lines[s_idx] = f"Samples: {text}"
    if c_idx is None:
        lines.insert(s_idx + 1, f"Calibrated: {date}")
    else:
        lines[c_idx] = f"Calibrated: {date}"


WRITERS = {"add-evidence": cmd_add_evidence, "allow": cmd_allow,
           "reject-direction": cmd_reject_direction, "instruct": cmd_instruct,
           "samples": cmd_samples}


def write_atomic(path, lines, crlf):
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    nl = "\r\n" if crlf else "\n"
    data = (nl.join(lines) + nl).encode("utf-8")
    fd, tmp = tempfile.mkstemp(prefix=".voice-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def norm_problem(text):
    """A problem without its line numbers, which shift when lines are added."""
    return re.sub(r"\bline \d+", "line N", text)


def run_write(command, args):
    path = args.file or default_path()
    old, crlf = read_lines(path)
    created = old is None
    base = [] if created else old
    if not created:
        dup = [p for p in parse(old)["problems"] if "appears twice" in p]
        refuse_problems(dup, path)
    lines = list(new_profile() if created else old)
    notes = []
    WRITERS[command](lines, args, notes.append)
    for n in notes:
        print(f"voice.py: {n}", file=sys.stderr)
    if lines == base:
        return 0
    if not created:
        check_preserved(old, lines)
    new_problems = ({norm_problem(x) for x in parse(lines)["problems"]}
                    - {norm_problem(x) for x in (parse(base)["problems"] if base else [])})
    if new_problems:
        raise Refused("the change would leave the profile malformed: "
                      + "; ".join(sorted(new_problems)))
    diff = difflib.unified_diff(base, lines, fromfile=path if not created else "/dev/null",
                                tofile=path, lineterm="", n=1)
    print("\n".join(diff))
    if args.dry_run:
        print("voice.py: dry run; nothing written", file=sys.stderr)
        return 0
    write_atomic(path, lines, crlf)
    print(f"voice.py: wrote {path}", file=sys.stderr)
    return 0


# --- show -------------------------------------------------------------------

def profile_json(path, lines):
    if lines is None:
        return {"path": path, "exists": False}
    p = parse(lines)
    traits = []
    for t in p["traits"]:
        traits.append({
            "rule": t["rule"], "line": t["line"],
            "applies_to": [m.strip() for m in t["applies"][1].split(",")] if t["applies"] else None,
            "record": {"for": t["record"][1], "against": t["record"][2]} if t["record"] else None,
            "evidence": [dict(ev, line=i + 1) for i, ev in t["evidence"]],
            "other_lines": [{"line": i + 1, "text": l} for i, l in t["other"]],
        })
    return {"path": path, "exists": True, "samples": p["samples"],
            "calibrated": p["calibrated"], "traits": traits, "allowances": p["allowances"],
            "rejected_directions": p["rejected"], "instructions": p["instructions"],
            "problems": p["problems"]}


def cmd_show(args):
    path = args.file or default_path()
    lines, _ = read_lines(path)
    data = profile_json(path, lines)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=1))
        return 0 if data["exists"] else 1
    if not data["exists"]:
        print(f"no profile at {path}")
        return 1
    out = [f"profile: {path}", f"samples: {data['samples'] or '(none recorded)'}",
           f"calibrated: {data['calibrated'] or '(none recorded)'}", "",
           f"traits ({len(data['traits'])}):"]
    for t in data["traits"]:
        applies = ", ".join(t["applies_to"]) if t["applies_to"] else "(missing)"
        rec = t["record"]
        rec_s = f"{rec['for']} for, {rec['against']} against" if rec else "(missing)"
        out.append(f"  {t['rule']}  [applies to: {applies}; record: {rec_s}; "
                   f"evidence: {len(t['evidence'])}]")
        for ev in t["evidence"]:
            out.append(f"    {ev['date']} {ev['kind']}: {ev['what']} ({ev['where']})")
    out.append(f"scanner allowances ({len(data['allowances'])}):")
    out += [f"  {a['rule']}: {a['evidence']}" for a in data["allowances"]]
    out.append(f"rejected directions ({len(data['rejected_directions'])}):")
    out += [f"  {r['date']}: {r['direction']} ({r['where']})" for r in data["rejected_directions"]]
    out.append(f"instructions ({len(data['instructions'])}):")
    out += [f"  {x['text']} ({x['date']})" for x in data["instructions"]]
    out.append("problems: " + ("none" if not data["problems"] else ""))
    out += [f"  {x}" for x in data["problems"]]
    print("\n".join(out))
    return 0


# --- measure ----------------------------------------------------------------

MINOR = frozenset("""
a an the and but or nor for so yet at by in of on to up as via with from into onto over
per than vs off out is are be if
""".split())
WORDS = re.compile(r"[^\W\d_][\w'’-]*")
SENT_SPLIT = re.compile(r"(?<=[.!?…])[\"”’)\]]*\s+(?=[\"“‘'(\[]?[A-Z0-9])")
INLINE_CODE = re.compile(r"`[^`]*`")
MD_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
URL = re.compile(r"\b(?:https?://|www\.)\S+")
EMOJI = re.compile("[\U0001F300-\U0001FAFF\U0001F1E6-\U0001F1FF☀-➿⭐⭕]")
CONTRACTION = re.compile(r"\b(?:[A-Za-z]+n['’]t|[A-Za-z]+['’](?:re|ve|ll|d|m)"
                         r"|(?:it|that|there|here|what|who|where|how|he|she|let)['’]s)\b",
                         re.IGNORECASE)
EXPANDED = re.compile(r"\b(?:do not|does not|did not|is not|are not|was not|were not|have not"
                      r"|has not|had not|will not|would not|should not|could not|cannot|can not"
                      r"|it is|that is|there is|we are|you are|they are|I am|I will|we will"
                      r"|you will|I have|we have|you have|let us)\b", re.IGNORECASE)
ITEM = r"[\w'’-]+(?: [\w'’-]+){0,2}"
OXFORD_WITH = re.compile(rf"\b{ITEM}, {ITEM}, (?:and|or) [\w'’-]+")
OXFORD_WITHOUT = re.compile(rf"\b{ITEM}, {ITEM}, {ITEM} (?:and|or) [\w'’-]+")
PERSON = {
    "you": re.compile(r"\b(?:you|your|yours|yourself|yourselves)\b", re.IGNORECASE),
    "we": re.compile(r"\b(?:[Ww]e|[Oo]urs?|us|[Oo]urselves)\b"),
    "I": re.compile(r"\bI\b|\b(?:[Mm]e|[Mm]y|[Mm]ine|[Mm]yself)\b"),
}


def spelling_table():
    table = {}

    def pair(brit, amer):
        table[brit] = "British"
        table[amer] = "American"

    for root in ("colour", "favour", "behaviour", "honour", "labour", "neighbour", "flavour",
                 "humour", "rumour", "harbour", "endeavour"):
        amer = root[:-2] + "r"
        for suf in ("", "s", "ed", "ing", "ite", "ites", "able", "ful", "less", "hood"):
            pair(root + suf, amer + suf)
    for root in ("centre", "theatre", "fibre", "litre", "calibre", "spectre"):
        amer = root[:-2] + "er"
        for suf in ("", "s", "d"):
            pair(root + suf, amer + ("ed" if suf == "d" else suf))
    for stem in ("organ", "real", "recogn", "apolog", "priorit", "optim", "custom", "minim",
                 "maxim", "summar", "emphas", "util", "standard", "normal", "author",
                 "categor", "memor", "visual", "special", "final", "initial", "serial",
                 "synchron", "author", "critic", "modern", "monet", "personal"):
        for suf in ("e", "es", "ed", "ing", "er", "ers", "ation", "ations"):
            pair(stem + "is" + suf, stem + "iz" + suf)
    for b, a in (("analyse", "analyze"), ("analysed", "analyzed"), ("analysing", "analyzing"),
                 ("paralyse", "paralyze"), ("catalogue", "catalog"), ("catalogues", "catalogs"),
                 ("travelled", "traveled"), ("travelling", "traveling"),
                 ("traveller", "traveler"), ("cancelled", "canceled"),
                 ("cancelling", "canceling"), ("modelled", "modeled"),
                 ("modelling", "modeling"), ("labelled", "labeled"), ("labelling", "labeling"),
                 ("signalled", "signaled"), ("fuelled", "fueled"), ("defence", "defense"),
                 ("offence", "offense"), ("grey", "gray"), ("aluminium", "aluminum"),
                 ("enrol", "enroll"), ("fulfil", "fulfill"), ("plough", "plow"),
                 ("cosy", "cozy"), ("sceptical", "skeptical"), ("mould", "mold"),
                 ("manoeuvre", "maneuver"), ("oestrogen", "estrogen"), ("ageing", "aging"),
                 ("jewellery", "jewelry"), ("tyre", "tire"), ("kerb", "curb")):
        pair(b, a)
    for k in ("tire", "curb", "mold", "gray"):  # also ordinary words; only the
        table.pop(k, None)                       # British side is a marker
    return table


SPELLING = spelling_table()


class Sample:
    """Measured text: prose segments with their locations."""

    def __init__(self):
        self.prose = []      # (loc, text, block)
        self.headings = []   # (loc, text)


def clean(text):
    text = INLINE_CODE.sub(" ", text)
    text = MD_LINK.sub(r"\1", text)
    text = URL.sub(" ", text)
    text = re.sub(r"[*_]{1,3}(?=\w)|(?<=\w)[*_]{1,3}", "", text)
    return text


def load_samples(files):
    sample = Sample()
    for f in files:
        if f == "-":
            data = sys.stdin.read()
            with tempfile.TemporaryDirectory(prefix="prose-live-") as tmp:
                p = os.path.join(tmp, "pasted.md")
                with open(p, "w", encoding="utf-8") as h:
                    h.write(data)
                rows = find_copy.extract(p)
            label = "pasted"
        else:
            if not os.path.isfile(f):
                raise UsageError(f"no such file: {f}")
            try:
                rows = find_copy.extract(f)
            except find_copy.UsageError as e:
                raise UsageError(str(e))
            label = f
        for r in rows:
            loc = label if label == "pasted" else f"{label}:{r['line']}"
            if r["block"] == "heading":
                sample.headings.append((loc, r["text"]))
            elif r["block"] != "table":
                sample.prose.append((loc, clean(r["text"]), r["block"]))
    return sample


def heading_style(text):
    words = WORDS.findall(clean(text))
    if len(words) < 2:
        return None
    letters = [w for w in words if len(w) > 1]
    if letters and all(w.isupper() for w in letters):
        return "all caps"
    rest = [w for w in words[1:] if w.lower() not in MINOR and not w.isupper()
            and not re.search(r"[a-z][A-Z]", w)]
    if not rest:
        return None
    cap = sum(1 for w in rest if w[0].isupper())
    if words[0][0].islower() and cap == 0:
        return "lowercase"
    if cap == 0:
        return "sentence case"
    if len(rest) == 1:
        return None  # one capitalised word may be a name
    if cap / len(rest) >= 0.75:
        return "title case"
    return "sentence case"  # the capitals are taken to be names


def first_loc(items, pred):
    for loc, text, *_ in items:
        if pred(text):
            return loc
    return None


def candidate(mid, trait, what, where, counts):
    return {"id": mid, "trait": trait, "what": what, "where": where, "counts": counts}


def pct(n, d):
    return f"{100 * n / d:.0f}%" if d else "0%"


def nearest_rank(sorted_vals, q):
    k = max(1, -(-len(sorted_vals) * q // 1))
    return sorted_vals[int(k) - 1]


def measure(sample):
    out = []
    prose = sample.prose
    text_all = "\n".join(t for _, t, _ in prose)
    total_words = sum(len(WORDS.findall(t)) for _, t, _ in prose)
    first_where = prose[0][0] if prose else (sample.headings[0][0] if sample.headings else "pasted")

    # headings
    styles = {}
    first_of = {}
    for loc, h in sample.headings:
        st = heading_style(h)
        if st:
            styles[st] = styles.get(st, 0) + 1
            first_of.setdefault(st, loc)
    n = sum(styles.values())
    counts = {k: styles.get(k, 0) for k in ("sentence case", "title case", "lowercase", "all caps")}
    counts["unclassified"] = len(sample.headings) - n
    if n:
        top = max(sorted(styles), key=lambda k: styles[k])
        detail = ", ".join(f"{k} {v}" for k, v in counts.items() if k != top)
        trait = f"Headings in {top}" if n >= 2 and styles[top] / n >= 0.8 else None
        out.append(candidate("headings", trait,
                             f"headings in {top}: {styles[top]} of {n} ({detail})",
                             first_of[top], counts))
    else:
        out.append(candidate("headings", None, "no headings of two or more words",
                             first_where, counts))

    # dashes
    forms = {
        "spaced em dash": re.compile(r"\s—\s"), "unspaced em dash": re.compile(r"\S—\S"),
        "spaced en dash": re.compile(r"\s–\s"), "double hyphen": re.compile(r"\s--\s"),
        "spaced hyphen": re.compile(r"\w - \w"),
    }
    dcounts = {k: len(rx.findall(text_all)) for k, rx in forms.items()}
    d = sum(dcounts.values())
    rate = f"{1000 * d / total_words:.1f} per 1,000 words" if total_words else "no words"
    if d:
        top = max(sorted(dcounts), key=lambda k: dcounts[k])
        where = first_loc(prose, lambda t: bool(forms[top].search(t)))
        plural = top + ("es" if top.endswith("dash") else "s")
        trait = f"Uses {plural}" if dcounts[top] / d >= 0.8 else None
        rest = ", ".join(f"{k} {v}" for k, v in dcounts.items() if k != top)
        out.append(candidate("dashes", trait, f"{dcounts[top]} of {d} dashes are {plural}, "
                             f"{rate} ({rest})", where, dcounts))
    else:
        trait = "Uses no dashes" if total_words >= 300 else None
        out.append(candidate("dashes", trait, f"no dashes in {total_words} words",
                             first_where, dcounts))

    # quotes and apostrophes
    q = {"straight": text_all.count('"'), "curly": text_all.count("“") + text_all.count("”")}
    qt = q["straight"] + q["curly"]
    if qt:
        top = "straight" if q["straight"] >= q["curly"] else "curly"
        mark = '"' if top == "straight" else "“"
        trait = f"Uses {top} double quotes" if q[top] / qt >= 0.9 else None
        out.append(candidate("quotes", trait, f"{q[top]} of {qt} double quote marks are {top}",
                             first_loc(prose, lambda t: mark in t), q))
    else:
        out.append(candidate("quotes", None, "no double quote marks", first_where, q))
    ap = {"straight": len(re.findall(r"\w'\w", text_all)),
          "curly": len(re.findall(r"\w’\w", text_all))}
    at = ap["straight"] + ap["curly"]
    if at:
        top = "straight" if ap["straight"] >= ap["curly"] else "curly"
        mark = re.compile(r"\w'\w" if top == "straight" else r"\w’\w")
        trait = f"Uses {top} apostrophes" if ap[top] / at >= 0.9 else None
        out.append(candidate("apostrophes", trait, f"{ap[top]} of {at} apostrophes are {top}",
                             first_loc(prose, lambda t: bool(mark.search(t))), ap))
    else:
        out.append(candidate("apostrophes", None, "no apostrophes inside words", first_where, ap))

    # contractions
    c = len(CONTRACTION.findall(text_all))
    e = len(EXPANDED.findall(text_all))
    per100 = f"{100 * c / total_words:.1f} per 100 words" if total_words else "no words"
    ccounts = {"contracted": c, "spelled out": e, "words": total_words}
    if c + e >= 3:
        share = c / (c + e)
        trait = ("Uses contractions" if share >= 0.75 else
                 "Avoids contractions" if share <= 0.25 else None)
        where = first_loc(prose, lambda t: bool((CONTRACTION if share >= 0.5 else EXPANDED).search(t)))
        out.append(candidate("contractions", trait, f"contracted {c} of {c + e} times a "
                             f"contraction was possible, {per100}", where, ccounts))
    else:
        out.append(candidate("contractions", None, f"too few chances to tell ({c} contracted, "
                             f"{e} spelled out)", first_where, ccounts))

    # Oxford comma
    w = len(OXFORD_WITH.findall(text_all))
    wo = len(OXFORD_WITHOUT.findall(text_all))
    ocounts = {"with": w, "without": wo}
    if w + wo:
        top = "with" if w >= wo else "without"
        rx = OXFORD_WITH if top == "with" else OXFORD_WITHOUT
        trait = None
        if w + wo >= 2 and max(w, wo) / (w + wo) >= 0.75:
            trait = "Uses the Oxford comma" if top == "with" else "Leaves out the Oxford comma"
        out.append(candidate("oxford-comma", trait, f"{max(w, wo)} of {w + wo} lists of three "
                             f"or more {'have' if top == 'with' else 'lack'} a comma before "
                             "and/or", first_loc(prose, lambda t: bool(rx.search(t))), ocounts))
    else:
        out.append(candidate("oxford-comma", None, "no lists of three or more found",
                             first_where, ocounts))

    # person
    pc = {k: len(rx.findall(text_all)) for k, rx in PERSON.items()}
    rates = {k: (100 * v / total_words if total_words else 0) for k, v in pc.items()}
    rate_s = ", ".join(f"{k} {pc[k]} ({rates[k]:.1f} per 100 words)" for k in pc)
    top = max(sorted(pc), key=lambda k: pc[k])
    trait = None
    if pc[top] and rates[top] >= 1 and all(pc[top] >= 2 * pc[k] for k in pc if k != top):
        trait = {"you": "Addresses the reader as you", "we": "Writes as we",
                 "I": "Writes in the first person (I)"}[top]
        where = first_loc(prose, lambda t: bool(PERSON[top].search(t)))
    elif total_words >= 200 and all(r < 0.3 for r in rates.values()):
        trait, where = "Impersonal: no you, we or I", first_where
    else:
        where = first_loc(prose, lambda t: bool(PERSON[top].search(t))) or first_where
    out.append(candidate("person", trait, rate_s, where, pc))

    # sentence length
    sents = []
    for loc, t, block in prose:
        for s in SENT_SPLIT.split(t):
            n_words = len(WORDS.findall(s))
            if n_words:
                sents.append(n_words)
    if len(sents) >= 5:
        sv = sorted(sents)
        med = statistics.median(sv)
        lo, hi = nearest_rank(sv, 0.25), nearest_rank(sv, 0.75)
        short = sum(1 for x in sv if x < 8)
        long_ = sum(1 for x in sv if x > 25)
        med_s = f"{med:g}"
        out.append(candidate(
            "sentence-length", f"Sentences run a median {med_s} words, middle half {lo}-{hi}",
            f"{len(sv)} sentences: median {med_s} words, middle half {lo}-{hi}, range "
            f"{sv[0]}-{sv[-1]}; {pct(short, len(sv))} under 8 words, {pct(long_, len(sv))} "
            "over 25", first_where,
            {"sentences": len(sv), "median": med, "p25": lo, "p75": hi, "min": sv[0],
             "max": sv[-1], "under_8": short, "over_25": long_}))
    else:
        out.append(candidate("sentence-length", None, f"only {len(sents)} sentences; need 5",
                             first_where, {"sentences": len(sents)}))

    # paragraph length
    paras = [(loc, t) for loc, t, block in prose if block in ("paragraph", "quote")]
    if len(paras) >= 3:
        ps = sorted(len([s for s in SENT_SPLIT.split(t) if WORDS.search(s)]) for _, t in paras)
        pw = sorted(len(WORDS.findall(t)) for _, t in paras)
        one = sum(1 for x in ps if x == 1)
        med = statistics.median(ps)
        out.append(candidate(
            "paragraph-length", f"Paragraphs run a median {med:g} sentences ({ps[0]}-{ps[-1]})",
            f"{len(paras)} paragraphs: median {med:g} sentences (range {ps[0]}-{ps[-1]}), "
            f"median {statistics.median(pw):g} words; {one} with one sentence", paras[0][0],
            {"paragraphs": len(paras), "median_sentences": med, "min": ps[0], "max": ps[-1],
             "median_words": statistics.median(pw), "one_sentence": one}))
    else:
        out.append(candidate("paragraph-length", None, f"only {len(paras)} paragraphs; need 3",
                             first_where, {"paragraphs": len(paras)}))

    # lists vs prose
    lw = sum(len(WORDS.findall(t)) for _, t, b in prose if b == "list")
    items = sum(1 for _, _, b in prose if b == "list")
    share = lw / total_words if total_words else 0
    lcounts = {"list_items": items, "list_words": lw, "words": total_words}
    if total_words >= 100:
        if items == 0:
            trait = "Writes in paragraphs, no lists" if len(paras) >= 3 else None
            where = paras[0][0] if paras else first_where
        else:
            trait = ("Leans on lists" if share >= 0.4 else
                     "Mostly paragraphs; lists are rare" if share <= 0.15 else None)
            where = next(loc for loc, _, b in prose if b == "list")
        out.append(candidate("lists", trait, f"{items} list items carry {pct(lw, total_words)} "
                             f"of {total_words} words", where, lcounts))
    else:
        out.append(candidate("lists", None, f"only {total_words} words; need 100",
                             first_where, lcounts))

    # exclamation marks
    ex = len(re.findall(r"!(?!=)", text_all))
    if ex:
        out.append(candidate("exclamations", None, f"{ex} exclamation marks in {total_words} "
                             f"words ({1000 * ex / max(total_words, 1):.1f} per 1,000)",
                             first_loc(prose, lambda t: "!" in t), {"exclamations": ex}))
    else:
        out.append(candidate("exclamations",
                             "No exclamation marks" if total_words >= 300 else None,
                             f"no exclamation marks in {total_words} words", first_where,
                             {"exclamations": 0}))

    # emoji
    em = EMOJI.findall(text_all)
    if em:
        distinct = "".join(sorted(set(em)))
        out.append(candidate("emoji", None, f"{len(em)} emoji ({distinct}) in {total_words} words",
                             first_loc(prose, lambda t: bool(EMOJI.search(t))),
                             {"emoji": len(em)}))
    else:
        out.append(candidate("emoji", "No emoji" if total_words >= 300 else None,
                             f"no emoji in {total_words} words", first_where, {"emoji": 0}))

    # spelling
    found = {"British": {}, "American": {}}
    first = {}
    for loc, t, _ in prose:
        for wd in re.findall(r"[a-z]+", t.lower()):
            side = SPELLING.get(wd)
            if side:
                found[side][wd] = found[side].get(wd, 0) + 1
                first.setdefault(side, loc)
    b, a = sum(found["British"].values()), sum(found["American"].values())
    scounts = {"British": b, "American": a}
    if a + b:
        top = "British" if b >= a else "American"
        words = ", ".join(sorted(found[top]))[:80]
        trait = f"{top} spelling" if a + b >= 2 and max(a, b) / (a + b) >= 0.8 else None
        out.append(candidate("spelling", trait, f"{max(a, b)} of {a + b} spelling markers are "
                             f"{top} ({words})", first[top], scounts))
    else:
        out.append(candidate("spelling", None, "no British or American spelling markers",
                             first_where, scounts))
    return out, total_words


def cmd_measure(args):
    if not args.files:
        raise UsageError("measure needs at least one FILE (or - for stdin)")
    sample = load_samples(args.files)
    results, words = measure(sample)
    if args.json:
        print(json.dumps({"words": words, "files": args.files, "candidates": results},
                         ensure_ascii=False, indent=1))
        return 0
    lines = [f"measured {words} words in {len(args.files)} sample(s); candidates only, "
             "nothing written", ""]
    for r in results:
        lines.append(r["id"])
        lines.append(f"  trait: {r['trait'] or '(no candidate)'}")
        lines.append(f"  what:  {r['what']}")
        lines.append(f"  where: {r['where']}")
    lines.append("")
    lines.append("To keep one: voice.py add-evidence --kind sample --trait TRAIT --what WHAT "
                 "--where WHERE")
    print("\n".join(lines))
    return 0


# --- CLI --------------------------------------------------------------------

def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--file", metavar="PATH",
                        help="profile path (default: .prose/voice.md at the git root, else here)")
    writing = argparse.ArgumentParser(add_help=False, parents=[common])
    writing.add_argument("--dry-run", action="store_true",
                         help="print the change without writing it")
    dated = argparse.ArgumentParser(add_help=False)
    dated.add_argument("--date", metavar="YYYY-MM-DD", help="date for the line (default: today)")

    ap = argparse.ArgumentParser(prog="voice.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    p = sub.add_parser("show", parents=[common], help="print the parsed profile")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("add-evidence", parents=[writing, dated],
                       help="append an evidence line under a trait")
    p.add_argument("--trait", required=True, metavar="RULE")
    p.add_argument("--kind", required=True, choices=KINDS)
    p.add_argument("--what", required=True, metavar="TEXT")
    p.add_argument("--where", required=True, metavar="FILE:LINE|pasted")
    p.add_argument("--against", action="store_true", help="the line counts against the trait")
    p.add_argument("--applies-to", metavar="MEDIA",
                   help="comma-separated media or 'all' (new trait default: all)")

    p = sub.add_parser("allow", parents=[writing], help="add or extend a scanner allowance")
    p.add_argument("--rule", required=True, metavar="CATEGORY:RULE")
    p.add_argument("--evidence", required=True, metavar="TEXT")

    p = sub.add_parser("reject-direction", parents=[writing, dated],
                       help="record a direction the user turned down")
    p.add_argument("--direction", required=True, metavar="TEXT")
    p.add_argument("--where", required=True, metavar="FILE:LINE|pasted")

    p = sub.add_parser("instruct", parents=[writing, dated],
                       help="record the user's own instruction, verbatim")
    p.add_argument("--text", required=True, metavar="TEXT")

    p = sub.add_parser("samples", parents=[writing, dated],
                       help="set the Samples and Calibrated lines")
    p.add_argument("--text", required=True, metavar="TEXT")

    p = sub.add_parser("measure", help="count habits in writing samples; writes nothing")
    p.add_argument("files", nargs="*", metavar="FILE")
    p.add_argument("--json", action="store_true")
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.command == "show":
            return cmd_show(args)
        if args.command == "measure":
            return cmd_measure(args)
        return run_write(args.command, args)
    except UsageError as e:
        print(f"voice.py: error: {e}", file=sys.stderr)
        return 2
    except Refused as e:
        print(f"voice.py: refused: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
