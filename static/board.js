// The Status page's widgets. After a press on Edit & Arrange they can be moved and resized, and snap to a grid of 12 columns.
// A box has x and w in columns, y and h in rows. h = 0 means as tall as what is in it, up to a limit.
import { ask, h, icon, logo, morph, sure, toast } from "/ui.js";
import { desk } from "/app.js";
import { widgetsAsleep, widgetsToGet } from "/widgets.js";
import { widgetLook } from "/looks.js";
import { editWidget } from "/custom.js";

// LONG: no box grows past this many rows by itself. What does not fit is reached by scrolling inside the box.
const COLUMNS = 12, ROW = 20, GAP = 16, LEAST = 3, LONG = 22;

// Puts the boxes on the grid. Each one falls up as far as it can, in the order they have from top to bottom.
export function settle(boxes, held, from) {
  let order = boxes.map((b) => ({ ...b })).sort((a, b) => a.y - b.y || a.x - b.x);
  const one = held && order.find((b) => b.id === held.id), meet = (a, b) => a.x < b.x + b.w && a.x + a.w > b.x;
  if (one) {
    Object.assign(one, held);
    const others = order.filter((b) => b !== one), before = [];
    for (const b of others) {
      const middle = b.y + b.tall / 2, under = b.y >= from.y + from.tall && meet(b, from);
      if (under ? middle < one.y + one.tall && one.y > from.y : middle < one.y) before.push(b);
      // a neighbour in the same row makes room to the side when it can
      if (one.x !== from.x && b.y < from.y + from.tall && b.y + b.tall > from.y && meet(b, one)) {
        const to = one.x > from.x ? one.x - b.w : one.x + one.w;
        if (to >= 0 && to + b.w <= COLUMNS) b.x = to;
      }
    }
    order = [...before, one, ...others.filter((b) => !before.includes(b))];
  }
  const floor = Array(COLUMNS).fill(0);
  for (const b of order) {
    b.y = Math.max(...floor.slice(b.x, b.x + b.w));
    floor.fill(b.y + b.tall, b.x, b.x + b.w);
  }
  return order;
}
// Boxes nobody placed yet go to the first spot where they fit
export function fit(placed, w, tall) {
  for (let y = 0; ; y++) for (let x = 0; x + w <= COLUMNS; x++) if (!placed.some((b) => x < b.x + b.w && x + w > b.x && y < b.y + b.tall && y + tall > b.y)) return { x, y };
}

// The notices stood beside the grid before they were a widget. Whoever arranged the page then keeps the same picture: the others move closer together and leave them their place
export function withNotices(boxes, right, narrow) {
  if (narrow) return [{ id: "notices", x: 0, y: 0, w: COLUMNS, h: 0 }, ...boxes];
  const rest = COLUMNS - LEAST, from = right ? 0 : LEAST, at = (x) => Math.round((x * rest) / COLUMNS);
  return [{ id: "notices", x: right ? rest : 0, y: 0, w: LEAST, h: 0 }, ...boxes.map((b) => { const x = at(b.x), w = Math.max(LEAST, at(b.x + b.w) - x); return { ...b, x: from + Math.min(x, rest - w), w }; })];
}

// items(): [{ id, title, w, el, extra, long, tall, off }]. long: its own limit, in rows. extra: only shown when the person adds it.
// tall(w): always this many rows, until somebody drags it. off: switched off in the settings, and wake() switches it on
export function board(items) {
  const area = h("div", { class: "board" }), shells = new Map();
  let boxes = [], arranging = false, held = null, wide = 0, was = "";
  const began = performance.now();
  const saved = () => desk.state.board || {};
  const away = () => saved().away || [];
  const one = () => area.clientWidth < 760;  // a phone: one below the other
  const pitch = () => (area.clientWidth + GAP) / COLUMNS;

  const save = async (more = {}) => {
    if (one()) {  // a phone knows no places, so it leaves those of the large page alone
      desk.state.board = { ...saved(), ...more };
      try { await ask("board", { boxes: saved().boxes || [], away: away(), also: saved().also || [], order: saved().order || [], ...more }); } catch (e) { toast(e.message); }
      return;
    }
    const seen = new Set(boxes.map((b) => b.id)), kept = (saved().boxes || []).filter((b) => !seen.has(b.id));  // those of apps that are off just now
    const next = { boxes: [...boxes.map(({ id, x, y, w, h: tall }) => ({ id, x, y, w, h: tall })), ...kept], away: away(), also: saved().also || [], order: saved().order || [], ...more };
    desk.state.board = { ...saved(), ...next };
    try { await ask("board", next); } catch (e) { toast(e.message); }
  };
  const wanted = () => { const placed = new Set((saved().boxes || []).map((b) => b.id)); return items().filter((i) => !i.off && !away().includes(i.id) && (!i.extra || placed.has(i.id) || (saved().also || []).includes(i.id))); };

  const place = (el, b) => { const p = pitch(), tall = b.h || (b.long ? b.tall : 0); el.style.width = `${b.w * p - GAP}px`; el.style.transform = `translate(${b.x * p}px, ${b.y * ROW}px)`; el.style.height = tall ? `${tall * ROW - GAP}px` : ""; el.classList.toggle("fixed", tall > 0); };
  const lay = (list = boxes, but) => {
    for (const b of list) if (b.id !== but) place(shells.get(b.id).el, b);
    area.style.height = `${Math.max(0, ...list.map((b) => b.y + b.tall)) * ROW}px`;
  };
  const limit = (id) => (saved().whole ? Infinity : shells.get(id).long);
  const rows = (id) => { const { inner } = shells.get(id); return Math.ceil(((inner.firstElementChild?.offsetHeight || 0) + GAP) / ROW); };
  const measure = (b) => { const { tall } = shells.get(b.id); if (tall && !b.h) { b.tall = tall(b.w); b.long = true; return; } const all = rows(b.id), most = limit(b.id); b.tall = b.h || Math.min(most, all); b.long = !b.h && all > most; };

  function shell(item) {
    const inner = h("div", { class: "inside" });
    const el = h("section", { class: "box", "aria-label": item.title }, inner,
      h("button", { class: "grab", "aria-label": `Move ${item.title}`, title: "Drag to move. Arrow keys work too, with Shift to resize.", onpointerdown: (e) => drag(e, item.id, false), onkeydown: (e) => keys(e, item.id) }, h("i", {})),
      h("button", { class: "corner", "aria-label": `Resize ${item.title}`, title: "Drag to resize. Double-click to fit.", tabindex: -1, onpointerdown: (e) => drag(e, item.id, true), ondblclick: () => { const b = find(item.id); b.h = 0; b.w = item.w; commit(settle(boxes.map((x) => x), b, b)); } }),
      h("div", { class: "tools" }, h("button", { class: "icon up", "aria-label": `Move ${item.title} up`, onclick: () => step(item.id, -1) }, icon("arrow-up")), h("button", { class: "icon up", "aria-label": `Move ${item.title} down`, onclick: () => step(item.id, 1) }, icon("arrow-down")), h("button", { class: "icon", "aria-label": `Name and color of ${item.title}`, title: "Name and color", onclick: () => editWidget(item.id, item.title, draw) }, icon("pencil")), h("button", { class: "icon", "aria-label": `Remove ${item.title}`, onclick: () => hide(item.id) }, icon("x"))));
    el.addEventListener("pointerdown", (e) => { if (arranging && !one() && !e.target.closest(".corner, .tools, .grab")) drag(e, item.id, false); });
    el.addEventListener("click", (e) => { if (arranging && !e.target.closest(".tools, .grab, .corner")) { e.preventDefault(); e.stopPropagation(); } }, true);
    area.append(el);
    return { el, inner, long: item.long || LONG, tall: item.tall };
  }
  const find = (id) => boxes.find((b) => b.id === id);
  const hide = async (id) => { boxes = boxes.filter((b) => b.id !== id); const kept = (saved().boxes || []).filter((b) => b.id !== id); desk.state.board = { ...saved(), boxes: kept }; await save({ away: [...new Set([...away(), id])], also: (saved().also || []).filter((a) => a !== id) }); draw(); };
  // A box got longer or shorter by itself, for example because a list in it was opened. The others make room, gliding
  const grown = new ResizeObserver(() => { if (!held) again(boxes.map((b) => b.id)); });
  function again(ids) {
    if (one()) { if (ids.length) stack(); return; }
    let same = true;
    for (const id of ids) { const b = find(id), { tall, long } = b; measure(b); same &&= b.tall === tall && b.long === long; }
    if (same) return;
    if (performance.now() - began < 3000 && !arranging && !(saved().boxes || []).length) { was = ""; draw(); return; }  // letters and pictures arrived: the first places are found again
    boxes = settle(boxes);
    lay();
  }
  // Puts what is new in a box. Returns whether anything was
  function fill(s, next, id) {
    const { name, color } = widgetLook(id), title = name && next.querySelector("h2, h3");
    if (title) { const at = title.querySelector("a") || title; for (const c of [...at.childNodes]) if (c.nodeType === 3) c.remove(); at.append(name); }
    s.el.classList.toggle("tinted", Boolean(color));
    if (color) s.el.style.setProperty("--tint", color); else s.el.style.removeProperty("--tint");
    const html = next.outerHTML;
    if (s.html === html) return false;
    s.html = html;
    const old = s.inner.firstElementChild, top = s.inner.scrollTop;
    if (old) morph(old, next); else s.inner.append(next);
    if (s.inner.firstElementChild !== old) { if (old) grown.unobserve(old); grown.observe(s.inner.firstElementChild); }
    if (s.inner.scrollTop !== top) s.inner.scrollTop = top;  // whoever is reading further down stays there
    return true;
  }
  const commit = (list) => { boxes = list; boxes.forEach(measure); boxes = settle(boxes); lay(); save(); tools(); };

  function drag(e, id, sizing) {
    if (!arranging || e.button || one()) return;
    e.preventDefault();
    const b = find(id), { el } = shells.get(id), p = pitch(), from = { ...b }, start = { x: e.pageX, y: e.pageY }, wasWide = el.offsetWidth, wasTall = el.offsetHeight;
    const ghost = h("div", { class: "ghost" });
    area.prepend(ghost);
    el.classList.add("held");
    area.classList.add("busy");
    held = id;
    let next = boxes, last = e, scroll = 0;
    const update = () => {
      const dx = last.clientX + scrollX - start.x, dy = last.clientY + scrollY - start.y;
      let now;
      if (sizing) {
        const w = Math.min(COLUMNS - from.x, Math.max(LEAST, Math.round((wasWide + dx + GAP) / p))), tall = Math.max(4, Math.round((wasTall + dy + GAP) / ROW));
        now = { ...from, w, h: Math.abs(dy) > ROW ? tall : from.h };
        el.style.width = `${Math.max(LEAST * p - GAP, wasWide + dx)}px`;
        el.style.height = now.h ? `${Math.max(4 * ROW, wasTall + dy)}px` : "";
        measure(now);
        if (now.long) el.style.height = `${now.tall * ROW - GAP}px`;
        el.classList.toggle("fixed", Boolean(el.style.height));
      } else {
        now = { ...from, x: Math.min(COLUMNS - from.w, Math.max(0, Math.round((from.x * p + dx) / p))), y: Math.max(0, Math.round((from.y * ROW + dy) / ROW)) };
        el.style.transform = `translate(${from.x * p + dx}px, ${from.y * ROW + dy}px) scale(1.015)`;
      }
      next = settle(boxes, now, from);
      lay(next, id);
      const at = next.find((x) => x.id === id);
      Object.assign(ghost.style, { width: `${at.w * p - GAP}px`, height: `${at.tall * ROW - GAP}px`, transform: `translate(${at.x * p}px, ${at.y * ROW}px)` });
    };
    const roll = () => { const edge = last.clientY < 70 ? -1 : last.clientY > innerHeight - 70 ? 1 : 0; if (edge) { scrollBy(0, 9 * edge); update(); } scroll = requestAnimationFrame(roll); };
    const move = (m) => { last = m; update(); };
    const stop = (done) => () => {
      cancelAnimationFrame(scroll);
      for (const [name, work] of ways) removeEventListener(name, work);
      ghost.remove();
      el.classList.remove("held");
      area.classList.remove("busy");
      held = null;
      if (done && next !== boxes) commit(next); else lay();
    };
    const escape = (k) => { if (k.key === "Escape") stop(false)(); };
    const ways = [["pointermove", move], ["pointerup", stop(true)], ["pointercancel", stop(false)], ["keydown", escape]];
    for (const [name, work] of ways) addEventListener(name, work);
    roll();
  }

  function keys(e, id) {
    const side = { ArrowLeft: -1, ArrowRight: 1 }[e.key], way = { ArrowUp: -1, ArrowDown: 1 }[e.key];
    if (!arranging || (!side && !way)) return;
    e.preventDefault();
    if (one()) return void (way && step(id, way));
    const b = find(id), now = { ...b };
    if (e.shiftKey) { if (side) now.w = Math.min(COLUMNS - b.x, Math.max(LEAST, b.w + side)); else now.h = Math.max(4, b.tall + way); now.tall = now.h || now.tall; }
    else if (side) now.x = Math.min(COLUMNS - b.w, Math.max(0, b.x + side));
    else { const near = boxes.filter((o) => o !== b && o.x < b.x + b.w && o.x + o.w > b.x && (way > 0 ? o.y > b.y : o.y < b.y)).sort((a, c) => way * (a.y - c.y))[0]; if (!near) return; now.y = way > 0 ? near.y + near.tall : near.y; }
    commit(settle(boxes, now, b));
  }
  // On a phone the boxes have an order of their own
  const inOrder = () => { const order = saved().order || []; const at = (b) => (order.includes(b.id) ? order.indexOf(b.id) : b.id === "notices" ? -1 : 1e6 + b.y * 100 + b.x); return [...boxes].sort((a, b) => at(a) - at(b)); };
  const phoneLimit = (id) => (shells.get(id).tall ? 20 : limit(id));
  function step(id, way) {
    const order = inOrder().map((b) => b.id), at = order.indexOf(id), to = at + way;
    if (to < 0 || to >= order.length) return;
    [order[at], order[to]] = [order[to], order[at]];
    save({ order });
    stack();
    shells.get(id).el.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }
  const stack = () => { for (const [n, b] of inOrder().entries()) { const { el } = shells.get(b.id); const most = phoneLimit(b.id), long = rows(b.id) > most; Object.assign(el.style, { width: "", transform: "", order: n, height: long ? `${most * ROW - GAP}px` : "" }); el.classList.toggle("fixed", long); } area.style.height = ""; };

  function draw() {
    if (held) return;
    const had = saved().boxes || [];
    if (!one() && had.length && !had.some((b) => b.id === "notices") && !away().includes("notices")) desk.state.board = { ...saved(), boxes: withNotices(had, saved().side === "right", innerWidth <= 1100) };
    const list = wanted(), ids = new Set(list.map((i) => i.id)), { boxes: places, away: gone, order, whole } = saved(), now = JSON.stringify([[...ids], places, gone, order, whole, one(), area.clientWidth]);
    if (now === was) return again(list.filter((i) => fill(shells.get(i.id), i.el(), i.id)).map((i) => i.id));  // only what is in the boxes changed
    was = now;
    for (const [id, s] of shells) if (!ids.has(id)) { s.el.remove(); shells.delete(id); }
    const old = new Map([...(saved().boxes || []), ...boxes].map((b) => [b.id, b]));
    area.classList.toggle("one", one());
    area.classList.add("still");  // no gliding while things find their first place
    boxes = [];
    const fresh = [];
    for (const item of list) {
      if (!shells.has(item.id)) shells.set(item.id, shell(item));
      const s = shells.get(item.id), known = (saved().boxes || []).length && old.get(item.id), b = { id: item.id, x: known?.x ?? 0, y: known?.y ?? 0, w: known?.w ?? item.w, h: known?.h ?? 0 };
      fill(s, item.el(), item.id);
      if (!one()) { measure(b); place(s.el, b); }
      (known ? boxes : fresh).push(b);
    }
    if (one()) { boxes.push(...fresh); stack(); return; }
    for (const b of fresh) {
      measure(b);
      if (b.id === "notices" && saved().side === "right" && !boxes.length) { boxes.push(Object.assign(b, { x: COLUMNS - b.w, y: 0 })); continue; }
      let at = fit(boxes, b.w, b.tall);
      if (b.w === 6) {  // a gap a third of the page wide is filled too, when that brings the widget clearly higher
        const slim = { ...b, w: 4 };
        place(shells.get(b.id).el, slim);
        measure(slim);
        const there = fit(boxes, 4, slim.tall);
        if (there.y + slim.tall <= at.y + 2 && boxes.some((o) => o.w === 8 && o.y < there.y + slim.tall && o.y + o.tall > there.y)) { Object.assign(b, slim); at = there; }
      }
      boxes.push(Object.assign(b, at));
    }
    boxes = settle(boxes);
    lay();
    requestAnimationFrame(() => requestAnimationFrame(() => area.classList.remove("still")));
  }

  function adding() {
    const shown = new Set(boxes.map((b) => b.id)), every = items(), more = every.filter((i) => !shown.has(i.id)), asleep = widgetsAsleep(every.map((i) => i.id));
    const close = () => { box.close(); box.remove(); };
    const add = async (i) => { close(); const y = Math.max(0, ...boxes.map((b) => b.y + b.tall)); if (i.off) await i.wake(); desk.state.board = { ...saved(), boxes: [...(saved().boxes || []).filter((b) => b.id !== i.id), { id: i.id, x: 0, y, w: i.w, h: 0 }] }; boxes = boxes.filter((b) => b.id !== i.id); await save({ away: away().filter((a) => a !== i.id) }); draw(); shells.get(i.id)?.el.scrollIntoView({ block: "center", behavior: "smooth" }); };
    const wake = async (i) => { close(); await save({ away: away().filter((a) => a !== i.id) }); toast(`${i.title} comes to your page as soon as it has something to tell`); };
    const small = more.filter((i) => i.extra), full = [...more.filter((i) => !i.extra), ...asleep], get = widgetsToGet();
    const list = (some) => h("div", { class: "browse tall" }, some.map((i) => h("button", { onclick: () => (asleep.includes(i) ? wake(i) : add(i)) }, logo(i.look), h("span", { class: "tight" }, i.title, i.text && h("span", { class: "dim small" }, i.text)))));
    const box = h("dialog", { "aria-label": "Add a widget" }, h("div", { class: "stack" }, h("h2", {}, "Add a widget"), full.length ? list(full) : h("p", { class: "dim" }, small.length ? "Every large widget is on the page already." : "Everything there is, is on the page already."),
      small.length > 0 && h("details", { open: !full.length }, h("summary", {}, `Small ones, one for each app (${small.length})`), list(small)),
      get.length > 0 && !desk.state.look_only && h("details", {}, h("summary", {}, `Widgets that come with other apps (${get.length})`), h("div", { class: "browse tall" }, get.map((g) => h("button", { onclick: () => { close(); location.hash = `#/app/${g.app.id}`; } }, logo(g.app), h("span", { class: "tight" }, g.title, h("span", { class: "dim small" }, `Comes with ${g.app.name}`)))))),
      h("div", { class: "row" }, h("button", { class: "end", onclick: close }, "Close"))));
    box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
    document.body.append(box);
    box.showModal();
  }
  const bar = h("div", { class: "row wrap" });
  const lengths = async () => { await save({ whole: !saved().whole }); draw(); tools(); };
  const tools = () => bar.replaceChildren(...[...(arranging
    ? [h("button", { "aria-pressed": String(!saved().whole), title: "On: a long widget keeps its length and you scroll inside it. Off: it grows with what is in it.", onclick: lengths }, icon(saved().whole ? "square" : "check"), "Scroll inside long widgets"), h("button", { onclick: adding }, icon("plus"), "Add a widget"), h("a", { class: "button", href: "#/settings/look" }, icon("palette"), "Look"), h("button", { onclick: async () => { if (await sure("Start over?", "Every widget goes back to its first place and size, and the ones you removed come back.", "Start over")) { boxes = []; desk.state.board = {}; await save({ boxes: [], away: [], also: [], order: [], whole: false }); draw(); } } }, icon("undo-2"), "Start over"), !one() && boxes.some((b) => b.h) && h("button", { title: "Takes back every length you dragged", onclick: () => { for (const b of boxes) b.h = 0; commit(boxes); tools(); } }, icon("refresh-cw"), "Fit all to content"), h("button", { class: "main", onclick: () => mode(false) }, "Done")]
    : [h("button", { onclick: () => mode(true) }, icon("layout-grid"), "Edit & Arrange")])].filter(Boolean));
  const mode = (on) => { arranging = on; area.classList.toggle("arranging", on); tools(); };
  tools();
  const watch = new ResizeObserver(() => { if (area.clientWidth !== wide) { wide = area.clientWidth; draw(); } });
  watch.observe(area);
  return { area, bar, draw, hide, leave: () => { watch.disconnect(); grown.disconnect(); } };
}
