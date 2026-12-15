#!/usr/bin/env python3
"""Local server for prose-live's on-page mode.

Serves the overlay, passes the user's page through from a loopback dev server
(or serves static files), adds the overlay tag to each HTML document in
transit, and queues events between the page and the agent. Bound to
127.0.0.1 only; it makes no connection except to the loopback upstream.

Usage (started by onpage.py open; not meant to be run by hand):
    onpage_server.py --state DIR
        DIR is the project's .prose/ui folder. Its session.json holds the
        configuration; the server adds its pid, port, tokens and 'ready'.

Routes under /__prose/ are answered here and never forwarded:
    GET  /__prose/onpage.js, /__prose/onpage.css    overlay assets
    GET  /__prose/feed?k=PAGE                       event stream for the page
    POST /__prose/event                             browser events
    POST /__prose/locate                            where a pick lives
    POST /__prose/scan                              scanner hits for page blocks
    GET  /__prose/profile                           the voice profile as JSON
    GET  /__prose/rule?id=RULE                      a catalogue entry
    GET  /__prose/agent/take?after=N&wait=S         agent long poll
    POST /__prose/agent/post                        agent messages
    GET  /__prose/agent/overview                    session overview
    POST /__prose/agent/shutdown                    stop the server
Page routes take the page token (X-Prose-Page, or k on the feed); agent
routes take the agent token (X-Prose-Agent). Neither works on the other's
routes.

The server writes only under DIR: session.json, log.jsonl, proposals/ and
server.log. It never edits project files.
"""

import argparse
import base64
import collections
import datetime
import hmac
import html
import http.client
import ipaddress
import json
import mimetypes
import os
import queue
import re
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import onpage_source as source  # noqa: E402

SKILL = os.path.dirname(HERE)
ASSETS = os.path.join(SKILL, "assets")
MARGIN = os.path.join(HERE, "margin.py")
CATALOGUE = os.path.normpath(os.path.join(SKILL, "..", "prose", "references", "catalogue.md"))
MEDIA = ("blog", "social", "email", "im", "docs", "creative")

TIMING = {"keepalive": 15.0, "busy": 600.0, "quiet_away": 120.0, "idle_exit": 8 * 3600.0,
          "poll": 1.0, "first_byte": 10.0}

LIMIT_EVENT = 64 * 1024
LIMIT_SCAN = 512 * 1024
LIMIT_AGENT = 256 * 1024
HEAD_LIMIT = 512 * 1024
BUFFER_LIMIT = 8 * 1024 * 1024


def load_timing():
    t = dict(TIMING)
    raw = os.environ.get("PROSE_ONPAGE_TIMING")
    if raw:
        try:
            for k, v in json.loads(raw).items():
                if k in t:
                    t[k] = float(v)
        except (ValueError, AttributeError, TypeError):
            pass
    return t


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds") \
        .replace("+00:00", "Z")


def write_json_atomic(path, data, mode=0o600):
    folder = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# --- Loopback checks ------------------------------------------------------------

class NotLoopback(Exception):
    pass


def loopback_addresses(host, port):
    """Resolved addresses for host, all loopback; NotLoopback otherwise."""
    h = host.strip("[]")
    try:
        infos = socket.getaddrinfo(h, port, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise NotLoopback(f"{host} does not resolve: {e}")
    addrs = []
    for info in infos:
        a = info[4][0]
        if a not in addrs:
            addrs.append(a)
    if not addrs:
        raise NotLoopback(f"{host} does not resolve")
    for a in addrs:
        if not ipaddress.ip_address(a.split("%")[0]).is_loopback:
            raise NotLoopback(f"{host} resolves to {a}, which is not a loopback address")
    return sorted(addrs, key=lambda a: ":" in a)


class Upstream:
    def __init__(self, url):
        u = urllib.parse.urlsplit(url)
        if u.scheme not in ("http", "https") or not u.hostname:
            raise ValueError(f"not an http or https URL: {url}")
        self.url = url
        self.scheme = u.scheme
        self.host = u.hostname
        self.port = u.port or (443 if u.scheme == "https" else 80)
        default = (u.scheme == "http" and self.port == 80) or (u.scheme == "https" and self.port == 443)
        hn = f"[{self.host}]" if ":" in self.host else self.host
        self.hostport = hn if default and u.port is None else f"{hn}:{self.port}"
        self.origin = f"{u.scheme}://{self.hostport}"


# --- Content-Security-Policy -------------------------------------------------------

FALLBACK = {"script": ("script-src-elem", "script-src", "default-src"),
            "style": ("style-src-elem", "style-src", "default-src"),
            "connect": ("connect-src", "default-src"),
            "frame": ("frame-src", "child-src", "default-src")}
NEW_NAME = {"script": "script-src", "style": "style-src", "connect": "connect-src",
            "frame": "frame-src"}


class Policy:
    """One CSP policy kept as its raw ';'-separated pieces."""

    def __init__(self, text):
        self.text = text
        self.pieces = text.split(";")
        self.changed = False

    def find(self, name):
        for i, p in enumerate(self.pieces):
            toks = p.split()
            if toks and toks[0].lower() == name:
                return i
        return None

    def sources(self, i):
        return self.pieces[i].split()[1:]

    def has(self, name):
        return self.find(name) is not None

    def set_sources(self, i, srcs):
        name = self.pieces[i].split()[0]
        lead = " " if i > 0 else ""
        self.pieces[i] = lead + " ".join([name] + srcs)
        self.changed = True

    def add(self, name, srcs):
        piece = " " + " ".join([name] + srcs)
        if self.pieces and not self.pieces[-1].strip():
            self.pieces.insert(len(self.pieces) - 1, piece)
        else:
            if self.pieces and not self.pieces[0].strip() and len(self.pieces) == 1:
                self.pieces = [piece.strip()]
            else:
                self.pieces.append(piece)
        self.changed = True

    def serialize(self):
        return ";".join(self.pieces) if self.changed else self.text


def _low(srcs):
    return [s.lower() for s in srcs]


def allows_self(srcs, proxy_origin):
    low = _low(srcs)
    po = proxy_origin.lower()
    hostport = po.split("://", 1)[-1]
    return any(s in ("'self'", "*", "http:", po, po + "/", hostport) for s in low)


def nonces_of(srcs):
    return {s[7:-1] for s in srcs if s.lower().startswith("'nonce-") and s.endswith("'")}


def has_hash(srcs):
    return any(re.match(r"'sha(256|384|512)-", s, re.IGNORECASE) for s in srcs)


def only_none(srcs):
    return _low(srcs) == ["'none'"]


def decide(need, srcs, proxy_origin):
    """What a source list needs so the overlay's piece of that kind loads."""
    low = _low(srcs)
    if need == "script":
        n = nonces_of(srcs)
        if n:
            return ("nonce", n)
        strict = "'strict-dynamic'" in low
        if not strict and allows_self(srcs, proxy_origin):
            return ("ok", None)
        if only_none(srcs):
            return ("none-nonce", None)
        if has_hash(srcs) or strict:
            return ("add-nonce", None)
        return ("add-self", None)
    if need == "style":
        n = nonces_of(srcs)
        if n:
            return ("nonce", n)
        if "'unsafe-inline'" in low and not has_hash(srcs):
            return ("ok", None)
        if only_none(srcs):
            return ("none-nonce", None)
        return ("add-nonce", None)
    if allows_self(srcs, proxy_origin):
        return ("ok", None)
    if only_none(srcs):
        return ("none-self", None)
    return ("add-self", None)


def rewrite_csp(policy_texts, proxy_origin, fresh=None):
    """Rewrite enforced policies so the overlay loads. Returns (texts, nonce, counts)."""
    policies = [Policy(t) for t in policy_texts]
    plans = []
    for pi, p in enumerate(policies):
        if p.has("sandbox"):
            continue
        for need in ("script", "style", "connect", "frame"):
            gov = next((n for n in FALLBACK[need] if p.has(n)), None)
            if gov is None:
                continue
            i = p.find(gov)
            action, extra = decide(need, p.sources(i), proxy_origin)
            if action != "ok":
                plans.append((pi, need, gov, action, extra))
    nonce_plans = [x for x in plans if x[3] in ("nonce", "add-nonce", "none-nonce")]
    nonce = None
    if nonce_plans and all(x[3] == "nonce" for x in nonce_plans):
        common = set.intersection(*[set(x[4]) for x in nonce_plans])
        if common:
            nonce = sorted(common)[0]
    reuse = nonce is not None
    if nonce is None:
        nonce = fresh or base64.b64encode(secrets.token_bytes(16)).decode("ascii")
    counts = collections.Counter()
    for pi, need, gov, action, _extra in plans:
        if action == "nonce" and reuse:
            continue
        p = policies[pi]
        i = p.find(gov)
        srcs = p.sources(i)
        add = f"'nonce-{nonce}'" if action in ("nonce", "add-nonce", "none-nonce") else "'self'"
        if action in ("none-nonce", "none-self"):
            srcs = [s for s in srcs if s.lower() != "'none'"]
        if gov == "default-src":
            name = NEW_NAME[need]
            p.add(name, srcs + [add])
            counts[name] += 1
        else:
            p.set_sources(i, srcs + [add])
            counts[gov] += 1
    return [p.serialize() for p in policies], nonce, counts


def relax_frame_ancestors(text):
    p = Policy(text)
    i = p.find("frame-ancestors")
    if i is not None and only_none(p.sources(i)):
        p.set_sources(i, ["'self'"])
    return p.serialize(), p.changed


# --- HTML rewrite ------------------------------------------------------------------

HEAD_CLOSE = re.compile(rb"</head\s*>", re.IGNORECASE)
BODY_OPEN = re.compile(rb"<body\b[^>]*>", re.IGNORECASE)
META_CSP = re.compile(rb"<meta\b[^>]*\bhttp-equiv\s*=\s*[\"']?content-security-policy[\"']?"
                      rb"[^>]*>", re.IGNORECASE)
META_CONTENT = re.compile(rb"""\bcontent\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.IGNORECASE)


def injection_point(buf, eof):
    m = HEAD_CLOSE.search(buf, 0, HEAD_LIMIT)
    if m:
        return m.start()
    if len(buf) >= HEAD_LIMIT or eof:
        m = BODY_OPEN.search(buf)
        if m:
            return m.end()
        if eof:
            return len(buf)
    return None


def meta_policies(head):
    """[(start, end, content start, content end, policy text)] for meta CSP tags."""
    out = []
    for m in META_CSP.finditer(head):
        c = META_CONTENT.search(m.group(0))
        if not c:
            continue
        g = 1 if c.group(1) is not None else 2
        cs, ce = m.start() + c.start(g), m.start() + c.end(g)
        out.append((cs, ce, html.unescape(head[cs:ce].decode("latin-1")), '"' if g == 1 else "'"))
    return out


def overlay_tag(nonce, app):
    attrs = [("src", "/__prose/onpage.js"), ("nonce", nonce), ("data-prose-k", app.page_token),
             ("data-prose-s", app.session_id), ("data-prose-up", app.upstream_origin()),
             ("data-prose-narrow", str(app.narrow))]
    inner = " ".join(f'{k}="{html.escape(v, quote=True)}"' for k, v in attrs[:1])
    rest = " ".join(f'{k}="{html.escape(v, quote=True)}"' for k, v in attrs[1:])
    return f"<script {inner} defer {rest}></script>".encode("utf-8")


def rewrite_document(head, header_csps, app, frame_relax=False, origin=None):
    """(new head bytes before the tag, tag, new header CSP values).

    head: the held bytes up to the injection point.
    """
    body_at = BODY_OPEN.search(head)
    scope = head[:body_at.start()] if body_at else head
    metas = meta_policies(scope)
    header_lists = [[p for p in v.split(",")] for v in header_csps]
    flat = [p for lst in header_lists for p in lst]
    texts = flat + [m[2] for m in metas]
    new, nonce, counts = rewrite_csp(texts, origin or app.proxy_origin(), app.fresh_nonce())
    app.count_csp(counts)
    out_headers, k = [], 0
    for lst in header_lists:
        vals = new[k:k + len(lst)]
        k += len(lst)
        if frame_relax:
            vals = [relax_frame_ancestors(v)[0] for v in vals]
        out_headers.append(",".join(vals))
    new_meta = new[k:]
    buf = head
    for (cs, ce, old, q), nv in sorted(zip(metas, new_meta), key=lambda x: -x[0][0]):
        if nv != old:
            enc = nv.replace("&", "&amp;").replace(q, "&quot;" if q == '"' else "&#39;")
            buf = buf[:cs] + enc.encode("latin-1", "replace") + buf[ce:]
    return buf, overlay_tag(nonce, app), out_headers


# --- Events: validation ------------------------------------------------------------

class HttpError(Exception):
    def __init__(self, status, code, message, **extra):
        super().__init__(message)
        self.status, self.code, self.message, self.extra = status, code, message, extra


def bad(message):
    return HttpError(400, "invalid_event", message)


def want_str(v, name, limit, nullable=False, required=True):
    if v is None and (nullable or not required):
        return
    if not isinstance(v, str):
        raise bad(f"{name} must be a string")
    if len(v) > limit:
        raise bad(f"{name} is longer than {limit} characters")


def want_int(v, name, lo=None, hi=None):
    if not isinstance(v, int) or isinstance(v, bool):
        raise bad(f"{name} must be an integer")
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        raise bad(f"{name} must be between {lo} and {hi}")


def want_enum(v, name, options):
    if v not in options:
        raise bad(f"{name} must be one of: " + ", ".join(options))


PICK_KEYS = {"id", "text", "tokens", "selection", "target", "element", "neighbors", "page",
             "fit", "place"}


def check_pick_obj(p):
    if not isinstance(p, dict):
        raise bad("pick must be an object")
    unknown = set(p) - PICK_KEYS
    if unknown:
        raise bad("unknown field in pick: " + ", ".join(sorted(unknown)))
    sel = p.get("selection")
    # a selection inside a long block is allowed: the block may pass 4000 characters as
    # long as the selected part does not (the overlay refuses the rest)
    want_str(p.get("text"), "pick.text", LIMIT_EVENT if isinstance(sel, dict) else 4000)
    want_str(p.get("id"), "pick.id", 40, required=False)
    for k, typ in (("tokens", dict), ("selection", dict), ("element", dict), ("page", dict),
                   ("place", dict)):
        if p.get(k) is not None and not isinstance(p[k], typ):
            raise bad(f"pick.{k} must be an object or null")
    want_str(p.get("target"), "pick.target", 20, required=False)
    if p.get("target") not in (None, "text", "aria-label", "title", "alt", "placeholder"):
        raise bad("pick.target must be text, aria-label, title, alt or placeholder")
    nb = p.get("neighbors")
    if nb is not None:
        if not isinstance(nb, list) or len(nb) > 6:
            raise bad("pick.neighbors must be a list of at most 6")
        for n in nb:
            if not isinstance(n, dict):
                raise bad("each neighbor must be an object")
            want_str(n.get("text"), "neighbor.text", 200)
    if sel is not None:
        want_int(sel.get("start"), "selection.start", 0)
        want_int(sel.get("end"), "selection.end", 0)
        if not sel["start"] < sel["end"] <= len(p["text"]) or sel["end"] - sel["start"] > 4000:
            raise bad("pick.selection must be a span of 1 to 4000 characters inside pick.text")


def pick_ref(v):
    if isinstance(v, dict) and isinstance(v.get("id"), str):
        return v["id"]
    if isinstance(v, str) and v:
        return v
    raise bad("pick must be a pick id or a pick object with an id")


EVENT_FIELDS = {
    "ask": {"pick", "mode", "prompt", "count", "replace"},
    "refine": {"pick", "variant", "prompt"},
    "outcome": {"pick", "choice", "variant", "text", "instruction", "reason", "fit"},
    "use": {"pick", "variant", "text", "related", "revert"},
    "teach": {"pick"},
    "place": {"pick", "candidate"},
    "approve": {"proposal", "digest"},
    "decline": {"proposal"},
    "verified": {"proposal", "shown", "seen", "how", "reason"},
    "record": {"trial", "digest", "drop"},
    "discard-trial": {"trial"},
    "margin": {"hit", "choice"},
    "candidates": {"items"},
    "trait": {"heading", "action", "note"},
    "samples": {"blocks", "ai_free"},
    "cancel": {"pick"},
    "end": set(),
}
WAITING = ("asked", "writing", "refining")
# a bench holds up to 4 rows, but each blend comes back as one more row numbered after
# the existing ones, so variant numbers can pass 4; check_phase checks the row exists
MAX_ROW = 99


def check_shape(ev):
    """Types and limits; raises 400. Returns the event type."""
    if not isinstance(ev, dict):
        raise bad("the event must be a JSON object")
    t = ev.get("type")
    if t not in EVENT_FIELDS:
        raise bad(f"unknown event type: {t!r}")
    unknown = set(ev) - EVENT_FIELDS[t] - {"type"}
    if unknown:
        raise bad(f"unknown field in {t}: " + ", ".join(sorted(unknown)))
    if t == "ask":
        check_pick_obj(ev.get("pick"))
        want_enum(ev.get("mode"), "mode", ("rewrite", "bench"))
        want_str(ev.get("prompt", ""), "prompt", 500)
        want_int(ev.get("count"), "count")
        if ev["mode"] == "rewrite" and ev["count"] != 1 or \
                ev["mode"] == "bench" and ev["count"] not in (3, 4):
            raise bad("count is 1 for rewrite and 3 or 4 for bench")
        if ev["mode"] == "rewrite" and not (ev.get("prompt") or "").strip():
            raise bad("a rewrite needs a prompt")
        if "replace" in ev and not isinstance(ev["replace"], bool):
            raise bad("replace must be true or false")
    elif t in ("refine", "outcome", "use", "teach", "place", "cancel"):
        pick_ref(ev.get("pick"))
        if t == "refine":
            want_int(ev.get("variant"), "variant", 1, MAX_ROW)
            want_str(ev.get("prompt"), "prompt", 500)
        elif t == "outcome":
            want_enum(ev.get("choice"), "choice", ("variant", "current", "edited", "blend",
                                                   "reject"))
            if ev["choice"] in ("variant", "edited"):
                want_int(ev.get("variant"), "variant", 1, MAX_ROW)
            if ev["choice"] == "edited":
                want_str(ev.get("text"), "text", 4000)
            if ev["choice"] == "blend":
                want_str(ev.get("instruction"), "instruction", 500)
            if ev["choice"] == "reject":
                want_str(ev.get("reason", ""), "reason", 500)
            for k in ("text", "instruction", "reason"):
                if k in ev:
                    want_str(ev[k], k, 4000 if k == "text" else 500, nullable=True)
        elif t == "use":
            given = [k for k in ("variant", "text", "related", "revert") if ev.get(k) is not None]
            if len(given) != 1:
                raise bad("use takes exactly one of variant, text, related or revert")
            if "variant" in given:
                want_int(ev["variant"], "variant", 1, MAX_ROW)
            else:
                want_str(ev[given[0]], given[0], 4000)
        elif t == "place":
            want_int(ev.get("candidate"), "candidate", 0, 1000)
    elif t in ("approve", "decline", "verified"):
        want_str(ev.get("proposal"), "proposal", 40)
        if t == "approve":
            want_str(ev.get("digest"), "digest", 128)
        if t == "verified":
            if not isinstance(ev.get("shown"), bool):
                raise bad("shown must be true or false")
            want_str(ev.get("seen"), "seen", 4000, nullable=True)
            want_enum(ev.get("how"), "how", ("hot-reload", "reload", "later"))
            want_str(ev.get("reason", ""), "reason", 300, nullable=True)
    elif t in ("record", "discard-trial"):
        want_str(ev.get("trial"), "trial", 40)
        if t == "record":
            want_str(ev.get("digest"), "digest", 128)
            drop = ev.get("drop")
            if not isinstance(drop, list) or not all(isinstance(d, int) and not isinstance(d, bool)
                                                     for d in drop):
                raise bad("drop must be a list of item numbers")
    elif t == "margin":
        want_str(ev.get("hit"), "hit", 40)
        want_enum(ev.get("choice"), "choice", ("fix", "keep-once", "allow-rule", "keep-phrase",
                                               "ask-exception"))
    elif t == "candidates":
        items = ev.get("items")
        if not isinstance(items, list) or len(items) > 200:
            raise bad("items must be a list")
        for it in items:
            if not isinstance(it, dict) or set(it) - {"id", "action", "text"}:
                raise bad("each item is {id, action, text?}")
            want_str(it.get("id"), "item.id", 40)
            want_enum(it.get("action"), "item.action", ("confirm", "edit", "drop"))
            want_str(it.get("text"), "item.text", 1000, required=it["action"] == "edit")
    elif t == "trait":
        want_str(ev.get("heading"), "heading", 300)
        want_enum(ev.get("action"), "action", ("doubt",))
        want_str(ev.get("note", ""), "note", 500, nullable=True)
    elif t == "samples":
        blocks = ev.get("blocks")
        if not isinstance(blocks, list) or not blocks or len(blocks) > 40:
            raise bad("blocks must be a list of 1 to 40")
        for b in blocks:
            if not isinstance(b, dict) or set(b) - {"text", "url", "place"}:
                raise bad("each block is {text, url, place}")
            want_str(b.get("text"), "block.text", 4000)
            want_str(b.get("url"), "block.url", 2000, nullable=True)
            if b.get("place") is not None and not isinstance(b["place"], (dict, str)):
                raise bad("block.place must be an object, a string or null")
        if ev.get("ai_free") is not True:
            raise bad("samples need ai_free: true (the user wrote them without AI help)")
    return t


# --- Application state -------------------------------------------------------------

BROWSER_MESSAGES = {"taken", "bench", "say", "places", "proposal", "applied", "trial", "written",
                    "voice-candidates", "ended", "source-changed"}
PROPOSAL_FOR_BROWSER = ("proposal", "pick", "file", "line", "diff", "digest", "warnings",
                        "related", "related_beyond", "phase", "verification", "expect")


class Feed:
    def __init__(self):
        self.q = queue.Queue()


class App:
    def __init__(self, state_dir, timing=None, in_process=False):
        self.in_process = in_process
        self.state_dir = os.path.abspath(state_dir)
        self.timing = timing or load_timing()
        self.lock = threading.RLock()
        self.cond = threading.Condition(self.lock)
        cfg = read_json(os.path.join(self.state_dir, "session.json"))
        if not cfg:
            raise SystemExit(f"no session.json in {self.state_dir}")
        self.cfg = cfg
        self.root = cfg["root"]
        self.session_id = cfg["session"]
        self.mode = cfg["mode"]
        self.narrow = int(cfg.get("narrow", 375))
        self.medium = cfg.get("medium", "docs")
        self.upstream = Upstream(cfg["upstream"]) if self.mode == "proxy" else None
        self.static_root = os.path.realpath(cfg["static_root"]) if self.mode == "static" else None
        self.page_token = secrets.token_urlsafe(32)
        self.agent_token = secrets.token_urlsafe(32)
        self.feeds = set()
        self.seq = 0
        self.picks, self.proposals, self.trials = {}, {}, {}
        self.hits, self.keep_once = {}, []
        self.voice_candidates = None
        self.events = []
        self.delivered = set()
        self.cursor = 0
        self.ended = None
        self.closing = False
        self.counters = {"documents": 0, "overlay_connections": 0, "requests": 0}
        self.csp_counts = collections.Counter()
        self.not_rewritten = collections.Counter()
        self.corrupt = 0
        self.ids = {"p": 0, "x": 0, "t": 0, "h": 0}
        self.takes_open = 0
        self.last_take = None
        self.last_request = time.monotonic()
        self.served = {}
        self.profile = {"exists": False}
        self.httpd = None
        self.port = None
        self.log_file = None
        self._last_presence = None

    # -- lifecycle

    def start(self):
        os.makedirs(os.path.join(self.state_dir, "proposals"), exist_ok=True)
        self.replay()
        self.log_file = open(os.path.join(self.state_dir, "log.jsonl"), "a", encoding="utf-8")
        os.chmod(os.path.join(self.state_dir, "log.jsonl"), 0o600)
        port = int(self.cfg.get("port") or 0)
        try:
            self.httpd = Server(("127.0.0.1", port), Handler)
        except OSError:
            if self.cfg.get("port_strict"):
                raise
            self.httpd = Server(("127.0.0.1", 0), Handler)
        self.httpd.app = self
        self.port = self.httpd.server_address[1]
        self.refresh_profile()
        cfg = read_json(os.path.join(self.state_dir, "session.json")) or self.cfg
        cfg.update({"pid": None if self.in_process else os.getpid(), "port": self.port, "page_token": self.page_token,
                    "agent_token": self.agent_token, "ready": True,
                    "server_started": now_iso()})
        cfg.pop("port_strict", None)
        write_json_atomic(os.path.join(self.state_dir, "session.json"), cfg)
        for target in (self.ticker, self.static_poller):
            threading.Thread(target=target, daemon=True).start()
        return self

    def serve_forever(self):
        try:
            self.httpd.serve_forever(poll_interval=0.2)
        finally:
            self.httpd.server_close()
            if self.log_file:
                self.log_file.close()

    def stop(self, reason="closed"):
        self.shutdown(reason)
        self.httpd.shutdown()

    def shutdown(self, reason, abandon=True):
        with self.lock:
            if self.closing:
                return
            for pid, p in list(self.proposals.items()):
                if abandon and p["phase"] in ("proposed", "approved"):
                    self.record("phase", what="proposal", id=pid, phase="abandoned")
            for tid, t in list(self.trials.items()):
                if abandon and t["phase"] in ("shown", "approved", "rebuild"):
                    self.record("phase", what="trial", id=tid, phase="abandoned")
            self.post_message({"type": "ended", "reason": reason})
            self.closing = True
            for f in list(self.feeds):
                f.q.put(None)
            self.cond.notify_all()

    def touch(self):
        self.last_request = time.monotonic()

    def error(self, text):
        try:
            with open(os.path.join(self.state_dir, "server.log"), "a", encoding="utf-8") as f:
                f.write(f"{now_iso()} {text}\n")
        except OSError:
            pass

    def ticker(self):
        while not self.closing:
            time.sleep(min(self.timing["keepalive"], 1.0))
            if time.monotonic() - self.last_request > self.timing["idle_exit"]:
                self.error("no request for the idle limit; stopping")
                self.shutdown("idle", abandon=False)
                threading.Thread(target=self.httpd.shutdown, daemon=True).start()
                return
            with self.lock:
                p = self.presence()
                if p != self._last_presence:
                    self._last_presence = p
                    self.broadcast_state()

    def static_poller(self):
        while not self.closing:
            time.sleep(self.timing["poll"])
            if self.mode != "static":
                continue
            cutoff = time.monotonic() - 600
            for full, info in list(self.served.items()):
                if info["served"] < cutoff:
                    self.served.pop(full, None)
                    continue
                try:
                    m = os.stat(full).st_mtime_ns
                except OSError:
                    continue
                if m != info["mtime"]:
                    info["mtime"] = m
                    with self.lock:
                        self.post_message({"type": "source-changed", "path": info["path"]})

    def refresh_profile(self):
        data = source.voice_show(self.root)
        summary = {"exists": bool(data.get("exists"))}
        if data.get("exists"):
            summary.update({"problems": data.get("problems", []),
                            "traits": len(data.get("traits", [])),
                            "rejected_directions": [{"direction": r["direction"], "date": r["date"]}
                                                    for r in data.get("rejected_directions", [])]})
        with self.lock:
            self.profile = summary

    # -- origins

    def proxy_origin(self, host=None):
        return f"http://{host or f'localhost:{self.port}'}"

    def upstream_origin(self):
        return self.upstream.origin if self.upstream else ""

    def fresh_nonce(self):
        return base64.b64encode(secrets.token_bytes(16)).decode("ascii")

    def count_csp(self, counts):
        with self.lock:
            self.csp_counts.update(counts)

    # -- log and state

    def replay(self):
        path = os.path.join(self.state_dir, "log.jsonl")
        if not os.path.exists(path):
            return
        with open(path, encoding="utf-8", errors="replace") as f:
            for raw in f:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    entry = json.loads(raw)
                    if not isinstance(entry, dict) or not isinstance(entry.get("seq"), int):
                        raise ValueError("no seq")
                    self.apply(entry)
                    self.seq = max(self.seq, entry["seq"])
                except Exception:  # a corrupt line is skipped and counted
                    self.corrupt += 1
        self.cursor = max(self.cursor, int(self.cfg.get("cursor") or 0))
        self.ended = None  # a restarted server serves the session again

    def record(self, kind, **fields):
        """Append one log entry and apply it. Caller holds the lock."""
        self.seq += 1
        entry = dict({"seq": self.seq, "at": now_iso(), "kind": kind}, **fields)
        if self.log_file:
            self.log_file.write(json.dumps(entry, ensure_ascii=False) + "\n")
            self.log_file.flush()
        self.apply(entry)
        xid = (entry.get("event") or entry.get("message") or {}).get("proposal") \
            if kind in ("event", "message") else entry.get("id") if entry.get("what") == "proposal" \
            else None
        if isinstance(xid, str) and xid in self.proposals and self.log_file:
            write_json_atomic(os.path.join(self.state_dir, "proposals", f"{xid}.json"),
                              self.proposals[xid])
        return entry

    def bump(self, prefix, ident):
        m = re.match(rf"^{prefix}(\d+)$", ident or "")
        if m:
            self.ids[prefix] = max(self.ids[prefix], int(m.group(1)))

    def new_id(self, prefix):
        self.ids[prefix] += 1
        return f"{prefix}{self.ids[prefix]}"

    def apply(self, entry):
        kind = entry["kind"]
        if kind == "event":
            ev = entry["event"]
            self.events.append(ev)
            self.apply_event(ev)
        elif kind == "message":
            self.apply_message(entry["message"])
        elif kind == "delivered":
            self.delivered.add(entry["of"])
        elif kind == "ack":
            self.cursor = max(self.cursor, entry["after"])
        elif kind == "phase":
            table = {"proposal": self.proposals, "trial": self.trials, "pick": self.picks}
            obj = table[entry["what"]].get(entry["id"])
            if obj is not None:
                obj["phase"] = entry["phase"]
        elif kind == "scan":
            self.hits = entry["hits"]
            for h in self.hits:
                self.bump("h", h)
        elif kind == "keep":
            self.keep_once.append(entry["item"])

    def apply_event(self, ev):
        t = ev["type"]
        pid = ev.get("pick") if isinstance(ev.get("pick"), str) else None
        pk = self.picks.get(pid) if pid else None
        if t == "ask":
            p = ev["pick_obj"]
            pid = p["id"]
            self.bump("p", pid)
            for old in ev.get("replaced", []):
                if old in self.picks:
                    self.picks[old]["phase"] = "cancelled"
            prev = self.picks.get(pid, {})
            self.picks[pid] = {"id": pid, "phase": "asked", "pick": p, "mode": ev["mode"],
                               "prompt": ev.get("prompt", ""), "count": ev["count"],
                               "bench": prev.get("bench"), "medium": prev.get("medium"),
                               "outcome": prev.get("outcome"),
                               "candidates": ((p.get("place") or {}).get("candidates")
                                              or prev.get("candidates")),
                               "chosen": prev.get("chosen"), "asked_seq": ev["seq"]}
        elif pk is None:
            pass
        elif t == "refine":
            if pk["phase"] in ("bench", "decided"):
                pk["phase"] = "refining"
                pk["refine"] = ev["variant"]
        elif t == "outcome":
            if pk["phase"] in ("bench", "decided"):
                pk["phase"] = "decided"
                pk["outcome"] = {k: ev.get(k) for k in ("choice", "variant", "text",
                                                        "instruction", "reason", "fit")}
        elif t == "place":
            pk["chosen"] = ev["candidate"]
        elif t == "cancel":
            pk["phase"] = "cancelled"
        if t == "approve" and ev["proposal"] in self.proposals:
            p = self.proposals[ev["proposal"]]
            p["phase"] = "approved"
            p["approved_digest"] = ev["digest"]
        elif t == "decline" and ev["proposal"] in self.proposals:
            self.proposals[ev["proposal"]]["phase"] = "declined"
        elif t == "verified" and ev["proposal"] in self.proposals:
            p = self.proposals[ev["proposal"]]
            if p["phase"] in ("applied", "not-shown"):
                p["phase"] = "verified" if ev["shown"] else "not-shown"
                p["verification"] = {k: ev.get(k) for k in ("shown", "seen", "how", "reason")}
        elif t == "record" and ev["trial"] in self.trials:
            tr = self.trials[ev["trial"]]
            tr["phase"] = "approved" if not ev["drop"] else "rebuild"
            tr["approved_digest"] = ev["digest"] if not ev["drop"] else None
            tr["drop"] = ev["drop"]
        elif t == "discard-trial" and ev["trial"] in self.trials:
            self.trials[ev["trial"]]["phase"] = "discarded"
        elif t == "margin" and ev["choice"] == "keep-once":
            h = self.hits.get(ev["hit"])
            if h:
                self.keep_once.append({"hit": ev["hit"], "rule": h["rule"], "match": h["match"],
                                       "block_norm": h.get("block_norm"), "note": None})
        elif t == "candidates" and self.voice_candidates:
            # answered: the snapshot stops offering them, so a reload does not show them
            # again; info keeps them, since the agent builds the trial from them
            self.voice_candidates = dict(self.voice_candidates, answered=ev["seq"])
        elif t == "end":
            self.ended = "ended from the page"

    def apply_message(self, msg):
        t = msg["type"]
        pk = self.picks.get(msg.get("pick")) if isinstance(msg.get("pick"), str) else None
        if t == "taken" and pk and pk["phase"] == "asked":
            pk["phase"] = "writing"
        elif t == "bench" and pk:
            pk["bench"] = msg["rows"]
            pk["medium"] = msg.get("medium")
            pk["phase"] = "bench"
        elif t == "say" and pk and msg.get("level") == "problem":
            if pk["phase"] in ("asked", "writing"):
                pk["phase"] = "located"
            elif pk["phase"] == "refining":
                pk["phase"] = "bench"
        elif t == "places" and pk:
            pk["candidates"] = msg.get("candidates")
        elif t == "proposal":
            rec = dict(msg)
            rec["phase"] = "proposed"
            self.proposals[msg["proposal"]] = rec
            self.bump("x", msg["proposal"])
        elif t == "applied" and msg.get("proposal") in self.proposals:
            self.proposals[msg["proposal"]]["phase"] = "applied"
        elif t == "trial":
            for other in self.trials.values():
                if other["phase"] == "rebuild" and other.get("pick") == msg.get("pick"):
                    other["phase"] = "discarded"
            rec = dict(msg)
            rec["phase"] = "shown"
            self.trials[msg["trial"]] = rec
            self.bump("t", msg["trial"])
        elif t == "written" and msg.get("trial") in self.trials:
            self.trials[msg["trial"]]["phase"] = "written"
        elif t == "voice-candidates":
            self.voice_candidates = msg
        elif t == "ended":
            self.ended = msg.get("reason") or "closed"
        elif t == "retarget":
            self.upstream = Upstream(msg["upstream"])
        if t == "say" and msg.get("keep_hit"):
            h = self.hits.get(msg["keep_hit"])
            if h:
                self.keep_once.append({"hit": msg["keep_hit"], "rule": h["rule"],
                                       "match": h["match"], "block_norm": h.get("block_norm"),
                                       "note": "shows on every scan"})

    # -- broadcasting

    def post_message(self, msg):
        """Log an agent-to-browser message and send it to every tab. Lock held."""
        entry = self.record("message", message=msg)
        out = dict(msg, seq=entry["seq"], at=entry["at"])
        if msg["type"] == "proposal":
            out = {k: out.get(k) for k in PROPOSAL_FOR_BROWSER + ("seq", "at", "type")
                   if k in out or k in ("type",)}
            out["type"] = "proposal"
        if msg["type"] in BROWSER_MESSAGES:
            frame = "event: message\ndata: " + json.dumps(out, ensure_ascii=False) + "\n\n"
            for f in list(self.feeds):
                f.q.put(frame)
        self.broadcast_state()
        self.cond.notify_all()
        return entry

    def broadcast_state(self):
        frame = "event: state\ndata: " + json.dumps(self.snapshot(), ensure_ascii=False) + "\n\n"
        for f in list(self.feeds):
            f.q.put(frame)

    def presence(self):
        now = time.monotonic()
        if self.takes_open:
            return "listening"
        if self.last_take is None:
            return "away"
        status, at = self.last_take
        if status == "event":
            return "busy" if now - at < self.timing["busy"] else "away"
        return "listening" if now - at < self.timing["quiet_away"] else "away"

    def snapshot(self):
        picks = {}
        for pid, p in self.picks.items():
            # the overlay re-adopts a pick after a reload from `pick` (the object as it
            # sent it) and `bench` ({medium, rows}, already merged by the server)
            bench = p.get("bench")
            picks[pid] = {"id": pid, "phase": p["phase"], "pick": p["pick"],
                          "text": p["pick"].get("text"),
                          "mode": p["mode"], "count": p["count"], "prompt": p.get("prompt"),
                          "bench": {"medium": p.get("medium"), "rows": bench}
                          if bench is not None else None, "medium": p.get("medium"),
                          "outcome": p.get("outcome"), "candidates": p.get("candidates"),
                          "chosen": p.get("chosen")}
        props = {}
        for xid, x in self.proposals.items():
            props[xid] = {k: x.get(k) for k in PROPOSAL_FOR_BROWSER}
            props[xid]["verified"] = x.get("verification")
        trials = {tid: {k: t.get(k) for k in ("trial", "pick", "diff", "digest", "items", "phase",
                                              "drop")}
                  for tid, t in self.trials.items()}
        return {"session": self.session_id, "seq": self.seq, "presence": self.presence(),
                "browsers": len(self.feeds), "mode": self.mode,
                "upstream": self.upstream_origin(), "narrow": self.narrow, "medium": self.medium,
                "picks": picks, "proposals": props, "trials": trials,
                "hits": sorted(self.hits), "keep_once": self.keep_once,
                "candidates": None if not self.voice_candidates
                or self.voice_candidates.get("answered") else self.voice_candidates,
                "profile": self.profile, "ended": self.ended}

    def overview(self, after=None):
        with self.lock:
            cur = max(self.cursor, after or 0)
            queue_len = sum(1 for e in self.events if e["seq"] > cur and self.deliverable(e))
            return json.loads(json.dumps({"session": self.session_id, "mode": self.mode, "port": self.port,
                    "upstream": self.upstream.url if self.upstream else None,
                    "root": self.static_root, "presence": self.presence(),
                    "browsers": len(self.feeds),
                    "requests_proxied": self.counters["requests"],
                    "documents_rewritten": self.counters["documents"],
                    "overlay_connections": self.counters["overlay_connections"],
                    "csp_rewrites": dict(self.csp_counts),
                    "html_not_rewritten": dict(self.not_rewritten),
                    "picks": self.picks, "proposals": self.proposals, "trials": self.trials,
                    "hits": self.hits, "keep_once": self.keep_once,
                    "candidates": self.voice_candidates, "queue": queue_len,
                    "cursor": cur, "seq": self.seq, "corrupt_lines": self.corrupt,
                    "ended": self.ended, "profile": self.profile, "narrow": self.narrow,
                    "medium": self.medium}, ensure_ascii=False))

    # -- browser events

    def handle_event(self, ev):
        check_shape(ev)
        with self.lock:
            if self.closing:
                raise HttpError(409, "phase", "the session has ended")
            ev = self.check_phase(dict(ev))
            ev["seq"] = self.seq + 1
            ev["at"] = now_iso()
            entry = self.record("event", event=ev)
            self.broadcast_state()
            self.cond.notify_all()
            out = {"ok": True, "seq": entry["seq"]}
            if ev["type"] == "ask":
                out["pick"] = ev["pick"]
            return out

    def pick_or_409(self, ev):
        pid = pick_ref(ev.get("pick"))
        ev["pick"] = pid
        p = self.picks.get(pid)
        if p is None:
            raise HttpError(409, "phase", f"no pick {pid}")
        return p

    def check_phase(self, ev):
        t = ev["type"]
        if t == "ask":
            p = ev["pick"]
            pid = p.get("id")
            if not pid or not re.match(r"^p\d+$", pid) or (pid not in self.picks and
                                                           int(pid[1:]) <= 0):
                pid = self.new_id("p")
            p = dict(p, id=pid)
            waiting = [x for x, v in self.picks.items() if v["phase"] in WAITING]
            if waiting and not ev.get("replace"):
                raise HttpError(409, "busy", f"pick {waiting[0]} is still waiting for its "
                                             "options; replace it or cancel it first")
            ev["replaced"] = waiting
            ev["pick_obj"] = p
            ev["pick"] = pid
            return ev
        if t in ("refine", "outcome", "use", "teach", "place", "cancel"):
            p = self.pick_or_409(ev)
            ph = p["phase"]
            if t == "refine":
                if ph == "cancelled":
                    return ev
                if ph not in ("bench", "decided"):
                    raise HttpError(409, "phase", f"pick {p['id']} is {ph}; refine needs a bench")
                if not any(r["n"] == ev["variant"] for r in p.get("bench") or []):
                    raise HttpError(409, "phase", f"pick {p['id']} has no row {ev['variant']}")
            elif t == "outcome":
                if ph not in ("bench", "decided", "cancelled"):
                    raise HttpError(409, "phase", f"pick {p['id']} is {ph}; there is no bench "
                                                  "to decide on")
                if ev["choice"] in ("variant", "edited") and ph != "cancelled" and \
                        not any(r["n"] == ev["variant"] for r in p.get("bench") or []):
                    raise HttpError(409, "phase", f"pick {p['id']} has no row {ev['variant']}")
            elif t == "use":
                if ev.get("revert"):
                    x = self.proposals.get(ev["revert"])
                    if not x or x["phase"] not in ("applied", "verified", "not-shown"):
                        raise HttpError(409, "phase", f"{ev['revert']} has not been written")
                elif ev.get("related"):
                    if not any(r.get("id") == ev["related"] for x in self.proposals.values()
                               for r in x.get("related") or []):
                        raise HttpError(409, "phase", f"no related copy {ev['related']}")
                elif ev.get("variant") is not None:
                    if not any(r["n"] == ev["variant"] for r in p.get("bench") or []):
                        raise HttpError(409, "phase", f"pick {p['id']} has no row "
                                                      f"{ev['variant']}")
                if ph in WAITING:
                    raise HttpError(409, "phase", f"pick {p['id']} is {ph}")
            elif t == "teach" and ph not in ("decided",):
                raise HttpError(409, "phase", f"pick {p['id']} is {ph}; teach needs a decision")
            elif t == "place":
                cands = p.get("candidates") or []
                if ev["candidate"] >= len(cands):
                    raise HttpError(409, "phase", f"pick {p['id']} has no candidate "
                                                  f"{ev['candidate']}")
            elif t == "cancel" and ph == "cancelled":
                raise HttpError(409, "phase", f"pick {p['id']} is already cancelled")
            return ev
        if t in ("approve", "decline", "verified"):
            x = self.proposals.get(ev["proposal"])
            if x is None:
                raise HttpError(409, "phase", f"no proposal {ev['proposal']}")
            if t == "approve":
                if x["phase"] != "proposed":
                    raise HttpError(409, "phase", f"{ev['proposal']} is {x['phase']}")
                if not hmac.compare_digest(ev["digest"], x["digest"]):
                    raise HttpError(409, "changed", f"{ev['proposal']} changed since it was "
                                                    "shown; look at the new diff")
            elif t == "decline" and x["phase"] not in ("proposed", "stale"):
                raise HttpError(409, "phase", f"{ev['proposal']} is {x['phase']}")
            elif t == "verified":
                if x["phase"] not in ("applied", "not-shown", "verified"):
                    raise HttpError(409, "phase", f"{ev['proposal']} is {x['phase']}")
                if x["phase"] == "verified":
                    ev["log_only"] = True
            return ev
        if t in ("record", "discard-trial"):
            tr = self.trials.get(ev["trial"])
            if tr is None:
                raise HttpError(409, "phase", f"no trial {ev['trial']}")
            if tr["phase"] != "shown":
                raise HttpError(409, "phase", f"{ev['trial']} is {tr['phase']}")
            if t == "record" and not hmac.compare_digest(ev["digest"], tr["digest"]):
                raise HttpError(409, "changed", f"{ev['trial']} changed since it was shown")
            if t == "record" and ev["drop"]:
                # the user leaves out whole items (one voice.py call each), never single lines
                n = len(tr.get("items") or [])
                if len(set(ev["drop"])) != len(ev["drop"]) or not all(1 <= d <= n for d in ev["drop"]):
                    raise HttpError(400, "invalid_event", f"drop holds item numbers 1 to {n}, "
                                                          "each once")
                if len(ev["drop"]) == n:
                    raise HttpError(409, "phase", "every item is left out: send discard-trial "
                                                  "to write nothing")
            return ev
        if t == "margin":
            h = self.hits.get(ev["hit"])
            if h is None:
                raise HttpError(409, "phase", f"no hit {ev['hit']} in the last scan")
            if h["severity"] == "DEBRIS" and ev["choice"] in ("allow-rule", "keep-phrase"):
                raise HttpError(409, "debris_fix_only", "DEBRIS can only be fixed; it can never "
                                                        "be allowed or kept always")
            if ev["choice"] == "keep-once":
                ev["log_only"] = True
            ev["rule"] = h["rule"]
            ev["severity"] = h["severity"]
            ev["match"] = h["match"]
            return ev
        return ev

    def deliverable(self, ev):
        return not ev.get("log_only")

    # -- agent

    def take(self, after, wait):
        deadline = time.monotonic() + wait
        with self.cond:
            if after > self.cursor:
                self.record("ack", after=after)
            self.takes_open += 1
            self.broadcast_state()
            try:
                while True:
                    if self.closing:
                        return {"status": "closed", "reason": self.ended or "closed"}
                    nxt = next((e for e in self.events if e["seq"] > after and self.deliverable(e)),
                               None)
                    if nxt is not None:
                        repeat = nxt["seq"] in self.delivered
                        if not repeat:
                            self.record("delivered", of=nxt["seq"])
                        out = dict(nxt)
                        out.pop("pick_obj", None)
                        out.pop("replaced", None)
                        if nxt["type"] == "ask":
                            out["pick"] = self.picks.get(nxt["pick"], {}).get("pick", nxt["pick"])
                        moot = self.moot(nxt)
                        if moot:
                            out["moot"] = moot
                        if not repeat and not moot and nxt["type"] in ("ask", "refine", "use",
                                                                       "teach"):
                            self.post_message({"type": "taken", "pick": nxt.get("pick"),
                                               "event": nxt["seq"]})
                        pending = sum(1 for e in self.events if e["seq"] > nxt["seq"]
                                      and self.deliverable(e))
                        self.last_take = ("event", time.monotonic())
                        return {"status": "event", "event": out, "repeat": repeat,
                                "pending": pending, "browsers": len(self.feeds)}
                    if self.ended:
                        return {"status": "closed", "reason": self.ended}
                    left = deadline - time.monotonic()
                    if left <= 0:
                        self.last_take = ("quiet", time.monotonic())
                        return {"status": "quiet", "browsers": len(self.feeds), "pending": 0}
                    self.cond.wait(min(left, 1.0))
            finally:
                self.takes_open -= 1
                self.broadcast_state()

    def moot(self, ev):
        pid = ev.get("pick") if isinstance(ev.get("pick"), str) else None
        p = self.picks.get(pid) if pid else None
        if p and p["phase"] == "cancelled" and ev["type"] != "cancel":
            return "pick cancelled"
        if ev["type"] == "record":
            tr = self.trials.get(ev["trial"])
            if tr and tr["phase"] in ("discarded", "written", "abandoned") and not ev["drop"]:
                return f"trial {tr['phase']}"
        return None

    def handle_agent_post(self, msg):
        if not isinstance(msg, dict) or not isinstance(msg.get("type"), str):
            raise HttpError(400, "invalid_message", "a message is a JSON object with a type")
        t = msg["type"]
        with self.lock:
            if self.closing:
                raise HttpError(409, "phase", "the session has ended")
            if t == "cli":
                self.record("cli", command=str(msg.get("command", ""))[:200],
                            exit=msg.get("exit"))
                return {"ok": True}
            if t == "stale":
                x = self.proposals.get(msg.get("proposal"))
                if not x:
                    raise HttpError(409, "phase", "no such proposal")
                self.record("phase", what="proposal", id=msg["proposal"], phase="stale")
                self.broadcast_state()
                return {"ok": True}
            if t == "retarget":
                Upstream(msg["upstream"])
                self.cfg["upstream"] = msg["upstream"]
                cfgp = os.path.join(self.state_dir, "session.json")
                cfg = read_json(cfgp) or {}
                cfg["upstream"] = msg["upstream"]
                write_json_atomic(cfgp, cfg)
                self.record("message", message={"type": "retarget", "upstream": msg["upstream"]})
                return {"ok": True}
            ids = {}
            pk = self.picks.get(msg.get("pick")) if isinstance(msg.get("pick"), str) else None
            if t == "bench":
                if not pk:
                    raise HttpError(409, "phase", f"no pick {msg.get('pick')}")
                mode = msg.get("mode")
                ok = {"full": ("writing",), "refine": ("refining",), "append": ("decided",)}
                if pk["phase"] not in ok.get(mode, ()):
                    raise HttpError(409, "phase", f"pick {pk['id']} is {pk['phase']}")
                rows = msg.get("rows") or []
                if mode != "full":
                    msg = dict(msg, changed_rows=rows)
                    cur = {r["n"]: r for r in pk.get("bench") or []}
                    for r in rows:
                        cur[r["n"]] = r
                    msg["rows"] = [cur[n] for n in sorted(cur)]
            elif t == "say":
                text = msg.get("text")
                if not isinstance(text, str) or not text or len(text) > 500:
                    raise HttpError(400, "invalid_message", "say text is 1 to 500 characters")
                if msg.get("pick") is not None and not pk:
                    raise HttpError(409, "phase", f"no pick {msg.get('pick')}")
                if msg.get("keep_hit") and msg["keep_hit"] not in self.hits:
                    raise HttpError(409, "phase", f"no hit {msg['keep_hit']}")
            elif t == "places":
                if not pk:
                    raise HttpError(409, "phase", f"no pick {msg.get('pick')}")
            elif t == "proposal":
                if msg.get("pick") is not None and not pk:
                    raise HttpError(409, "phase", f"no pick {msg.get('pick')}")
                xid = self.new_id("x")
                msg = dict(msg, proposal=xid)
                for item in msg.get("related") or []:
                    item["id"] = f"{xid}.{item.get('id', '')}"
                ids["proposal"] = xid
            elif t == "applied":
                x = self.proposals.get(msg.get("proposal"))
                if not x or x["phase"] != "approved":
                    raise HttpError(409, "phase", f"{msg.get('proposal')} is not approved")
            elif t == "trial":
                tid = self.new_id("t")
                msg = dict(msg, trial=tid)
                ids["trial"] = tid
            elif t == "written":
                tr = self.trials.get(msg.get("trial"))
                if not tr or tr["phase"] != "approved":
                    raise HttpError(409, "phase", f"{msg.get('trial')} is not approved")
            elif t == "voice-candidates":
                pass
            else:
                raise HttpError(400, "invalid_message", f"unknown message type {t!r}")
            entry = self.post_message(msg)
        if t == "written":
            self.refresh_profile()
            with self.lock:
                self.broadcast_state()
        return dict({"ok": True, "seq": entry["seq"]}, **ids)

    # -- scan

    def scan(self, body):
        medium = body.get("medium") or self.medium
        if medium not in MEDIA:
            raise HttpError(400, "invalid_scan", "medium must be one of " + ", ".join(MEDIA))
        blocks = body.get("blocks")
        if not isinstance(blocks, list) or len(blocks) > 2000:
            raise HttpError(400, "invalid_scan", "blocks must be a list of at most 2000")
        clean = []
        for b in blocks:
            if not isinstance(b, dict) or not isinstance(b.get("id"), str) \
                    or not isinstance(b.get("text"), str) or set(b) - {"id", "text", "locator"}:
                raise HttpError(400, "invalid_scan", "each block is {id, text, locator?}")
            clean.append({"id": b["id"], "text": b["text"]})
        tmp = tempfile.mkdtemp(prefix="prose-live-scan-")
        try:
            path = os.path.join(tmp, "blocks.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(clean, f, ensure_ascii=False)
            cmd = [sys.executable, MARGIN, "--blocks", path, "--json", "--channel", medium]
            prof = source.profile_path(self.root)
            if os.path.isfile(prof):
                cmd += ["--profile", prof]
            proc = subprocess.run(cmd, cwd=self.root, capture_output=True, text=True,
                                  encoding="utf-8", timeout=60)
        finally:
            for name in os.listdir(tmp):
                os.unlink(os.path.join(tmp, name))
            os.rmdir(tmp)
        try:
            data = json.loads(proc.stdout)
        except ValueError:
            msg = proc.stderr.strip().splitlines()
            raise HttpError(500, "scan_failed", msg[-1] if msg else "the scanner failed")
        texts = {b["id"]: b["text"] for b in clean}
        with self.lock:
            hits = {}
            for blk in data["blocks"]:
                bn = source.norm(texts.get(blk["id"], ""))
                for h in blk["hits"]:
                    hid = self.new_id("h")
                    h["hit"] = hid
                    kept = next((k for k in self.keep_once if k["rule"] == h["rule"] and
                                 k["match"] == h["match"] and k.get("block_norm") == bn), None)
                    if kept:
                        h["kept"] = True
                        h["note"] = kept.get("note")
                    hits[hid] = {"block": blk["id"], "severity": h["severity"], "rule": h["rule"],
                                 "match": h["match"], "start": h["start"], "end": h["end"],
                                 "block_norm": bn}
            self.record("scan", hits=hits, medium=medium)
            self.broadcast_state()
        data["medium"] = medium
        return data


# --- HTTP handler -------------------------------------------------------------------

HOP = {"connection", "keep-alive", "proxy-connection", "proxy-authenticate",
       "proxy-authorization", "te", "trailer", "trailers", "transfer-encoding", "upgrade"}


def tokens(value):
    return {t.strip().lower() for t in (value or "").split(",") if t.strip()}


def is_document(headers, method):
    dest = (headers.get("Sec-Fetch-Dest") or "").lower()
    if dest:
        return dest in ("document", "iframe")
    return "text/html" in (headers.get("Accept") or "").lower()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def handle_error(self, request, client_address):
        # a browser that drops a connection is routine; anything else goes to the log, once
        err = sys.exc_info()[1]
        if isinstance(err, (ConnectionError, TimeoutError, socket.timeout)):
            return
        sys.stderr.write(f"{now_iso()} request failed: {type(err).__name__}: {err}\n")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "prose-onpage"
    sys_version = ""
    timeout = 300

    def log_message(self, fmt, *args):
        pass  # never log request lines: the feed URL carries the page token

    def do_GET(self):
        self.dispatch()

    do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = do_GET

    @property
    def app(self):
        return self.server.app

    def dispatch(self):
        app = self.app
        app.touch()
        try:
            host = (self.headers.get("Host") or "").lower()
            if host not in (f"127.0.0.1:{app.port}", f"localhost:{app.port}"):
                return self.send_plain(421, "misdirected request: unknown Host\n")
            if not self.path.startswith("/"):
                return self.send_plain(400, "bad request target\n")
            path = self.path.split("?", 1)[0]
            if path == "/__prose" or path.startswith("/__prose/"):
                return self.prose_route(path)
            if app.mode == "proxy":
                return self.proxy()
            return self.static()
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception:
            app.error("handler error:\n" + traceback.format_exc())
            self.close_connection = True
            try:
                self.send_plain(500, "internal error; see server.log\n")
            except Exception:
                pass

    # -- small responses

    def send_plain(self, status, text, ctype="text/plain; charset=utf-8", extra=()):
        data = text.encode("utf-8") if isinstance(text, str) else text
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in extra:
            self.send_header(k, v)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def send_json(self, status, obj):
        self.send_plain(status, json.dumps(obj, ensure_ascii=False),
                        "application/json; charset=utf-8")

    def send_error_json(self, e):
        self.send_json(e.status, dict({"error": e.code, "message": e.message}, **e.extra))

    def read_body(self, limit):
        if "chunked" in tokens(self.headers.get("Transfer-Encoding")):
            raise HttpError(411, "length_required", "send a Content-Length")
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise HttpError(400, "invalid_event", "bad Content-Length")
        if n > limit:
            self.close_connection = True
            raise HttpError(413, "too_large", f"the body is larger than {limit} bytes")
        data = self.rfile.read(n) if n else b""
        try:
            return json.loads(data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise HttpError(400, "invalid_event", "the body is not JSON")

    # -- /__prose/ routes

    def auth(self, kind, query):
        app = self.app
        page = self.headers.get("X-Prose-Page") or (query.get("k", [None])[0]
                                                    if kind == "feed" else None)
        agent = self.headers.get("X-Prose-Agent")
        want = app.agent_token if kind == "agent" else app.page_token
        other = app.page_token if kind == "agent" else app.agent_token
        given = agent if kind == "agent" else page
        if given and hmac.compare_digest(given.encode(), want.encode()):
            return
        presented = [x for x in (page, agent, query.get("k", [None])[0]) if x]
        if any(hmac.compare_digest(x.encode(), other.encode()) for x in presented):
            raise HttpError(403, "wrong_token", "that token does not work on this route")
        raise HttpError(401, "unauthorized", "missing or wrong token")

    def check_origin(self):
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "").lower()
        if origin is None or origin.lower() != f"http://{host}":
            raise HttpError(403, "cross_origin", "requests must come from the page's own origin")

    def prose_route(self, path):
        app = self.app
        query = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
        method = self.command
        try:
            if method == "OPTIONS":
                return self.send_plain(405, "method not allowed\n", extra=[("Allow", "GET, POST")])
            if path in ("/__prose/onpage.js", "/__prose/onpage.css"):
                if method not in ("GET", "HEAD"):
                    raise HttpError(405, "method", "GET only")
                return self.asset(path.rsplit("/", 1)[1])
            routes = {
                "/__prose/feed": ("GET", "feed"), "/__prose/event": ("POST", "page"),
                "/__prose/locate": ("POST", "page"), "/__prose/scan": ("POST", "page"),
                "/__prose/profile": ("GET", "page"), "/__prose/rule": ("GET", "page"),
                "/__prose/agent/take": ("GET", "agent"), "/__prose/agent/post": ("POST", "agent"),
                "/__prose/agent/overview": ("GET", "agent"),
                "/__prose/agent/shutdown": ("POST", "agent"),
            }
            if path not in routes:
                raise HttpError(404, "not_found", "no such route")
            want_method, kind = routes[path]
            if method != want_method:
                raise HttpError(405, "method", f"{want_method} only")
            self.auth(kind, query)
            if kind == "agent" and self.headers.get("Origin"):
                raise HttpError(403, "cross_origin", "agent routes do not take browser requests")
            if kind == "page" and method == "POST":
                self.check_origin()
            if path == "/__prose/feed":
                return self.feed()
            if path == "/__prose/event":
                return self.send_json(200, app.handle_event(self.read_body(LIMIT_EVENT)))
            if path == "/__prose/locate":
                body = self.read_body(LIMIT_EVENT)
                pick = body.get("pick", body) if isinstance(body, dict) else None
                check_pick_obj(pick)
                return self.send_json(200, self.locate(pick))
            if path == "/__prose/scan":
                body = self.read_body(LIMIT_SCAN)
                if not isinstance(body, dict):
                    raise HttpError(400, "invalid_scan", "the body is {medium, blocks}")
                return self.send_json(200, app.scan(body))
            if path == "/__prose/profile":
                data = source.voice_show(app.root)
                return self.send_json(200, data if data.get("exists") else {"exists": False})
            if path == "/__prose/rule":
                rid = (query.get("id") or [""])[0]
                if not re.match(r"^[a-z]+:[a-z][a-z-]*$", rid):
                    raise HttpError(400, "invalid_rule", "id must look like category:rule")
                entry = rule_entry(rid)
                if entry is None:
                    raise HttpError(404, "not_found", f"no catalogue entry for {rid}")
                return self.send_plain(200, entry)
            if path == "/__prose/agent/take":
                try:
                    after = int((query.get("after") or ["0"])[0])
                    wait = float((query.get("wait") or ["90"])[0])
                except ValueError:
                    raise HttpError(400, "invalid_query", "after and wait are numbers")
                wait = max(0.0, min(wait, 280.0))
                return self.send_json(200, app.take(after, wait))
            if path == "/__prose/agent/post":
                return self.send_json(200, app.handle_agent_post(self.read_body(LIMIT_AGENT)))
            if path == "/__prose/agent/overview":
                try:
                    after = int((query.get("after") or ["0"])[0])
                except ValueError:
                    after = 0
                return self.send_json(200, app.overview(after))
            if path == "/__prose/agent/shutdown":
                body = self.read_body(LIMIT_AGENT)
                reason = (body or {}).get("reason", "closed") if isinstance(body, dict) else "closed"
                summary = app.overview()
                app.shutdown(str(reason)[:200])
                self.close_connection = True
                self.send_json(200, {"ok": True, "overview": summary})
                threading.Thread(target=app.httpd.shutdown, daemon=True).start()
                return
        except HttpError as e:
            if not path.startswith("/__prose/agent/") and e.status != 401:
                app.error(f"refused {method} {path}: {e.status} {e.code}: {e.message}")
            return self.send_error_json(e)

    def asset(self, name):
        full = os.path.join(ASSETS, name)
        try:
            with open(full, "rb") as f:
                data = f.read()
        except OSError:
            return self.send_plain(404, "overlay asset not built\n")
        ctype = "text/javascript; charset=utf-8" if name.endswith(".js") else "text/css; charset=utf-8"
        return self.send_plain(200, data, ctype)

    def locate(self, pick):
        app = self.app
        sel = source.pick_selection(pick)
        page = pick.get("page") or {}
        try:
            return source.locate(app.root, pick.get("text") or "", sel, pick.get("neighbors"),
                                 page.get("url"), page.get("lang"),
                                 deadline=time.monotonic() + 2.0)
        except Exception:
            app.error("locate failed:\n" + traceback.format_exc())
            return {"status": "not_found", "candidates": [],
                    "reasons": ["locate failed; see server.log"]}

    def feed(self):
        app = self.app
        f = Feed()
        with app.lock:
            if app.closing:
                raise HttpError(409, "phase", "the session has ended")
            app.feeds.add(f)
            app.counters["overlay_connections"] += 1
            first = "retry: 2000\nevent: state\ndata: " + \
                json.dumps(app.snapshot(), ensure_ascii=False) + "\n\n"
            app.feeds.discard(f)
            app.broadcast_state()
            app.feeds.add(f)
        self.close_connection = True
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(first.encode("utf-8"))
            self.wfile.flush()
            while True:
                try:
                    item = f.q.get(timeout=app.timing["keepalive"])
                except queue.Empty:
                    item = ": keepalive\n\n"
                if item is None:
                    break
                self.wfile.write(item.encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            with app.lock:
                app.feeds.discard(f)
                if not app.closing:
                    app.broadcast_state()

    # -- proxy

    def rewrite_origin_header(self, value):
        app = self.app
        host = self.headers.get("Host", "").lower()
        mine = f"http://{host}"
        if value.lower().startswith(mine):
            return app.upstream.origin + value[len(mine):]
        return value

    def upstream_conn(self, up):
        addrs = loopback_addresses(up.host, up.port)
        last = None
        for a in addrs:
            try:
                if up.scheme == "https":
                    ctx = ssl.create_default_context()
                    # the host is proven loopback; dev servers use self-signed certificates
                    ctx.check_hostname = False
                    ctx.verify_mode = ssl.CERT_NONE
                    conn = http.client.HTTPSConnection(a, up.port, timeout=self.app.timing["first_byte"],
                                                       context=ctx)
                else:
                    conn = http.client.HTTPConnection(a, up.port,
                                                      timeout=self.app.timing["first_byte"])
                conn.connect()
                return conn
            except OSError as e:
                last = e
        raise last or OSError("no address")

    def forward_headers(self, up, is_doc):
        hop = HOP | tokens(self.headers.get("Connection"))
        out = [("Host", up.hostport)]
        for k, v in self.headers.items():
            lk = k.lower()
            if lk in hop or lk == "host" or lk.startswith("x-prose-"):
                continue
            if lk in ("origin", "referer"):
                v = self.rewrite_origin_header(v)
            if is_doc and lk in ("accept-encoding", "if-none-match", "if-modified-since"):
                continue
            out.append((k, v))
        if is_doc:
            out.append(("Accept-Encoding", "gzip, identity"))
        return out

    def proxy(self):
        app = self.app
        up = app.upstream
        is_doc = is_document(self.headers, self.command)
        with app.lock:
            app.counters["requests"] += 1
        if "upgrade" in tokens(self.headers.get("Connection")) and self.headers.get("Upgrade"):
            return self.tunnel(up)
        headers = self.forward_headers(up, is_doc)
        chunked_in = "chunked" in tokens(self.headers.get("Transfer-Encoding"))
        length = int(self.headers.get("Content-Length") or 0) if not chunked_in else None
        try:
            conn = self.upstream_conn(up)
            conn.putrequest(self.command, self.path, skip_host=True, skip_accept_encoding=True)
            for k, v in headers:
                conn.putheader(k, v)
            if chunked_in:
                conn.putheader("Transfer-Encoding", "chunked")
            conn.endheaders()
            if chunked_in:
                for chunk in self.read_chunked():
                    conn.send(b"%x\r\n%s\r\n" % (len(chunk), chunk))
                conn.send(b"0\r\n\r\n")
            elif length:
                left = length
                while left > 0:
                    d = self.rfile.read(min(65536, left))
                    if not d:
                        break
                    conn.send(d)
                    left -= len(d)
            resp = conn.getresponse()
        except NotLoopback as e:
            app.error(f"upstream refused: {e}")
            return self.send_plain(502, f"the upstream is no longer a loopback address: {e}\n")
        except (OSError, http.client.HTTPException) as e:
            return self.upstream_down(is_doc, e)
        try:
            if conn.sock:
                conn.sock.settimeout(None)
            self.relay(resp, is_doc)
        finally:
            conn.close()

    def read_chunked(self):
        while True:
            line = self.rfile.readline(65537)
            size = int(line.split(b";")[0].strip() or b"0", 16)
            if size == 0:
                while self.rfile.readline(65537) not in (b"\r\n", b"\n", b""):
                    pass
                return
            yield self.rfile.read(size)
            self.rfile.readline(3)

    def upstream_down(self, is_doc, err):
        app = self.app
        self.close_connection = True
        if not is_doc:
            return self.send_plain(502, f"the dev server at {app.upstream.url} is not answering\n")
        nonce = app.fresh_nonce()
        url = html.escape(app.upstream.url)
        page = (f"<!DOCTYPE html><html><head><meta charset=\"utf-8\"><title>Dev server not "
                f"answering</title>").encode() + overlay_tag(nonce, app) + (
            f"</head><body><p>The dev server at {url} is not answering. This page retries "
            f"every 2 seconds and reloads when it answers.</p><script nonce=\"{nonce}\">"
            "setInterval(function(){fetch(location.href,{cache:'no-store'}).then(function(r)"
            "{if(r.status!==502){location.reload();}}).catch(function(){});},2000);"
            "</script></body></html>").encode()
        return self.send_plain(502, page, "text/html; charset=utf-8")

    def response_headers(self, resp, frame_relax):
        app = self.app
        up = app.upstream
        host = self.headers.get("Host", "").lower()
        mine = f"http://{host}"
        out = []
        hop = HOP | tokens(resp.getheader("Connection"))
        for k, v in resp.getheaders():
            lk = k.lower()
            if lk in hop:
                continue
            if lk in ("location", "content-location") and v.lower().startswith(up.origin.lower()):
                v = mine + v[len(up.origin):]
            elif lk == "set-cookie":
                v = re.sub(r";\s*domain\s*=\s*\.?" + re.escape(up.host) + r"\s*(?=;|$)", "", v,
                           flags=re.IGNORECASE)
            elif frame_relax and lk == "x-frame-options" and v.strip().upper() == "DENY":
                v = "SAMEORIGIN"
            out.append((k, v))
        return out

    def relay(self, resp, is_doc):
        app = self.app
        frame_relax = (self.headers.get("Sec-Fetch-Dest", "").lower() == "iframe" and
                       self.headers.get("Sec-Fetch-Site", "").lower() == "same-origin")
        headers = self.response_headers(resp, frame_relax)
        ctype = (resp.getheader("Content-Type") or "").split(";")[0].strip().lower()
        no_body = self.command == "HEAD" or resp.status in (204, 304) or 100 <= resp.status < 200
        is_html = ctype in ("text/html", "application/xhtml+xml")
        if is_doc and is_html and not no_body:
            enc = (resp.getheader("Content-Encoding") or "identity").strip().lower()
            if enc in ("identity", "", "gzip", "x-gzip", "deflate"):
                return self.relay_html(resp, headers, enc, frame_relax)
            with app.lock:
                app.not_rewritten[f"content-encoding {enc}"] += 1
            app.error(f"HTML with Content-Encoding {enc} sent without the overlay")
        if frame_relax:
            headers = [(k, relax_frame_ancestors(v)[0]) if k.lower() == "content-security-policy"
                       else (k, v) for k, v in headers]
        self.send_response(resp.status, resp.reason)
        length = resp.getheader("Content-Length")
        stream_chunked = not no_body and length is None
        for k, v in headers:
            if stream_chunked and k.lower() == "content-length":
                continue
            self.send_header(k, v)
        if stream_chunked:
            self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        if no_body:
            return
        while True:
            d = resp.read1(65536)
            if not d:
                break
            if stream_chunked:
                self.wfile.write(b"%x\r\n%s\r\n" % (len(d), d))
            else:
                self.wfile.write(d)
            self.wfile.flush()
        if stream_chunked:
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()

    def decoded_chunks(self, resp, enc):
        if enc in ("gzip", "x-gzip"):
            dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
        elif enc == "deflate":
            dec = None
        else:
            dec = False
        while True:
            d = resp.read1(65536)
            if not d:
                break
            if dec is None:
                dec = zlib.decompressobj(zlib.MAX_WBITS if (d[0] & 0x0F) == 8 and
                                         ((d[0] << 8) | d[1]) % 31 == 0 else -zlib.MAX_WBITS) \
                    if len(d) >= 2 else zlib.decompressobj(-zlib.MAX_WBITS)
            out = dec.decompress(d) if dec else d
            if out:
                yield out
        if dec:
            tail = dec.flush()
            if tail:
                yield tail

    def relay_html(self, resp, headers, enc, frame_relax):
        app = self.app
        length = resp.getheader("Content-Length")
        buffer_all = length is not None and int(length) <= BUFFER_LIMIT
        chunks = self.decoded_chunks(resp, enc)
        held = b""
        eof = False
        inj = None
        try:
            if buffer_all:
                held = b"".join(chunks)
                eof = True
            while True:
                if held.startswith((b"\xff\xfe", b"\xfe\xff")):
                    inj = "utf16"
                    break
                inj = injection_point(held, eof)
                if inj is not None:
                    break
                try:
                    held += next(chunks)
                except StopIteration:
                    eof = True
        except zlib.error as e:
            app.error(f"could not decode {enc} HTML: {e}")
            return self.send_plain(502, "the dev server sent HTML that could not be decoded\n")
        base = [(k, v) for k, v in headers if k.lower() not in ("content-length",
                                                                "content-encoding")]
        if inj == "utf16":
            with app.lock:
                app.not_rewritten["utf-16"] += 1
            body_parts, csp = [held], None
            out_headers = base
        else:
            csps = [v for k, v in base if k.lower() == "content-security-policy"]
            new_head, tag, new_csps = rewrite_document(held[:inj], csps, app, frame_relax,
                                                       "http://" + self.headers.get("Host", ""))
            body_parts = [new_head, tag, held[inj:]]
            out_headers, k = [], 0
            for name, v in base:
                ln = name.lower()
                if ln == "content-security-policy":
                    out_headers.append((name, new_csps[k]))
                    k += 1
                elif ln in ("etag", "last-modified", "cache-control", "expires"):
                    continue
                else:
                    out_headers.append((name, v))
            out_headers.append(("Cache-Control", "no-store"))
            with app.lock:
                app.counters["documents"] += 1
        self.send_response(resp.status, resp.reason)
        for name, v in out_headers:
            self.send_header(name, v)
        if eof:
            body = b"".join(body_parts)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        def emit(d):
            if d:
                self.wfile.write(b"%x\r\n%s\r\n" % (len(d), d))
                self.wfile.flush()
        emit(b"".join(body_parts))
        for d in chunks:
            emit(d)
        self.wfile.write(b"0\r\n\r\n")
        self.wfile.flush()

    def tunnel(self, up):
        try:
            addrs = loopback_addresses(up.host, up.port)
            sock = socket.create_connection((addrs[0], up.port), timeout=self.app.timing["first_byte"])
            if up.scheme == "https":
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                sock = ctx.wrap_socket(sock, server_hostname=up.host)
        except (OSError, NotLoopback) as e:
            return self.upstream_down(False, e)
        lines = [f"{self.command} {self.path} HTTP/1.1", f"Host: {up.hostport}"]
        for k, v in self.headers.items():
            lk = k.lower()
            if lk == "host" or lk.startswith("x-prose-"):
                continue
            if lk in ("origin", "referer"):
                v = self.rewrite_origin_header(v)
            lines.append(f"{k}: {v}")
        sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))
        buf = b""
        try:
            while b"\r\n\r\n" not in buf:
                d = sock.recv(65536)
                if not d:
                    break
                buf += d
        except OSError:
            pass
        self.close_connection = True
        if not buf:
            sock.close()
            return self.send_plain(502, "the dev server closed the upgrade\n")
        self.wfile.write(buf)
        self.wfile.flush()
        sock.settimeout(None)
        client = self.connection
        client.settimeout(None)

        def up_to_client():
            try:
                while True:
                    d = sock.recv(65536)
                    if not d:
                        break
                    client.sendall(d)
            except OSError:
                pass
            try:
                client.shutdown(socket.SHUT_WR)
            except OSError:
                pass

        t = threading.Thread(target=up_to_client, daemon=True)
        t.start()
        try:
            while True:
                d = self.rfile.read1(65536)
                if not d:
                    break
                sock.sendall(d)
        except OSError:
            pass
        try:
            sock.shutdown(socket.SHUT_WR)
        except OSError:
            pass
        t.join(timeout=30)
        sock.close()

    # -- static

    def static(self):
        app = self.app
        if self.command not in ("GET", "HEAD"):
            return self.send_plain(405, "method not allowed\n", extra=[("Allow", "GET, HEAD")])
        raw = self.path.split("?", 1)[0].split("#", 1)[0]
        path = urllib.parse.unquote(raw)
        segs = path.split("/")
        if ("\x00" in path or "\\" in path or path.startswith("//") or ".." in segs
                or ".." in raw.split("/") or re.match(r"^/[A-Za-z]:", path)):
            return self.send_plain(403, "forbidden\n")
        full = os.path.realpath(os.path.join(app.static_root, path.lstrip("/")))
        if full != app.static_root and not full.startswith(app.static_root + os.sep):
            return self.send_plain(403, "forbidden\n")
        if os.path.isdir(full):
            if not raw.endswith("/"):
                return self.send_plain(301, "", extra=[("Location", raw + "/")])
            full = os.path.join(full, "index.html")
            if os.path.realpath(full) != full and not os.path.realpath(full).startswith(
                    app.static_root + os.sep):
                return self.send_plain(403, "forbidden\n")
        if not os.path.isfile(full):
            return self.send_plain(404, "not found\n")
        with open(full, "rb") as f:
            data = f.read()
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        if ctype.startswith("text/html") and is_document(self.headers, self.command):
            app.served[full] = {"mtime": os.stat(full).st_mtime_ns, "path": raw,
                                "served": time.monotonic()}
            if data.startswith((b"\xff\xfe", b"\xfe\xff")):
                with app.lock:
                    app.not_rewritten["utf-16"] += 1
            else:
                inj = injection_point(data, True)
                head, tag, _ = rewrite_document(data[:inj], [], app,
                                                origin="http://" + self.headers.get("Host", ""))
                data = head + tag + data[inj:]
                with app.lock:
                    app.counters["documents"] += 1
        with app.lock:
            app.counters["requests"] += 1
        return self.send_plain(200, data, ctype)


# --- Catalogue entries ----------------------------------------------------------------

def rule_entry(rid, limit=4000):
    try:
        with open(CATALOGUE, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return None
    sections = re.split(r"(?m)^(?=### )", text)
    named = None
    for sec in sections:
        if not sec.startswith("### "):
            continue
        head = sec.split("\n", 1)[0]
        ids = re.findall(r"`([a-z]+:[a-z-]+)`", head)
        if rid in ids:
            return sec.strip()[:limit]
        scanner = re.search(r"Scanner:([^\n]*)", sec)
        if named is None and scanner and f"`{rid}`" in scanner.group(1):
            named = sec.strip()[:limit]
    return named


def main(argv=None):
    ap = argparse.ArgumentParser(prog="onpage_server.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--state", required=True, metavar="DIR")
    args = ap.parse_args(argv)
    app = App(args.state)
    try:
        app.start()
    except OSError as e:
        app.error(f"could not start: {e}")
        print(f"onpage_server.py: could not start: {e}", file=sys.stderr)
        return 3
    try:
        app.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
