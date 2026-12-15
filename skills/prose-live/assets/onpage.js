/* prose-live page overlay. Plain ES2020 script: no modules, no dependencies.
   All page, server and agent text is rendered with textContent only. */
(function () {
  'use strict';

  const GUARD = Symbol.for('prose.onpage');
  if (window[GUARD]) return;
  Object.defineProperty(window, GUARD, { value: true });

  const script = document.currentScript;
  const attr = (n, d) => (script && script.hasAttribute(n) ? script.getAttribute(n) : d);
  const TOKEN = attr('data-prose-k', '');
  const SID = attr('data-prose-s', '');
  const UP = attr('data-prose-up', '');
  const NONCE = script ? (script.nonce || script.getAttribute('nonce') || '') : '';
  const narrowAttr = attr('data-prose-narrow', '375');
  const NARROW = /^\d+$/.test(narrowAttr) ? parseInt(narrowAttr, 10) : 0;
  const STATIC = !UP;
  const ORIGIN = location.origin;

  let MODE = 'top';
  if (/^prose-measure-/.test(window.name)) MODE = 'measure';
  else if (window !== window.top) {
    try { if (window.top.location.origin === ORIGIN) MODE = 'child'; } catch (e) { MODE = 'top'; }
  }

  // ---------------------------------------------------------------- text model

  const LIST = new Set('a strong em code span b i abbr kbd mark small sub sup time'.split(' '));
  const REPLACED = new Set('img br svg video audio canvas iframe object embed picture input select textarea meter progress math'.split(' '));
  const SKIP = new Set('script style noscript template head title meta link wbr'.split(' '));
  const MARK = /\u27e6\/?\d+\/?\u27e7/g;
  const L = '\u27e6', R = '\u27e7';
  let host = null;
  let ui = { say() {}, previewLost() {} };

  const css = (el) => getComputedStyle(el);
  const norm = (s) => String(s == null ? '' : s).replace(/\s+/g, ' ').trim();
  const clip = (s, n) => (s.length > n ? s.slice(0, n - 1) + '\u2026' : s);

  function parentOf(el) {
    const p = el.parentNode;
    if (!p) return null;
    if (p.nodeType === 11) return p.host || null;
    return p.nodeType === 1 ? p : null;
  }

  function hiddenSelf(el) {
    const s = css(el);
    return s.display === 'none' || s.visibility === 'hidden';
  }

  function visible(el) {
    if (!el || !el.isConnected) return false;
    const s = css(el);
    if (s.display === 'contents') return true;
    if (s.display === 'none' || s.visibility === 'hidden') return false;
    if (el.checkVisibility && !el.checkVisibility({ visibilityProperty: true })) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 || r.height > 0;
  }

  function isInline(el) {
    const t = el.localName;
    if (REPLACED.has(t) || t === 'button') return false;
    const d = css(el).display;
    if (LIST.has(t)) return d.startsWith('inline') || d === 'contents';
    return d === 'inline';
  }

  function hasText(el) { return /\S/.test(el.textContent || ''); }

  // A parent with block children puts its inline children in boxes of their own.
  function mixed(el) {
    if (!el || el.nodeType !== 1) return false;
    for (let c = el.firstElementChild; c; c = c.nextElementSibling) {
      const t = c.localName;
      if (SKIP.has(t) || REPLACED.has(t) || c === host) continue;
      if (!isInline(c) && !hiddenSelf(c)) return true;
    }
    return false;
  }

  function ownText(el, depth) {
    const mix = !depth && mixed(el);
    for (let c = el.firstChild; c; c = c.nextSibling) {
      if (c.nodeType === 3) { if (/\S/.test(c.data)) return true; }
      else if (!mix && c.nodeType === 1 && !SKIP.has(c.localName) && (depth || 0) < 8 && isInline(c) && !hiddenSelf(c) && ownText(c, (depth || 0) + 1)) return true;
    }
    return false;
  }

  function isBlock(el) {
    const t = el.localName;
    if (SKIP.has(t) || REPLACED.has(t) || el === host) return false;
    if (isInline(el)) return mixed(parentOf(el)) && ownText(el, 1);
    return ownText(el);
  }

  function contentRoot(block) {
    let c = block;
    for (let guard = 0; guard < 10; guard++) {
      let only = null, other = false;
      for (let n = c.firstChild; n; n = n.nextSibling) {
        if (n.nodeType === 3) { if (/\S/.test(n.data)) { other = true; break; } }
        else if (n.nodeType === 1) {
          if (SKIP.has(n.localName) || hiddenSelf(n)) continue;
          if (only || !isInline(n) || REPLACED.has(n.localName)) { other = true; break; }
          only = n;
        }
      }
      if (other || !only || !hasText(only)) return c;
      c = only;
    }
    return c;
  }

  // Flatten a block into marked text, its text nodes with offset maps, and
  // slots (the runs between token marks) for previews.
  function flatten(block) {
    const f = { block, text: '', tokens: {}, nodes: [], slots: [], marks: [] };
    let out = '', sp = true, n = 0;
    const slot = (parent, ref) => f.slots.push({ nodes: [], parent, ref });
    const cur = () => f.slots[f.slots.length - 1];
    const root = contentRoot(block);
    slot(root, root.firstChild);
    const walk = (parent) => {
      for (let c = parent.firstChild; c; c = c.nextSibling) {
        if (c.nodeType === 3) {
          const d = c.data, map = new Array(d.length + 1), start = out.length;
          for (let i = 0; i < d.length; i++) {
            map[i] = out.length;
            const ch = d.charCodeAt(i);
            if (ch === 32 || ch === 9 || ch === 10 || ch === 13 || ch === 12) { if (!sp) { out += ' '; sp = true; } }
            else { out += d[i]; sp = false; }
          }
          map[d.length] = out.length;
          f.nodes.push({ node: c, start, map });
          cur().nodes.push(c);
        } else if (c.nodeType === 1) {
          const t = c.localName;
          if (SKIP.has(t) || c === host) continue;
          if (hiddenSelf(c) && css(c).display !== 'contents') continue;
          const inl = isInline(c);
          if (REPLACED.has(t) || (inl && !hasText(c))) {
            const k = String(++n), m = L + k + '/' + R;
            out += m; f.marks.push(m);
            f.tokens[k] = { tag: t, text: '' };
            if (t === 'br') sp = true;
            slot(c.parentNode, c.nextSibling);
          } else if (inl) {
            const k = String(++n), open = L + k + R, close = L + '/' + k + R;
            out += open; f.marks.push(open);
            f.tokens[k] = { tag: t, text: '' };
            slot(c, c.firstChild);
            const at = out.length;
            walk(c);
            f.tokens[k].text = norm(stripMarks(out.slice(at)).plain);
            out += close; f.marks.push(close);
            slot(c.parentNode, c.nextSibling);
          } else if (css(c).display === 'contents') {
            walk(c);
          }
        }
      }
    };
    walk(root);
    if (out.endsWith(' ')) out = out.slice(0, -1);
    f.text = out;
    return f;
  }

  function stripMarks(text) {
    let plain = '';
    const p2m = [];
    let i = 0, m;
    const push = (s, at) => {
      for (let j = 0; j < s.length; j++) {
        if (s[j] === ' ' && (plain === '' || plain.endsWith(' '))) continue;
        p2m.push(at + j); plain += s[j];
      }
    };
    MARK.lastIndex = 0;
    while ((m = MARK.exec(text))) {
      push(text.slice(i, m.index), i);
      if (m[0].endsWith('/' + R) && plain && !plain.endsWith(' ')) { p2m.push(m.index); plain += ' '; }
      i = m.index + m[0].length;
    }
    push(text.slice(i), i);
    while (plain.endsWith(' ')) { plain = plain.slice(0, -1); p2m.pop(); }
    p2m.push(text.length);
    return { plain, p2m };
  }

  const plainOf = (text) => stripMarks(text).plain;
  const fp = (text) => (plainOf(text).toLowerCase().match(/[\p{L}\p{N}]+/gu) || []).join(' ');

  function splitMarks(text) {
    const marks = text.match(MARK) || [];
    return { segs: text.split(MARK), marks };
  }

  function domPos(f, off, forEnd) {
    let pick = null;
    for (const e of f.nodes) {
      const end = e.map[e.map.length - 1];
      if (!forEnd && off >= e.start && off < end) { pick = e; break; }
      if (forEnd && off > e.start && off <= end) { pick = e; break; }
    }
    if (!pick) pick = f.nodes.find((e) => (forEnd ? e.start === off : e.map[e.map.length - 1] === off));
    if (!pick) return null;
    let i = 0;
    while (i < pick.map.length - 1 && pick.map[i] < off) i++;
    return { e: pick, i };
  }

  // ---------------------------------------------------------------- locators

  function stepPath(el) {
    const parts = [];
    let e = el;
    while (e && e.nodeType === 1) {
      let i = 1;
      for (let s = e.previousElementSibling; s; s = s.previousElementSibling) if (s.localName === e.localName) i++;
      parts.unshift(e.localName + ':nth-of-type(' + i + ')');
      const p = e.parentNode;
      if (!p || p.nodeType !== 1) break;
      e = p;
    }
    return parts.join(' > ');
  }

  function resolvePath(root, path) {
    if (!root || !path) return null;
    let cur = root;
    for (const part of path.split(' > ')) {
      const m = /^([^:\s]+):nth-of-type\((\d+)\)$/.exec(part.trim());
      if (!m) return null;
      let i = 0, found = null;
      for (let c = cur.firstElementChild; c; c = c.nextElementSibling) {
        if (c.localName === m[1] && ++i === +m[2]) { found = c; break; }
      }
      if (!found) return null;
      cur = found;
    }
    return cur === root ? null : cur;
  }

  function makeLocator(el, text) {
    const shadow = [];
    let r = el.getRootNode();
    while (r && r.nodeType === 11 && r.host) { shadow.unshift(stepPath(r.host)); r = r.host.getRootNode(); }
    return { frame: [], shadow, path: stepPath(el), fingerprint: fp(text) };
  }

  function forEachRoot(fn) {
    const visit = (root, depth) => {
      fn(root);
      if (depth > 6) return;
      const w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
      for (let n = w.nextNode(); n; n = w.nextNode()) if (n.shadowRoot && n !== host) visit(n.shadowRoot, depth + 1);
    };
    visit(document, 0);
  }

  function allBlocks(opts) {
    opts = opts || {};
    const cap = opts.cap || 5000, out = [];
    forEachRoot((root) => {
      if (out.length >= cap) return;
      const w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT, {
        acceptNode(n) {
          if (n === host || SKIP.has(n.localName)) return NodeFilter.FILTER_REJECT;
          if (n.localName === 'textarea' || n.localName === 'select' || n.getAttribute('contenteditable') === 'true' || n.getAttribute('contenteditable') === '') return NodeFilter.FILTER_REJECT;
          if (opts.scan && n.getAttribute('aria-hidden') === 'true') return NodeFilter.FILTER_REJECT;
          return NodeFilter.FILTER_ACCEPT;
        },
      });
      for (let n = w.nextNode(); n && out.length < cap; n = w.nextNode()) {
        if (isBlock(n) && visible(n)) out.push(n);
      }
    });
    return out;
  }

  function findBlock(loc, alt, neighbors) {
    if (!loc) return null;
    let root = document;
    for (const hp of loc.shadow || []) {
      const h = resolvePath(root, hp);
      root = h && h.shadowRoot;
      if (!root) break;
    }
    const want = [loc.fingerprint, alt].filter(Boolean);
    if (root) {
      const el = resolvePath(root, loc.path);
      if (el && el.isConnected && (!want.length || want.includes(fp(flatten(el).text)))) return el;
    }
    if (!want.length) return null;
    const firsts = want.map((w) => w.split(' ')[0]);
    const hits = allBlocks().filter((b) => {
      const tc = (b.textContent || '').toLowerCase();
      return firsts.some((w) => tc.includes(w)) && want.includes(fp(flatten(b).text));
    });
    if (hits.length <= 1 || !neighbors || !neighbors.length) return hits[0] || null;
    const nf = neighbors.map((x) => fp(x.text));
    let best = hits[0], bestScore = -1;
    for (const b of hits) {
      const ctx = neighborsOf(b).map((x) => fp(x.text));
      const score = nf.filter((x) => ctx.includes(x)).length;
      if (score > bestScore) { best = b; bestScore = score; }
    }
    return best;
  }

  function neighborsOf(el) {
    const box = (el.closest && el.closest('main,nav,header,footer,aside,section,article,form,dialog,[role=main],[role=region],[role=dialog]')) || document.body;
    const list = allBlocks({ cap: 3000 }).filter((b) => box.contains(b) || b === el);
    const i = list.indexOf(el);
    if (i < 0) return [];
    const out = [];
    for (const b of list.slice(Math.max(0, i - 3), i)) out.push({ rel: 'before', text: clip(plainOf(flatten(b).text), 200) });
    for (const b of list.slice(i + 1, i + 4)) out.push({ rel: 'after', text: clip(plainOf(flatten(b).text), 200) });
    return out;
  }

  function controlOf(el) {
    return (el.closest && el.closest('button,a,input,textarea,select,img,[role=button],[role=link],[role=tab],[role=menuitem],label')) || el;
  }

  // ---------------------------------------------------------------- previews

  const blank = (o) => Object.assign({ orig: new Map(), inserted: [], attrSaved: false, attrOrig: null }, o);

  function writeNode(st, node, val) {
    if (node.data === val) return;
    if (!st.orig.has(node)) st.orig.set(node, node.data);
    node.data = val;
  }

  function restoreInto(st) {
    for (const [n, v] of st.orig) if (n.data !== v) n.data = v;
    st.orig.clear();
    for (const t of st.inserted) if (t.parentNode) t.parentNode.removeChild(t);
    st.inserted = [];
    if (st.attrSaved && st.attrEl) {
      if (st.attrOrig == null) st.attrEl.removeAttribute(st.target); else st.attrEl.setAttribute(st.target, st.attrOrig);
      st.attrSaved = false;
    }
  }

  function applySelection(st, row) {
    const f = st.flat, a = domPos(f, st.sel.start, false), b = domPos(f, st.sel.end, true);
    if (!a || !b) return false;
    if (a.e === b.e) {
      const d = a.e.node.data;
      writeNode(st, a.e.node, d.slice(0, a.i) + row + d.slice(b.i));
      return true;
    }
    let inside = false;
    for (const e of f.nodes) {
      if (e === a.e) { writeNode(st, e.node, e.node.data.slice(0, a.i) + row); inside = true; }
      else if (e === b.e) { writeNode(st, e.node, e.node.data.slice(b.i)); break; }
      else if (inside) writeNode(st, e.node, '');
    }
    return true;
  }

  // Put one text into the block, starting from its original values.
  function applyInto(st, row) {
    restoreInto(st);
    if (row == null) return true;
    if (st.target !== 'text') {
      if (!st.attrEl) return false;
      st.attrOrig = st.attrEl.getAttribute(st.target);
      st.attrSaved = true;
      st.attrEl.setAttribute(st.target, row);
      return true;
    }
    const f = st.flat;
    let full = row;
    if (st.sel) {
      const part = f.text.slice(st.sel.start, st.sel.end);
      MARK.lastIndex = 0;
      const marked = MARK.test(part) || MARK.test(row);
      MARK.lastIndex = 0;
      if (!marked) return applySelection(st, row);
      full = f.text.slice(0, st.sel.start) + row + f.text.slice(st.sel.end);
    }
    const a = splitMarks(f.text), b = splitMarks(full);
    if (a.marks.join('|') !== b.marks.join('|') || a.segs.length !== f.slots.length) return false;
    for (let i = 0; i < f.slots.length; i++) {
      const s = f.slots[i], want = b.segs[i] || '';
      if (want === a.segs[i]) continue;
      if (s.nodes.length) {
        writeNode(st, s.nodes[0], want);
        for (const n of s.nodes.slice(1)) writeNode(st, n, '');
      } else if (want) {
        const t = document.createTextNode(want);
        const ref = s.ref && s.ref.parentNode === s.parent ? s.ref : null;
        if (!s.parent || !s.parent.isConnected) return false;
        s.parent.insertBefore(t, ref);
        st.inserted.push(t);
      }
    }
    return true;
  }

  function expectedText(st, row) {
    if (row == null) return st.flat.text;
    return st.sel ? st.flat.text.slice(0, st.sel.start) + row + st.flat.text.slice(st.sel.end) : row;
  }

  let pv = null;
  let docObs = null;
  let onDocChange = () => {};

  function quietly(fn) {
    try { return fn(); } finally {
      if (pv && pv.obs) pv.obs.takeRecords();
      if (docObs) onDocChange(docObs.takeRecords(), pv && pv.block);
    }
  }

  function pvStart(o) {
    pvStop();
    pv = blank(Object.assign({ row: null, times: [], paused: false, obs: null }, o));
    pv.obs = new MutationObserver(() => pvCheck());
    pv.obs.observe(o.target === 'text' ? o.block : o.attrEl || o.block, { subtree: true, childList: true, characterData: true, attributes: o.target !== 'text' });
  }

  function pvShow(row) {
    if (!pv) return true;
    pv.paused = false;
    const ok = quietly(() => applyInto(pv, row));
    pv.row = ok ? row : null;
    if (!ok) quietly(() => restoreInto(pv));
    return ok;
  }

  function pvStop() {
    if (!pv) return;
    const p = pv;
    pv = null;
    if (p.obs) p.obs.disconnect();
    try { restoreInto(p); } catch (e) { /* nodes may be gone */ }
    if (docObs) onDocChange(docObs.takeRecords(), p.block);
    hitsDirty(p.block);
  }

  function pvCheck() {
    if (!pv || pv.row == null || pv.paused) return;
    if (pv.target !== 'text') {
      if (pv.attrEl.getAttribute(pv.target) !== pv.row) pvReapply(pv.block, pv.flat);
      return;
    }
    let block = pv.block;
    if (!block.isConnected) block = findBlock(pv.loc);
    if (!block) return;
    const f = flatten(block);
    if (norm(f.text) === norm(expectedText(pv, pv.row))) return;
    if (f.text !== pv.flat.text) {
      pv.orig.clear();
      const old = pv; pv = null; old.obs.disconnect();
      for (const t of old.inserted) if (t.parentNode) t.parentNode.removeChild(t);
      ui.say('The text changed on the page; preview stopped.', 'info');
      ui.previewLost();
      return;
    }
    pvReapply(block, f);
  }

  function pvReapply(block, f) {
    const now = performance.now();
    pv.times = pv.times.filter((t) => now - t < 1000);
    if (pv.times.length >= 20) {
      pv.paused = true;
      ui.say('The app keeps redrawing this text; preview paused.', 'info');
      return;
    }
    pv.times.push(now);
    for (const t of pv.inserted) if (t.parentNode && t.parentNode.isConnected) t.parentNode.removeChild(t);
    pv.orig = new Map(); pv.inserted = []; pv.attrSaved = false;
    if (block !== pv.block) {
      pv.block = block;
      pv.obs.disconnect();
      pv.obs.observe(block, { subtree: true, childList: true, characterData: true });
    }
    pv.flat = f;
    quietly(() => applyInto(pv, pv.row));
  }

  // ---------------------------------------------------------------- fit

  let canvasCtx = null;
  function textWidth(el, text) {
    if (!canvasCtx) canvasCtx = document.createElement('canvas').getContext('2d');
    const s = css(el);
    canvasCtx.font = s.font || (s.fontStyle + ' ' + s.fontWeight + ' ' + s.fontSize + ' ' + s.fontFamily);
    return canvasCtx.measureText(text).width;
  }

  function siblingHits(block) {
    const out = new Set(), p = block.parentElement;
    if (!p) return out;
    const r = block.getBoundingClientRect();
    let i = 0;
    for (const s of p.children) {
      if (++i > 60) break;
      if (s === block || s === host) continue;
      const q = s.getBoundingClientRect();
      if (q.width && q.height && r.left < q.right - 0.5 && q.left < r.right - 0.5 && r.top < q.bottom - 0.5 && q.top < r.bottom - 0.5) out.add(s);
    }
    return out;
  }

  function labelOf(block) {
    let el = block;
    for (let i = 0; el && i < 4; i++, el = parentOf(el)) {
      if (el.hasAttribute('aria-label')) return el.getAttribute('aria-label');
      if (/^(button|a|label)$/.test(el.localName) || /^(button|link|tab|menuitem)$/.test(el.getAttribute('role') || '')) break;
    }
    return null;
  }

  function measureNow(st, base) {
    const block = st.block, W = document.documentElement.clientWidth || window.innerWidth;
    const r = { shown: true, width: Math.round(window.innerWidth), lines: null, overflow_px: 0, truncated: false, overlap: false, label_in_name: null };
    if (st.target === 'text') {
      const rg = document.createRange(), tops = [];
      let right = 0;
      for (const n of st.flat.nodes.map((e) => e.node).concat(st.inserted)) {
        if (!n.isConnected || !/\S/.test(n.data)) continue;
        rg.selectNodeContents(n);
        for (const b of rg.getClientRects()) {
          if (b.width < 0.5 || b.height < 0.5) continue;
          if (!tops.some((t) => Math.abs(t - b.top) <= 2)) tops.push(b.top);
          right = Math.max(right, b.right);
        }
      }
      r.lines = tops.length;
      if (right > W + 0.5) r.overflow_px = Math.round(right - W);
    } else if (st.target === 'placeholder' && st.attrEl) {
      const el = st.attrEl, s = css(el);
      const avail = el.clientWidth - parseFloat(s.paddingLeft || 0) - parseFloat(s.paddingRight || 0);
      const over = textWidth(el, el.getAttribute('placeholder') || '') - avail;
      r.lines = 1;
      if (over > 0.5) { r.overflow_px = Math.round(over); r.truncated = true; }
      return r;
    } else {
      return null;
    }
    let el = block;
    for (let i = 0; el && i < 5 && el !== document.body && el !== document.documentElement; i++, el = parentOf(el)) {
      const s = css(el);
      const scroller = /(auto|scroll)/.test(s.overflowX + ' ' + s.overflowY);
      if (scroller && el !== block) break;
      if (s.overflowX !== 'visible' && el.scrollWidth > el.clientWidth + 0.5) r.overflow_px = Math.max(r.overflow_px, Math.round(el.scrollWidth - el.clientWidth));
      if (s.overflowY !== 'visible' && el.scrollHeight > el.clientHeight + 1) r.overflow_px = Math.max(r.overflow_px, Math.round(el.scrollHeight - el.clientHeight));
      if (s.textOverflow === 'ellipsis' && el.scrollWidth > el.clientWidth + 0.5) r.truncated = true;
      const clamp = s.webkitLineClamp || s.getPropertyValue('line-clamp');
      if (clamp && clamp !== 'none' && el.scrollHeight > el.clientHeight + 1) r.truncated = true;
    }
    if (base) { for (const s of siblingHits(block)) if (!base.has(s)) r.overlap = true; }
    const label = labelOf(block);
    if (label != null) {
      const shown = norm(plainOf(expectedText(st, st.row))).toLowerCase();
      r.label_in_name = norm(label).toLowerCase().includes(shown);
    }
    return r;
  }

  // Measure several texts in one task: apply, force layout, measure, restore.
  function measureTexts(o, texts) {
    const st = blank(Object.assign({ row: null }, o));
    const active = pv && pv.block === o.block ? pv.row : undefined;
    const out = [];
    quietly(() => {
      if (active !== undefined) restoreInto(pv);
      try {
        const base = siblingHits(o.block);
        for (const t of texts) {
          st.row = t;
          if (!applyInto(st, t)) { out.push(null); continue; }
          void o.block.offsetWidth;
          out.push(measureNow(st, base));
        }
      } finally {
        restoreInto(st);
        if (active !== undefined && pv) applyInto(pv, active);
      }
    });
    return out;
  }

  const SWEEP = 'button,a,label,h1,h2,h3,h4,h5,h6,th,summary,option,[role=button],[role=tab],[role=menuitem],[role=option]';
  function sweepLocal() {
    const out = [];
    const els = Array.from(document.querySelectorAll(SWEEP)).filter((e) => !(host && host.contains(e)) && visible(e) && hasText(e)).slice(0, 300);
    for (const el of els) {
      const f = flatten(el);
      if (!f.nodes.length) continue;
      const r = measureTexts({ block: el, flat: f, target: 'text', sel: null }, [null])[0];
      out.push({ el, locator: makeLocator(el, f.text), text: plainOf(f.text), tag: el.localName, fit: r });
    }
    return out;
  }

  // ---------------------------------------------------------------- frame ops

  // Operations a frame instance answers for the top instance (or a child for its top).
  // A block under preview no longer matches its fingerprint, so reuse it.
  function frameBlock(msg) {
    if (pv && pv.block.isConnected && pv.loc && msg.locator && pv.loc.path === msg.locator.path) return pv.block;
    return findBlock(msg.locator, msg.alt);
  }
  function frameOp(msg) {
    const o = msg.op;
    if (o === 'restore') { pvStop(); return {}; }
    if (o === 'sweep') return { items: sweepLocal().map((x) => ({ locator: x.locator, text: x.text, tag: x.tag, fit: x.fit })) };
    const block = frameBlock(msg);
    if (!block) return { found: false };
    const f = pv && pv.block === block ? pv.flat : flatten(block);
    const attrEl = msg.target !== 'text' ? controlOf(block) : null;
    const o2 = { block, flat: f, target: msg.target || 'text', sel: msg.sel || null, attrEl, loc: msg.locator };
    if (o === 'measure') return { found: true, results: measureTexts(o2, msg.texts || [null]) };
    if (o === 'preview') {
      if (!pv || pv.block !== block || pv.target !== o2.target) pvStart(o2);
      return { found: true, ok: pvShow(msg.text == null ? null : msg.text) };
    }
    return {};
  }

  function waitFor(fn, ms, step) {
    return new Promise((res) => {
      const t0 = Date.now();
      const tick = () => {
        let v = null;
        try { v = fn(); } catch (e) { v = null; }
        if (v || Date.now() - t0 > ms) res(v || null); else setTimeout(tick, step || 200);
      };
      tick();
    });
  }

  if (MODE === 'measure') {
    window.addEventListener('message', async (e) => {
      if (e.origin !== ORIGIN || e.source !== window.parent || !e.data || e.data.prose !== 'op') return;
      const msg = e.data;
      let res;
      if (msg.op === 'measure' || msg.op === 'preview') {
        await waitFor(() => frameBlock(msg), 3000, 250);
      }
      try { res = frameOp(msg); } catch (err) { res = { error: String(err && err.message) }; }
      window.parent.postMessage({ prose: 'reply', id: msg.id, res }, ORIGIN);
    });
    const ready = () => setTimeout(() => window.parent.postMessage({ prose: 'measure-ready' }, ORIGIN), 300);
    if (document.readyState === 'complete') ready(); else window.addEventListener('load', ready);
    return;
  }

  // ---------------------------------------------------------------- shared shell (top and child)

  function h(tag, props, kids) {
    const el = document.createElement(tag);
    if (props) {
      for (const k of Object.keys(props)) {
        const v = props[k];
        if (v == null || v === false) continue;
        if (k === 'text') el.textContent = String(v);
        else if (k === 'class') el.className = v;
        else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
        else if (k === 'value' || k === 'checked' || k === 'disabled' || k === 'hidden' || k === 'selected') el[k] = v;
        else el.setAttribute(k, v === true ? '' : String(v));
      }
    }
    if (kids != null) add(el, kids);
    return el;
  }
  function add(el, kids) {
    for (const c of [].concat(kids)) {
      if (c == null || c === false) continue;
      el.append(typeof c === 'string' || typeof c === 'number' ? document.createTextNode(String(c)) : c);
    }
    return el;
  }
  function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); return el; }

  host = document.createElement('prose-onpage');
  const root = host.attachShadow({ mode: 'closed' });
  const layer = h('div', { class: 'layer', 'aria-hidden': 'true' });
  const live = h('div', { class: 'sr', 'aria-live': 'polite' });
  const alertR = h('div', { class: 'sr', 'aria-live': 'assertive' });
  root.append(layer, live, alertR);
  for (const t of ['keydown', 'keyup', 'keypress', 'pointerdown', 'pointerup', 'mousedown', 'mouseup', 'click', 'dblclick', 'touchstart', 'touchend', 'input', 'change', 'focusin', 'focusout', 'wheel', 'contextmenu']) {
    host.addEventListener(t, (e) => e.stopPropagation());
  }
  const keepHost = new MutationObserver(() => { if (!dead && !host.isConnected) document.documentElement.appendChild(host); });
  let dead = false;

  let cssReady = false;
  async function loadCss() {
    for (let i = 0; i < 6 && !cssReady; i++) {
      try {
        const r = await fetch('/__prose/onpage.css', { cache: 'no-store', credentials: 'same-origin' });
        if (r.ok) {
          const st = document.createElement('style');
          if (NONCE) st.nonce = NONCE;
          st.textContent = await r.text();
          root.prepend(st);
          cssReady = true;
          return true;
        }
      } catch (e) { /* retry */ }
      await new Promise((res) => setTimeout(res, 500 * (i + 1)));
    }
    return cssReady;
  }

  function announce(text, assertive) {
    const r = assertive ? alertR : live;
    r.textContent = '';
    setTimeout(() => { r.textContent = text; }, 30);
  }

  // Boxes in the layer, placed from client rects.
  function box(cls, rect, label) {
    const b = h('div', { class: 'box ' + cls });
    b.style.left = rect.left + 'px'; b.style.top = rect.top + 'px';
    b.style.width = Math.max(0, rect.width) + 'px'; b.style.height = Math.max(0, rect.height) + 'px';
    if (label) { b.append(h('span', { class: 'tag', text: label })); if (rect.top < 28) b.classList.add('flip'); }
    return b;
  }

  const marks = { hover: null, hoverLabel: '', pick: null, ok: null, okLabel: '', kb: null, cmp: false, flash: null };
  const hoverLayer = h('div'), pickLayer = h('div'), lineLayer = h('div'), shieldLayer = h('div'), veilLayer = h('div');
  layer.append(lineLayer, pickLayer, veilLayer, hoverLayer, shieldLayer);
  const XFRAME = 'This frame comes from another site; its text cannot be picked.';
  const shields = new Map();
  // Pointer events over a cross-origin frame never reach this document, so
  // in pick mode each such frame gets a shield in the overlay's own layer.
  function drawShields() {
    const seen = new Set();
    if (pickMode.on) {
      for (const f of document.querySelectorAll('iframe')) {
        if (f.contentDocument) continue;
        seen.add(f);
        let sh = shields.get(f);
        if (!sh) {
          sh = h('div', { class: 'box shield' });
          sh.addEventListener('pointerenter', () => { marks.hover = f; marks.hoverLabel = XFRAME; schedule(); });
          sh.addEventListener('pointerleave', () => { if (marks.hover === f) { marks.hover = null; schedule(); } });
          sh.addEventListener('click', (e) => { e.preventDefault(); onRefused(XFRAME); });
          shieldLayer.append(sh);
          shields.set(f, sh);
        }
        const r = f.getBoundingClientRect();
        sh.style.left = r.left + 'px'; sh.style.top = r.top + 'px'; sh.style.width = r.width + 'px'; sh.style.height = r.height + 'px';
      }
    }
    for (const [f, sh] of shields) if (!seen.has(f)) { sh.remove(); shields.delete(f); }
  }
  let rafPending = false;
  function schedule() {
    if (rafPending || dead) return;
    rafPending = true;
    requestAnimationFrame(() => { rafPending = false; relayout(); });
  }
  function relayout() {
    clear(hoverLayer); clear(pickLayer);
    const el = marks.kb || marks.hover;
    if (el && el.isConnected) hoverLayer.append(box('hover', el.getBoundingClientRect(), marks.hoverLabel));
    if (marks.pick && marks.pick.isConnected) pickLayer.append(box('picked' + (marks.cmp ? ' cmp' : ''), marks.pick.getBoundingClientRect()));
    if (marks.ok && marks.ok.isConnected) pickLayer.append(box('ok', marks.ok.getBoundingClientRect(), marks.okLabel));
    if (marks.flash) {
      const vh = window.innerHeight;
      for (const e of marks.flash) {
        if (!e.isConnected) continue;
        const r = e.getBoundingClientRect();
        if (r.bottom >= 0 && r.top <= vh && r.width) pickLayer.append(box('flash', r));
      }
    }
    drawShields();
    drawLines();
    placeVeil();
  }
  let drawLines = () => {};
  let placeVeil = () => {};
  let hitsDirty = () => {};
  window.addEventListener('scroll', schedule, { capture: true, passive: true });
  window.addEventListener('resize', schedule, { passive: true });

  function labelFor(el, text) {
    const role = el.getAttribute('role');
    return (role || el.localName) + ' \u00b7 "' + clip(plainOf(text), 40) + '"';
  }

  // What pointer or key targets: a block, or a refusal with the element to outline.
  function targetFrom(path) {
    if (!path || !path.length) return null;
    if (path.includes(host)) return null;
    const first = path.find((n) => n && n.nodeType === 1);
    if (!first) return null;
    if (first.localName === 'iframe') {
      let same = false;
      try { same = !!first.contentDocument; } catch (e) { same = false; }
      if (!same) return { refuse: XFRAME, el: first };
      return null;
    }
    if (first.localName === 'canvas') return { refuse: 'Canvas text cannot be picked.', el: first };
    if (first.localName === 'input' && (first.type || '').toLowerCase() === 'password') return { refuse: 'Password fields cannot be picked.', el: first };
    if (first.localName === 'img' && !first.hasAttribute('alt')) return { refuse: 'This image has no alt text; there is nothing to pick.', el: first };
    if (first.localName.includes('-') && !first.shadowRoot && !hasText(first) && first.getBoundingClientRect().width > 0) {
      return { refuse: "This text is inside a closed component; pick it in the component's source instead.", el: first };
    }
    if (/^(input|textarea|select|img)$/.test(first.localName)) {
      const a = attrTargets(first);
      if (a.length) return { block: first, attrOnly: true };
    }
    let start = first;
    if (start.closest && start.closest('[contenteditable=""],[contenteditable="true"]')) return { refuse: 'Text being edited in a field is never read.', el: start };
    const b = (function climb(el) {
      while (el) {
        if (el === host) return null;
        if (SKIP.has(el.localName)) return null;
        if (isBlock(el)) return el;
        el = parentOf(el);
      }
      return null;
    })(start);
    return b ? { block: b } : null;
  }

  const ATTRS = ['aria-label', 'title', 'alt', 'placeholder'];
  function attrTargets(el) {
    const c = controlOf(el);
    if (c.localName === 'input' && (c.type || '').toLowerCase() === 'password') return [];
    return ATTRS.filter((a) => c.hasAttribute(a) && norm(c.getAttribute(a)));
  }

  function buildPick(block, selRange, attrOnly) {
    const f = flatten(block);
    let sel = null;
    if (selRange) {
      const toOff = (node, off) => {
        if (node.nodeType === 3) {
          const e = f.nodes.find((x) => x.node === node);
          if (e) return e.map[Math.min(off, e.map.length - 1)];
        }
        const r = document.createRange();
        r.setStart(node, off);
        for (const e of f.nodes) if (r.comparePoint(e.node, 0) >= 0) return e.start;
        return f.text.length;
      };
      let s = toOff(selRange.startContainer, selRange.startOffset), e = toOff(selRange.endContainer, selRange.endOffset);
      while (s < e && f.text[s] === ' ') s++;
      while (e > s && f.text[e - 1] === ' ') e--;
      if (e > s && !(s === 0 && e === f.text.length)) sel = { start: s, end: e };
    }
    const c = controlOf(block);
    const attrs = {};
    for (const a of ATTRS) attrs[a] = c.hasAttribute(a) ? c.getAttribute(a) : null;
    attrs.type = c.localName === 'input' || c.localName === 'button' ? c.getAttribute('type') : null;
    const targets = attrTargets(block);
    return {
      flat: f,
      pick: {
        id: null,
        text: f.text,
        tokens: f.tokens,
        selection: sel,
        target: attrOnly && targets.length ? targets[0] : 'text',
        element: { tag: block.localName, role: block.getAttribute('role'), attrs, locator: makeLocator(block, f.text) },
        neighbors: neighborsOf(block),
        page: { url: location.href, title: document.title, lang: document.documentElement.lang || null },
        fit: { now: null, narrow: null },
        place: null,
      },
      targets,
    };
  }

  // ---------------------------------------------------------------- pick mode (top and child)

  const pickMode = { on: false, collect: false, kbList: null, kbIndex: -1 };
  let onPicked = () => {};
  let onRefused = () => {};

  function setPickMode(on, collect) {
    pickMode.on = on;
    pickMode.collect = !!collect;
    pickMode.kbList = null;
    marks.hover = null; marks.kb = null;
    host.toggleAttribute('data-picking', on);
    schedule();
  }

  // Focus rings are for the keyboard. After a pointer press, focus that the script moves (into
  // the dock, to the bench, back to the pill) keeps no ring until a key is pressed; a shortcut
  // with Ctrl or Cmd and a lone modifier key leave the mode as it is. Registered before the
  // pick-mode listeners, which stop these events.
  let pointerMode = false;
  const modeEls = [];
  function inputMode(p, force) {
    if (p === pointerMode && !force) return;
    pointerMode = p;
    for (const el of modeEls) el.classList.toggle('ptr', p);
  }
  window.addEventListener('pointerdown', () => inputMode(true), true);
  window.addEventListener('keydown', (e) => { if (!e.ctrlKey && !e.metaKey && !/^(Shift|Alt|Control|Meta|AltGraph|CapsLock)$/.test(e.key)) inputMode(false); }, true);

  function swallow(e) {
    if (!pickMode.on) return false;
    if (e.composedPath().includes(host)) return false;
    e.preventDefault();
    e.stopImmediatePropagation();
    return true;
  }
  for (const t of ['pointerdown', 'mousedown', 'mouseup', 'touchstart', 'pointerup', 'auxclick', 'dblclick']) {
    window.addEventListener(t, swallow, { capture: true, passive: false });
  }
  window.addEventListener('click', (e) => {
    if (!swallow(e)) return;
    const t = targetFrom(e.composedPath());
    if (!t) return;
    if (t.refuse) { onRefused(t.refuse); return; }
    onPicked(t.block, null, t.attrOnly);
  }, { capture: true });
  window.addEventListener('pointermove', (e) => {
    if (!pickMode.on || e.composedPath().includes(host)) return;
    const t = targetFrom(e.composedPath());
    marks.kb = null;
    if (!t) { marks.hover = null; schedule(); return; }
    marks.hover = t.block || t.el;
    marks.hoverLabel = t.refuse ? t.refuse : labelFor(t.block, t.attrOnly ? (controlOf(t.block).getAttribute(attrTargets(t.block)[0]) || '') : flatten(t.block).text);
    schedule();
  }, { capture: true, passive: true });

  function kbMove(dir) {
    if (!pickMode.kbList) pickMode.kbList = allBlocks({ cap: 4000 });
    const list = pickMode.kbList;
    if (!list.length) return;
    let cur = marks.kb && list.indexOf(marks.kb);
    if (cur == null || cur < 0) {
      cur = list.findIndex((b) => b.getBoundingClientRect().bottom > 0);
      if (cur < 0) cur = 0;
      if (dir === 'down' || dir === 'up') dir = 'stay';
    }
    let next = list[cur];
    if (dir === 'down') next = list[Math.min(list.length - 1, cur + 1)];
    else if (dir === 'up') next = list[Math.max(0, cur - 1)];
    else if (dir === 'left') { let p = parentOf(list[cur]); while (p && !list.includes(p)) p = parentOf(p); if (p) next = p; }
    else if (dir === 'right') { const c = list.slice(cur + 1).find((b) => list[cur].contains(b)); if (c) next = c; }
    marks.kb = next;
    marks.hoverLabel = labelFor(next, flatten(next).text);
    next.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    announce(marks.hoverLabel);
    schedule();
  }

  function pickKeys(e) {
    if (!pickMode.on) return false;
    const path = e.composedPath();
    if (path.includes(host) && /^(input|textarea|select)$/.test((path[0] && path[0].localName) || '')) return false;
    const map = { ArrowDown: 'down', ArrowUp: 'up', ArrowLeft: 'left', ArrowRight: 'right' };
    if (map[e.key]) { e.preventDefault(); e.stopImmediatePropagation(); kbMove(map[e.key]); return true; }
    if (e.key === 'Enter' && marks.kb) { e.preventDefault(); e.stopImmediatePropagation(); onPicked(marks.kb, null, false); return true; }
    if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); onEscPick(); return true; }
    return false;
  }
  let onEscPick = () => setPickMode(false);

  function selectionPick() {
    const s = window.getSelection();
    if (!s || s.isCollapsed || !s.rangeCount) return false;
    const r = s.getRangeAt(0);
    const a = targetFrom([r.startContainer.nodeType === 1 ? r.startContainer : r.startContainer.parentElement]);
    const b = targetFrom([r.endContainer.nodeType === 1 ? r.endContainer : r.endContainer.parentElement]);
    if (!a || !b || !a.block || a.block !== b.block) { onRefused('Select within one paragraph or label.'); return true; }
    onPicked(a.block, r, false);
    return true;
  }

  function inPassword(e) {
    const t = e.composedPath()[0];
    return t && t.localName === 'input' && (t.type || '').toLowerCase() === 'password';
  }

  // ---------------------------------------------------------------- child frame instance

  if (MODE === 'child') {
    document.documentElement.appendChild(host);
    keepHost.observe(document.documentElement, { childList: true });
    loadCss();
    const top = window.top;
    const tell = (m) => top.postMessage(Object.assign({ prose: 'child' }, m), ORIGIN);
    onPicked = (block, range, attrOnly) => {
      const b = buildPick(block, range, attrOnly);
      tell({ kind: 'pick', pick: b.pick, targets: b.targets });
    };
    onRefused = (msg) => tell({ kind: 'refused', text: msg });
    onEscPick = () => { setPickMode(false); tell({ kind: 'pick-off' }); };
    window.addEventListener('keydown', (e) => {
      if (e.altKey && e.shiftKey && (e.code === 'KeyP' || e.code === 'KeyO') && !inPassword(e)) {
        e.preventDefault();
        if (e.code === 'KeyP' && selectionPick()) return;
        tell({ kind: 'key', code: e.code });
        return;
      }
      pickKeys(e);
    }, { capture: true });
    window.addEventListener('message', (e) => {
      if (e.origin !== ORIGIN || e.source !== top || !e.data || !e.data.prose) return;
      const m = e.data;
      if (m.prose === 'pickmode') setPickMode(!!m.on, m.collect);
      else if (m.prose === 'op') {
        let res;
        try { res = frameOp(m); } catch (err) { res = { error: String(err && err.message) }; }
        tell({ kind: 'reply', id: m.id, res });
      } else if (m.prose === 'end') { pvStop(); dead = true; host.remove(); }
    });
    window.addEventListener('pagehide', () => pvStop());
    docObs = new MutationObserver(schedule);
    docObs.observe(document.documentElement, { subtree: true, childList: true, characterData: true });
    return;
  }

  // ================================================================ top instance

  const STORE = 'prose-onpage:' + SID;
  const saved = (() => { try { return JSON.parse(sessionStorage.getItem(STORE) || 'null') || {}; } catch (e) { return {}; } })();
  const PILL_KEY = 'prose-onpage-pill';

  const S = {
    conn: 'connecting', presence: 'away', srv: null, mode: STATIC ? 'static' : 'proxy',
    pick: null, block: null, flat: null, targets: [], remote: null, remoteChain: null,
    phase: null, place: null, pendingPlace: null, lastPrompt: '',
    bench: null, fit: {}, active: null, held: null, flipped: false, edits: {}, editing: null, refining: null,
    decided: null, proposals: {}, trials: {}, cands: null, candVerdict: {}, drops: {},
    profile: null, scan: null, keepOnce: new Set(), showLines: true, medium: 'docs',
    sweep: null, sweeping: false, narrowView: false, tab: 'text', samples: [], aiFree: false,
    verify: {}, watch: [], dock: { open: false, side: 'auto', width: 360 }, notices: {}, waitingAway: false,
  };

  // ---------- network

  function restarted() {
    if (S.conn === 'restarted' || S.conn === 'ended') return;
    S.conn = 'restarted';
    if (es) { es.close(); es = null; }
    setNotice('conn', 'Prose restarted. Reload to reconnect.', 'problem', { label: 'Reload', fn: () => { save(); location.reload(); } });
    announce('Prose restarted. Reload to reconnect.', true);
    render();
  }

  async function api(path, opts) {
    opts = opts || {};
    const headers = { 'X-Prose-Page': TOKEN };
    let body;
    if (opts.json !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(opts.json); }
    let res;
    try {
      res = await fetch(path, { method: body ? 'POST' : 'GET', headers, body, credentials: 'same-origin', cache: 'no-store', signal: opts.signal });
    } catch (e) {
      return { ok: false, status: 0, data: null };
    }
    if (res.status === 401) restarted();
    let data = null;
    const ct = res.headers.get('content-type') || '';
    try { data = ct.includes('json') ? await res.json() : await res.text(); } catch (e) { data = null; }
    return { ok: res.ok, status: res.status, data };
  }

  const PLAIN_409 = {
    busy: 'Another request is still waiting for the agent.',
    phase: 'That step no longer applies.',
    changed: 'The change was updated after you saw it. Look at the new diff, then answer again.',
    debris_fix_only: 'Debris can only be fixed, never kept.',
  };

  function explain(r, what) {
    if (r.ok || r.status === 401) return;
    const d = r.data && typeof r.data === 'object' ? r.data : {};
    let text;
    if (r.status === 0) text = 'Lost contact with prose; ' + (what || 'that') + ' was not sent. Your text is kept.';
    else if (r.status === 409) text = (PLAIN_409[d.error] || 'That was refused: ' + (d.error || 'conflict') + '.') + (d.message && d.error !== 'busy' ? ' ' + d.message : '');
    else if (r.status === 413) text = 'That is too long to send.';
    else text = 'Prose refused that' + (d.message ? ': ' + d.message : '.');
    say(text, 'problem');
  }

  async function send(type, fields, what) {
    if (S.conn === 'connecting' || S.conn === 'down') await waitFor(() => S.conn === 'open', 5000, 100);
    if (S.conn !== 'open') { say('Not connected to prose; nothing was sent. Your text is kept.', 'problem'); return { ok: false, status: 0 }; }
    const r = await api('/__prose/event', { json: Object.assign({ type }, fields || {}) });
    if (!r.ok && !(r.status === 409 && r.data && r.data.error === 'busy' && type === 'ask')) explain(r, what);
    return r;
  }

  let es = null, backoff = 1000, retryTimer = null;
  function connect() {
    if (dead || S.conn === 'restarted' || S.conn === 'ended') return;
    clearTimeout(retryTimer);
    if (es) es.close();
    es = new EventSource('/__prose/feed?k=' + encodeURIComponent(TOKEN));
    es.onopen = () => {
      backoff = 1000;
      S.conn = 'open';
      setNotice('conn', null);
      render();
    };
    es.addEventListener('state', (e) => { let d; try { d = JSON.parse(e.data); } catch (x) { return; } onState(d); });
    es.addEventListener('message', (e) => { let d; try { d = JSON.parse(e.data); } catch (x) { return; } onMessage(d); });
    es.onerror = () => {
      if (es) es.close();
      es = null;
      if (S.conn === 'restarted' || S.conn === 'ended' || dead) return;
      const was = S.conn;
      S.conn = 'down';
      probe().then((status) => {
        if (status === 401 || status === 403) { restarted(); return; }
        setNotice('conn', 'Lost contact with prose. Retrying\u2026', 'problem');
        if (was === 'open') announce('Lost contact with prose.', true);
        render();
        retryTimer = setTimeout(connect, backoff);
        backoff = Math.min(15000, backoff * 2);
      });
    };
  }
  async function probe() {
    const ac = new AbortController();
    const t = setTimeout(() => ac.abort(), 3000);
    try {
      const r = await fetch('/__prose/feed?k=' + encodeURIComponent(TOKEN), { cache: 'no-store', signal: ac.signal });
      ac.abort();
      return r.status;
    } catch (e) { return 0; } finally { clearTimeout(t); }
  }
  const reconnectNow = () => { if (S.conn === 'down') { backoff = 1000; connect(); } };
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') reconnectNow(); });
  window.addEventListener('online', reconnectNow);

  // ---------- server state and messages

  const listOf = (v, key) => (Array.isArray(v) ? v : v && typeof v === 'object' ? Object.keys(v).map((k) => Object.assign({ [key]: k }, v[k])) : []);

  function onState(st) {
    S.srv = st;
    if (st.presence) S.presence = st.presence;
    if (st.medium && !saved.medium && !S.mediumSet) S.medium = st.medium;
    for (const p of listOf(st.proposals, 'proposal')) if (p.proposal) S.proposals[p.proposal] = Object.assign(S.proposals[p.proposal] || {}, p);
    for (const t of listOf(st.trials, 'trial')) if (t.trial) S.trials[t.trial] = Object.assign(S.trials[t.trial] || {}, t);
    const ko = st.keep_once || [];
    S.keepOnce = new Set(ko.map((x) => (typeof x === 'string' ? x : x && (x.hit || x.id))).filter(Boolean));
    S.keepOnceItems = ko.filter((x) => x && typeof x === 'object');
    if (st.profile && !S.profile) S.profileSummary = st.profile;
    // candidates waiting for verdicts come back after a reload; once answered (here or in
    // another tab) the server stops sending them
    if (st.candidates && st.candidates.items && !S.cands) { S.cands = st.candidates; S.candVerdict = {}; }
    else if (!st.candidates && S.cands) S.cands = null;
    const picks = listOf(st.picks, 'id');
    if (S.pick && S.pick.id) {
      const rec = picks.find((p) => p.id === S.pick.id);
      if (rec) {
        S.phase = rec.phase || S.phase;
        if (rec.bench && rec.bench.rows) setBench(rec.bench, false);
      }
    } else if (!S.pick) {
      const open = picks.filter((p) => p.pick && p.phase && !/^(cancelled)$/.test(p.phase));
      const rec = open[open.length - 1];
      if (rec) adoptPick(rec.pick, rec);
    }
    if (st.ended) { unmount(); return; }
    render();
  }

  function onMessage(m) {
    if (!m || !m.type) return;
    const mine = (id) => S.pick && id && S.pick.id === id;
    switch (m.type) {
      case 'taken':
        if (mine(m.pick)) { S.phase = S.phase === 'refining' ? 'refining' : 'writing'; S.taken = true; }
        break;
      case 'bench':
        if (mine(m.pick)) {
          const wasRefine = S.phase === 'refining';
          veilEnd(true);
          S.phase = 'bench'; S.taken = false;
          setBench(m, wasRefine || !!S.bench);
          announce((S.bench.rows.length - 1) + ' options; use arrow keys to preview');
          S.tab = 'text';
          openDock();
          if (root.activeElement) setTimeout(() => benchList.focus(), 0);
        }
        break;
      case 'say':
        S.veilDone = true; veilEnd(false);
        say(m.text || '', m.level === 'problem' ? 'problem' : 'info');
        if (m.level === 'problem' && mine(m.pick) && /^(asked|writing|refining)$/.test(S.phase || '')) {
          S.phase = S.phase === 'refining' ? 'bench' : 'located';
          S.taken = false;
          if (S.lastPrompt && !promptBox.value) promptBox.value = S.lastPrompt;
        }
        break;
      case 'places':
        if (mine(m.pick)) { S.place = { status: 'ambiguous', candidates: m.candidates || [] }; S.placeAsked = true; announce('Choose where this text lives.'); }
        break;
      case 'proposal':
        S.veilDone = true; veilEnd(false);
        S.proposals[m.proposal] = Object.assign(S.proposals[m.proposal] || {}, m, { phase: 'proposed' });
        announce('Proposal ready: ' + (m.file || '') + (m.line ? ':' + m.line : ''));
        if (!S.pick || m.pick === S.pick.id) { S.tab = 'text'; openDock(); }
        break;
      case 'applied':
        S.proposals[m.proposal] = Object.assign(S.proposals[m.proposal] || {}, { phase: 'applied', applied: m });
        verifyStart(m);
        break;
      case 'trial':
        S.trials[m.trial] = Object.assign(S.trials[m.trial] || {}, m, { phase: 'shown' });
        announce('Profile lines ready for your yes in the Voice tab.');
        break;
      case 'written':
        if (S.trials[m.trial]) S.trials[m.trial].phase = 'written';
        announce('Written to your voice profile.');
        loadProfile();
        break;
      case 'voice-candidates':
        S.cands = m; S.candVerdict = {};
        announce((m.items || []).length + ' candidates from your samples in the Voice tab.');
        break;
      case 'source-changed':
        sourceChanged(m.path);
        break;
      case 'ended':
        unmount();
        return;
      default:
        break;
    }
    render();
  }

  function sourceChanged(path) {
    const p = String(path || '').replace(/^\/+/, '');
    const here = location.pathname.replace(/^\/+/, '');
    const match = p === here || p === here + 'index.html' || p === (here ? here + '/index.html' : 'index.html') || (!here && p === 'index.html');
    if (!match) return;
    if (pv && pv.row != null) {
      setNotice('src', 'This file changed on disk. Reload', 'info', { label: 'Reload', fn: () => { save(); location.reload(); } });
      render();
    } else { save(); location.reload(); }
  }

  // ---------- notices

  function setNotice(key, text, level, action) {
    if (!text) delete S.notices[key]; else S.notices[key] = { text, level: level || 'info', action, at: Date.now() };
  }
  function say(text, level) {
    setNotice('msg', text, level);
    announce(text, level === 'problem');
    render();
  }

  // ---------- pick lifecycle

  function nextPickId() {
    let max = saved.pickSeq || 0;
    for (const p of listOf(S.srv && S.srv.picks, 'id')) { const n = parseInt(String(p.id).replace(/^p/, ''), 10); if (n > max) max = n; }
    for (const p of Object.values(S.proposals)) { const n = parseInt(String(p.pick || '').replace(/^p/, ''), 10); if (n > max) max = n; }
    saved.pickSeq = max + 1;
    return 'p' + (max + 1);
  }

  function currentText() {
    if (!S.pick) return '';
    if (S.pick.target !== 'text') return S.pick.element.attrs[S.pick.target] || '';
    const sel = S.pick.selection;
    return sel ? S.pick.text.slice(sel.start, sel.end) : S.pick.text;
  }

  function localOpts() {
    return { block: S.block, flat: S.flat, target: S.pick.target, sel: S.pick.target === 'text' ? S.pick.selection : null, attrEl: S.block ? controlOf(S.block) : null, loc: S.pick.element.locator };
  }

  function resetPickState() {
    stopPreview();
    veilStop();
    S.bench = null; S.fit = {}; S.active = null; S.held = null; S.flipped = false; S.edits = {}; S.editing = null; S.refining = null;
    S.decided = null; S.place = null; S.pendingPlace = null; S.phase = null; S.taken = false; S.placeAsked = false;
  }

  function takePick(built, block, remote) {
    resetPickState();
    S.pick = built.pick;
    S.targets = built.targets;
    S.block = block;
    S.flat = built.flat || (block ? flatten(block) : null);
    S.remote = remote || null;
    marks.pick = block;
    marks.ok = null;
    if (S.dock.open) placeDock();
    setPickMode(false);
    broadcastPickMode(false);
    S.tab = 'text';
    openDock(true);
    if (S.pick.text.length > 4000 && !S.pick.selection) {
      say('Select a part of it: this block is over 4000 characters.', 'problem');
      S.pick = null; marks.pick = null; render(); return;
    }
    if (S.pick.selection && S.pick.selection.end - S.pick.selection.start > 4000) {
      say('Select a part of it: the selection is over 4000 characters.', 'problem');
      S.pick = null; marks.pick = null; render(); return;
    }
    render();
    measureCurrent();
    locate();
    save();
  }

  function adoptPick(p, rec) {
    resetPickState();
    S.pick = p;
    S.block = (p.element && p.element.locator && !(p.element.locator.frame || []).length) ? findBlock(p.element.locator, null, p.neighbors) : null;
    S.flat = S.block ? flatten(S.block) : null;
    S.targets = S.block ? attrTargets(S.block) : [];
    S.place = p.place || null;
    marks.pick = S.block;
    if (rec) { S.phase = rec.phase || null; if (rec.bench && rec.bench.rows) setBench(rec.bench, false); }
    if (S.flat && S.flat.text !== p.text) S.flat = null;
  }

  function onPickedTop(block, range, attrOnly) {
    if (pickMode.collect) { collectSample(block); return; }
    takePick(buildPick(block, range, attrOnly), block, null);
  }
  onPicked = onPickedTop;
  onRefused = (msg) => { say(msg, 'info'); };
  onEscPick = () => { setPickMode(false); broadcastPickMode(false); render(); };

  async function locate() {
    const id = S.pick;
    setTimeout(() => { if (S.pick === id && !S.place) { S.placeSlow = true; render(); } }, 1000);
    const r = await api('/__prose/locate', { json: { pick: pickPayload() } });
    if (S.pick !== id) return;
    S.placeSlow = false;
    if (r.ok && r.data && typeof r.data === 'object') {
      S.place = r.data;
      announce('Picked "' + clip(plainOf(currentText()), 60) + '". ' + placeLine());
    } else {
      S.place = { status: 'unknown', candidates: [] };
      announce('Picked "' + clip(plainOf(currentText()), 60) + '".');
    }
    render();
  }

  function placeLine() {
    const p = S.place;
    if (!p) return S.placeSlow ? 'Finding where it lives\u2026' : '';
    if (p.status === 'found' && p.candidates && p.candidates[0]) {
      const c = p.candidates[0];
      return c.file + ':' + c.line + (c.key ? ' \u00b7 key ' + c.key : '');
    }
    if (p.status === 'ambiguous') {
      if (S.pendingPlace != null && p.candidates[S.pendingPlace]) { const c = p.candidates[S.pendingPlace]; return 'Chosen: ' + c.file + ':' + c.line; }
      return 'Appears in ' + (p.candidates || []).length + ' places, choose one';
    }
    if (p.status === 'not_found') return 'Not found in source (looks built at runtime)';
    return 'Location not checked';
  }

  function pickPayload() {
    const p = Object.assign({}, S.pick);
    if (S.place && S.place.status !== 'unknown') p.place = S.place; else p.place = null;
    return p;
  }

  // ---------- fit

  async function frameCall(win, msg, ms) {
    return new Promise((res) => {
      const id = 'q' + Math.random().toString(36).slice(2);
      const t = setTimeout(() => { delete waiting[id]; res(null); }, ms || 15000);
      waiting[id] = (v) => { clearTimeout(t); res(v); };
      win.postMessage(Object.assign({ prose: 'op', id }, msg), ORIGIN);
    });
  }
  const waiting = {};

  const NF = { wrap: null, el: null, url: '', ready: null, readyRes: null, shown: false };
  function narrowFrame() {
    if (!NARROW) return null;
    if (!NF.el) {
      NF.wrap = h('div', { class: 'nf' });
      if (supportsPopover) NF.wrap.setAttribute('popover', 'manual');
      NF.el = h('iframe', { name: 'prose-measure-' + Math.random().toString(36).slice(2, 10), title: 'Page at ' + NARROW + ' px', 'aria-hidden': 'true', tabindex: '-1', width: String(NARROW), height: String(window.innerHeight) });
      NF.el.inert = true;
      NF.wrap.append(NF.el);
      root.append(NF.wrap);
      if (supportsPopover) { try { NF.wrap.showPopover(); } catch (e) { /* ignore */ } }
    }
    if (NF.url !== location.href) {
      NF.url = location.href;
      NF.ready = new Promise((res) => { NF.readyRes = res; });
      NF.el.src = location.href;
    }
    return NF;
  }

  async function narrowCall(msg) {
    const nf = narrowFrame();
    if (!nf) return null;
    const ok = await Promise.race([nf.ready.then(() => true), new Promise((r) => setTimeout(() => r(false), 15000))]);
    if (!ok || !nf.el.contentWindow) return null;
    return frameCall(nf.el.contentWindow, msg, 15000);
  }

  function opMsg(op, extra) {
    const loc = Object.assign({}, S.pick.element.locator, { frame: [] });
    return Object.assign({ op, locator: loc, target: S.pick.target, sel: S.pick.target === 'text' ? S.pick.selection : null }, extra);
  }

  async function measureAt(texts) {
    if (S.remote) {
      const r = await frameCall(S.remote, opMsg('measure', { texts }), 5000);
      return r && r.found ? r.results : texts.map(() => null);
    }
    if (!S.block || !S.block.isConnected || !S.flat) return texts.map(() => null);
    return measureTexts(localOpts(), texts);
  }

  // at or under the narrow width the page already is the narrow view: one measurement
  const atNarrow = () => !!NARROW && window.innerWidth <= NARROW;

  async function measureNarrow(texts) {
    if (atNarrow()) return texts.map(() => null);
    if (!NARROW || S.remote || (S.pick.element.locator.frame || []).length || !['text', 'placeholder'].includes(S.pick.target)) return texts.map(() => undefined);
    const r = await narrowCall(opMsg('measure', { texts }));
    if (!r) return texts.map(() => undefined);
    if (!r.found) return texts.map(() => ({ shown: false, width: NARROW }));
    return r.results;
  }

  async function measureCurrent() {
    const pick = S.pick;
    const now = await measureAt([null]);
    if (S.pick !== pick) return;
    S.fit[0] = { now: now[0], narrow: S.fit[0] ? S.fit[0].narrow : undefined };
    pick.fit.now = now[0];
    render();
    const nar = await measureNarrow([null]);
    if (S.pick !== pick) return;
    S.fit[0].narrow = nar[0];
    pick.fit.narrow = nar[0] === undefined ? null : nar[0];
    render();
  }

  async function measureBench() {
    if (!S.bench) return;
    const pick = S.pick, rows = S.bench.rows;
    const texts = rows.map((r) => (r.n === 0 ? null : r.text));
    const now = await measureAt(texts);
    if (S.pick !== pick) return;
    rows.forEach((r, i) => { S.fit[r.n] = { now: now[i], narrow: S.fit[r.n] && S.fit[r.n].text === r.text ? S.fit[r.n].narrow : undefined, text: r.text }; });
    render();
    const nar = await measureNarrow(texts);
    if (S.pick !== pick) return;
    rows.forEach((r, i) => { if (S.fit[r.n]) S.fit[r.n].narrow = nar[i] === undefined ? null : nar[i]; });
    render();
  }

  function badges(r, o, narrow) {
    const pre = narrow ? 'narrow: ' : '';
    if (r === undefined) return [{ cls: 'wait', text: pre + 'checking\u2026' }];
    if (r === null) return [{ cls: 'na', text: narrow ? 'narrow: not checked' : 'not measured' }];
    if (r.shown === false) return [{ cls: 'na', text: 'narrow: not shown at ' + NARROW + ' px' }];
    if (r.lines == null && r.label_in_name == null) return [{ cls: 'na', text: pre + 'not visible text' }];
    const out = [];
    const tip = 'lines ' + r.lines + ', overflow ' + r.overflow_px + ' px' + (r.truncated ? ', cut off' : '') + ', at ' + r.width + ' px wide';
    const base = o || { lines: r.lines, overflow_px: 0, truncated: false, label_in_name: r.label_in_name };
    if (o && r.lines !== o.lines && r.lines != null && o.lines != null) out.push({ cls: r.lines > o.lines ? 'warn' : 'info', text: pre + o.lines + ' \u2192 ' + r.lines + ' lines', tip });
    if (r.overflow_px > (base.overflow_px || 0)) out.push({ cls: 'bad', text: pre + 'overflows ' + r.overflow_px + ' px', tip });
    if (r.truncated && !base.truncated) out.push({ cls: 'bad', text: pre + 'cut off', tip });
    if (r.overlap) out.push({ cls: 'bad', text: pre + 'overlaps', tip });
    if (base.label_in_name === true && r.label_in_name === false) out.push({ cls: 'warn', text: pre + 'label no longer matches', tip });
    if (!out.some((b) => b.cls === 'bad' || b.cls === 'warn')) out.unshift({ cls: 'ok', text: pre + 'fits', tip });
    return out;
  }

  function fitSummary(r, narrow) {
    const pre = narrow ? 'Narrow (' + NARROW + ' px): ' : 'Now (' + window.innerWidth + ' px): ';
    if (r === undefined) return pre + 'checking\u2026';
    if (r === null) return pre + 'not checked';
    if (r.shown === false) return pre + 'not shown at this width';
    if (r.lines == null) return pre + 'not visible text';
    const bits = [r.lines + (r.lines === 1 ? ' line' : ' lines')];
    if (r.overflow_px) bits.push('overflows ' + r.overflow_px + ' px');
    if (r.truncated) bits.push('cut off');
    if (!r.overflow_px && !r.truncated) bits.push('fits');
    return pre + bits.join(', ');
  }

  // ---------- previews from the dock

  function stopPreview() {
    S.holding = null;
    marks.cmp = false;
    if (S.remote) S.remote.postMessage({ prose: 'op', op: 'restore', id: 'x' }, ORIGIN);
    pvStop();
    if (S.narrowView && NF.el && NF.el.contentWindow) NF.el.contentWindow.postMessage({ prose: 'op', op: 'restore', id: 'x' }, ORIGIN);
    schedule(); // the restored text may change the block's size; redraw its outline
  }

  function rowText(n) {
    if (!S.bench) return null;
    const r = S.bench.rows.find((x) => x.n === n);
    if (!r || r.n === 0) return null;
    return S.editing === n && editBox.value ? editBox.value : r.text;
  }

  function showRow(n) {
    S.active = n;
    marks.cmp = n != null && n !== 0;
    pushPreview(n == null ? null : rowText(n));
    save();
  }

  function pushPreview(text) {
    if (V.ending) veilStop();
    if (S.remote) {
      S.remote.postMessage({ prose: 'op', id: 'x', ...opMsg('preview', { text }) }, ORIGIN);
    } else if (S.block && S.block.isConnected && S.flat) {
      if (!pv || pv.block !== S.block || pv.target !== S.pick.target) pvStart(localOpts());
      if (!pvShow(text) && text != null) say('This option changes the inline structure, so it cannot be previewed.', 'info');
      if (S.dock.side === 'auto') placeDock(); else keepPickVisible();
      schedule();
    }
    if (S.narrowView && NF.el && NF.el.contentWindow && NF.ready) {
      NF.ready.then(() => NF.el.contentWindow.postMessage({ prose: 'op', id: 'x', ...opMsg('preview', { text }) }, ORIGIN));
    }
    schedule();
  }

  ui = {
    say: (t, l) => say(t, l),
    previewLost: () => { S.active = null; if (S.holding != null) S.holdLost = true; S.holding = null; render(); },
  };

  // While a diff for the chosen option waits for its answer, the page keeps showing that
  // option. Approve keeps it until the write lands (the reload shows the file); decline,
  // cancel or a new request put the current text back.
  function holdText() {
    const d = S.decided;
    if (!d || d.text == null || !S.pick || !S.pick.id || !/^(variant|edited)$/.test(d.choice) || S.holdLost) return null;
    const open = Object.values(S.proposals).some((p) => p.pick === S.pick.id && !p.revert && /^(proposed|approved|stale)$/.test(p.phase || (p.diff ? 'proposed' : '')));
    return open ? d.text : null;
  }
  function syncHold() {
    const t = holdText();
    if (t != null) {
      if (S.active != null) return; // the reader is looking through the rows
      const shown = S.remote ? S.holding === t : !!(pv && pv.row === t);
      if (!shown && (S.remote || (S.block && S.block.isConnected && S.flat))) { pushPreview(t); S.holding = t; }
    } else if (S.holding != null) {
      if (S.active == null) stopPreview();
      S.holding = null;
    }
  }

  // ---------- page tone: the cover and deck follow the page's own light or dark

  let toneCtx = null;
  function rgbaOf(c) {
    if (!toneCtx) { const cv = document.createElement('canvas'); cv.width = cv.height = 1; toneCtx = cv.getContext('2d', { willReadFrequently: true }); }
    toneCtx.clearRect(0, 0, 1, 1);
    toneCtx.fillStyle = '#000';
    toneCtx.fillStyle = c;
    toneCtx.fillRect(0, 0, 1, 1);
    const d = toneCtx.getImageData(0, 0, 1, 1).data;
    return [d[0], d[1], d[2], d[3] / 255];
  }
  function pageTone() {
    for (const el of [document.body, document.documentElement]) {
      if (!el) continue;
      const c = rgbaOf(css(el).backgroundColor);
      if (c[3] <= 0.5) continue;
      const lin = (v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
      return 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]) > 0.4 ? 'light' : 'dark';
    }
    return null;
  }
  function applyTone() {
    if (dead) return;
    const t = pageTone();
    if (t) host.setAttribute('data-tone', t); else host.removeAttribute('data-tone');
    if (V.deck) { deckColours(); deckKick(); }
  }
  host.setAttribute('data-tone', 'light');
  const toneObs = new MutationObserver(() => applyTone());
  const schemeMQ = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;

  // ---------- the working veil: covers the pick while the agent writes or refines

  const BIG_PIECE = 400; // px: a picked box wider or taller than this gets text hairlines, not the deck
  const MAX_HAIRLINES = 40;
  const SWEEP_MS = 1800;
  const motionMQ = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
  const still = () => !!(motionMQ && motionMQ.matches);
  const veil = h('div', { class: 'veil', hidden: true });
  const vLines = h('div', { class: 'hls' });
  const vChip = h('span', { class: 'vchip' });
  const vCap = h('span', { class: 'vcap' });
  const vTop = h('div', { class: 'vtop' }, [vChip]);
  const deckCv = h('canvas', { class: 'deck', width: '1', height: '1' });
  const plate = h('div', { class: 'vplate', hidden: true });
  // the sheen and the hairlines are clipped to the veil; the chip and caption sit outside it
  add(veil, [h('div', { class: 'vclip' }, [h('div', { class: 'sheen' }), vLines]), vTop, vCap]);
  veilLayer.append(veil, plate);
  const V = { on: false, kind: 'ask', count: 0, arrived: 0, n: null, slot: 0, t0: 0, big: false, lines: [], boxW: 0, boxH: 0, raf: 0, tick: null, end: null, deck: null, ending: false };

  function veilStart(kind, count, n) {
    veilStop();
    if (!S.block || !S.block.isConnected || S.remote) return;
    const r = S.block.getBoundingClientRect();
    const rows = S.bench ? S.bench.rows.filter((x) => x.n !== 0).map((x) => x.n) : [];
    const refine = kind === 'refine';
    const total = refine ? Math.max(1, rows.length) : Math.max(1, count);
    Object.assign(V, { on: true, kind, count: total, n, slot: refine ? Math.max(0, rows.indexOf(n)) : 0, arrived: refine ? total - 1 : 0, t0: Date.now(), big: r.width > BIG_PIECE || r.height > BIG_PIECE, ending: false });
    veil.classList.toggle('big', V.big);
    if (V.big) vTop.append(vCap); else veil.append(vCap);
    if (V.big) { deckCv.remove(); V.deck = null; measureHairlines(); } else deckInit();
    V.tick = setInterval(veilCaption, 1000);
    veilCaption();
    schedule();
  }

  // work ended: with arrivals, the cards land (or the lines fill) for a moment first
  function veilEnd(landed) {
    if (!V.on || V.ending) return;
    if (!landed) { veilStop(); return; }
    V.ending = true;
    V.arrived = V.count;
    clearInterval(V.tick);
    veilCaption();
    if (V.deck) deckStates(); else hairlinesFull();
    V.end = setTimeout(veilStop, still() ? 500 : 900);
  }

  function veilStop() {
    clearTimeout(V.end); clearInterval(V.tick);
    if (V.raf) cancelAnimationFrame(V.raf);
    V.raf = 0; V.on = false; V.ending = false; V.deck = null; V.plateIdx = null; V.plateKey = ''; V.plateAt = null; V.chipKey = '';
    veil.hidden = true; plate.hidden = true;
    clear(vLines); V.lines = [];
  }

  function veilCaption() {
    if (!V.on) return;
    const s = Math.floor((Date.now() - V.t0) / 1000);
    const parts = [];
    if (V.kind === 'refine') {
      parts.push('refining option ' + V.n);
      if (s <= 10) parts.push('other options untouched');
    } else {
      parts.push('writing ' + V.count + (V.count === 1 ? ' option' : ' options'));
      if (!V.big) parts.push(V.arrived + ' of ' + V.count);
    }
    if (s > 10 && !V.ending) parts.push(s + ' s');
    const t = parts.join(' \u00b7 ');
    vCap.textContent = t.charAt(0).toUpperCase() + t.slice(1);
    vChip.textContent = V.arrived + ' of ' + V.count;
  }

  placeVeil = () => {
    if (!V.on) return;
    const el = S.block;
    const vw = document.documentElement.clientWidth || window.innerWidth, vh = window.innerHeight;
    const r = el && el.isConnected ? el.getBoundingClientRect() : null;
    const L = r ? Math.max(0, r.left) : 0, T = r ? Math.max(0, r.top) : 0;
    const W = r ? Math.min(vw, r.right) - L : 0, H = r ? Math.min(vh, r.bottom) - T : 0;
    if (W < 2 || H < 2) { veil.hidden = true; plate.hidden = true; return; }
    veil.hidden = false;
    veil.style.left = L + 'px'; veil.style.top = T + 'px'; veil.style.width = W + 'px'; veil.style.height = H + 'px';
    if (V.big) {
      if (Math.abs(r.width - V.boxW) > 1 || Math.abs(r.height - V.boxH) > 1) measureHairlines();
      vLines.style.transform = 'translate(' + (r.left - L) + 'px,' + (r.top - T) + 'px)';
      chipSpot(L, T, W, H, vw, vh);
      return;
    }
    deckPlace(L, T, W, H, vw, vh);
  };

  // ---- hairlines: one per rendered line of text, at its baseline

  const ascCache = new Map();
  function ascentShare(el) {
    const s = css(el), f = s.font || (s.fontWeight + ' ' + s.fontSize + ' ' + s.fontFamily);
    if (ascCache.has(f)) return ascCache.get(f);
    if (!canvasCtx) canvasCtx = document.createElement('canvas').getContext('2d');
    canvasCtx.font = f;
    const m = canvasCtx.measureText('Hg');
    const a = m.fontBoundingBoxAscent, d = m.fontBoundingBoxDescent;
    const v = a > 0 && d >= 0 ? a / (a + d) : 0.8;
    ascCache.set(f, v);
    return v;
  }

  function measureHairlines() {
    const el = S.block, r = el.getBoundingClientRect();
    V.boxW = r.width; V.boxH = r.height;
    const rows = [], rg = document.createRange();
    const tw = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let n = tw.nextNode(); n && rows.length < 4000; n = tw.nextNode()) {
      if (!/\S/.test(n.data) || !n.parentElement) continue;
      const share = ascentShare(n.parentElement);
      rg.selectNodeContents(n);
      for (const b of rg.getClientRects()) {
        if (b.width < 1 || b.height < 1) continue;
        const base = b.top + b.height * share;
        // one rendered line: centres closer than half the shorter box (tall glyph boxes of
        // neighbouring lines overlap when the line height is tight, so overlap is not enough)
        const mid = (b.top + b.bottom) / 2;
        const row = rows.find((x) => Math.abs(mid - (x.top + x.bottom) / 2) < Math.min(b.height, x.bottom - x.top) / 2);
        if (row) { row.left = Math.min(row.left, b.left); row.right = Math.max(row.right, b.right); row.top = Math.min(row.top, b.top); row.bottom = Math.max(row.bottom, b.bottom); row.base = Math.max(row.base, base); }
        else rows.push({ left: b.left, right: b.right, top: b.top, bottom: b.bottom, base });
      }
    }
    rows.sort((a, z) => a.top - z.top);
    const step = Math.ceil(rows.length / MAX_HAIRLINES) || 1;
    clear(vLines);
    V.lines = rows.filter((x, i) => i % step === 0).map((x) => {
      const d = h('div', { class: 'hl' });
      d.style.left = (x.left - r.left) + 'px'; d.style.top = Math.round(x.base - r.top) + 'px'; d.style.width = (x.right - x.left) + 'px';
      vLines.append(d);
      return d;
    });
    V.lineT0 = performance.now();
    if (still() || V.ending) hairlinesFull(); else if (!V.raf) V.raf = requestAnimationFrame(hairlineFrame);
  }
  function hairlinesFull() { for (const d of V.lines) d.style.transform = 'scaleX(1)'; }
  // one line after another, left to right, each over the sheen's time; then again
  function hairlineFrame(now) {
    V.raf = 0;
    if (!V.on || !V.big || V.ending) return;
    if (still()) { hairlinesFull(); return; }
    const n = V.lines.length, t = (now - V.lineT0) % ((n + 0.5) * SWEEP_MS);
    V.lines.forEach((d, i) => { d.style.transform = 'scaleX(' + Math.min(1, Math.max(0, (t - i * SWEEP_MS) / SWEEP_MS)).toFixed(3) + ')'; });
    V.raf = requestAnimationFrame(hairlineFrame);
  }

  // ---- the deck: an isometric tray of index cards, one per option asked for

  const CW = 64, CARD_H = 46, THICK = 1.6, CR = 3, LIFT = 16, HOVER = 8;
  const POSE = { pending: [42, 0], active: [14, LIFT], landed: [0, 0] };
  const RULES = [[30, 50, 44, 30], [24, 46, 52, 22], [36, 52, 38, 46], [28, 40, 52]];
  const proj = (x, y, z) => [(x - y) * 0.7071, (x + y) * 0.35355 - z * 0.866];
  const ease = (t) => 1 - Math.pow(1 - t, 4);

  function roundRect(x0, y0, x1, y1, r) {
    const out = [];
    const corner = (cx, cy, a0) => { for (let k = 0; k <= 5; k++) { const a = (a0 + k * 18) * Math.PI / 180; out.push([cx + r * Math.cos(a), cy + r * Math.sin(a)]); } };
    corner(x0 + r, y0 + r, 180); corner(x1 - r, y0 + r, 270); corner(x1 - r, y1 - r, 0); corner(x0 + r, y1 - r, 90);
    return out;
  }
  function hull(pts) {
    const p = pts.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    const lo = [], up = [];
    for (const q of p) { while (lo.length >= 2 && cross(lo[lo.length - 2], lo[lo.length - 1], q) <= 0) lo.pop(); lo.push(q); }
    for (const q of p.reverse()) { while (up.length >= 2 && cross(up[up.length - 2], up[up.length - 1], q) <= 0) up.pop(); up.push(q); }
    return lo.slice(0, -1).concat(up.slice(0, -1));
  }
  // a point on card i, at (u along its width, v up its face, w behind it) in its pose
  function cardPt(c, u, v, w) {
    const a = c.th * Math.PI / 180, sn = Math.sin(a), cs = Math.cos(a);
    return proj(u, c.y - v * sn - w * cs, v * cs + c.lf - w * sn);
  }

  function deckInit() {
    const n = V.count, sp = n > 1 ? Math.min(16, Math.max(9, 62 / (n - 1))) : 0;
    const back = -9, front = (n - 1) * sp + 9 + 34;
    const rimB = roundRect(-7, back, CW + 7, front, 7);
    const pts = [];
    for (const [x, y] of rimB) pts.push(proj(x, y, 0), proj(x, y, 5));
    const D = { cards: [], hull: hull(pts), rim: roundRect(-5, back + 2, CW + 5, front - 2, 5).map(([x, y]) => proj(x, y, 5)), w: 0, s: 1 };
    for (let i = 0; i < n; i++) {
      const c = { i, y: (n - 1 - i) * sp, th: 42, lf: 0, from: null, to: null, start: 0, state: 'pending', mix: 0, mixFrom: 0, mixTo: 0, mixStart: 0, act: 0 };
      D.cards.push(c);
      for (const [th, lf] of [[0, LIFT + HOVER], [14, LIFT + HOVER], [42, 0]]) {
        const t = { y: c.y, th, lf };
        for (const [u, v] of [[0, 0], [CW, 0], [0, CARD_H], [CW, CARD_H]]) pts.push(cardPt(t, u, v, 0), cardPt(t, u, v, THICK));
      }
    }
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const [x, y] of pts) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
    Object.assign(D, { x0: x0 - 5, y0: y0 - 5, bw: x1 - x0 + 10, bh: y1 - y0 + 10 });
    D.A = D.bw / D.bh;
    V.deck = D;
    deckColours();
    deckStates(true);
  }

  function deckColours() {
    const cs = getComputedStyle(host), g = (k) => cs.getPropertyValue(k).trim();
    V.deck.col = { paper: g('--paper'), strong: g('--d-strong'), mid: g('--d-mid'), faint: g('--d-faint'), accent: g('--accent'), ink: g('--on-accent') };
  }

  // what each card should be now: landed when arrived, the next one active, the rest waiting
  function deckStates(jump) {
    const D = V.deck;
    if (!D) return;
    const now = performance.now();
    let first = -1;
    for (const c of D.cards) {
      let st;
      if (V.kind === 'refine') st = V.ending || c.i !== V.slot ? 'landed' : 'active';
      else st = c.i < V.arrived ? 'landed' : c.i === V.arrived ? 'active' : 'pending';
      if (st === c.state && !jump) continue;
      if (first < 0) first = c.i;
      c.state = st;
      const [th, lf] = POSE[st];
      const mixTo = st === 'landed' ? 1 : 0, actTo = st === 'active' ? 1 : 0;
      if (jump || still()) { c.th = th; c.lf = lf; c.to = null; c.mix = mixTo; c.mixTo = mixTo; c.act = actTo; continue; }
      c.from = [c.th, c.lf]; c.to = [th, lf]; c.start = now + 45 * Math.abs(c.i - first);
      c.mixFrom = c.mix; c.mixTo = mixTo; c.mixStart = c.start; c.act = actTo;
    }
    deckKick();
  }
  function deckKick() { if (V.on && V.deck && !V.raf) V.raf = requestAnimationFrame(deckFrame); }

  function deckFrame(now) {
    V.raf = 0;
    const D = V.deck;
    if (!V.on || !D) return;
    let moving = false;
    for (const c of D.cards) {
      if (c.to) {
        const t = Math.min(1, Math.max(0, (now - c.start) / 700)), e = ease(t);
        c.th = c.from[0] + (c.to[0] - c.from[0]) * e; c.lf = c.from[1] + (c.to[1] - c.from[1]) * e;
        if (t >= 1) c.to = null; else moving = true;
      }
      if (c.mix !== c.mixTo) {
        const t = Math.min(1, Math.max(0, (now - c.mixStart) / 260));
        c.mix = c.mixFrom + (c.mixTo - c.mixFrom) * (1 - Math.pow(1 - t, 2));
        if (t >= 1) c.mix = c.mixTo; else moving = true;
      }
    }
    deckDraw(now);
    if (moving || (!still() && D.cards.some((c) => c.state === 'active'))) V.raf = requestAnimationFrame(deckFrame);
  }

  function hexRGB(c) {
    const m = /^#([0-9a-f]{6})$/i.exec(c || '');
    return m ? [0, 2, 4].map((k) => parseInt(m[1].slice(k, k + 2), 16)) : rgbaOf(c).slice(0, 3);
  }
  function mixCol(a, b, t) {
    if (t <= 0) return a;
    if (t >= 1) return b;
    const x = hexRGB(a), y = hexRGB(b);
    return 'rgb(' + x.map((v, k) => Math.round(v + (y[k] - v) * t)).join(',') + ')';
  }

  function deckDraw(now) {
    const D = V.deck;
    if (!D || !D.w) return;
    const ctx = deckCv.getContext('2d'), dpr = window.devicePixelRatio || 1, k = dpr * D.s, C = D.col;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, deckCv.width, deckCv.height);
    ctx.setTransform(k, 0, 0, k, -D.x0 * k, -D.y0 * k);
    ctx.lineJoin = 'round'; ctx.lineCap = 'round';
    const lw = 0.75 / D.s;
    const path = (pts, close) => { ctx.beginPath(); pts.forEach((q, i) => (i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1]))); if (close) ctx.closePath(); };
    path(D.hull, true); ctx.fillStyle = C.paper; ctx.fill(); ctx.strokeStyle = C.strong; ctx.lineWidth = lw; ctx.stroke();
    path(D.rim, true); ctx.strokeStyle = C.faint; ctx.stroke();
    for (let i = D.cards.length - 1; i >= 0; i--) {
      const c = D.cards[i], m = c.mix;
      const face = (w) => {
        const P = (u, v) => cardPt(c, u, v, w);
        ctx.beginPath();
        let q = P(CR, 0); ctx.moveTo(q[0], q[1]);
        const seg = (lx, ly, cx, cy, ex, ey) => { q = P(lx, ly); ctx.lineTo(q[0], q[1]); const a = P(cx, cy), b = P(ex, ey); ctx.quadraticCurveTo(a[0], a[1], b[0], b[1]); };
        seg(CW - CR, 0, CW, 0, CW, CR); seg(CW, CARD_H - CR, CW, CARD_H, CW - CR, CARD_H); seg(CR, CARD_H, 0, CARD_H, 0, CARD_H - CR); seg(0, CR, 0, 0, CR, 0);
        ctx.closePath();
      };
      const fill = mixCol(C.paper, C.accent, m);
      face(THICK); ctx.fillStyle = fill; ctx.fill(); ctx.setLineDash([]); ctx.strokeStyle = mixCol(C.faint, C.ink, m); ctx.lineWidth = lw; ctx.stroke();
      face(0); ctx.fillStyle = fill; ctx.fill(); ctx.strokeStyle = mixCol(C.strong, C.ink, m);
      if (c.state === 'active' && !still()) { ctx.setLineDash([4, 3]); ctx.lineDashOffset = -((now / 100) % 7); }
      ctx.stroke(); ctx.setLineDash([]);
      // ruled text lines: a heavier heading, then shorter body lines
      const rules = RULES[i % RULES.length];
      rules.forEach((len, j) => {
        const v = CARD_H - 10 - j * 7 - (j ? 2 : 0);
        if (v < 6) return;
        const a = cardPt(c, 7, v, 0), b = cardPt(c, 7 + len, v, 0);
        ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]);
        ctx.strokeStyle = mixCol(j ? C.faint : (c.act ? C.strong : C.mid), C.ink, m);
        ctx.lineWidth = (j ? 0.75 : 1.5) / D.s;
        ctx.stroke();
      });
    }
  }

  // the deck sits inside the veil when there is room, else on a plate beside it
  function deckPlace(L, T, W, H, vw, vh) {
    const D = V.deck;
    if (!D) return;
    const fit = Math.min(300, W - 32, (H - 72) * D.A);
    const inside = fit >= 130;
    const w = inside ? Math.floor(fit) : 170, hh = Math.round(w / D.A);
    if (inside) {
      if (deckCv.parentNode !== veil) veil.insertBefore(deckCv, vCap);
      if (vCap.parentNode !== veil) veil.append(vCap);
      plate.hidden = true;
      deckCv.style.left = Math.round((W - w) / 2) + 'px'; deckCv.style.top = Math.round((H - hh) / 2) + 'px';
    } else {
      if (deckCv.parentNode !== plate || vCap.parentNode !== plate) plate.append(deckCv, vCap);
      plate.hidden = false;
      const at = plateSpot(L, T, W, H, plate.offsetWidth || w + 22, plate.offsetHeight || hh + 50, vw, vh);
      plate.style.left = at[0] + 'px'; plate.style.top = at[1] + 'px';
    }
    if (w !== D.w) {
      const dpr = window.devicePixelRatio || 1;
      D.w = w; D.s = w / D.bw;
      deckCv.width = Math.round(w * dpr); deckCv.height = Math.round(hh * dpr);
      deckCv.style.width = w + 'px'; deckCv.style.height = hh + 'px';
      deckDraw(performance.now());
      deckKick();
    }
  }

  // The chip row of a hairline veil sits outside the veil, so it covers no text of the piece:
  // above its left edge, below it, above its right edge or below that, the first place on
  // screen, clear of the dock and over no page text; else the place over the least text;
  // inside the veil's top-left corner only when no place outside is on screen.
  const CHIP_GAP = 6, CHIP_OUT = 4; // px: gap to the veil, overhang past its sides
  function chipSpot(L, T, W, H, vw, vh) {
    const cw = vTop.offsetWidth, ch = vTop.offsetHeight;
    const d = S.dock.open ? restRect(dock) : null;
    const key = [L, T, W, H, vw, vh, cw, ch].concat(d ? [d.left, d.top, d.right, d.bottom] : []).map(Math.round).join(',');
    if (V.chipKey === key) return;
    V.chipKey = key;
    const xl = L - CHIP_OUT, xr = L + W + CHIP_OUT - cw, ya = T - CHIP_GAP - ch, yb = T + H + CHIP_GAP;
    const spots = [['', xl, ya], ['vt-below', xl, yb], ['vt-right', xr, ya], ['vt-below vt-right', xr, yb]];
    const boxes = spots.map(([, x, y]) => [x, y, x + cw, y + ch]);
    const words = pageTextRects([Math.min(xl, xr), ya, Math.max(xl, xr) + cw, yb + ch]);
    const area = (a, b) => Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
    const score = boxes.map((b) => (b[0] < 0 || b[1] < 0 || b[2] > vw || b[3] > vh ? 1e9 : 0) + (d && area(b, [d.left, d.top, d.right, d.bottom]) ? 1e8 : 0) + words.reduce((n, t) => n + area(b, t), 0));
    let best = 0;
    score.forEach((v, i) => { if (v < score[best]) best = i; });
    veil.classList.remove('vt-below', 'vt-right', 'vt-in');
    if (score[best] >= 1e8) veil.classList.add('vt-in');
    else for (const c of spots[best][0].split(' ')) if (c) veil.classList.add(c);
  }

  // Where the plate sits: 10 px below the veil, above it, right of it or left of it, kept
  // 8 px inside the viewport. A place over the dock or the pill (where it would be hidden) or
  // over the picked piece loses; among the rest the one over the least page text wins, the
  // earlier place on a tie, and the current place stays unless another covers clearly less.
  const PLATE_GAP = 10, PLATE_MARGIN = 8, PLATE_STAY = 400; // px, px, px² of text
  function plateSpot(L, T, W, H, pw, ph, vw, vh) {
    const M = PLATE_MARGIN, G = PLATE_GAP;
    const cx = (x) => Math.round(Math.max(M, Math.min(x, vw - pw - M)));
    const cy = (y) => Math.round(Math.max(M, Math.min(y, vh - ph - M)));
    const spots = [[cx(L), cy(T + H + G)], [cx(L), cy(T - G - ph)], [cx(L + W + G), cy(T)], [cx(L - G - pw), cy(T)]];
    const hidden = [];
    if (S.dock.open) { const d = restRect(dock); hidden.push([d.left, d.top, d.right, d.bottom]); }
    if (!pill.hidden) { const q = pill.getBoundingClientRect(); if (q.width) hidden.push([q.left, q.top, q.right, q.bottom]); }
    const piece = [L - 6, T - 6, L + W + 6, T + H + 6];
    const key = [L, T, W, H, pw, ph, vw, vh].map(Math.round).concat(hidden.flat().map(Math.round)).join(',');
    if (V.plateKey === key && V.plateAt) return V.plateAt;
    const hit = (a, b) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
    const area = (a, b) => Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
    const boxes = spots.map(([x, y]) => [x, y, x + pw, y + ph]);
    const words = pageTextRects([Math.min(...boxes.map((b) => b[0])), Math.min(...boxes.map((b) => b[1])), Math.max(...boxes.map((b) => b[2])), Math.max(...boxes.map((b) => b[3]))]);
    const score = boxes.map((b) => (hidden.some((k) => hit(b, k)) ? 1e9 : 0) + (hit(b, piece) ? 1e8 : 0) + words.reduce((n, t) => n + area(b, t), 0));
    let best = 0;
    score.forEach((v, i) => { if (v < score[best]) best = i; });
    if (V.plateIdx != null && V.plateIdx !== best && score[V.plateIdx] <= score[best] + PLATE_STAY) best = V.plateIdx;
    V.plateIdx = best; V.plateKey = key; V.plateAt = spots[best];
    return spots[best];
  }
  // the client rects of the page's own text inside R ([left, top, right, bottom])
  function pageTextRects(R) {
    const out = [], rg = document.createRange();
    const tw = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
    for (let n = tw.nextNode(), k = 0; n && k < 4000; n = tw.nextNode()) {
      const pe = n.parentElement;
      if (!pe || !/\S/.test(n.data) || SKIP.has(pe.localName)) continue;
      const p = pe.getBoundingClientRect();
      if (!p.width || !p.height || p.right < R[0] || p.left > R[2] || p.bottom < R[1] || p.top > R[3]) continue;
      k++;
      rg.selectNodeContents(n);
      for (const b of rg.getClientRects()) if (b.width && b.height) out.push([b.left, b.top, b.right, b.bottom]);
    }
    return out;
  }

  // ---------- after a write

  function matcher(expect) {
    const want = norm(plainOf((expect && expect.text) || ''));
    let re = null;
    if (expect && expect.pattern) { try { re = new RegExp(expect.pattern); } catch (e) { re = null; } }
    return (text) => {
      const t = norm(plainOf(text));
      return (want && t === want) || (re ? re.test(t) : false) || (want && fp(t) === fp(want));
    };
  }

  function verifyStart(m) {
    stopPreview();
    S.active = null;
    const loc = m.locator || (S.pick && S.pick.element.locator);
    const ok = matcher(m.expect);
    const alt = fp((m.expect && m.expect.text) || '');
    S.verify[m.proposal] = { state: 'watching' };
    render();
    const reload = () => {
      saved.verify = { proposal: m.proposal, expect: m.expect, locator: loc };
      save(); location.reload();
    };
    if (STATIC) { reload(); return; }
    const t0 = Date.now();
    const tick = () => {
      if (dead) return;
      const el = findBlock(loc, alt);
      if (el && ok(flatten(el).text)) { verified(m.proposal, el, true, 'hot-reload'); return; }
      if (Date.now() - t0 > 3000) { reload(); return; }
      setTimeout(tick, 150);
    };
    tick();
  }

  let okTimer = null; // the "Now showing" outline fades after a few seconds or on the next pick
  function verified(id, el, shown, how, seen, reason) {
    const text = el ? plainOf(flatten(el).text) : null;
    S.verify[id] = { state: shown ? 'shown' : 'not-shown', seen: seen !== undefined ? seen : text, how };
    if (S.proposals[id]) S.proposals[id].verified = { shown, seen: S.verify[id].seen, how };
    if (shown && el) {
      marks.ok = el; marks.okLabel = 'Now showing';
      clearTimeout(okTimer);
      okTimer = setTimeout(() => { if (marks.ok === el) { marks.ok = null; schedule(); } }, 6000);
      if (S.dock.open && S.dock.side === 'auto') placeDock();
      announce('Now showing on the page.');
      if (S.scan) setTimeout(() => runScan(true), 400);
      if (S.types) setTimeout(() => { typeScan(); render(); }, 400);
    } else if (!shown) {
      announce(reason === 'not on screen' ? 'Written; not on screen here yet. Watching for it.' : 'Written, but the page shows something else.', true);
    }
    send('verified', { proposal: id, shown: !!shown, seen: S.verify[id].seen == null ? null : clip(S.verify[id].seen, 4000), how, reason: reason || '' });
    render(); schedule();
  }

  async function resumeVerify(v) {
    const ok = matcher(v.expect);
    const alt = fp((v.expect && v.expect.text) || '');
    const el = await waitFor(() => findBlock(v.locator, alt), 3000, 200);
    if (el && ok(flatten(el).text)) { verified(v.proposal, el, true, 'reload'); return; }
    if (el) { verified(v.proposal, el, false, 'reload', plainOf(flatten(el).text), 'different text'); return; }
    verified(v.proposal, null, false, 'later', null, 'not on screen');
    S.watch.push({ proposal: v.proposal, ok, alt, loc: v.locator });
  }

  let watchTimer = null;
  function checkWatch() {
    if (!S.watch.length || watchTimer) return;
    watchTimer = setTimeout(() => {
      watchTimer = null;
      for (const w of S.watch.slice()) {
        const el = findBlock(w.loc, w.alt);
        if (el && w.ok(flatten(el).text)) { S.watch.splice(S.watch.indexOf(w), 1); verified(w.proposal, el, true, 'later'); }
      }
    }, 500);
  }

  // ---------- page scan

  const scanBlocks = new Map();
  const scanEls = new Map();
  function hitKept(hit) {
    if (S.keepOnce.has(hit.id)) return true;
    return (S.keepOnceItems || []).some((k) => k.rule === hit.rule && k.match === hit.match);
  }

  async function runScan(auto) {
    if (S.conn !== 'open') { say('Not connected to prose; scan not run.', 'problem'); return; }
    S.scanning = true; render();
    const blocks = allBlocks({ scan: true, cap: 2000 });
    const items = [];
    let size = 0;
    scanBlocks.clear();
    scanEls.clear();
    S.scanStale = false;
    for (const b of blocks) {
      const f = flatten(b), t = plainOf(f.text);
      if (!t) continue;
      size += t.length * 2 + 30;
      if (size > 500 * 1024) break;
      const id = 'b' + (items.length + 1);
      items.push({ id, text: t });
      const rec = { el: b, text: t, stale: false };
      scanBlocks.set(id, rec);
      scanEls.set(b, rec);
    }
    const r = await api('/__prose/scan', { json: { medium: S.medium, blocks: items } });
    S.scanning = false;
    if (!r.ok) { explain(r, 'the scan'); render(); return; }
    const hits = [];
    const d = r.data || {};
    const take = (x, blockId) => hits.push({ id: x.id || x.hit, block: x.block || blockId, severity: String(x.severity || '').toUpperCase(), rule: x.rule, match: x.match, hint: x.hint, start: x.start, end: x.end });
    if (Array.isArray(d.hits)) d.hits.forEach((x) => take(x, x.block));
    if (Array.isArray(d.blocks)) d.blocks.forEach((b) => (b.hits || []).forEach((x) => take(x, b.id)));
    S.scan = { hits, at: Date.now() };
    S.card = null;
    const live = hits.filter((x) => !hitKept(x));
    const debris = live.filter((x) => x.severity === 'DEBRIS').length;
    announce('Scan found ' + live.length + (live.length === 1 ? ' hit' : ' hits') + (debris ? ', ' + debris + ' debris' : '') + '.');
    if (auto) say(debris ? 'Rescanned after the write: ' + debris + ' debris left.' : 'Rescanned after the write: no debris left' + (S.keepOnce.size ? ' apart from hits kept once.' : '.'), 'info');
    render(); schedule();
  }

  function hitRects(hit) {
    const b = scanBlocks.get(hit.block);
    if (!b || !b.el.isConnected || b.stale) return null;
    if (!hit.range || hit.dirty) {
      hit.dirty = false;
      hit.range = null;
      if (hit.start != null && hit.end != null) {
        const f = flatten(b.el), sp = stripMarks(f.text);
        if (sp.plain === b.text && hit.end <= sp.plain.length) {
          const a = domPos(f, sp.p2m[hit.start], false), z = domPos(f, sp.p2m[hit.end - 1] + 1, true);
          if (a && z) { const rg = document.createRange(); rg.setStart(a.e.node, a.i); rg.setEnd(z.e.node, z.i); hit.range = rg; }
        }
      }
    }
    if (hit.range) return Array.from(hit.range.getClientRects()).filter((r) => r.width > 0.5);
    return [b.el.getBoundingClientRect()];
  }

  hitsDirty = (block) => {
    if (!S.scan || !block) return;
    for (const h0 of S.scan.hits) { const b = scanBlocks.get(h0.block); if (b && b.el === block) h0.dirty = true; }
    schedule();
  };

  drawLines = () => {
    clear(lineLayer);
    if (!S.scan || !S.showLines) return;
    const vh = window.innerHeight;
    for (const hit of S.scan.hits) {
      if (hitKept(hit)) continue;
      const rects = hitRects(hit);
      if (!rects) continue;
      const whole = !hit.range;
      for (const r of rects) {
        if (r.bottom < 0 || r.top > vh) continue;
        const sev = hit.severity === 'DEBRIS' ? 'debris' : 'flag';
        const el = whole
          ? box('whole ' + sev, r, hit.severity + ' ' + hit.rule)
          : box('line ' + sev, { left: r.left, top: r.bottom - 3, width: r.width, height: 6 });
        el.setAttribute('data-label', hit.severity + ' ' + hit.rule);
        (whole ? el.firstChild : el).addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); openCard(hit); });
        lineLayer.append(el);
      }
    }
  };

  onDocChange = (records, ignore) => {
    let any = false;
    for (const r of records) {
      const t = r.target.nodeType === 1 ? r.target : r.target.parentNode;
      if (!t || (ignore && (ignore === t || ignore.contains(t)))) continue;
      any = true;
      if (S.scan && scanEls.size && r.type !== 'attributes') {
        for (let a = t, i = 0; a && i < 60; a = parentOf(a), i++) {
          const b = scanEls.get(a);
          if (b && !b.stale) { b.stale = true; S.scanStale = true; }
        }
      }
    }
    if (pv && pv.block && !pv.block.isConnected) pvCheck();
    if (any) { schedule(); checkWatch(); if (S.scanStale) renderSoon(); }
  };

  async function openCard(hit) {
    S.card = { hit, why: null };
    S.tab = 'page';
    openDock();
    render();
    setTimeout(() => { const c = root.querySelector('.card.hit'); if (c) c.focus(); }, 0);
  }

  // A catalogue entry is Markdown; show it as plain structured text (DOM nodes only):
  // headings as bold lines, list items as a list, emphasis and code without their markers.
  const unmark = (t) => t.replace(/`([^`]*)`/g, '$1').replace(/\*\*([^*]+)\*\*/g, '$1').replace(/__([^_]+)__/g, '$1')
    .replace(/(^|[^\w*])\*([^*\s][^*]*?)\*(?!\w)/g, '$1$2').replace(/(^|[^\w_])_([^_\s][^_]*?)_(?!\w)/g, '$1$2')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1');
  function whyView(md) {
    const box = h('div', { class: 'why' });
    let list = null, para = [];
    const flush = () => { if (para.length) { box.append(h('p', { text: unmark(para.join(' ')) })); para = []; } };
    for (const raw of String(md).split('\n')) {
      const line = raw.trim();
      const head = /^#{1,6}\s+(.*)$/.exec(line);
      const item = /^(?:[-*+]|\d+[.)])\s+(.*)$/.exec(line);
      if (!line) { flush(); list = null; continue; }
      if (head) { flush(); list = null; box.append(h('p', { class: 'wh' }, [h('strong', { text: unmark(head[1]) })])); continue; }
      if (item) { flush(); if (!list) { list = h('ul'); box.append(list); } list.append(h('li', { text: unmark(item[1]) })); continue; }
      if (list && /^\s/.test(raw)) { const last = list.lastChild; last.textContent += ' ' + unmark(line); continue; }
      list = null;
      para.push(line);
    }
    flush();
    return box;
  }

  async function loadWhy() {
    if (!S.card) return;
    const card = S.card;
    card.why = 'Loading\u2026';
    render();
    const r = await api('/__prose/rule?id=' + encodeURIComponent(card.hit.rule));
    card.why = r.ok && typeof r.data === 'string' ? clip(r.data, 4000) : 'No catalogue entry found for this rule.';
    render();
  }

  async function margin(hit, choice) {
    const r = await send('margin', { hit: hit.id, choice }, 'the verdict');
    if (!r.ok) return;
    if (choice === 'keep-once') { S.keepOnce.add(hit.id); S.card = null; announce('Kept once; the underline is hidden for this session.'); }
    else if (choice === 'fix') {
      const b = scanBlocks.get(hit.block);
      if (b && b.el.isConnected) {
        takePick(buildPick(b.el, null, false), b.el, null);
        promptBox.value = 'Fix ' + hit.severity + ' ' + hit.rule;
        S.tab = 'text';
        setTimeout(() => benchBtn.focus(), 0);
      }
    } else announce('Sent to the agent. The yes happens in the Voice tab.');
    render(); schedule();
  }

  async function runSweep() {
    S.sweeping = true; S.sweep = null; render();
    const now = sweepLocal();
    const nar = NARROW && !atNarrow() ? await narrowCall({ op: 'sweep' }) : null;
    const byPath = new Map();
    for (const x of now) byPath.set(x.locator.path, { el: x.el, text: x.text, tag: x.tag, now: x.fit, narrow: null });
    for (const x of (nar && nar.items) || []) {
      const e = byPath.get(x.locator.path);
      if (e) e.narrow = x.fit; else byPath.set(x.locator.path, { el: null, text: x.text, tag: x.tag, now: null, narrow: x.fit, loc: x.locator });
    }
    const bad = (r) => r && (r.overflow_px > 0 || r.truncated);
    S.sweep = Array.from(byPath.values()).filter((x) => bad(x.now) || bad(x.narrow));
    S.sweepNarrow = !!nar;
    S.sweeping = false;
    announce('Fit sweep: ' + S.sweep.length + ' items overflow or are cut off.');
    render();
  }

  // ---------- profile and voice

  async function loadProfile() {
    const r = await api('/__prose/profile');
    if (r.ok && r.data && typeof r.data === 'object') S.profile = r.data;
    render();
  }

  function rejectedDirections() {
    return (S.profile && S.profile.exists && S.profile.rejected_directions) || [];
  }
  function profileProblems() {
    const p = S.profile || S.profileSummary;
    return (p && p.problems) || [];
  }

  function collectSample(block) {
    const f = flatten(block), t = plainOf(f.text);
    const i = S.samples.findIndex((s) => s.el === block);
    if (i >= 0) { S.samples.splice(i, 1); render(); return; }
    if (S.samples.length >= 40) { say('At most 40 blocks per batch of samples.', 'info'); return; }
    const s = { el: block, text: clip(t, 4000), place: null };
    S.samples.push(s);
    marks.hover = null;
    render();
    const b = buildPick(block, null, false);
    api('/__prose/locate', { json: { pick: b.pick } }).then((r) => {
      if (r.ok && r.data && r.data.status === 'found' && r.data.candidates && r.data.candidates[0]) {
        const c = r.data.candidates[0]; s.place = c.file + ':' + c.line; render();
      }
    });
  }

  // ---------- persistence

  function save() {
    if (dead) return;
    try {
      const d = {
        tab: S.tab, dock: S.dock, prompt: promptBox.value, count: countSel.value, held: S.held, active: S.active,
        edits: S.edits, editing: S.editing, editText: editBox.value, drops: S.drops, medium: S.medium, pickSeq: saved.pickSeq || 0,
        pick: S.pick, place: S.place, phase: S.phase, pendingPlace: S.pendingPlace, decided: S.decided, lastPrompt: S.lastPrompt,
        narrowView: S.narrowView, verify: saved.verify || null, work: { count: S.workCount || 0, n: S.workN == null ? null : S.workN, done: !!S.veilDone }, glance: S.glance, bench: S.bench && S.pick && S.pick.id ? { pick: S.pick.id, medium: S.bench.medium, rows: S.bench.rows.filter((r) => r.n !== 0) } : null, blend: blendBox.value, reason: rejectBox.value, refine: refineBox.value,
      };
      sessionStorage.setItem(STORE, JSON.stringify(d));
    } catch (e) { /* storage full or blocked */ }
  }
  let saveTimer = null;
  const saveSoon = () => { clearTimeout(saveTimer); saveTimer = setTimeout(save, 300); };

  // ================================================================ dock UI

  const supportsPopover = typeof HTMLElement !== 'undefined' && Object.prototype.hasOwnProperty.call(HTMLElement.prototype, 'popover');
  let returnFocus = null;

  const presenceText = { listening: 'Listening', busy: 'Working', away: 'Away' };
  const pill = h('button', { class: 'pill', type: 'button', 'aria-expanded': 'false', 'aria-controls': 'prose-dock', hidden: true });
  const pillDot = h('span', { class: 'dot', 'aria-hidden': 'true' });
  const pillPres = h('span', { class: 'pres' });
  const pillHits = h('span', { class: 'count', hidden: true });
  const pillWait = h('span', { class: 'count', hidden: true });
  add(pill, [pillDot, h('span', { class: 'name', text: 'Prose' }), pillPres, pillHits, pillWait]);
  let corner = 'br';
  try { corner = localStorage.getItem(PILL_KEY) || 'br'; } catch (e) { corner = 'br'; }
  if (!/^(tl|tr|bl|br)$/.test(corner)) corner = 'br';
  pill.classList.add('c-' + corner);

  let drag = null;
  pill.addEventListener('pointerdown', (e) => { if (e.button === 0) drag = { x: e.clientX, y: e.clientY, moved: false }; });
  pill.addEventListener('pointermove', (e) => {
    if (!drag) return;
    if (Math.abs(e.clientX - drag.x) + Math.abs(e.clientY - drag.y) > 6) {
      drag.moved = true;
      try { pill.setPointerCapture(e.pointerId); } catch (x) { /* ignore */ }
      pill.classList.add('dragging');
      pill.style.left = (e.clientX - 40) + 'px'; pill.style.top = (e.clientY - 16) + 'px';
      pill.style.right = 'auto'; pill.style.bottom = 'auto';
    }
  });
  pill.addEventListener('pointerup', (e) => {
    if (!drag) return;
    const moved = drag.moved;
    drag = null;
    if (!moved) return;
    pill.classList.remove('dragging');
    pill.style.left = pill.style.top = pill.style.right = pill.style.bottom = '';
    const c = (e.clientY < window.innerHeight / 2 ? 't' : 'b') + (e.clientX < window.innerWidth / 2 ? 'l' : 'r');
    pill.classList.remove('c-' + corner);
    corner = c;
    pill.classList.add('c-' + corner);
    try { localStorage.setItem(PILL_KEY, corner); } catch (x) { /* ignore */ }
    pill.dataset.dragged = '1';
  });
  pill.addEventListener('click', () => {
    if (pill.dataset.dragged) { delete pill.dataset.dragged; return; }
    if (S.dock.open) closeDock(); else { returnFocus = deepActive(); openDock(true); }
  });

  const dock = h('section', { class: 'dock', id: 'prose-dock', role: 'region', 'aria-label': 'Prose copy tools', hidden: true });
  if (supportsPopover) dock.setAttribute('popover', 'manual');
  const sideSel = h('select', { 'aria-label': 'Dock position' }, [
    h('option', { value: 'auto', text: 'Auto side' }), h('option', { value: 'left', text: 'Left' }),
    h('option', { value: 'right', text: 'Right' }), h('option', { value: 'bottom', text: 'Bottom' }),
  ]);
  sideSel.addEventListener('change', () => { S.dock.side = sideSel.value; placeDock(); save(); });
  const pickBtn = h('button', { type: 'button', onclick: () => togglePick() }, 'Pick text');
  const endBtn = h('button', { type: 'button', onclick: endSession }, 'End session');
  const closeBtn = h('button', { type: 'button', 'aria-label': 'Close the dock', onclick: () => closeDock(true) }, 'Close');
  const presLine = h('span', { class: 'presence' });
  const resizer = h('button', { type: 'button', class: 'resizer', 'aria-label': 'Resize the dock; use the arrow keys', tabindex: '-1' });
  const sizeRange = h('input', { type: 'range', min: '280', max: '900', step: '20', 'aria-label': 'Dock size', class: 'size' });
  sizeRange.addEventListener('input', () => { if (effectiveSide() === 'bottom') S.dock.height = +sizeRange.value; else S.dock.width = +sizeRange.value; placeDock(); saveSoon(); });
  const noticeEl = h('div', { class: 'notice', hidden: true });

  const TABS = [['text', 'Text'], ['page', 'Page'], ['voice', 'Voice'], ['glance', 'Glance'], ['changes', 'Changes']];
  const tablist = h('div', { role: 'tablist', 'aria-label': 'Prose sections', class: 'tabs' });
  const tabBtns = {}, panels = {};
  for (const [k, label] of TABS) {
    tabBtns[k] = h('button', { type: 'button', role: 'tab', id: 'tab-' + k, 'aria-controls': 'panel-' + k, onclick: () => setTab(k) }, label);
    panels[k] = h('div', { role: 'tabpanel', id: 'panel-' + k, 'aria-labelledby': 'tab-' + k, class: 'panel', tabindex: '-1' });
    tablist.append(tabBtns[k]);
  }
  tablist.addEventListener('keydown', (e) => {
    const keys = TABS.map((t) => t[0]);
    let i = keys.indexOf(S.tab);
    if (e.key === 'ArrowRight') i = (i + 1) % keys.length;
    else if (e.key === 'ArrowLeft') i = (i - 1 + keys.length) % keys.length;
    else if (e.key === 'Home') i = 0;
    else if (e.key === 'End') i = keys.length - 1;
    else return;
    e.preventDefault();
    setTab(keys[i]);
    tabBtns[S.tab].focus();
  });
  function setTab(k) {
    if (S.tab === 'text' && k !== 'text' && S.active != null) { stopPreview(); S.active = null; }
    S.tab = k;
    if (k === 'glance') glanceOpen();
    render();
    save();
  }
  const nvBox = h('div', { class: 'nvbox', hidden: true, 'aria-label': 'Narrow view' });
  const body = h('div', { class: 'body' }, TABS.map((t) => panels[t[0]]));
  add(dock, [
    resizer,
    h('div', { class: 'head' }, [h('strong', { class: 'title', text: 'Prose' }), presLine, h('span', { class: 'grow' }), sideSel, closeBtn]),
    h('div', { class: 'tools' }, [pickBtn, endBtn, h('span', { class: 'grow' }), sizeRange]),
    noticeEl, tablist, body, nvBox,
  ]);
  root.append(pill, dock);
  modeEls.push(dock, pill);
  inputMode(pointerMode, true);
  let resizeTimer = null;
  window.addEventListener('resize', () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => { if (S.dock.open) placeDock(); }, 100); }, { passive: true });

  let resizing = null;
  resizer.addEventListener('pointerdown', (e) => { resizing = { x: e.clientX, y: e.clientY, w: S.dock.width, h: bottomSize() }; resizer.setPointerCapture(e.pointerId); });
  resizer.addEventListener('pointermove', (e) => {
    if (!resizing) return;
    const side = effectiveSide();
    const d = side === 'left' ? e.clientX - resizing.x : side === 'right' ? resizing.x - e.clientX : resizing.y - e.clientY;
    if (side === 'bottom') S.dock.height = Math.max(160, Math.min(window.innerHeight - 80, resizing.h + d));
    else S.dock.width = Math.max(280, Math.min(window.innerWidth - 40, resizing.w + d));
    placeDock();
  });
  resizer.addEventListener('pointerup', () => { resizing = null; save(); });
  resizer.addEventListener('keydown', (e) => {
    const side = effectiveSide();
    const grow = { left: 'ArrowRight', right: 'ArrowLeft', bottom: 'ArrowUp' }[side];
    const shrink = { left: 'ArrowLeft', right: 'ArrowRight', bottom: 'ArrowDown' }[side];
    if (e.key !== grow && e.key !== shrink) return;
    e.preventDefault();
    if (side === 'bottom') S.dock.height = Math.max(160, Math.min(window.innerHeight - 80, bottomSize() + (e.key === grow ? 24 : -24)));
    else S.dock.width = Math.max(280, Math.min(1200, S.dock.width + (e.key === grow ? 24 : -24)));
    placeDock(); save();
  });

  dock.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !e.defaultPrevented) {
      e.preventDefault();
      if (pickMode.on) { setPickMode(false); broadcastPickMode(false); render(); return; }
      const t = returnFocus;
      returnFocus = null;
      if (t && t.isConnected && t.focus) t.focus(); else pill.focus();
    }
  });

  function deepActive() {
    let a = document.activeElement;
    while (a && a.shadowRoot && a.shadowRoot.activeElement) a = a.shadowRoot.activeElement;
    return a === host ? null : a;
  }

  // Auto side keeps the picked block in view: a side with room for the dock, else the
  // bottom; under 700 px wide always a bottom sheet of about half the height.
  const NARROW_VIEWPORT = 700;
  const DOCK_GAP = 16;
  function bottomSize() {
    const H = window.innerHeight;
    return Math.round(Math.min(H - 80, S.dock.height || (window.innerWidth < NARROW_VIEWPORT ? H * 0.5 : H * 0.45)));
  }
  // what the reader sees of the pick: a block's text, not the empty width it stretches over
  function pickRect() {
    const el = focusEl();
    const r = el.getBoundingClientRect();
    if (!/^(block|flex|grid|list-item|table)$/.test(getComputedStyle(el).display)) return r;
    const rg = document.createRange();
    rg.selectNodeContents(el);
    const t = rg.getBoundingClientRect();
    if (!t.width) return r;
    return { left: Math.max(r.left, t.left - 4), right: Math.min(r.right, t.right + 4), top: r.top, bottom: r.bottom, width: t.width + 8, height: r.height };
  }
  // what the dock must keep clear: the pick, or after a reload the "Now showing" text
  function focusEl() {
    if (marks.pick && marks.pick.isConnected) return marks.pick;
    if (marks.ok && marks.ok.isConnected) return marks.ok;
    return null;
  }
  function placement() {
    const W = window.innerWidth;
    if (S.dock.side === 'bottom') return { side: 'bottom', size: bottomSize() };
    if (S.dock.side !== 'auto') return { side: S.dock.side, size: S.dock.width };
    if (W < NARROW_VIEWPORT) return { side: 'bottom', size: bottomSize() };
    const w = Math.min(S.dock.width, W - 40);
    if (!focusEl()) return { side: 'right', size: w };
    const r = pickRect();
    // the panel floats DOCK_GAP px off the viewport edge
    if (r.right <= W - w - 8 - DOCK_GAP) return { side: 'right', size: w };
    if (r.left >= w + 8 + DOCK_GAP) return { side: 'left', size: w };
    return { side: 'bottom', size: bottomSize() };
  }
  function effectiveSide() { return placement().side; }

  function placeDock() {
    const pl = placement();
    dock.classList.remove('s-left', 's-right', 's-bottom');
    dock.classList.add('s-' + pl.side);
    dock.style.setProperty('--size', Math.round(pl.size) + 'px');
    if (S.narrowView) placeNarrow();
    keepPickVisible();
  }

  // a box without the shift of its entry slide, which is only on its way in
  function restRect(el) {
    const r = el.getBoundingClientRect();
    const m = /matrix\(([^)]+)\)/.exec(getComputedStyle(el).transform || '');
    if (!m) return r;
    const v = m[1].split(',').map(parseFloat), dx = v[4] || 0, dy = v[5] || 0;
    return { left: r.left - dx, right: r.right - dx, top: r.top - dy, bottom: r.bottom - dy, width: r.width, height: r.height };
  }

  // the picked block must not sit under the dock or off screen: scroll it into the free
  // area above a bottom dock (or into the viewport beside a side dock)
  function keepPickVisible() {
    if (!S.dock.open || !focusEl()) return;
    const a = pickRect(), b = restRect(dock);
    if (!b.width || !b.height) return;
    const bottom = dock.classList.contains('s-bottom');
    if (!bottom && a.left < b.right && a.right > b.left) return; // a side the reader chose
    const lim = bottom ? b.top : window.innerHeight;
    if (a.top >= 0 && a.bottom <= lim) return;
    const target = a.top < 0 || a.height > lim - 16 ? 8 : lim - 8 - a.height;
    window.scrollBy(0, Math.round(a.top - target));
    // at the end of the page there may be no room to scroll: lower an auto sheet instead
    const c = pickRect();
    if (bottom && S.dock.side === 'auto' && c.bottom > lim && c.top >= 0) {
      dock.style.setProperty('--size', Math.max(160, Math.round(window.innerHeight - c.bottom - 12)) + 'px');
    }
    schedule();
  }

  function openDock(focus) {
    if (!cssReady) return;
    if (!S.dock.open) {
      S.dock.open = true;
      dock.hidden = false;
      if (supportsPopover) { try { dock.showPopover(); } catch (e) { /* already open */ } }
      pill.setAttribute('aria-expanded', 'true');
      placeDock();
      if (S.narrowView) placeNarrow();
    }
    render();
    if (focus) setTimeout(() => (tabBtns[S.tab] || dock).focus(), 0);
  }

  function closeDock(toPill) {
    if (!S.dock.open) return;
    stopPreview();
    S.active = null;
    S.dock.open = false;
    if (supportsPopover) { try { dock.hidePopover(); } catch (e) { /* closed */ } }
    dock.hidden = true;
    pill.setAttribute('aria-expanded', 'false');
    S.narrowView = false;
    placeNarrow();
    save();
    if (toPill) {
      const t = returnFocus; returnFocus = null;
      if (t && t.isConnected && t.focus) t.focus(); else pill.focus();
    }
    render();
  }

  function placeNarrow() {
    nvBox.hidden = !S.narrowView || !S.dock.open;
    // in a bottom dock the narrow view sits beside the options, not under them
    const beside = !nvBox.hidden && dock.classList.contains('s-bottom');
    dock.classList.toggle('nv-beside', beside);
    nvBox.style.top = beside ? body.offsetTop + 'px' : '';
    if (!NF.wrap) return;
    if (!S.narrowView || !S.dock.open) {
      NF.wrap.classList.remove('show');
      NF.el.setAttribute('aria-hidden', 'true');
      NF.wrap.style.left = ''; NF.wrap.style.top = ''; NF.wrap.style.transform = '';
      return;
    }
    if (supportsPopover && !NF.shown) {
      try { NF.wrap.hidePopover(); NF.wrap.showPopover(); } catch (e) { /* ignore */ }
    }
    NF.shown = true;
    requestAnimationFrame(() => {
      const r = nvBox.getBoundingClientRect();
      const scale = Math.min(1, (r.width - 2) / NARROW);
      nvBox.style.height = beside ? '' : Math.round(window.innerHeight * scale * 0.6) + 'px';
      const d = dock.getBoundingClientRect(), dr = restRect(dock), r0 = nvBox.getBoundingClientRect();
      const r2 = { left: r0.left - d.left + dr.left, top: r0.top - d.top + dr.top, height: r0.height };
      NF.wrap.classList.add('show');
      NF.el.removeAttribute('aria-hidden');
      NF.wrap.style.left = (r2.left + 1) + 'px';
      NF.wrap.style.top = (r2.top + 1) + 'px';
      NF.wrap.style.width = NARROW + 'px';
      NF.wrap.style.height = Math.round((r2.height - 2) / scale) + 'px';
      NF.el.setAttribute('height', String(Math.round((r2.height - 2) / scale)));
      NF.wrap.style.transform = 'scale(' + scale + ')';
    });
  }

  function toggleNarrow(on) {
    if (!NARROW) { say('The narrow view is off for this session.', 'info'); return; }
    S.narrowView = on;
    if (on) { NF.shown = false; narrowFrame(); }
    placeNarrow();
    if (on && S.active != null) showRow(S.active);
    render(); save();
  }

  function togglePick(collect) {
    if (pickMode.on) { setPickMode(false); broadcastPickMode(false); render(); return; }
    if (!collect && selectionPick()) return;
    setPickMode(true, collect);
    broadcastPickMode(true, collect);
    const hint = collect ? 'Click blocks you wrote to add or remove them. Esc when done.' : 'Pick mode: click any text, or use the arrow keys and Enter. Esc leaves.';
    setNotice('pick', hint, 'info');
    announce(hint);
    render();
  }

  // ---------- frames

  function frameChainOf(win) {
    const walk = (w, chain, depth) => {
      if (depth > 5) return null;
      for (let i = 0; i < w.frames.length; i++) {
        const f = w.frames[i];
        if (f === win) return chain.concat(i);
        const r = walk(f, chain.concat(i), depth + 1);
        if (r) return r;
      }
      return null;
    };
    return walk(window, [], 0);
  }
  function eachFrame(fn) {
    const walk = (w, depth) => {
      if (depth > 5) return;
      for (let i = 0; i < w.frames.length; i++) {
        const f = w.frames[i];
        if (NF.el && f === NF.el.contentWindow) continue;
        fn(f);
        try { walk(f, depth + 1); } catch (e) { /* cross-origin */ }
      }
    };
    walk(window, 0);
  }
  function broadcastPickMode(on, collect) {
    eachFrame((f) => { try { f.postMessage({ prose: 'pickmode', on, collect: !!collect }, ORIGIN); } catch (e) { /* ignore */ } });
  }

  window.addEventListener('message', (e) => {
    if (e.origin !== ORIGIN || !e.data || typeof e.data !== 'object' || !e.data.prose) return;
    const m = e.data;
    if (NF.el && e.source === NF.el.contentWindow) {
      if (m.prose === 'measure-ready' && NF.readyRes) NF.readyRes();
      else if (m.prose === 'reply' && waiting[m.id]) { const f = waiting[m.id]; delete waiting[m.id]; f(m.res); }
      return;
    }
    if (m.prose !== 'child') return;
    const chain = frameChainOf(e.source);
    if (!chain) return;
    if (m.kind === 'reply' && waiting[m.id]) { const f = waiting[m.id]; delete waiting[m.id]; f(m.res); }
    else if (m.kind === 'pick' && m.pick) {
      if (pickMode.collect) { say('Samples can be taken from the top page only.', 'info'); return; }
      m.pick.element.locator.frame = chain;
      takePick({ pick: m.pick, targets: m.targets || [], flat: null }, null, e.source);
    } else if (m.kind === 'refused') say(String(m.text || ''), 'info');
    else if (m.kind === 'pick-off') { setPickMode(false); broadcastPickMode(false); render(); }
    else if (m.kind === 'key') { if (m.code === 'KeyP') togglePick(); else toggleDockKey(); }
  });

  function toggleDockKey() {
    if (S.dock.open && dock.contains(root.activeElement)) { closeDock(true); return; }
    returnFocus = deepActive();
    openDock(true);
  }

  // ---------- global keys

  window.addEventListener('keydown', (e) => {
    if (dead) return;
    if (e.altKey && e.shiftKey && !e.ctrlKey && !e.metaKey && (e.code === 'KeyP' || e.code === 'KeyO')) {
      if (inPassword(e)) return;
      e.preventDefault();
      e.stopPropagation();
      if (e.code === 'KeyP') togglePick(); else toggleDockKey();
      return;
    }
    pickKeys(e);
  }, { capture: true });

  // Links that point at the upstream origin go to the same path here.
  window.addEventListener('click', (e) => {
    if (!UP || pickMode.on || e.defaultPrevented || e.button !== 0) return;
    const a = e.composedPath().find((n) => n && n.localName === 'a' && n.href);
    if (!a || a.getRootNode() === root) return;
    let u;
    try { u = new URL(a.href); } catch (x) { return; }
    if (u.origin !== UP) return;
    e.preventDefault();
    const to = ORIGIN + u.pathname + u.search + u.hash;
    if (e.metaKey || e.ctrlKey || e.shiftKey || a.target === '_blank') window.open(to, '_blank', 'noopener'); else location.assign(to);
  });

  window.addEventListener('pagehide', () => { save(); stopPreview(); });

  // ---------- Text tab

  const P = panels.text;
  const secEmpty = h('div', { class: 'empty' });
  const secHead = h('div', { class: 'sec' });
  const secFit = h('div', { class: 'sec fit' });
  const secChooser = h('div', { class: 'sec' });
  const secAsk = h('div', { class: 'sec' });
  const secBench = h('div', { class: 'sec' });
  const secDecision = h('div', { class: 'sec' });
  const secProps = h('div', { class: 'sec' });
  add(P, [secEmpty, secHead, secFit, secChooser, secAsk, secBench, secDecision, secProps]);

  const CHIPS = ['Shorter', 'Plainer', 'Warmer', 'More direct', 'Result first', 'Addresses you'];
  const chipRow = h('div', { class: 'chips', role: 'group', 'aria-label': 'Quick prompts' });
  const rejectedRow = h('div', { class: 'chips rejected', role: 'group', 'aria-label': 'Rejected directions' });
  const promptBox = h('textarea', { id: 'prompt', rows: '2', maxlength: '500', placeholder: 'For example: warmer, keep it short' });
  const countSel = h('select', { id: 'count' }, [h('option', { value: '3', text: '3 options' }), h('option', { value: '4', text: '4 options' })]);
  const rewriteBtn = h('button', { type: 'button', onclick: () => ask('rewrite') }, 'Rewrite');
  const benchBtn = h('button', { type: 'button', class: 'primary', onclick: () => ask('bench') }, 'Show options');
  const askStatus = h('div', { class: 'status', role: 'status' });
  const askSpin = h('span', { class: 'spin', 'aria-hidden': 'true', hidden: true });
  const cancelBtn = h('button', { type: 'button', onclick: cancelAsk }, 'Cancel request');
  const replaceBtn = h('button', { type: 'button', hidden: true, onclick: () => ask(S.lastMode || 'bench', true) }, 'Replace the waiting request');
  promptBox.addEventListener('input', saveSoon);
  promptBox.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); ask('bench'); } });
  countSel.addEventListener('change', saveSoon);
  add(secAsk, [
    h('h3', { text: 'Ask for new wording' }), chipRow, rejectedRow,
    h('label', { for: 'prompt', text: 'What should change? (optional for options)' }), promptBox,
    h('div', { class: 'row' }, [h('label', { for: 'count', class: 'sr', text: 'How many options' }), countSel, rewriteBtn, benchBtn]),
    h('div', { class: 'statusrow' }, [askSpin, askStatus]), h('div', { class: 'row' }, [cancelBtn, replaceBtn]),
  ]);

  const benchList = h('ul', { role: 'listbox', tabindex: '0', 'aria-label': 'Options; arrow keys preview each on the page', class: 'bench' });
  const chooseBtn = h('button', { type: 'button', class: 'primary', onclick: () => choose() }, 'Choose');
  const editBtn = h('button', { type: 'button', onclick: () => startEdit() }, 'Edit');
  const refineBtn = h('button', { type: 'button', onclick: () => startRefine() }, 'Refine');
  const holdBtn = h('button', { type: 'button', 'aria-pressed': 'false', onclick: () => hold() }, 'Hold');
  const holdNote = h('span', { class: 'muted' });
  const editWrap = h('div', { class: 'subform', hidden: true });
  const editBox = h('textarea', { id: 'editbox', rows: '3', maxlength: '4000' });
  editBox.addEventListener('input', () => { if (S.editing != null) { S.edits[S.editing] = editBox.value; if (S.active === S.editing) showRow(S.editing); } saveSoon(); });
  add(editWrap, [h('label', { for: 'editbox', text: 'Edit this option' }), editBox, h('div', { class: 'row' }, [
    h('button', { type: 'button', class: 'primary', onclick: () => useEdit() }, 'Choose my edit'),
    h('button', { type: 'button', onclick: () => { S.editing = null; render(); benchList.focus(); } }, 'Cancel edit'),
  ])]);
  const refineWrap = h('div', { class: 'subform', hidden: true });
  const refineBox = h('input', { id: 'refinebox', type: 'text', maxlength: '500' });
  add(refineWrap, [h('label', { for: 'refinebox', text: 'How should this option change?' }), refineBox, h('div', { class: 'row' }, [
    h('button', { type: 'button', class: 'primary', onclick: () => sendRefine() }, 'Send refinement'),
    h('button', { type: 'button', onclick: () => { S.refining = null; render(); benchList.focus(); } }, 'Cancel'),
  ])]);
  const blendBox = h('input', { id: 'blendbox', type: 'text', maxlength: '500', placeholder: "1 with 3's ending" });
  const rejectBox = h('input', { id: 'rejectbox', type: 'text', maxlength: '500', placeholder: 'What missed?' });
  blendBox.addEventListener('input', saveSoon); rejectBox.addEventListener('input', saveSoon); refineBox.addEventListener('input', saveSoon);
  const narrowBtn = h('button', { type: 'button', 'aria-pressed': 'false', onclick: () => toggleNarrow(!S.narrowView) }, 'Narrow view');
  const benchBody = h('div', { class: 'meta' });
  add(secBench, [
    h('h3', { id: 'bench-h', text: 'Options' }), benchBody, benchList,
    h('div', { class: 'row', role: 'group', 'aria-label': 'Actions for the highlighted option' }, [chooseBtn, editBtn, refineBtn, holdBtn, holdNote]),
    editWrap, refineWrap,
    h('div', { class: 'row' }, [h('button', { type: 'button', onclick: () => outcome('current') }, 'Keep current'), narrowBtn]),
    h('label', { for: 'blendbox', text: 'Blend' }),
    h('div', { class: 'row' }, [blendBox, h('button', { type: 'button', onclick: () => outcome('blend') }, 'Send blend')]),
    h('label', { for: 'rejectbox', text: 'None of these' }),
    h('div', { class: 'row' }, [rejectBox, h('button', { type: 'button', onclick: () => outcome('reject') }, 'Reject all')]),
  ]);

  benchList.addEventListener('keydown', (e) => {
    if (!S.bench) return;
    const ns = S.bench.rows.map((r) => r.n);
    let i = ns.indexOf(S.active == null ? -1 : S.active);
    const k = e.key;
    if (k === 'ArrowDown' || k === 'ArrowUp') {
      e.preventDefault();
      i = k === 'ArrowDown' ? Math.min(ns.length - 1, i + 1) : Math.max(0, i < 0 ? 0 : i - 1);
      S.flipped = false;
      showRow(ns[i]); render();
    } else if (k === 'Home' || k === 'End') {
      e.preventDefault(); showRow(ns[k === 'Home' ? 0 : ns.length - 1]); render();
    } else if (k === 'Enter') { e.preventDefault(); choose(); }
    else if (k === 'e' || k === 'E') { e.preventDefault(); startEdit(); }
    else if (k === 'r' || k === 'R') { e.preventDefault(); startRefine(); }
    else if (k === 'h' || k === 'H') { e.preventDefault(); hold(); }
    else if (k === ' ') { e.preventDefault(); flip(); }
    else if (k === 'Escape') { e.preventDefault(); stopPreview(); S.active = null; S.flipped = false; render(); benchList.focus(); }
  });
  benchList.addEventListener('focus', () => { if (S.bench && S.active == null) { showRow(0); render(); } });

  function setBench(b, merge) {
    const incoming = (b.rows || []).map((r, i) => Object.assign({ n: r.n != null ? r.n : i + 1 }, r));
    let rows;
    if (merge && S.bench) {
      rows = S.bench.rows.filter((r) => r.n !== 0 && !incoming.some((x) => x.n === r.n)).concat(incoming);
    } else rows = incoming;
    rows.sort((a, z) => a.n - z.n);
    // the blended row has arrived: the blend is no longer the decision on screen
    if (S.decided && S.decided.choice === 'blend' && rows.some((r) => r.n > (S.decided.rowsAt || 0))) S.decided = null;
    const cur = currentText();
    const old = S.bench ? JSON.stringify(S.bench.rows) : '';
    S.bench = { medium: b.medium || (S.bench && S.bench.medium), rows: [{ n: 0, name: 'Current', text: cur, changed: '', flags_kept: [] }].concat(rows.filter((r) => r.n !== 0)) };
    if (JSON.stringify(S.bench.rows) !== old) measureBench();
    if (S.restoreActive != null && S.bench.rows.some((r) => r.n === S.restoreActive)) {
      const n = S.restoreActive;
      S.restoreActive = null;
      setTimeout(() => { showRow(n); render(); }, 0);
    }
  }

  const rowPointer = { x: NaN, y: NaN };
  function rowEl(r) {
    const id = 'row-' + r.n;
    const f = S.fit[r.n] || {};
    const f0 = S.fit[0] || {};
    const delta = r.n === 0 ? '' : signed(plainOf(r.text).length - plainOf(currentText()).length) + ' chars';
    const li = h('li', { role: 'option', id, 'aria-selected': S.active === r.n ? 'true' : 'false', class: 'opt' + (S.held === r.n ? ' held' : '') });
    // Preview on hover only after the pointer really moves: a redraw under a resting pointer must not undo arrow-key previews.
    li.addEventListener('pointermove', (e) => {
      const moved = e.screenX !== rowPointer.x || e.screenY !== rowPointer.y;
      rowPointer.x = e.screenX; rowPointer.y = e.screenY;
      if (moved && S.editing == null && S.active !== r.n) { showRow(r.n); render(); }
    });
    li.addEventListener('click', () => { showRow(r.n); render(); benchList.focus(); });
    const fitRow = h('div', { class: 'badges' });
    for (const b of badges(f.now, r.n === 0 ? null : f0.now, false).concat(atNarrow() ? [] : badges(f.narrow, r.n === 0 ? null : f0.narrow, true))) {
      fitRow.append(h('span', { class: 'badge ' + b.cls, title: b.tip || null, text: b.text }));
    }
    add(li, [
      h('div', { class: 'opthead' }, [h('span', { class: 'num', text: String(r.n) }), h('span', { class: 'dir', text: r.name || (r.n === 0 ? 'Current' : 'Option ' + r.n) }), delta ? h('span', { class: 'muted', text: delta }) : null, S.held === r.n ? h('span', { class: 'badge info', text: 'held' }) : null]),
      tokenText(S.edits[r.n] && r.n !== 0 ? S.edits[r.n] : r.text),
      r.changed ? h('div', { class: 'muted', text: 'What changed: ' + r.changed }) : null,
      (r.flags_kept || []).length ? h('div', { class: 'chips' }, [h('span', { class: 'muted', text: 'Kept on purpose:' })].concat(r.flags_kept.map((x) => h('span', { class: 'rule', text: x })))) : null,
      fitRow,
    ]);
    return li;
  }

  const signed = (n) => (n > 0 ? '+' + n : n < 0 ? '\u2212' + Math.abs(n) : '\u00b10');

  function tokenText(text) {
    const el = h('div', { class: 'tt' });
    const parts = String(text || '').split(/(\u27e6\/?\d+\/?\u27e7)/);
    const stack = [el];
    for (const p of parts) {
      if (!p) continue;
      let m;
      if ((m = /^\u27e6(\d+)\u27e7$/.exec(p))) {
        const tag = S.pick && S.pick.tokens && S.pick.tokens[m[1]] ? S.pick.tokens[m[1]].tag : 'tag';
        const chip = h('span', { class: 'tok', title: '<' + tag + '> kept as is' });
        chip.append(h('span', { class: 'toktag', text: tag }));
        stack[stack.length - 1].append(chip);
        stack.push(chip);
      } else if (/^\u27e6\/\d+\u27e7$/.test(p)) { if (stack.length > 1) stack.pop(); }
      else if ((m = /^\u27e6(\d+)\/\u27e7$/.exec(p))) {
        const tag = S.pick && S.pick.tokens && S.pick.tokens[m[1]] ? S.pick.tokens[m[1]].tag : 'element';
        stack[stack.length - 1].append(h('span', { class: 'tok solo', text: tag }));
      } else stack[stack.length - 1].append(document.createTextNode(p));
    }
    return el;
  }

  function activeRow() { return S.bench && S.bench.rows.find((r) => r.n === S.active); }

  function hold() {
    if (S.active == null) return;
    S.held = S.held === S.active ? null : S.active;
    S.flipped = false;
    announce(S.held == null ? 'Hold released.' : 'Holding option ' + S.held + '. Space flips between it and the current text.');
    render(); save();
  }
  function flip() {
    if (S.held == null) { announce('Hold an option first with H.'); return; }
    S.flipped = !S.flipped;
    showRow(S.flipped ? 0 : S.held);
    announce(S.flipped ? 'Showing current text.' : 'Showing option ' + S.held + '.');
    render();
  }
  function startEdit() {
    const r = activeRow();
    if (!r || r.n === 0) { announce('Highlight an option to edit.'); return; }
    S.editing = r.n; S.refining = null;
    editBox.value = S.edits[r.n] || r.text;
    render();
    setTimeout(() => editBox.focus(), 0);
  }
  function startRefine() {
    const r = activeRow();
    if (!r || r.n === 0) { announce('Highlight an option to refine.'); return; }
    S.refining = r.n; S.editing = null;
    render();
    setTimeout(() => refineBox.focus(), 0);
  }

  function fitPayload() {
    const out = {};
    for (const k of Object.keys(S.fit)) {
      const f = S.fit[k];
      out[k] = { now: f.now === undefined ? null : f.now, narrow: f.narrow === undefined ? null : f.narrow };
    }
    return out;
  }

  async function choose() {
    const r = activeRow();
    if (!r) { announce('Highlight an option first.'); return; }
    if (r.n === 0) return outcome('current');
    return outcome('variant', r.n);
  }
  function useEdit() {
    const n = S.editing;
    if (n == null) return;
    const text = editBox.value;
    if (!norm(text)) { announce('The edit is empty.'); return; }
    outcome('edited', n, text);
  }

  async function outcome(choice, n, text) {
    if (!S.pick || !S.pick.id) { say('Ask for options first.', 'info'); return; }
    const f = { pick: S.pick.id, choice, fit: fitPayload() };
    if (choice === 'variant' || choice === 'edited') f.variant = n;
    if (choice === 'edited') f.text = text;
    if (choice === 'blend') { f.instruction = blendBox.value.trim(); if (!f.instruction) { say('Say how to blend, for example "1 with 3\'s ending".', 'info'); blendBox.focus(); return; } }
    if (choice === 'reject') { f.reason = rejectBox.value.trim(); if (!f.reason) { say('Say in a few words what missed.', 'info'); rejectBox.focus(); return; } }
    const r = await send('outcome', f, 'your choice');
    if (!r.ok) return;
    stopPreview();
    S.active = null; S.flipped = false;
    S.phase = 'decided';
    S.decided = { choice, variant: n, text: choice === 'edited' ? text : choice === 'variant' ? rowText(n) : null };
    S.holdLost = false;
    if (choice === 'blend') { blendBox.value = ''; S.decided.waiting = 'The agent will send the blended text as a new option.'; S.decided.rowsAt = S.bench ? Math.max.apply(null, S.bench.rows.map((x) => x.n)) : 0; }
    if (choice === 'reject') { rejectBox.value = ''; S.decided.waiting = 'The agent will suggest what to record and a fresh set of options.'; }
    if (choice === 'edited') { S.editing = null; }
    announce('Choice recorded. Nothing in your files has changed.');
    render(); save();
    setTimeout(() => { const b = secDecision.querySelector('button'); if (b) b.focus(); }, 0);
  }

  async function sendRefine() {
    const n = S.refining;
    const prompt = refineBox.value.trim();
    if (n == null) return;
    if (!prompt) { refineBox.focus(); return; }
    const prev = S.phase;
    S.phase = 'refining'; S.workN = n; S.veilDone = false;
    render();
    const r = await send('refine', { pick: S.pick.id, variant: n, prompt }, 'the refinement');
    if (!r.ok) { S.phase = prev; render(); return; }
    S.refining = null; refineBox.value = ''; S.taken = false;
    announce('Refinement sent.');
    render();
  }

  async function ask(mode, replace) {
    if (!S.pick) return;
    const prompt = promptBox.value.trim();
    if (mode === 'rewrite' && !prompt) { say('Type what should change, or tap a quick prompt.', 'info'); promptBox.focus(); return; }
    const hit = rejectedDirections().find((d) => prompt && norm(d.direction).toLowerCase() === norm(prompt).toLowerCase());
    if (hit) say('You rejected "' + hit.direction + '" on ' + hit.date + '. The agent will ask before trying it again.', 'info');
    const prevPhase = S.phase;
    if (!S.pick.id || (S.phase && !/^(located|failed|cancelled)$/.test(S.phase))) S.pick.id = nextPickId();
    if (S.phase === 'cancelled') S.pick.id = nextPickId();
    const count = mode === 'bench' ? parseInt(countSel.value, 10) : 1;
    S.lastPrompt = prompt; S.lastMode = mode;
    S.phase = 'asked'; S.taken = false; replaceBtn.hidden = true;
    S.workCount = count; S.veilDone = false;
    render();
    const r = await send('ask', { pick: pickPayload(), mode, prompt, count, replace: !!replace }, 'the request');
    if (!r.ok) {
      S.phase = prevPhase;
      if (r.status === 409 && r.data && r.data.error === 'busy') {
        say(PLAIN_409.busy + ' Replace it, or wait for its options.', 'problem');
        replaceBtn.hidden = false;
      }
      render();
      return;
    }
    if (r.data && typeof r.data.pick === 'string') S.pick.id = r.data.pick;
    S.bench = null; S.fit = { 0: S.fit[0] }; S.active = null; S.held = null; S.decided = null; S.edits = {};
    stopPreview();
    promptBox.value = '';
    if (S.pendingPlace != null) { await send('place', { pick: S.pick.id, candidate: S.pendingPlace }); }
    announce('Request sent. Writing options\u2026');
    render(); save();
  }

  async function cancelAsk() {
    if (!S.pick || !S.pick.id) return;
    const r = await send('cancel', { pick: S.pick.id }, 'the cancel');
    if (r.ok) { S.phase = 'cancelled'; veilStop(); if (S.lastPrompt && !promptBox.value) promptBox.value = S.lastPrompt; announce('Request cancelled.'); render(); }
  }

  async function choosePlace(i) {
    if (S.pick && S.pick.id && S.phase) {
      const r = await send('place', { pick: S.pick.id, candidate: i }, 'the location');
      if (!r.ok) return;
    }
    S.pendingPlace = i;
    announce('Location chosen.');
    render(); save();
  }

  async function useChoice() {
    const d = S.decided;
    if (!d) return;
    const f = { pick: S.pick.id };
    if (d.choice === 'edited') f.text = d.text; else f.variant = d.variant;
    const r = await send('use', f, 'the request');
    if (r.ok) { d.useSent = true; announce('Asked the agent for a proposal.'); render(); }
  }
  async function teach(pickId) {
    const r = await send('teach', { pick: pickId || S.pick.id }, 'the request');
    if (r.ok) { if (S.decided) S.decided.teachSent = true; announce('Asked the agent for profile lines.'); render(); }
  }

  function syncVeil() {
    const waiting = /^(asked|writing|refining)$/.test(S.phase || '') && !S.veilDone;
    if (V.on && !V.ending && !waiting) veilStop();
    else if (!V.on && waiting && S.block && S.block.isConnected && !S.remote) {
      veilStart(S.phase === 'refining' ? 'refine' : 'ask', S.workCount || parseInt(countSel.value, 10) || 3, S.workN);
    }
  }

  function renderText() {
    const has = !!S.pick;
    secEmpty.hidden = has;
    for (const s of [secHead, secFit, secAsk]) s.hidden = !has;
    clear(secEmpty);
    if (!has) {
      add(secEmpty, [h('p', { text: 'Press Pick text (Alt+Shift+P) and click any text on the page, or select part of a paragraph and press Alt+Shift+P.' })]);
      secChooser.hidden = secBench.hidden = secDecision.hidden = true;
      renderProposals(null);
      return;
    }
    // header
    clear(secHead);
    const cur = currentText();
    const words = (plainOf(cur).match(/\S+/g) || []).length;
    const targetRow = S.targets.length ? (() => {
      const sel = h('select', { id: 'target', onchange: (e) => switchTarget(e.target.value) }, [h('option', { value: 'text', text: 'Visible text' })].concat(S.targets.map((a) => h('option', { value: a, text: a }))));
      sel.value = S.pick.target;
      return h('div', { class: 'row' }, [h('label', { for: 'target', text: 'Work on' }), sel]);
    })() : null;
    add(secHead, [
      h('h3', { text: S.pick.selection ? 'Picked selection' : 'Picked text' }),
      tokenText(cur || '(empty)'),
      targetRow,
      h('div', { class: 'meta' }, [h('span', { text: placeLine() || ' ' })]),
      h('div', { class: 'meta muted', text: plainOf(cur).length + ' characters, ' + words + (words === 1 ? ' word' : ' words') + (S.pick.element.locator.frame.length ? ' \u00b7 in a frame' : '') }),
      S.pick && !S.block && !S.remote ? h('div', { class: 'meta muted', text: 'This text is not on the page now; previews are off.' }) : null,
    ]);
    if (S.place && S.place.status === 'not_found' && (S.place.reasons || []).length) {
      secHead.append(h('ul', { class: 'reasons' }, S.place.reasons.map((x) => h('li', { text: String(x) }))));
    }
    // fit strip
    clear(secFit);
    const f0 = S.fit[0] || {};
    add(secFit, [h('div', { text: fitSummary(f0.now, false) }), atNarrow() ? null : h('div', { text: NARROW ? fitSummary(f0.narrow, true) : 'Narrow check is off for this session' })]);
    // chooser
    clear(secChooser);
    const amb = S.place && S.place.status === 'ambiguous';
    secChooser.hidden = !amb;
    if (amb) {
      add(secChooser, [h('h3', { text: 'Where does this text live?' })]);
      (S.place.candidates || []).forEach((c, i) => {
        const chosen = S.pendingPlace === i;
        secChooser.append(h('div', { class: 'card' + (chosen ? ' chosen' : '') }, [
          h('div', { class: 'mono', text: c.file + ':' + c.line + (c.key ? '  \u00b7 key ' + c.key : '') }),
          c.source_text ? h('pre', { class: 'snippet', text: String(c.source_text).split('\n').slice(0, 2).join('\n') }) : null,
          (c.evidence || []).length ? h('ul', { class: 'reasons' }, c.evidence.map((x) => h('li', { text: String(x) }))) : null,
          h('button', { type: 'button', 'data-k': 'place-' + i, 'aria-pressed': chosen ? 'true' : 'false', onclick: () => choosePlace(i) }, chosen ? 'Chosen' : 'Choose'),
        ]));
      });
    }
    // ask
    const waitingNow = /^(asked|writing|refining)$/.test(S.phase || '');
    clear(chipRow); clear(rejectedRow);
    const rej = rejectedDirections();
    for (const c of CHIPS) {
      const r = rej.find((d) => norm(d.direction).toLowerCase() === c.toLowerCase());
      chipRow.append(h('button', { type: 'button', 'data-k': 'chip-' + c, class: 'chip', disabled: !!r, title: r ? 'Rejected on ' + r.date : null, onclick: () => addChip(c) }, r ? c + ' (rejected ' + r.date + ')' : c));
    }
    for (const d of rej) rejectedRow.append(h('span', { class: 'chip rej', text: d.direction + ' \u00b7 rejected ' + d.date }));
    rejectedRow.hidden = !rej.length;
    const down = S.conn !== 'open';
    for (const b of [rewriteBtn, benchBtn]) { b.disabled = down || waitingNow; b.title = down ? 'Not connected to prose' : waitingNow ? 'A request is waiting' : ''; }
    cancelBtn.hidden = !waitingNow;
    cancelBtn.disabled = down;
    let st = '';
    if (waitingNow) {
      st = S.phase === 'refining' ? 'Refining that option\u2026' : 'Writing options\u2026';
      st += S.taken || S.phase === 'writing' ? ' The agent is on it.' : ' Waiting for the agent to take it.';
      if (S.presence === 'away') st += ' The agent is not listening right now; your request is queued. Resume prose-live in chat.';
    } else if (S.phase === 'cancelled') st = 'Request cancelled.';
    askStatus.textContent = st;
    askSpin.hidden = !waitingNow;
    // bench
    secBench.hidden = !S.bench;
    clear(benchList);
    if (S.bench) {
      S.bench.rows.forEach((r) => benchList.append(rowEl(r)));
      if (S.active != null && S.bench.rows.some((r) => r.n === S.active)) benchList.setAttribute('aria-activedescendant', 'row-' + S.active);
      else benchList.removeAttribute('aria-activedescendant');
      clear(benchBody).append(h('div', { class: 'muted', text: (S.bench.medium ? 'Medium ' + S.bench.medium + '. ' : '') + 'Up and Down preview on the page; Enter chooses; E edits; R refines; H holds; Space flips.' }));
      const a = activeRow();
      chooseBtn.disabled = !a || down;
      editBtn.disabled = refineBtn.disabled = !a || a.n === 0;
      refineBtn.disabled = refineBtn.disabled || down;
      holdBtn.disabled = !a;
      holdBtn.setAttribute('aria-pressed', S.held != null && S.held === S.active ? 'true' : 'false');
      holdNote.textContent = S.held != null ? 'Held: ' + S.held + (S.flipped ? ' (showing current)' : '') : '';
      editWrap.hidden = S.editing == null;
      refineWrap.hidden = S.refining == null;
      narrowBtn.setAttribute('aria-pressed', S.narrowView ? 'true' : 'false');
      narrowBtn.disabled = !NARROW;
    }
    // decision
    clear(secDecision);
    const d = S.decided;
    secDecision.hidden = !d;
    if (d) {
      secDecision.append(h('p', { class: 'calm', text: 'Choice recorded. Nothing in your files has changed.' }));
      if (d.waiting) secDecision.append(h('p', { class: 'muted', text: d.waiting }));
      if (d.choice === 'variant' || d.choice === 'edited') {
        secDecision.append(h('div', { class: 'card' }, [
          h('h4', { text: 'Put this in the source' }),
          h('p', { class: 'muted', text: 'The agent prepares the exact change. You see the diff before anything is written.' }),
          h('button', { type: 'button', 'data-k': 'use', class: 'primary', disabled: down || d.useSent, onclick: useChoice }, d.useSent ? 'Asked for a proposal' : 'Put this in the source'),
        ]));
      }
      if (d.choice !== 'reject') {
        const blocked = profileProblems().length > 0;
        secDecision.append(h('div', { class: 'card' }, [
          h('h4', { text: 'Teach my voice from this choice' }),
          h('p', { class: 'muted', text: blocked ? 'Your profile has problems to fix first (see the Voice tab).' : 'The agent prepares profile lines. You approve them in the Voice tab.' }),
          h('button', { type: 'button', 'data-k': 'teach', disabled: down || d.teachSent || blocked, onclick: () => teach() }, d.teachSent ? 'Asked for profile lines' : 'Teach my voice'),
        ]));
      }
    }
    renderProposals(S.pick.id);
  }

  function addChip(c) {
    const v = promptBox.value.trim();
    promptBox.value = v ? (v.toLowerCase().includes(c.toLowerCase()) ? v : v + ', ' + c.toLowerCase()) : c;
    promptBox.focus();
    saveSoon();
  }

  function switchTarget(t) {
    stopPreview();
    S.pick.target = t;
    S.bench = null; S.fit = {}; S.active = null; S.held = null; S.decided = null;
    if (S.pick.id && S.phase) S.pick.id = null;
    S.phase = null;
    render();
    measureCurrent();
  }

  // ---------- proposal and applied cards

  const RELATED_LABEL = {
    'same-key': 'same key in another catalogue', 'other-language': 'will be out of date (another language)',
    'source-text': 'translation will stop matching until the catalogue is re-extracted', test: 'test or snapshot asserting the old text',
    docs: 'docs quoting the old text', 'same-text': 'same text elsewhere, not changed', 'key-usage': 'this key also renders here',
    attribute: 'attribute on the same element',
  };

  function diffView(diff) {
    const pre = h('pre', { class: 'diff', 'aria-label': 'Diff' });
    for (const line of String(diff || '').split('\n')) {
      let cls = 'ctx';
      if (/^(\+\+\+|---)/.test(line)) cls = 'file';
      else if (line.startsWith('+')) cls = 'add';
      else if (line.startsWith('-')) cls = 'del';
      else if (line.startsWith('@@')) cls = 'hunk';
      pre.append(h('span', { class: cls, text: line }));
    }
    return pre;
  }

  function proposalCard(p) {
    const down = S.conn !== 'open';
    const v = S.verify[p.proposal] || (p.verified ? { state: p.verified.shown ? 'shown' : 'not-shown', seen: p.verified.seen } : null);
    const card = h('div', { class: 'card prop' }, [
      h('h4', { text: (p.phase === 'applied' || p.phase === 'verified' || p.phase === 'not-shown' ? 'Written: ' : 'Proposed change: ') + (p.file || '') + (p.line ? ':' + p.line : '') }),
      h('div', { class: 'muted', text: 'Status: ' + (p.phase || 'proposed') + ' \u00b7 ' + p.proposal }),
    ]);
    if (p.phase === 'proposed' || p.phase === 'stale' || !p.phase) {
      if (p.diff) card.append(diffView(p.diff));
      if ((p.warnings || []).length) card.append(h('ul', { class: 'warn' }, p.warnings.map((w) => h('li', { text: 'Warning: ' + (typeof w === 'string' ? w : w.message || JSON.stringify(w)) }))));
      if ((p.related || []).length) {
        const ul = h('ul', { class: 'related' });
        for (const r of p.related) {
          ul.append(h('li', {}, [
            h('div', { class: 'mono', text: (r.file || '') + (r.line ? ':' + r.line : '') }),
            h('div', { class: 'muted', text: RELATED_LABEL[r.kind] || String(r.kind || '') }),
            r.snippet ? h('div', { class: 'snippet', text: r.snippet }) : null,
            r.action === 'propose' ? h('button', { type: 'button', 'data-k': 'rel-' + p.proposal + '-' + r.id, disabled: down, onclick: () => send('use', { pick: p.pick, related: r.id }, 'the request').then((x) => { if (x.ok) announce('Asked for that proposal.'); }) }, 'Propose this too') : null,
          ]));
        }
        card.append(h('h5', { text: 'Related copies' }), ul);
      }
      if (p.phase !== 'stale') {
        card.append(h('div', { class: 'row' }, [
          h('button', { type: 'button', 'data-k': 'approve-' + p.proposal, class: 'primary', disabled: down || !p.digest, onclick: () => approve(p) }, 'Write to file'),
          h('button', { type: 'button', 'data-k': 'decline-' + p.proposal, disabled: down, onclick: () => send('decline', { proposal: p.proposal }, 'the answer').then((x) => { if (x.ok) { p.phase = 'declined'; render(); } }) }, 'Not now'),
        ]));
      } else card.append(h('p', { class: 'muted', text: 'The file changed before the write; the agent proposes again.' }));
    }
    if (v) {
      const txt = v.state === 'watching' ? 'Checking the page\u2026'
        : v.state === 'shown' ? 'Now showing on the page.'
        : 'Not showing here yet' + (v.seen ? '; the page shows: "' + clip(v.seen, 120) + '"' : '; watching for it.');
      card.append(h('p', { class: v.state === 'shown' ? 'good' : 'muted', role: 'status', text: txt }));
    }
    return card;
  }

  async function approve(p) {
    const r = await send('approve', { proposal: p.proposal, digest: p.digest }, 'the yes');
    if (r.ok) { p.phase = 'approved'; announce('Approved. The agent writes the file now.'); render(); }
  }

  function renderProposals(pickId) {
    clear(secProps);
    const list = Object.values(S.proposals).filter((p) => (pickId && p.pick === pickId && p.phase !== 'declined') || /^(proposed|approved)$/.test(p.phase || '') || (!p.phase && p.diff));
    secProps.hidden = !list.length;
    for (const p of list) secProps.append(proposalCard(p));
  }

  // ---------- Page tab

  const PG = panels.page;
  const mediumSel = h('select', { id: 'medium' }, ['docs', 'blog', 'email'].map((m) => h('option', { value: m, text: m })));
  mediumSel.addEventListener('change', () => { S.medium = mediumSel.value; S.mediumSet = true; save(); });
  const scanBtn = h('button', { type: 'button', class: 'primary', onclick: () => runScan(false) }, 'Scan this page');
  const linesBox = h('input', { type: 'checkbox', id: 'lines', checked: true });
  linesBox.addEventListener('change', () => { S.showLines = linesBox.checked; schedule(); });
  const sweepBtn = h('button', { type: 'button', onclick: runSweep }, 'Fit sweep');
  const narrowBox = h('input', { type: 'checkbox', id: 'nview' });
  narrowBox.addEventListener('change', () => toggleNarrow(narrowBox.checked));
  const scanOut = h('div');
  const sweepOut = h('div');
  add(PG, [
    h('div', { class: 'row' }, [h('label', { for: 'medium', text: 'Medium' }), mediumSel, scanBtn]),
    h('div', { class: 'row' }, [linesBox, h('label', { for: 'lines', text: 'Show underlines' })]),
    scanOut,
    h('h3', { text: 'Fit' }),
    h('div', { class: 'row' }, [sweepBtn, narrowBox, h('label', { for: 'nview', text: 'Narrow view' })]),
    sweepOut,
  ]);

  function renderPage() {
    mediumSel.value = S.medium;
    scanBtn.disabled = S.conn !== 'open' || S.scanning;
    scanBtn.textContent = S.scanning ? 'Scanning\u2026' : 'Scan this page';
    narrowBox.checked = S.narrowView;
    narrowBox.disabled = !NARROW;
    clear(scanOut);
    if (S.scan) {
      const live = S.scan.hits.filter((x) => !hitKept(x));
      const groups = { DEBRIS: live.filter((x) => x.severity === 'DEBRIS'), FLAG: live.filter((x) => x.severity !== 'DEBRIS') };
      if (S.scanStale) scanOut.append(h('p', { class: 'muted', text: 'Changed since scan; scan again.' }));
      if (S.card) scanOut.append(hitCard(S.card));
      scanOut.append(h('p', { role: 'status', text: live.length ? live.length + (live.length === 1 ? ' hit' : ' hits') + ': ' + groups.DEBRIS.length + ' debris, ' + groups.FLAG.length + ' flags.' : 'No hits on this page.' }));
      for (const g of ['DEBRIS', 'FLAG']) {
        if (!groups[g].length) continue;
        scanOut.append(h('h4', { text: (g === 'DEBRIS' ? 'Debris' : 'Flags') + ' (' + groups[g].length + ')' }));
        const ul = h('ul', { class: 'hits' });
        for (const x of groups[g]) {
          const b = scanBlocks.get(x.block);
          ul.append(h('li', {}, [h('button', { type: 'button', 'data-k': 'hit-' + x.id, class: 'hitbtn', onclick: () => { openCard(x); if (b && b.el.isConnected) b.el.scrollIntoView({ block: 'center' }); } }, [
            h('span', { class: 'sev ' + g.toLowerCase(), text: g }), ' ', h('span', { class: 'mono', text: x.rule }), ' \u00b7 "' + clip(String(x.match || ''), 60) + '"',
          ])]));
        }
        scanOut.append(ul);
      }
    }
    clear(sweepOut);
    if (S.sweeping) sweepOut.append(h('p', { text: 'Measuring\u2026' }));
    else if (S.sweep) {
      sweepOut.append(h('p', { role: 'status', text: S.sweep.length ? S.sweep.length + ' items overflow or are cut off' + (S.sweepNarrow ? '' : ' (narrow width not checked)') + '.' : 'Nothing overflows or is cut off' + (S.sweepNarrow ? ' at either width.' : ' at this width (narrow not checked).') }));
      const ul = h('ul', { class: 'hits' });
      for (const x of S.sweep) {
        const parts = [];
        const say1 = (r, w) => { if (r && (r.overflow_px || r.truncated)) parts.push(w + ': ' + (r.truncated ? 'cut off' : 'overflows ' + r.overflow_px + ' px')); };
        say1(x.now, 'now'); say1(x.narrow, 'narrow');
        ul.append(h('li', {}, [
          h('div', {}, [h('span', { class: 'mono', text: x.tag }), ' "' + clip(x.text, 60) + '"']),
          h('div', { class: 'muted', text: parts.join(' \u00b7 ') }),
          x.el && x.el.isConnected ? h('button', { type: 'button', 'data-k': 'sweep-' + x.text.slice(0, 30), onclick: () => takePick(buildPick(x.el, null, false), x.el, null) }, 'Pick') : h('span', { class: 'muted', text: 'only at narrow width' }),
        ]));
      }
      sweepOut.append(ul);
    }
  }

  function hitCard(c) {
    const x = c.hit, debris = x.severity === 'DEBRIS', down = S.conn !== 'open';
    const why = h('details', {}, [h('summary', { text: 'Why' }), whyView(c.why || '')]);
    why.addEventListener('toggle', () => { if (why.open && !c.why) loadWhy(); });
    if (c.why) why.open = true;
    const el = h('div', { class: 'card hit', tabindex: '-1', role: 'group', 'aria-label': x.severity + ' ' + x.rule }, [
      h('div', {}, [h('span', { class: 'sev ' + (debris ? 'debris' : 'flag'), text: x.severity }), ' ', h('span', { class: 'mono', text: x.rule })]),
      h('div', { text: '"' + String(x.match || '') + '"' }),
      x.hint ? h('p', { class: 'muted', text: x.hint }) : null,
      why,
      h('div', { class: 'row' }, [
        h('button', { type: 'button', class: 'primary', disabled: down, onclick: () => margin(x, 'fix') }, 'Fix'),
        debris ? h('button', { type: 'button', disabled: down, onclick: () => margin(x, 'ask-exception') }, 'Is this quoted on purpose?') : h('button', { type: 'button', disabled: down, onclick: () => margin(x, 'keep-once') }, 'Keep once'),
        h('button', { type: 'button', onclick: () => { S.card = null; render(); } }, 'Close'),
      ]),
    ]);
    if (!debris) {
      el.append(h('h5', { text: 'Keep always' }), h('div', { class: 'stack' }, [
        h('button', { type: 'button', disabled: down, onclick: () => margin(x, 'allow-rule') }, 'Stop flagging this rule everywhere'),
        h('p', { class: 'muted', text: 'Turns the rule off in every scan of every file.' }),
        h('button', { type: 'button', disabled: down, onclick: () => margin(x, 'keep-phrase') }, 'Keep this phrase in this kind of text'),
        h('p', { class: 'muted', text: 'Records a trait in your voice profile for this medium.' }),
      ]));
    } else el.append(h('p', { class: 'muted', text: 'Debris is always fixed; it cannot be kept.' }));
    return el;
  }

  // ---------- Voice tab

  const VO = panels.voice;
  const voBanner = h('div', { class: 'banner', role: 'alert', hidden: true });
  const voTrials = h('div', { class: 'sec' });
  const voCands = h('div', { class: 'sec' });
  const voProfile = h('div', { class: 'sec' });
  const voSamples = h('div', { class: 'sec' });
  const aiBox = h('input', { type: 'checkbox', id: 'aifree' });
  aiBox.addEventListener('change', () => { S.aiFree = aiBox.checked; render(); });
  add(VO, [voBanner, voTrials, voCands, voProfile, voSamples]);

  function renderVoice() {
    const probs = profileProblems();
    voBanner.hidden = !probs.length;
    clear(voBanner);
    if (probs.length) add(voBanner, [h('strong', { text: 'Your profile has problems to fix before anything more is written:' }), h('ul', {}, probs.map((p) => h('li', { text: String(p) })))]);
    const down = S.conn !== 'open';
    // trials
    clear(voTrials);
    const open = Object.values(S.trials).filter((t) => t.phase === 'shown' || !t.phase);
    voTrials.append(h('h3', { text: 'Waiting for your yes' + (open.length ? ' (' + open.length + ')' : '') }));
    if (!open.length) voTrials.append(h('p', { class: 'muted', text: 'Nothing waiting.' }));
    for (const t of open) {
      const drops = S.drops[t.trial] || [];
      const card = h('div', { class: 'card' }, [h('h4', { text: 'Profile lines ' + t.trial })]);
      if (t.note) card.append(h('p', { text: t.note }));
      // one item = one profile change (a trait's evidence, an allowance, a rejected
      // direction, an instruction): the user keeps or leaves out whole items, never lines
      const items = t.items || [];
      const ul = h('ul', { class: 'tlines' });
      for (const it of items) {
        const id = 'drop-' + t.trial + '-' + it.n;
        const out = drops.includes(it.n);
        const cb = h('input', { type: 'checkbox', id, checked: out });
        cb.addEventListener('change', () => {
          const d = new Set(S.drops[t.trial] || []);
          if (cb.checked) d.add(it.n); else d.delete(it.n);
          S.drops[t.trial] = Array.from(d).sort((a, z) => a - z);
          render(); save();
        });
        ul.append(h('li', { class: 'titem' + (out ? ' out' : ''), 'data-item': String(it.n) }, [
          h('div', { class: 'tsum', text: it.summary || it.call || ('Item ' + it.n) }),
          (it.lines || []).map((ln) => h('div', {}, [h('div', { class: 'mono add', text: '+ ' + (ln.text || '') }), ln.note ? h('div', { class: 'muted', text: ln.note }) : null])),
          (it.removed || []).map((x) => h('div', { class: 'mono del', text: '- ' + x })),
          !(it.lines || []).length && !(it.removed || []).length ? h('div', { class: 'muted', text: 'Changes no line of the profile.' }) : null,
          h('div', { class: 'row' }, [cb, h('label', { for: id, text: 'Leave this out' })]),
        ].flat()));
      }
      card.append(ul);
      if (t.diff) { const det = h('details', {}, [h('summary', { text: 'Full diff' }), diffView(t.diff)]); card.append(det); }
      const n = drops.length;
      const none = items.length > 0 && n >= items.length;
      const label = none ? 'Write nothing' : n ? 'Rebuild without ' + n + (n === 1 ? ' item' : ' items') : 'Write these lines';
      card.append(h('div', { class: 'row' }, [
        h('button', { type: 'button', 'data-k': 'record-' + t.trial, class: 'primary', disabled: down || (probs.length > 0 && !none), onclick: () => (none ? discardTrial(t) : record(t)) }, label),
        none ? null : h('button', { type: 'button', disabled: down, onclick: () => discardTrial(t) }, 'Discard'),
      ]));
      voTrials.append(card);
    }
    // candidates
    clear(voCands);
    if (S.cands && (S.cands.items || []).length) {
      voCands.append(h('h3', { text: 'Candidates from your samples' }), h('p', { class: 'muted', text: (S.cands.words || 0) + ' words of samples.' }));
      for (const it of S.cands.items) {
        const v = S.candVerdict[it.id] || {};
        const set = (action) => { S.candVerdict[it.id] = { action, text: v.text }; render(); };
        const card = h('div', { class: 'card' + (v.action ? ' chosen' : '') }, [
          h('div', {}, [h('strong', { text: it.trait || '' }), ' ', h('span', { class: 'badge ' + (it.strength === 'solid' ? 'ok' : 'warn'), text: it.strength === 'solid' ? 'solid' : 'thin' })]),
          h('div', { class: 'muted', text: 'Applies to: ' + (Array.isArray(it.applies_to) ? it.applies_to.join(', ') : it.applies_to || '') }),
          it.evidence ? h('div', { text: typeof it.evidence === 'string' ? it.evidence : JSON.stringify(it.evidence) }) : null,
          it.counts ? h('div', { class: 'muted', text: typeof it.counts === 'string' ? it.counts : Object.keys(it.counts).map((k) => k + ' ' + it.counts[k]).join(', ') }) : null,
        ]);
        const row = h('div', { class: 'row' });
        for (const [a, label] of [['confirm', 'Confirm'], ['edit', 'Edit'], ['drop', 'Drop']]) row.append(h('button', { type: 'button', 'data-k': 'cand-' + it.id + '-' + a, 'aria-pressed': v.action === a ? 'true' : 'false', onclick: () => set(a) }, label));
        card.append(row);
        if (v.action === 'edit') {
          const id = 'cand-' + it.id;
          const box = h('input', { type: 'text', id, value: v.text || it.trait || '', maxlength: '500' });
          box.addEventListener('input', () => { S.candVerdict[it.id].text = box.value; });
          card.append(h('label', { for: id, text: 'Your wording' }), box);
        }
        voCands.append(card);
      }
      const items = Object.keys(S.candVerdict).map((id) => Object.assign({ id, action: S.candVerdict[id].action }, S.candVerdict[id].action === 'edit' ? { text: S.candVerdict[id].text || '' } : {}));
      voCands.append(h('button', { type: 'button', class: 'primary', disabled: down || !items.length, onclick: () => send('candidates', { items }, 'the verdicts').then((x) => { if (x.ok) { S.cands = null; announce('Verdicts sent. The agent builds a trial for the confirmed ones.'); render(); } }) }, 'Send verdicts (' + items.length + ')'));
    }
    // profile
    clear(voProfile);
    voProfile.append(h('h3', { text: 'Profile' }));
    const p = S.profile;
    if (!p) voProfile.append(h('button', { type: 'button', onclick: loadProfile }, 'Load profile'));
    else if (!p.exists) voProfile.append(h('p', { class: 'muted', text: 'No voice profile yet. Choices you teach from create one.' }));
    else {
      voProfile.append(h('p', { class: 'muted', text: 'Samples: ' + (p.samples || 'none recorded') + ' \u00b7 Calibrated: ' + (p.calibrated || 'never') }));
      for (const t of p.traits || []) {
        const ap = t.applies_to || [];
        const rec = t.record || { for: 0, against: 0 };
        const settled = (ap.includes('all') || ap.includes(S.medium)) && rec.for >= 2 && rec.for > rec.against;
        const det = h('details', { class: 'trait' }, [
          h('summary', {}, [h('strong', { text: t.rule }), ' \u00b7 ' + rec.for + ' for, ' + rec.against + ' against \u00b7 ' + (settled ? 'settled for ' + S.medium : 'open for ' + S.medium)]),
          h('div', { class: 'muted', text: 'Applies to: ' + (ap.join(', ') || 'missing') }),
          h('ul', {}, (t.evidence || []).map((e) => h('li', { text: e.date + ' ' + e.kind + ': ' + e.what + ' (' + e.where + ')' }))),
        ]);
        const noteId = 'doubt-' + t.line;
        const note = h('input', { type: 'text', id: noteId, maxlength: '500', placeholder: 'What does not fit?' });
        det.append(h('label', { for: noteId, text: "Doesn't fit me" }), h('div', { class: 'row' }, [note, h('button', { type: 'button', disabled: down, onclick: () => send('trait', { heading: t.rule, action: 'doubt', note: note.value.trim() }, 'the note').then((x) => { if (x.ok) { note.value = ''; announce('Sent. The agent will offer options in chat.'); } }) }, 'Send')]));
        voProfile.append(det);
      }
      const list = (title, items, fmt) => { if (!items || !items.length) return; voProfile.append(h('h4', { text: title }), h('ul', {}, items.map((x) => h('li', { text: fmt(x) })))); };
      list('Scanner allowances', p.allowances, (a) => a.rule + ': ' + a.evidence);
      list('Rejected directions', p.rejected_directions, (r) => r.date + ': ' + r.direction + ' (' + r.where + ')');
      list('Instructions', p.instructions, (x) => '"' + x.text + '" (' + x.date + ')');
    }
    // samples
    clear(voSamples);
    const words = S.samples.reduce((n, s) => n + (s.text.match(/\S+/g) || []).length, 0);
    voSamples.append(
      h('h3', { text: 'Teach from this page' }),
      h('p', { class: 'muted', text: 'Choose blocks you wrote yourself. ' + S.samples.length + ' chosen, ' + words + ' words.' }),
      h('button', { type: 'button', 'data-k': 'collect', 'aria-pressed': pickMode.on && pickMode.collect ? 'true' : 'false', onclick: () => togglePick(true) }, pickMode.on && pickMode.collect ? 'Done choosing' : 'Choose blocks'),
    );
    if (S.samples.length) {
      voSamples.append(h('ul', { class: 'hits' }, S.samples.map((s) => h('li', {}, [h('span', { text: clip(s.text, 80) }), s.place ? h('span', { class: 'muted mono', text: ' ' + s.place }) : null, h('button', { type: 'button', onclick: () => { S.samples.splice(S.samples.indexOf(s), 1); render(); } }, 'Remove')]))));
    }
    aiBox.checked = S.aiFree;
    voSamples.append(h('div', { class: 'row' }, [aiBox, h('label', { for: 'aifree', text: 'I wrote these without AI help' })]),
      h('button', { type: 'button', class: 'primary', disabled: down || !S.samples.length || !S.aiFree || probs.length > 0, onclick: sendSamples }, 'Send samples'));
  }

  async function record(t) {
    const drop = S.drops[t.trial] || [];
    const r = await send('record', { trial: t.trial, digest: t.digest, drop }, 'the yes');
    if (r.ok) { t.phase = drop.length ? 'rebuild' : 'approved'; delete S.drops[t.trial]; announce(drop.length ? 'Asked for a fresh trial without those items.' : 'Approved. The agent writes these lines now.'); render(); save(); }
  }
  async function discardTrial(t) {
    const r = await send('discard-trial', { trial: t.trial }, 'the answer');
    if (r.ok) { t.phase = 'discarded'; delete S.drops[t.trial]; announce('Nothing will be written from ' + t.trial + '.'); render(); save(); }
  }

  async function sendSamples() {
    const blocks = S.samples.map((s) => ({ text: s.text, url: location.href, place: s.place || null }));
    const r = await send('samples', { blocks, ai_free: true }, 'the samples');
    if (r.ok) { S.samples = []; S.aiFree = false; setPickMode(false); announce('Samples sent. Candidates will appear here.'); render(); }
  }

  // ---------- Glance tab: the voice profile and the page's type, each on one screen

  const GL = panels.glance;
  const glSeg = h('div', { class: 'seg', role: 'group', 'aria-label': 'What to glance at' });
  const glBody = h('div', { class: 'gl' });
  for (const [k, label] of [['voice', 'Voice'], ['type', 'Type on this page']]) {
    glSeg.append(h('button', { type: 'button', 'data-k': 'gl-' + k, 'data-glance': k, onclick: () => { S.glance = k; glanceOpen(); render(); body.scrollTop = 0; save(); } }, label));
  }
  add(GL, [glSeg, glBody]);
  S.glance = 'voice';

  function glanceOpen() {
    if (S.glance === 'type') typeScan(); else loadProfile();
  }

  // "before" and "after" from an evidence line that quotes both
  function beforeAfter(what) {
    const t = String(what || '');
    let q = [], m;
    const dbl = /["\u201c\u201d]([^"\u201c\u201d]+)["\u201c\u201d]/g;
    while ((m = dbl.exec(t))) q.push({ s: m[1], at: m.index, end: m.index + m[0].length });
    if (q.length < 2) {
      q = [];
      const sgl = /(^|[^\w])['\u2018]([^'\u2018\u2019]+)['\u2019](?![\w])/g;
      while ((m = sgl.exec(t))) q.push({ s: m[2], at: m.index + m[1].length, end: m.index + m[0].length });
    }
    if (q.length < 2) return null;
    const mid = t.slice(q[0].end, q[1].at);
    return /\b(over|instead of|rather than|not)\b/i.test(mid) ? { before: q[1].s, after: q[0].s } : { before: q[0].s, after: q[1].s };
  }

  function voiceGlance() {
    const p = S.profile;
    if (!p) return [h('p', { class: 'muted', text: 'Reading the voice profile\u2026' })];
    const out = [];
    const probs = p.problems || [];
    if (probs.length) out.push(h('div', { class: 'problem', role: 'alert' }, [h('p', { text: 'The profile has problems to fix:' }), h('ul', {}, probs.map((x) => h('li', { text: String(x) })))]));
    if (!p.exists) {
      out.push(h('div', { class: 'empty' }, [h('p', { text: 'There is no voice profile yet.' }), h('p', { text: 'A pick or a teach on the Text tab starts one.' })]));
      return out;
    }
    out.push(h('dl', { class: 'glhead' }, [h('dt', { text: 'Samples' }), h('dd', { text: p.samples || 'none recorded' }), h('dt', { text: 'Calibrated' }), h('dd', { text: p.calibrated || 'never' })]));
    const traits = p.traits || [];
    const list = h('div', { class: 'vts' });
    for (const t of traits) {
      const rec = t.record || { for: 0, against: 0 };
      const settled = rec.for >= 2 && rec.for > rec.against;
      const ev = t.evidence || [];
      const last = ev[ev.length - 1];
      const dates = ev.map((e) => e.date).filter(Boolean).sort();
      const meter = h('div', { class: 'meter', role: 'img', 'aria-label': rec.for + ' for, ' + rec.against + ' against' });
      const mf = h('span', { class: 'mf' }), ma = h('span', { class: 'ma' });
      mf.style.flexGrow = String(rec.for); ma.style.flexGrow = String(rec.against);
      if (rec.for || rec.against) meter.append(mf, ma);
      let evEl = null;
      if (last) {
        const ba = beforeAfter(last.what);
        evEl = ba ? h('div', { class: 'ba' }, [h('span', { class: 'was', text: ba.before }), h('span', { class: 'arrow', 'aria-label': 'became', text: '\u2192' }), h('span', { text: ba.after })])
          : h('div', { class: 'evtext', text: last.what || '' });
      }
      list.append(h('div', { class: 'vt' }, [
        h('h4', {}, [h('span', { text: t.rule }), settled ? h('span', { class: 'settled', text: 'settled' }) : null]),
        (t.applies_to || []).length ? h('div', { class: 'chips' }, t.applies_to.map((a) => h('span', { class: 'ap', text: a }))) : null,
        meter,
        h('div', { class: 'mnums' }, [h('span', { class: 'f', text: rec.for + ' for' }), h('span', { class: 'a', text: rec.against + ' against' })]),
        evEl,
        h('div', { class: 'muted', text: ev.length + (ev.length === 1 ? ' evidence line' : ' evidence lines') + (dates.length ? ' \u00b7 ' + dates[0] + (dates.length > 1 && dates[dates.length - 1] !== dates[0] ? ' \u2013 ' + dates[dates.length - 1] : '') : '') + (last && last.kind ? ' \u00b7 latest: ' + last.kind : '') }),
      ]));
    }
    out.push(h('div', { class: 'sec' }, [h('h3', { text: 'Traits (' + traits.length + ')' }), traits.length ? list : h('p', { class: 'muted', text: 'No traits recorded yet.' })]));
    const section = (title, items, row) => { if (items && items.length) out.push(h('div', { class: 'sec' }, [h('h3', { text: title }), h('ul', { class: 'gllist' }, items.map((x) => h('li', {}, row(x))))])); };
    section('Rejected directions', p.rejected_directions, (r) => [h('span', { text: r.direction }), h('span', { class: 'muted', text: r.date + (r.where ? ' \u00b7 ' + r.where : '') })]);
    section('Scanner allowances', p.allowances, (a) => [h('span', { class: 'mono', text: a.rule }), h('span', { class: 'muted', text: a.evidence })]);
    section('Instructions', p.instructions, (x) => [h('span', { text: x.text }), h('span', { class: 'muted', text: x.date })]);
    return out;
  }

  // the page's text styles, read from the live DOM, biggest first
  function lineChars(el, budget) {
    const rows = [], rg = document.createRange();
    const tw = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let n = tw.nextNode(); n && budget.n > 0; n = tw.nextNode()) {
      const re = /\S+/g;
      let m;
      while ((m = re.exec(n.data)) && budget.n-- > 0) {
        rg.setStart(n, m.index); rg.setEnd(n, m.index + m[0].length);
        const b = rg.getClientRects()[0];
        if (!b || !b.width) continue;
        let row = rows.find((x) => b.top < x.bottom - 1 && b.bottom > x.top + 1);
        if (!row) rows.push(row = { top: b.top, bottom: b.bottom, chars: -1 });
        row.chars += m[0].length + 1;
      }
    }
    return rows.reduce((a, r) => Math.max(a, r.chars), 0);
  }

  function typeScan() {
    const groups = new Map(), start = document.body || document.documentElement;
    const tw = document.createTreeWalker(start, NodeFilter.SHOW_ELEMENT, {
      acceptNode: (n) => (n === host || SKIP.has(n.localName) || n.localName === 'svg' || n.localName === 'math' ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
    });
    let seen = 0;
    for (let el = tw.nextNode(); el && seen < 4000; el = tw.nextNode()) {
      let own = '';
      for (let c = el.firstChild; c; c = c.nextSibling) if (c.nodeType === 3) own += c.data;
      if (!/\S/.test(own) || !visible(el)) continue;
      seen++;
      const st = css(el), key = [st.fontFamily, st.fontSize, st.fontWeight, st.lineHeight].join('|');
      let g = groups.get(key);
      if (!g) groups.set(key, g = { family: st.fontFamily, size: st.fontSize, weight: st.fontWeight, lh: st.lineHeight, style: st.fontStyle, els: [], tags: new Set(), sample: '' });
      g.els.push(el);
      g.tags.add(el.localName);
      const t = norm(el.textContent);
      if (!g.sample || (g.sample.split(' ').length < 3 && t.split(' ').length > g.sample.split(' ').length)) g.sample = clip(t, 160);
    }
    const budget = { n: 8000 };
    const rows = Array.from(groups.values());
    for (const g of rows) g.longest = g.els.slice(0, 60).reduce((a, el) => Math.max(a, lineChars(el, budget)), 0);
    rows.sort((a, z) => parseFloat(z.size) - parseFloat(a.size) || parseFloat(z.weight) - parseFloat(a.weight) || z.els.length - a.els.length);
    S.types = { rows, count: seen, url: location.href };
  }

  let flashTimer = null;
  function flashStyle(g) {
    marks.flash = g.els.filter((e) => e.isConnected).slice(0, 400);
    const vh = window.innerHeight;
    const onScreen = marks.flash.some((e) => { const r = e.getBoundingClientRect(); return r.bottom > 0 && r.top < vh; });
    if (!onScreen && marks.flash[0]) marks.flash[0].scrollIntoView({ block: 'center', inline: 'nearest' });
    clearTimeout(flashTimer);
    flashTimer = setTimeout(() => { marks.flash = null; schedule(); }, 2000);
    announce('Outlined ' + marks.flash.length + (marks.flash.length === 1 ? ' element' : ' elements') + ' in this style.');
    schedule();
  }

  function typeGlance() {
    const T = S.types;
    if (!T) return [h('p', { class: 'muted', text: 'Reading the page\u2026' })];
    const out = [h('div', { class: 'row' }, [
      h('span', { class: 'muted grow', text: T.rows.length + (T.rows.length === 1 ? ' style' : ' styles') + ' across ' + T.count + ' text elements. Click one to outline them for 2 seconds.' }),
      h('button', { type: 'button', 'data-k': 'gl-remeasure', onclick: () => { typeScan(); render(); } }, 'Read again'),
    ])];
    if (!T.rows.length) { out.push(h('p', { class: 'muted', text: 'No visible text on this page.' })); return out; }
    const list = h('div', { class: 'hits' });
    T.rows.forEach((g, i) => {
      const spec = h('span', { class: 'spec', text: g.sample });
      spec.style.fontFamily = g.family; spec.style.fontSize = g.size; spec.style.fontWeight = g.weight; spec.style.lineHeight = g.lh; spec.style.fontStyle = g.style;
      const fam = (g.family.split(',')[0] || '').replace(/["']/g, '').trim();
      const n = g.els.length;
      list.append(h('button', { type: 'button', class: 'trow', 'data-k': 'type-' + i, onclick: () => flashStyle(g) }, [
        spec,
        h('span', { class: 'tmeta', text: g.size + '/' + (g.lh === 'normal' ? 'normal' : g.lh) + ' \u00b7 ' + g.weight + ' \u00b7 ' + fam }),
        h('span', { class: 'tmeta', text: n + (n === 1 ? ' element' : ' elements') + ' \u00b7 ' + Array.from(g.tags).slice(0, 8).join(', ') + ' \u00b7 longest line ' + g.longest + ' ch' }),
      ]));
    });
    out.push(list);
    return out;
  }

  function renderGlance() {
    for (const b of glSeg.children) b.setAttribute('aria-pressed', b.getAttribute('data-glance') === S.glance ? 'true' : 'false');
    clear(glBody);
    add(glBody, S.glance === 'type' ? typeGlance() : voiceGlance());
  }

  // ---------- Changes tab

  const CH = panels.changes;
  function renderChanges() {
    clear(CH);
    const list = Object.values(S.proposals);
    CH.append(h('h3', { text: 'Changes this session' }));
    if (!list.length) { CH.append(h('p', { class: 'muted', text: 'No proposals yet.' })); return; }
    const ul = h('ul', { class: 'hits' });
    for (const p of list) {
      const v = S.verify[p.proposal] || (p.verified ? { state: p.verified.shown ? 'shown' : 'not-shown' } : null);
      const canRevert = /^(applied|verified|not-shown)$/.test(p.phase || '');
      ul.append(h('li', {}, [
        h('div', { class: 'mono', text: p.proposal + '  ' + (p.file || '') + (p.line ? ':' + p.line : '') }),
        h('div', { class: 'muted', text: 'Status: ' + (p.phase || 'proposed') + (v ? ' \u00b7 ' + (v.state === 'shown' ? 'showing on the page' : v.state === 'watching' ? 'checking' : 'not seen on the page') : '') }),
        canRevert ? h('button', { type: 'button', 'data-k': 'revert-' + p.proposal, disabled: S.conn !== 'open', onclick: () => send('use', { pick: p.pick, revert: p.proposal }, 'the request').then((x) => { if (x.ok) announce('Asked for a reverse proposal.'); }) }, 'Revert') : null,
      ]));
    }
    CH.append(ul);
  }

  // ---------- render

  let renderTimer = null;
  function renderSoon() { if (!renderTimer) renderTimer = setTimeout(() => { renderTimer = null; render(); }, 100); }

  function render() {
    if (dead || !cssReady) return;
    const pres = S.conn === 'open' ? S.presence : 'off';
    pillDot.setAttribute('data-p', pres);
    pillPres.textContent = S.conn === 'open' ? presenceText[S.presence] || 'Away' : S.conn === 'restarted' ? 'Reload' : 'Offline';
    const hits = S.scan ? S.scan.hits.filter((x) => !hitKept(x)).length : 0;
    const waitingYes = Object.values(S.proposals).filter((p) => p.phase === 'proposed').length + Object.values(S.trials).filter((t) => t.phase === 'shown').length;
    pillHits.hidden = !hits; pillHits.textContent = hits + (hits === 1 ? ' hit' : ' hits');
    pillWait.hidden = !waitingYes; pillWait.textContent = waitingYes + ' waiting';
    pill.setAttribute('aria-label', 'Prose: ' + pillPres.textContent + (hits ? ', ' + hits + ' scan hits' : '') + (waitingYes ? ', ' + waitingYes + ' waiting for your yes' : '') + '. ' + (S.dock.open ? 'Close' : 'Open') + ' the dock (Alt+Shift+O)');
    presLine.textContent = S.conn === 'open' ? 'Agent: ' + (presenceText[S.presence] || 'Away') : 'Not connected';
    presLine.setAttribute('data-p', pres);
    pickBtn.textContent = pickMode.on ? (pickMode.collect ? 'Done choosing' : 'Stop picking') : 'Pick text';
    pickBtn.setAttribute('aria-pressed', pickMode.on ? 'true' : 'false');
    endBtn.disabled = S.conn !== 'open';
    sideSel.value = S.dock.side;
    sizeRange.value = String(Math.round(effectiveSide() === 'bottom' ? bottomSize() : S.dock.width));
    // notice
    if (!pickMode.on) delete S.notices.pick; // the pick-mode hint goes with pick mode
    const n = S.notices.conn || S.notices.src || S.notices.pick || S.notices.msg;
    clear(noticeEl);
    noticeEl.hidden = !n;
    if (n) {
      noticeEl.className = 'notice ' + n.level;
      noticeEl.append(h('span', { text: n.text }));
      if (n.action) noticeEl.append(h('button', { type: 'button', onclick: n.action.fn }, n.action.label));
      if (n === S.notices.msg) noticeEl.append(h('button', { type: 'button', 'aria-label': 'Dismiss message', onclick: () => { delete S.notices.msg; render(); } }, 'Dismiss'));
    }
    for (const [k] of TABS) {
      const on = S.tab === k;
      tabBtns[k].setAttribute('aria-selected', on ? 'true' : 'false');
      tabBtns[k].tabIndex = on ? 0 : -1;
      panels[k].hidden = !on;
    }
    const wv = Object.values(S.trials).filter((t) => t.phase === 'shown').length;
    tabBtns.voice.textContent = wv ? 'Voice (' + wv + ')' : 'Voice';
    tabBtns.page.textContent = hits ? 'Page (' + hits + ')' : 'Page';
    syncHold();
    syncVeil();
    if (!S.dock.open) return;
    const act = root.activeElement;
    const key = act && (act.id || act.getAttribute('data-k'));
    const range = act && typeof act.selectionStart === 'number' ? [act.selectionStart, act.selectionEnd] : null;
    const vals = {};
    for (const el of panels[S.tab].querySelectorAll('input[id]:not([type=checkbox]),textarea[id]')) vals[el.id] = el.value;
    if (S.tab === 'text') renderText();
    else if (S.tab === 'page') renderPage();
    else if (S.tab === 'voice') renderVoice();
    else if (S.tab === 'glance') renderGlance();
    else renderChanges();
    for (const id of Object.keys(vals)) { const el = root.getElementById(id); if (el && el.value !== vals[id]) el.value = vals[id]; }
    if (act && !act.isConnected) {
      const el = (key && (root.getElementById(key) || root.querySelector('[data-k="' + CSS.escape(key) + '"]'))) || (panels[S.tab].hidden ? null : panels[S.tab]);
      if (el && !el.disabled) {
        el.focus();
        if (range && el.setSelectionRange) { try { el.setSelectionRange(range[0], range[1]); } catch (e) { /* not a text field */ } }
      } else if (panels[S.tab]) panels[S.tab].focus();
    }
    if (S.narrowView) placeNarrow();
  }

  async function endSession() {
    const r = await send('end', {}, 'the end');
    if (r.ok) announce('Ending the session.');
  }

  function unmount() {
    if (dead) return;
    stopPreview();
    veilStop();
    toneObs.disconnect();
    dead = true;
    S.conn = 'ended';
    if (es) { es.close(); es = null; }
    eachFrame((f) => { try { f.postMessage({ prose: 'end' }, ORIGIN); } catch (e) { /* ignore */ } });
    setPickMode(false);
    try { sessionStorage.removeItem(STORE); } catch (e) { /* ignore */ }
    keepHost.disconnect();
    if (docObs) docObs.disconnect();
    if (supportsPopover) { try { dock.hidePopover(); } catch (e) { /* ignore */ } }
    host.remove();
  }

  // ---------- boot

  async function boot() {
    document.documentElement.appendChild(host);
    keepHost.observe(document.documentElement, { childList: true });
    docObs = new MutationObserver((recs) => onDocChange(recs, pv && pv.block));
    docObs.observe(document.documentElement, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['class', 'style', 'hidden'] });
    await loadCss();
    applyTone();
    const toneAttrs = { attributes: true, attributeFilter: ['class', 'style', 'data-theme', 'data-mode', 'data-color-mode', 'data-color-scheme', 'data-bs-theme'] };
    toneObs.observe(document.documentElement, toneAttrs);
    if (document.body) toneObs.observe(document.body, toneAttrs);
    if (schemeMQ && schemeMQ.addEventListener) schemeMQ.addEventListener('change', applyTone);
    pill.hidden = false;
    if (saved.dock) S.dock = Object.assign(S.dock, saved.dock, { open: false });
    if (saved.medium) S.medium = saved.medium;
    if (saved.tab) S.tab = saved.tab;
    if (saved.glance === 'type' || saved.glance === 'voice') S.glance = saved.glance;
    if (S.tab === 'glance' && S.glance === 'type') setTimeout(() => { typeScan(); render(); }, 300);
    promptBox.value = saved.prompt || '';
    if (saved.count) countSel.value = saved.count;
    blendBox.value = saved.blend || ''; rejectBox.value = saved.reason || ''; refineBox.value = saved.refine || '';
    S.drops = saved.drops || {};
    if (saved.pick) {
      adoptPick(saved.pick, null);
      S.place = saved.place || S.place;
      S.phase = saved.phase || null;
      S.pendingPlace = saved.pendingPlace == null ? null : saved.pendingPlace;
      S.decided = saved.decided || null;
      S.lastPrompt = saved.lastPrompt || '';
      if (saved.work) { S.workCount = saved.work.count; S.workN = saved.work.n; S.veilDone = saved.work.done; }
      S.held = saved.held == null ? null : saved.held;
      S.edits = saved.edits || {};
      if (saved.editing != null) { S.editing = saved.editing; editBox.value = saved.editText || ''; }
      S.restoreActive = saved.active;
      if (saved.bench && saved.bench.pick === S.pick.id) setBench(saved.bench, false);
    }
    connect();
    loadProfile();
    if (saved.dock && saved.dock.open || saved.pick) openDock(false);
    render();
    if (S.pick && S.block) measureCurrent();
    if (saved.verify) { const v = saved.verify; saved.verify = null; save(); resumeVerify(v); }
    if (saved.narrowView) toggleNarrow(true);
  }

  boot();
})();
