#!/usr/bin/env python3
"""The agent's side of prose-live's on-page mode.

Starts a local server that shows the user's page with the overlay, waits for
what the user does there, and answers it: benches, messages, proposals, file
writes after a yes, and voice-profile trials. Run every command from the
project root (the git root if there is one, else the working directory).

Usage:
    onpage.py open (--url URL | --static PATH) [--port N] [--narrow PX] [--no-narrow]
                   [--medium docs|blog|email] [--no-browser]
    onpage.py take [--wait SECONDS]
    onpage.py bench --pick ID --variants FILE|-
    onpage.py say --text MSG [--pick ID] [--problem] [--keep-hit HID]
    onpage.py locate (--pick ID | --text TEXT [--near TEXT]... [--url URL] [--lang LANG]) [--all]
    onpage.py propose --pick ID (--variant N | --text NEW | --related RID | --revert XID)
                      [--at FILE:LINE] [--patch FILE] [--why TEXT]
    onpage.py apply --proposal XID
    onpage.py related --at FILE:LINE [--text OLD]
    onpage.py voice-trial --calls FILE|- [--pick ID]
    onpage.py voice-write --trial TID
    onpage.py candidates --file FILE|-
    onpage.py info
    onpage.py trail [--tail N] [--session ID]
    onpage.py close

Every command prints one JSON object on stdout with a 'then' list of the
commands that usually follow. Errors print one JSON object on stderr:
{"error": CODE, "message": ...}.

Exit codes: 0 success (take returning quiet or closed, and locate finding
nothing, included); 1 refused: a rule or a missing yes stopped it, nothing
written; 2 usage error; 3 no session, or the server is not answering;
4 internal error.

State lives in .prose/ui/ at the project root and must not be committed.
"""

import argparse
import datetime
import json
import os
import secrets
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import find_copy  # noqa: E402
import onpage_server as server  # noqa: E402
import onpage_source as source  # noqa: E402

SELF = os.path.abspath(__file__)
SERVER = os.path.join(HERE, "onpage_server.py")
SCANNER = os.path.normpath(os.path.join(HERE, "..", "..", "prose", "scripts", "slop-scan.py"))
MEDIA_CHOICES = ("docs", "blog", "email")


class CliError(Exception):
    def __init__(self, code, message, exit_code, **extra):
        super().__init__(message)
        self.code, self.message, self.exit_code, self.extra = code, message, exit_code, extra


def refused(code, message, **extra):
    return CliError(code, message, 1, **extra)


def usage(message, code="usage"):
    return CliError(code, message, 2)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise usage(f"{self.prog}: {message}")


def cmd(*parts):
    return " ".join(["python3", shlex.quote(SELF)] + [shlex.quote(str(p)) for p in parts])


# --- Session --------------------------------------------------------------------

def project_root():
    top = find_copy.git_toplevel(os.getcwd())
    return os.path.realpath(top or os.getcwd())


def ui_dir(root):
    return os.path.join(root, ".prose", "ui")


def session_path(root):
    return os.path.join(ui_dir(root), "session.json")


def load_session(root, required=True):
    sess = server.read_json(session_path(root))
    if sess is None and required:
        raise CliError("no_session", "no on-page session in this project; run "
                                     "'onpage.py open' first", 3)
    return sess


def save_cursor(root, seq):
    path = session_path(root)
    sess = server.read_json(path)
    if sess is None:
        return
    sess["cursor"] = max(int(sess.get("cursor") or 0), seq)
    server.write_json_atomic(path, sess)


_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(sess, method, path, body=None, timeout=15):
    """(status, JSON) from the server's agent API; CliError exit 3 when it is down."""
    if not sess.get("port") or not sess.get("agent_token"):
        raise CliError("server_down", "the session has no running server; run "
                                      "'onpage.py open' again", 3)
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{sess['port']}{path}", data=data,
                                 method=method)
    req.add_header("X-Prose-Agent", sess["agent_token"])
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with _opener.open(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read().decode("utf-8") or "{}")
        except ValueError:
            payload = {"error": "http", "message": str(e)}
        return e.code, payload
    except (OSError, ValueError) as e:
        raise CliError("server_down", f"the on-page server is not answering ({e}); run "
                                      "'onpage.py open' to restart it", 3)


def post(sess, message):
    status, data = call(sess, "POST", "/__prose/agent/post", message)
    if status != 200:
        raise refused(data.get("error", "refused"), data.get("message", "the server refused"),
                      status=status)
    return data


def overview(sess):
    after = int(sess.get("cursor") or 0)
    status, data = call(sess, "GET", f"/__prose/agent/overview?after={after}")
    if status != 200:
        raise CliError("server_down", data.get("message", "overview failed"), 3)
    return data


def alive(sess):
    try:
        status, _ = call(sess, "GET", "/__prose/agent/overview", timeout=2)
        return status == 200
    except CliError:
        return False


def get_pick(ov, pid):
    p = ov["picks"].get(pid)
    if p is None:
        raise refused("phase", f"no pick {pid} in this session")
    return p


def read_input(arg):
    try:
        if arg == "-":
            return sys.stdin.read()
        with open(arg, encoding="utf-8") as f:
            return f.read()
    except OSError as e:
        raise usage(f"cannot read {arg}: {e.strerror}", "unreadable_input")


def read_json_input(arg):
    text = read_input(arg)
    try:
        return json.loads(text)
    except ValueError as e:
        raise usage(f"{arg} is not JSON: {e}", "unreadable_input")


def at_arg(value):
    path, sep, line = (value or "").rpartition(":")
    if not sep or not path or not line.isdigit() or int(line) < 1:
        raise usage(f"--at takes FILE:LINE, not {value!r}")
    return path, int(line)


# --- open -----------------------------------------------------------------------

def port_free(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # the server binds with SO_REUSEADDR; a port in TIME_WAIT is free to it, a listener is not
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def tail(path, n=15):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()[-n:]
    except OSError:
        return []


def trim_log(path, keep=1024 * 1024):
    try:
        size = os.path.getsize(path)
    except OSError:
        return
    if size > keep:
        with open(path, "rb") as f:
            f.seek(size - keep)
            data = f.read()
        with open(path, "wb") as f:
            f.write(data)


def gitignore_advice(root):
    if not find_copy.in_git_tree(root):
        return None
    try:
        proc = subprocess.run(["git", "-C", root, "check-ignore", "-q", ".prose/ui/session.json"],
                              capture_output=True)
    except OSError:
        return None
    return None if proc.returncode == 0 else "add .prose/ui/ to .gitignore"


def profile_summary(root):
    data = source.voice_show(root)
    return {"exists": bool(data.get("exists")), "problems": data.get("problems", [])}


def page_url(mode, port, up=None, start=""):
    if mode == "proxy":
        host = up.host if up.host in ("localhost", "127.0.0.1") else "localhost"
        parts = urllib.parse.urlsplit(up.url)
        path = parts.path or "/"
        return f"http://{host}:{port}{path}" + (f"?{parts.query}" if parts.query else "")
    return f"http://localhost:{port}/{start}"


def cmd_open(args, root):
    if not os.path.isfile(SCANNER):
        raise refused("prose_missing", "prose-live needs the prose skill installed beside it, "
                                       "in a 'prose' folder next to this skill")
    if args.narrow is not None and not 320 <= args.narrow <= 480:
        raise usage("--narrow takes a width from 320 to 480")
    narrow = 0 if args.no_narrow else (args.narrow or 375)
    if args.port is not None and not 1 <= args.port <= 65535:
        raise usage("--port takes a port number")
    up, start = None, ""
    if args.url:
        try:
            up = server.Upstream(args.url)
        except ValueError as e:
            raise usage(str(e))
        try:
            addrs = server.loopback_addresses(up.host, up.port)
        except server.NotLoopback as e:
            raise refused("upstream_not_loopback", f"{e}; the proxy only reaches dev servers "
                                                   "on this machine")
        reached = False
        for a in addrs:
            try:
                socket.create_connection((a, up.port), timeout=2).close()
                reached = True
                break
            except OSError:
                continue
        if not reached:
            raise refused("upstream_unreachable", f"nothing answers at {args.url}; start the "
                                                  "dev server and run open again")
        mode = "proxy"
    else:
        target = os.path.realpath(os.path.abspath(args.static))
        if target != root and not target.startswith(root + os.sep):
            raise refused("static_outside_project", f"{args.static} is outside the project "
                                                    "root; serve a folder inside it")
        if os.path.isfile(target):
            if not target.lower().endswith((".html", ".htm")):
                raise usage(f"{args.static} is not an .html file")
            static_root, start = os.path.dirname(target), os.path.basename(target)
        elif os.path.isdir(target):
            static_root = target
        else:
            raise usage(f"no such file or folder: {args.static}")
        mode = "static"

    ui = ui_dir(root)
    os.makedirs(ui, exist_ok=True)
    os.chmod(ui, 0o700)
    old = load_session(root, required=False)
    resumed_id, cursor, port_wish = None, 0, None
    if old:
        if old.get("ready") and alive(old):
            if old.get("mode") != mode or (mode == "static" and
                                           old.get("static_root") != static_root):
                raise refused("session_running", f"a {old.get('mode')} session is running; run "
                                                 "'onpage.py close' first")
            if mode == "proxy" and old.get("upstream") != args.url:
                post(old, {"type": "retarget", "upstream": args.url})
                old["upstream"] = args.url
            return open_output(root, old, True, up, start, mode)
        resumed_id = old.get("session")
        cursor = int(old.get("cursor") or 0)
        port_wish = old.get("port")
    if args.port is not None:
        if not port_free(args.port):
            raise refused("port_in_use", f"port {args.port} is busy; choose another or leave "
                                         "--port out")
        port_wish = args.port
    elif port_wish is None or not port_free(int(port_wish)):
        try:
            with open(os.path.join(ui, "port"), encoding="utf-8") as f:
                last = int(f.read().strip())
            port_wish = last if port_free(last) else 0
        except (OSError, ValueError):
            port_wish = 0
    sid = resumed_id or ("s" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" +
                         secrets.token_hex(2))
    log = os.path.join(ui, "server.log")
    trim_log(log)
    cfg = {"session": sid, "root": root, "mode": mode, "narrow": narrow,
           "medium": args.medium or "docs", "cursor": cursor, "port": int(port_wish or 0),
           "port_strict": args.port is not None, "ready": False,
           "started": server.now_iso()}
    if mode == "proxy":
        cfg["upstream"] = args.url
    else:
        cfg["static_root"] = static_root
        cfg["start"] = start
    server.write_json_atomic(session_path(root), cfg)
    with open(log, "ab") as logf:
        proc = subprocess.Popen([sys.executable, SERVER, "--state", ui], cwd=root,
                                stdin=subprocess.DEVNULL, stdout=logf, stderr=logf,
                                start_new_session=True, close_fds=True)
    deadline = time.monotonic() + 5
    sess = None
    while time.monotonic() < deadline:
        s = server.read_json(session_path(root))
        if s and s.get("ready") and s.get("pid") == proc.pid:
            sess = s
            break
        if proc.poll() is not None:
            break
        time.sleep(0.05)
    if sess is None:
        if proc.poll() is None:
            proc.kill()
        raise CliError("server_boot_failed", "the on-page server did not start; see the log "
                                             "lines", 3, log=tail(log))
    with open(os.path.join(ui, "port"), "w", encoding="utf-8") as f:
        f.write(str(sess["port"]))
    out = open_output(root, sess, False, up, start, mode)
    if not args.no_browser:
        webbrowser.open(out["url"])
    return out


def open_output(root, sess, resumed, up, start, mode):
    if mode == "proxy" and up is None:
        up = server.Upstream(sess["upstream"])
    if up is not None and sess.get("upstream") and up.url != sess["upstream"]:
        up = server.Upstream(sess["upstream"])
    out = {"session": sess["session"], "url": page_url(mode, sess["port"], up,
                                                       start or sess.get("start", "")),
           "mode": mode}
    if mode == "proxy":
        out["upstream"] = sess["upstream"]
    else:
        out["root"] = os.path.relpath(sess["static_root"], root).replace(os.sep, "/")
    out.update({"resumed": resumed, "port": sess["port"], "narrow": sess.get("narrow"),
                "gitignore_advice": gitignore_advice(root), "profile": profile_summary(root),
                "then": [cmd("take", "--wait", "90"), cmd("info")]})
    return out


# --- take -----------------------------------------------------------------------

def then_for_event(ev):
    t = ev.get("type")
    pid = ev.get("pick") if isinstance(ev.get("pick"), str) else (ev.get("pick") or {}).get("id")
    if ev.get("moot"):
        return [cmd("take", "--wait", "90")]
    table = {
        "ask": [cmd("locate", "--pick", pid), cmd("bench", "--pick", pid, "--variants", "-"),
                cmd("say", "--pick", pid, "--problem", "--text", "...")],
        "refine": [cmd("bench", "--pick", pid, "--variants", "-"),
                   cmd("say", "--pick", pid, "--problem", "--text", "...")],
        "use": [cmd("propose", "--pick", pid, "--variant", str(ev.get("variant") or "N"))
                if ev.get("variant") else
                cmd("propose", "--pick", pid, "--related", ev["related"]) if ev.get("related") else
                cmd("propose", "--pick", pid, "--revert", ev["revert"]) if ev.get("revert") else
                cmd("propose", "--pick", pid, "--text", "...")],
        "teach": [cmd("voice-trial", "--pick", pid, "--calls", "-")],
        "place": [cmd("propose", "--pick", pid, "--variant", "N")],
        "approve": [cmd("apply", "--proposal", ev.get("proposal"))],
        "record": [cmd("voice-write", "--trial", ev.get("trial"))] if not ev.get("drop") else
                  [cmd("voice-trial", "--rebuild", ev.get("trial"))],
        "candidates": [cmd("voice-trial", "--calls", "-")],
        "samples": [cmd("candidates", "--file", "-")],
        "trait": [cmd("say", "--text", "...")],
        "margin": [cmd("voice-trial", "--calls", "-")] if ev.get("choice") in
                  ("allow-rule", "keep-phrase") else [cmd("say", "--keep-hit", ev.get("hit"),
                                                          "--text", "...")]
                  if ev.get("choice") == "ask-exception" else [cmd("take", "--wait", "90")],
        "end": [cmd("close")],
    }
    return table.get(t, []) + ([cmd("take", "--wait", "90")] if t != "end" else [])


def cmd_take(args, root):
    sess = load_session(root)
    if not 1 <= args.wait <= 280:
        raise usage("--wait takes 1 to 280 seconds")
    after = int(sess.get("cursor") or 0)
    status, data = call(sess, "GET", f"/__prose/agent/take?after={after}&wait={args.wait}",
                        timeout=args.wait + 15)
    if status != 200:
        raise CliError("server_down", data.get("message", "take failed"), 3)
    if data["status"] == "event":
        data["then"] = then_for_event(data["event"])
        emit(data)
        save_cursor(root, data["event"]["seq"])
        return None
    data["then"] = [cmd("close")] if data["status"] == "closed" else [cmd("take", "--wait", "90")]
    return data


# --- bench and say ----------------------------------------------------------------

def session_profile(root):
    p = source.profile_path(root)
    return p if os.path.isfile(p) else None


def cmd_bench(args, root):
    sess = load_session(root)
    data = read_json_input(args.variants)
    if not isinstance(data, dict) or not isinstance(data.get("rows"), list):
        raise usage('variants are {"rows": [{"name", "text", "changed", "flags_kept"}]}',
                    "unreadable_input")
    rows = data["rows"]
    for r in rows:
        if not isinstance(r, dict):
            raise usage("each row is an object", "unreadable_input")
    ov = overview(sess)
    p = get_pick(ov, args.pick)
    pick = p["pick"]
    phase = p["phase"]
    stored = p.get("bench") or []
    if phase == "writing":
        mode, refine_n, count = "full", None, p["count"]
        rows = [dict(r, n=i) for i, r in enumerate(rows, 1)]
        others = []
    elif phase == "refining":
        mode = "refine"
        if len(rows) != 1 or not isinstance(rows[0].get("n"), int):
            raise refused("count", "a refine takes exactly one row, with its n")
        refine_n = rows[0]["n"]
        if not any(r["n"] == refine_n for r in stored):
            raise refused("count", f"the bench has no row {refine_n}")
        count = None
        others = [r["text"] for r in stored if r["n"] != refine_n]
    elif phase == "decided" and (p.get("outcome") or {}).get("choice") == "blend":
        mode = "append"
        if len(rows) != 1:
            raise refused("count", "a blend comes back as exactly one row")
        refine_n = len(stored) + 1
        if rows[0].get("n") not in (None, refine_n):
            raise refused("count", f"the blended row is numbered {refine_n}")
        rows = [dict(rows[0], n=refine_n)]
        count = None
        others = [r["text"] for r in stored]
    else:
        raise refused("phase", f"pick {args.pick} is {phase}; a bench answers an ask, a refine "
                               "or a blend")
    medium = data.get("medium")
    if medium is not None and medium not in server.MEDIA:
        raise usage("medium must be one of " + ", ".join(server.MEDIA))
    if medium is None:
        kind = source.pick_kind(pick)
        medium = source.KIND_MEDIUM.get(kind) if kind else None
        medium = medium or ov.get("medium") or "docs"
    prof = source.voice_show(root)
    rejected = [r["direction"] for r in prof.get("rejected_directions", [])] \
        if prof.get("exists") else []
    current = source.pick_selection(pick) or pick.get("text") or ""
    try:
        checked = source.check_bench(current, rows, count, rejected, medium,
                                     session_profile(root), others, refine_n)
    except source.Refusal as e:
        raise refused(e.code, e.message, **e.extra)
    post(sess, {"type": "bench", "pick": args.pick, "medium": medium, "rows": checked,
                "mode": mode})
    return {"pick": args.pick, "medium": medium, "rows": checked, "mode": mode,
            "then": [cmd("take", "--wait", "90")]}


def cmd_say(args, root):
    sess = load_session(root)
    if not args.text or len(args.text) > 500:
        raise usage("--text takes 1 to 500 characters")
    msg = {"type": "say", "pick": args.pick, "text": args.text,
           "level": "problem" if args.problem else "info"}
    if args.keep_hit:
        msg["keep_hit"] = args.keep_hit
    res = post(sess, msg)
    return {"said": args.text, "pick": args.pick, "level": msg["level"], "seq": res.get("seq"),
            "then": [cmd("take", "--wait", "90")]}


# --- locate, propose, apply, related -----------------------------------------------

def cmd_locate(args, root):
    if args.pick:
        sess = load_session(root)
        p = get_pick(overview(sess), args.pick)["pick"]
        page = p.get("page") or {}
        res = source.locate(root, p.get("text") or "", source.pick_selection(p),
                            p.get("neighbors"), page.get("url"), page.get("lang"), args.all)
        then = [cmd("propose", "--pick", args.pick, "--variant", "N")]
    elif args.text:
        res = source.locate(root, args.text, None, args.near or [], args.url, args.lang, args.all)
        then = [cmd("related", "--at", "FILE:LINE")]
    else:
        raise usage("locate takes --pick ID or --text TEXT")
    res["then"] = then
    return res


def fit_failure(outcome, n):
    """A short note when the overlay measured a fit problem for row n."""
    fit = (outcome or {}).get("fit")
    entry = None
    if isinstance(fit, dict):
        entry = fit.get(str(n))
    elif isinstance(fit, list) and 0 <= n < len(fit):
        entry = fit[n]
    if not isinstance(entry, dict):
        return None
    base_entry = fit.get("0") if isinstance(fit, dict) else fit[0] if isinstance(fit, list) \
        and fit else None
    bad = []
    for width in ("now", "narrow"):
        w = entry.get(width)
        if not isinstance(w, dict) or w.get("shown") is False:
            continue
        # the overlay sends measurements, not badges: compare with row 0 at the same width
        # the way its badges do
        b = (base_entry or {}).get(width) if isinstance(base_entry, dict) else None
        b = b if isinstance(b, dict) and b.get("shown") is not False else {}
        num = lambda d, k: d.get(k) if isinstance(d.get(k), (int, float)) else 0  # noqa: E731
        if num(w, "lines") and num(b, "lines") and num(w, "lines") > num(b, "lines"):
            bad.append(f"{width}: {b['lines']} → {w['lines']} lines")
        if num(w, "overflow_px") > num(b, "overflow_px"):
            bad.append(f"{width}: overflows {w['overflow_px']} px")
        if w.get("truncated") and not b.get("truncated"):
            bad.append(f"{width}: cut off")
        if w.get("overlap"):
            bad.append(f"{width}: overlaps")
        if b.get("label_in_name") is True and w.get("label_in_name") is False:
            bad.append(f"{width}: label no longer matches")
    return "; ".join(bad) or None


def cmd_propose(args, root):
    sess = load_session(root)
    ov = overview(sess)
    p = get_pick(ov, args.pick)
    pick = dict(p["pick"])
    given = [x for x in (args.variant, args.text, args.related, args.revert) if x is not None]
    if len(given) != 1:
        raise usage("propose takes exactly one of --variant, --text, --related, --revert")
    page_lang = (pick.get("page") or {}).get("lang")
    patch = read_input(args.patch) if args.patch else None
    fit_note = None
    try:
        if args.revert:
            x = ov["proposals"].get(args.revert)
            if not x or x["phase"] not in ("applied", "verified", "not-shown"):
                raise refused("phase", f"{args.revert} has not been written; nothing to revert")
            prop = source.build_revert(root, x)
            return send_proposal(sess, args.pick, prop)
        if args.related:
            parent, item = None, None
            for x in ov["proposals"].values():
                for r in x.get("related") or []:
                    if r.get("id") == args.related:
                        parent, item = x, r
            if item is None:
                raise refused("phase", f"no related copy {args.related}")
            if item.get("action") != "propose":
                raise refused("not_proposable", f"{args.related} is listed only; "
                                                f"{item.get('note') or 'it is not changed here'}")
            pick = {"text": parent["old_text"], "target": "text"}
            if item.get("attribute"):
                pick["target"] = item["attribute"]
            new_text = parent["new_text"]
            rel, line = item["file"], item["line"]
            prop = source.build_proposal(root, rel, line, pick, new_text, patch, args.why,
                                         None, page_lang, related_items=False)
            prop["related_of"] = parent["proposal"]
            return send_proposal(sess, args.pick, prop)
        if args.variant is not None:
            row = next((r for r in p.get("bench") or [] if r["n"] == args.variant), None)
            if row is None:
                raise refused("phase", f"pick {args.pick} has no bench row {args.variant}")
            new_text = row["text"]
            fit_note = fit_failure(p.get("outcome"), args.variant)
        else:
            new_text = args.text
        if args.at:
            rel, line = at_arg(args.at)
        elif p.get("chosen") is not None and p.get("candidates"):
            c = p["candidates"][p["chosen"]]
            rel, line = c["file"], c["line"]
        else:
            page = pick.get("page") or {}
            res = source.locate(root, pick.get("text") or "", source.pick_selection(pick),
                                pick.get("neighbors"), page.get("url"), page.get("lang"))
            if res["status"] == "ambiguous":
                post(sess, {"type": "places", "pick": args.pick, "candidates": res["candidates"]})
                raise refused("ambiguous", "the text is in several places; choose with --at "
                                           "when the code singles one out, or take the user's "
                                           "place event", candidates=res["candidates"])
            if res["status"] == "not_found":
                raise refused("not_found", "the text was not found in source",
                              reasons=res["reasons"])
            rel, line = res["candidates"][0]["file"], res["candidates"][0]["line"]
        prop = source.build_proposal(root, rel, line, pick, new_text, patch, args.why,
                                     fit_note, page_lang)
    except source.Refusal as e:
        raise refused(e.code, e.message, **e.extra)
    return send_proposal(sess, args.pick, prop)


def send_proposal(sess, pid, prop):
    msg = dict(prop, type="proposal", pick=pid)
    res = post(sess, msg)
    xid = res["proposal"]
    related = [dict(r, id=f"{xid}.{r['id']}") for r in prop.get("related") or []]
    return {"proposal": xid, "pick": pid, "file": prop["file"], "line": prop["line"],
            "diff": prop["diff"], "digest": prop["digest"], "warnings": prop["warnings"],
            "related": related, "related_beyond": prop.get("related_beyond", 0),
            "then": [cmd("take", "--wait", "90")]}


def cmd_apply(args, root):
    sess = load_session(root)
    ov = overview(sess)
    x = ov["proposals"].get(args.proposal)
    if x is None:
        raise refused("phase", f"no proposal {args.proposal}")
    if x["phase"] == "proposed" or not x.get("approved_digest"):
        raise refused("no_approval", f"{args.proposal} has no yes from the user; wait for "
                                     "approve")
    if x["approved_digest"] != x["digest"]:
        raise refused("no_approval", "the yes was for a different diff; propose again")
    if x["phase"] != "approved":
        raise refused("phase", f"{args.proposal} is {x['phase']}")
    try:
        rel = source.apply_proposal(root, x)
    except source.Refusal as e:
        if e.code == "stale":
            post(sess, {"type": "stale", "proposal": args.proposal})
        raise refused(e.code, e.message, **e.extra)
    pick = (ov["picks"].get(x.get("pick")) or {}).get("pick") or {}
    locator = (pick.get("element") or {}).get("locator")
    post(sess, {"type": "applied", "proposal": args.proposal, "file": rel, "line": x["line"],
                "expect": x["expect"], "locator": locator})
    return {"proposal": args.proposal, "file": rel, "line": x["line"], "expect": x["expect"],
            "then": [cmd("take", "--wait", "90")]}


def cmd_related(args, root):
    rel, line = at_arg(args.at)
    try:
        rel, full = source.project_path(root, rel)
    except source.Refusal as e:
        raise refused(e.code, e.message)
    if not os.path.isfile(full):
        raise usage(f"no such file: {rel}", "unreadable_input")
    fmt = find_copy.file_format(full)
    key = source.key_at(full, fmt, line) if fmt in source.CATALOGUE_FORMATS else None
    old = args.text
    if old is None:
        rows = [r for r in source.strings_of(full) if r["line"] == line]
        if not rows:
            raise usage(f"no string starts at {rel}:{line}; pass --text", "unreadable_input")
        old = rows[0]["text"]
    res = source.related(root, rel, line, old, key)
    res.update({"file": rel, "line": line, "key": key, "text": old, "then": []})
    return res


# --- voice --------------------------------------------------------------------------

def rebuild_calls(sess, root, tid):
    """(calls, pick) for a new trial: TRIAL's calls without the items the user left out."""
    tr = overview(sess)["trials"].get(tid)
    if tr is None:
        raise refused("no_trial", f"no trial {tid}")
    if tr["phase"] != "rebuild":
        raise refused("phase", f"{tid} is {tr['phase']}; --rebuild needs a trial the user "
                               "sent back with items left out")
    calls = tr.get("calls") or server.read_json(os.path.join(ui_dir(root), "trials", tid,
                                                              "calls.json")) or []
    keep = source.without_items(calls, tr.get("drop") or [])
    if not keep:
        raise refused("nothing_left", f"the user left out every item of {tid}; write nothing")
    return keep, tr.get("pick")


def cmd_voice_trial(args, root):
    sess = load_session(root)
    if args.rebuild:
        calls, pick = rebuild_calls(sess, root, args.rebuild)
        args.pick = args.pick or pick
    else:
        calls = read_json_input(args.calls)
    try:
        source.check_calls(calls)
    except source.Refusal as e:
        raise refused(e.code, e.message, **e.extra)
    trials = os.path.join(ui_dir(root), "trials")
    os.makedirs(trials, exist_ok=True)
    build = os.path.join(trials, ".build-" + secrets.token_hex(4))
    try:
        diff, items = source.run_trial(root, calls, build)
    except source.Refusal as e:
        shutil.rmtree(build, ignore_errors=True)
        raise refused(e.code, e.message, **e.extra)
    digest = source.sha256(diff, json.dumps(calls, ensure_ascii=False))
    try:
        res = post(sess, {"type": "trial", "pick": args.pick, "diff": diff, "digest": digest,
                          "items": items, "calls": calls})
    except CliError:
        shutil.rmtree(build, ignore_errors=True)
        raise
    tid = res["trial"]
    final = os.path.join(trials, tid)
    shutil.rmtree(final, ignore_errors=True)
    os.replace(build, final)
    with open(os.path.join(final, "calls.json"), "w", encoding="utf-8") as f:
        json.dump(calls, f, ensure_ascii=False, indent=1)
    with open(os.path.join(final, "diff.txt"), "w", encoding="utf-8") as f:
        f.write(diff)
    out = {"trial": tid, "diff": diff, "digest": digest, "items": items,
           "then": [cmd("take", "--wait", "90")]}
    if args.rebuild:
        out["rebuilt_from"] = args.rebuild
    return out


def cmd_voice_write(args, root):
    sess = load_session(root)
    ov = overview(sess)
    tr = ov["trials"].get(args.trial)
    if tr is None:
        raise refused("no_approval", f"no trial {args.trial}")
    if tr["phase"] == "rebuild":
        raise refused("no_approval", f"the user left out items {tr.get('drop')}; build a new "
                                     f"trial without them: voice-trial --rebuild {args.trial}")
    if tr["phase"] != "approved" or tr.get("approved_digest") != tr["digest"]:
        raise refused("no_approval", f"{args.trial} has no full yes ({tr['phase']})")
    folder = os.path.join(ui_dir(root), "trials", args.trial)
    marker = os.path.join(folder, "written.json")
    if os.path.isfile(marker):
        raise refused("phase", f"{args.trial} is already written")
    calls = tr.get("calls") or server.read_json(os.path.join(folder, "calls.json"))
    try:
        diff = source.write_trial(root, calls, folder)
    except source.Refusal as e:
        raise refused(e.code, e.message, **e.extra)
    # the profile is written: mark the trial so close reports it even if the post fails
    server.write_json_atomic(marker, {"trial": args.trial, "at": server.now_iso()})
    out = {"trial": args.trial, "written": ".prose/voice.md", "diff": diff,
           "then": [cmd("take", "--wait", "90")]}
    try:
        post(sess, {"type": "written", "trial": args.trial, "diff": diff})
    except CliError as e:
        out["note"] = (f"the lines are in .prose/voice.md, but the page was not told "
                       f"({e.code}); it shows them after open and a reload")
    return out


def cmd_candidates(args, root):
    sess = load_session(root)
    data = read_json_input(args.file)
    if isinstance(data, list):
        data = {"items": data}
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        raise usage('candidates are {"words": N, "items": [...]}', "unreadable_input")
    for i, it in enumerate(items, 1):
        if not isinstance(it, dict):
            raise usage(f"candidate {i} is not an object", "bad_candidates")
        missing = [k for k in ("trait", "applies_to", "evidence", "strength") if not it.get(k)]
        if missing:
            raise usage(f"candidate {i} lacks " + ", ".join(missing), "bad_candidates")
        if it["strength"] not in ("solid", "thin"):
            raise usage(f"candidate {i}: strength is solid or thin", "bad_candidates")
        it.setdefault("id", f"c{i}")
    msg = {"type": "voice-candidates", "words": data.get("words"), "items": items}
    post(sess, msg)
    return {"candidates": len(items), "words": data.get("words"),
            "then": [cmd("take", "--wait", "90")]}


# --- info, trail, close -------------------------------------------------------------

def cmd_info(args, root):
    sess = load_session(root)
    ov = overview(sess)
    picks = [{"id": k, "phase": v["phase"], "text": (v["pick"].get("text") or "")[:120]}
             for k, v in ov["picks"].items()]
    props = [{"id": k, "phase": v["phase"], "file": v.get("file"), "line": v.get("line")}
             for k, v in ov["proposals"].items()]
    trials = [{"id": k, "phase": v["phase"]} for k, v in ov["trials"].items()]
    waiting = [p for p in picks if p["phase"] in ("asked", "writing", "refining")]
    approved = [x for x in props if x["phase"] == "approved"]
    nxt = cmd("take", "--wait", "90")
    if approved:
        nxt = cmd("apply", "--proposal", approved[0]["id"])
    elif waiting and ov["queue"] == 0:
        nxt = cmd("bench", "--pick", waiting[0]["id"], "--variants", "-")
    out = {k: ov[k] for k in ("session", "mode", "upstream", "root", "port", "presence",
                              "browsers", "requests_proxied", "documents_rewritten",
                              "overlay_connections", "csp_rewrites", "html_not_rewritten",
                              "queue", "cursor", "corrupt_lines", "profile", "ended",
                              "candidates")}
    out.update({"picks": picks, "proposals": props, "trials": trials,
                "url": f"http://localhost:{ov['port']}/", "next": nxt,
                "then": [nxt, cmd("trail", "--tail", "50")]})
    if ov["documents_rewritten"] and not ov["overlay_connections"]:
        out["note"] = ("pages were served without the overlay connecting: a service worker, a "
                       "blocked script or a policy the proxy could not see")
    return out


def cmd_trail(args, root):
    if not 1 <= args.tail <= 1000:
        raise usage("--tail takes 1 to 1000")
    ui = ui_dir(root)
    if args.session:
        if not all(c.isalnum() or c in "-_" for c in args.session):
            raise usage("bad session id")
        path = os.path.join(ui, "history", f"{args.session}.jsonl")
    else:
        path = os.path.join(ui, "log.jsonl")
    if not os.path.isfile(path):
        raise CliError("no_session", f"no log at {os.path.relpath(path, root)}", 3)
    entries = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for raw in f.read().splitlines()[-args.tail:]:
            try:
                entries.append(json.loads(raw))
            except ValueError:
                entries.append({"corrupt": raw[:200]})
    return {"log": os.path.relpath(path, root), "entries": entries, "then": []}


def pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def cmd_close(args, root):
    sess = load_session(root)
    ui = ui_dir(root)
    ov = None
    try:
        status, data = call(sess, "POST", "/__prose/agent/shutdown",
                            {"reason": "closed by the agent"}, timeout=10)
        if status == 200:
            ov = data.get("overview")
    except CliError:
        pass
    pid = sess.get("pid")
    left = None
    if isinstance(pid, int) and pid != os.getpid():
        deadline = time.monotonic() + 5
        while pid_alive(pid) and time.monotonic() < deadline:
            time.sleep(0.05)
        if pid_alive(pid):
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
            deadline = time.monotonic() + 2
            while pid_alive(pid) and time.monotonic() < deadline:
                time.sleep(0.05)
            if pid_alive(pid):
                left = pid
    if left:
        raise refused("left", f"the server (pid {left}) would not stop; stop it by hand",
                      left=[{"pid": left}])
    state, rebuilt = ov, None
    if state is None:
        state, rebuilt = state_from_files(ui), True
    trials_dir = os.path.join(ui, "trials")
    applied, written, not_written, abandoned = [], [], [], []
    for xid, x in ((state or {}).get("proposals") or {}).items():
        if x["phase"] in ("applied", "verified", "not-shown"):
            applied.append({"proposal": xid, "at": f"{x['file']}:{x['line']}",
                            "verified": x["phase"] == "verified",
                            "phase": x["phase"]})
        elif x["phase"] in ("proposed", "approved", "abandoned"):
            abandoned.append({"proposal": xid, "phase": x["phase"]})
    for tid, t in ((state or {}).get("trials") or {}).items():
        if t["phase"] == "written" or os.path.isfile(os.path.join(trials_dir, tid,
                                                                  "written.json")):
            written.append(tid)
        elif t["phase"] == "approved":
            not_written.append(tid)
        elif t["phase"] in ("shown", "rebuild", "abandoned"):
            abandoned.append({"trial": tid, "phase": t["phase"]})
    hist = os.path.join(ui, "history")
    os.makedirs(hist, exist_ok=True)
    log = os.path.join(ui, "log.jsonl")
    dest = os.path.join(hist, f"{sess['session']}.jsonl")
    if os.path.isfile(log):
        with open(log, "rb") as src, open(dest, "ab") as out:
            shutil.copyfileobj(src, out)
        os.chmod(dest, 0o600)
        os.unlink(log)
    files = sorted((os.path.join(hist, f) for f in os.listdir(hist) if f.endswith(".jsonl")),
                   key=lambda p: os.path.getmtime(p), reverse=True)
    for old in files[10:]:
        os.unlink(old)
    for name in ("proposals", "trials"):
        shutil.rmtree(os.path.join(ui, name), ignore_errors=True)
    try:
        os.unlink(session_path(root))
    except FileNotFoundError:
        pass
    out = {"closed": sess["session"], "applied": applied, "trials_written": written,
           "trials_not_written": not_written, "abandoned": abandoned,
           "history": os.path.relpath(dest, root), "server_answered": ov is not None,
           "then": []}
    if rebuilt:
        out["rebuilt_from_log"] = state is not None
        if state is None:
            out["note"] = ("the server did not answer and the log could not be read, so these "
                           "lists may be incomplete; read 'trail --session "
                           f"{sess['session']}' and report from it")
        else:
            out["note"] = "the server did not answer; these lists come from the session log"
    return out


def state_from_files(ui):
    """The session's proposals and trials, replayed from log.jsonl; None when that fails."""
    if not os.path.isfile(os.path.join(ui, "log.jsonl")):
        return None
    try:
        app = server.App(ui)
        app.replay()
        return {"proposals": app.proposals, "trials": app.trials}
    except Exception:  # an unreadable session or log: the caller says it could not rebuild
        return None


# --- main ---------------------------------------------------------------------------

def build_parser():
    ap = Parser(prog="onpage.py", description=__doc__,
                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", metavar="COMMAND", parser_class=Parser)
    sub.required = True

    p = sub.add_parser("open")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--url")
    g.add_argument("--static", metavar="PATH")
    p.add_argument("--port", type=int)
    p.add_argument("--narrow", type=int)
    p.add_argument("--no-narrow", action="store_true")
    p.add_argument("--medium", choices=MEDIA_CHOICES)
    p.add_argument("--no-browser", action="store_true")

    p = sub.add_parser("take")
    p.add_argument("--wait", type=float, default=90)

    p = sub.add_parser("bench")
    p.add_argument("--pick", required=True)
    p.add_argument("--variants", required=True, metavar="FILE|-")

    p = sub.add_parser("say")
    p.add_argument("--text", required=True)
    p.add_argument("--pick")
    p.add_argument("--problem", action="store_true")
    p.add_argument("--keep-hit", metavar="HID")

    p = sub.add_parser("locate")
    p.add_argument("--pick")
    p.add_argument("--text")
    p.add_argument("--near", action="append")
    p.add_argument("--url")
    p.add_argument("--lang")
    p.add_argument("--all", action="store_true")

    p = sub.add_parser("propose")
    p.add_argument("--pick", required=True)
    p.add_argument("--variant", type=int)
    p.add_argument("--text")
    p.add_argument("--related")
    p.add_argument("--revert")
    p.add_argument("--at", metavar="FILE:LINE")
    p.add_argument("--patch", metavar="FILE")
    p.add_argument("--why", metavar="TEXT")

    p = sub.add_parser("apply")
    p.add_argument("--proposal", required=True)

    p = sub.add_parser("related")
    p.add_argument("--at", required=True, metavar="FILE:LINE")
    p.add_argument("--text")

    p = sub.add_parser("voice-trial")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--calls", metavar="FILE|-")
    g.add_argument("--rebuild", metavar="TRIAL",
                   help="a new trial from TRIAL's calls, without the items the user left out")
    p.add_argument("--pick")

    p = sub.add_parser("voice-write")
    p.add_argument("--trial", required=True)

    p = sub.add_parser("candidates")
    p.add_argument("--file", required=True, metavar="FILE|-")

    sub.add_parser("info")

    p = sub.add_parser("trail")
    p.add_argument("--tail", type=int, default=50)
    p.add_argument("--session")

    sub.add_parser("close")
    return ap


COMMANDS = {"open": cmd_open, "take": cmd_take, "bench": cmd_bench, "say": cmd_say,
            "locate": cmd_locate, "propose": cmd_propose, "apply": cmd_apply,
            "related": cmd_related, "voice-trial": cmd_voice_trial,
            "voice-write": cmd_voice_write, "candidates": cmd_candidates, "info": cmd_info,
            "trail": cmd_trail, "close": cmd_close}


def emit(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=1) + "\n")
    sys.stdout.flush()


def log_command(root, command, code):
    if command in ("close", "trail"):
        return
    sess = load_session(root, required=False)
    if not sess or not sess.get("ready"):
        return
    try:
        call(sess, "POST", "/__prose/agent/post", {"type": "cli", "command": command,
                                                    "exit": code}, timeout=3)
    except CliError:
        pass


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    command = None
    try:
        args = build_parser().parse_args(argv)
        command = args.command
        root = project_root()
        out = COMMANDS[command](args, root)
        if out is not None:
            emit(out)
        code = 0
    except CliError as e:
        sys.stderr.write(json.dumps(dict({"error": e.code, "message": e.message}, **e.extra),
                                    ensure_ascii=False) + "\n")
        code = e.exit_code
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    except Exception as e:
        tb = traceback.format_exc()
        sys.stderr.write(json.dumps({"error": "internal", "message": f"{type(e).__name__}: {e}",
                                     "trace": tb.strip().splitlines()[-3:]},
                                    ensure_ascii=False) + "\n")
        code = 4
    if command:
        try:
            log_command(project_root(), command, code)
        except Exception:
            pass
    return code


if __name__ == "__main__":
    sys.exit(main())
