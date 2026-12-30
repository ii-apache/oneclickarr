// Small building blocks shared by all pages.
import { ICONS } from "/icons.js";

const handled = new WeakSet();  // what does something when it is pressed or changed
export function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") el.className = value;
    else if (key.startsWith("on")) { el.addEventListener(key.slice(2), value); handled.add(el); }
    else if (["value", "checked", "disabled", "hidden", "selected"].includes(key)) el[key] = value;
    else if (key === "style") for (const [k, v] of Object.entries(value)) el.style.setProperty(k, v);
    else el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.flat(3).filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

const NS = "http://www.w3.org/2000/svg";
export function icon(name) {
  const [kind, body] = ICONS[name] || ICONS["layout-grid"];
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", `i ${kind === "f" ? "solid" : "line"}`);
  for (const [tag, attrs] of kind === "f" ? [["path", { d: body }]] : body) {
    const part = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) part.setAttribute(k, v);
    svg.append(part);
  }
  return svg;
}

// Turns what is on the page into what should be there, touching only what differs. So numbers tick, bars glide and nothing flickers.
// What can be pressed is swapped as a whole, because its work may have changed with it. Children with a data-key keep their place in a list.
const whole = (el) => handled.has(el) || /^(BUTTON|INPUT|SELECT|TEXTAREA|FORM|DETAILS|DIALOG)$/.test(el.nodeName);
export function morph(old, next) {
  if (old.nodeType === 3 && next.nodeType === 3) { if (old.data !== next.data) old.data = next.data; return old; }
  if (old.nodeName !== next.nodeName || whole(old) || whole(next)) { if (old.outerHTML === next.outerHTML) return old; old.replaceWith(next); return next; }
  for (const { name } of [...old.attributes]) if (!next.hasAttribute(name)) old.removeAttribute(name);
  for (const { name, value } of next.attributes) if (old.getAttribute(name) !== value) { if (name === "style") old.style.cssText = next.style.cssText; else old.setAttribute(name, value); }
  const names = (el) => el.nodeType === 1 && el.getAttribute("data-key"), wanted = [...next.childNodes], keyed = new Map([...old.childNodes].filter(names).map((c) => [names(c), c]));
  let at = old.firstChild;
  for (const child of wanted) {
    const key = names(child);
    let mine = key ? keyed.get(key) : at;
    if (key) keyed.delete(key); else while (mine && names(mine)) mine = mine.nextSibling;
    if (!mine) { old.insertBefore(child, at); continue; }
    if (mine !== at) old.insertBefore(mine, at);
    at = morph(mine, child).nextSibling;
  }
  while (at) { const gone = at; at = at.nextSibling; gone.remove(); }
  return old;
}

export const logo = (item, big) => h("div", { class: `logo${big ? " big" : ""}`, style: { background: item.color } }, icon(item.icon));

export const known = { mark: "" };  // up to where the page knows what the server knows, see live.js
// The cookie alone opens nothing, because a browser also sends it to the other apps on this computer. What is kept here only this page can read. See open_session in page.py
let mine = {};
try { mine = JSON.parse(localStorage.getItem("oneclickarr-key")) || {}; } catch { /* then it lasts until the page is closed */ }
export const keep = (got) => { mine = got ? { key: got.key, pass: got.pass } : {}; try { if (got) localStorage.setItem("oneclickarr-key", JSON.stringify(mine)); else localStorage.removeItem("oneclickarr-key"); } catch { /* the same */ } };
export const signed = (more = {}) => ({ "X-OneClickarr": "1", ...(mine.key ? { "X-OneClickarr-Key": mine.key } : {}), ...more });
export const passed = (address) => `${address}${address.includes("?") ? "&" : "?"}pass=${encodeURIComponent(mine.pass || "")}`;
addEventListener("storage", (e) => { if (e.key === "oneclickarr-key") try { mine = JSON.parse(e.newValue) || {}; } catch { mine = {}; } });  // signed in again in another tab
export async function send(path, body, signal) {
  let answer;
  try {
    answer = await fetch(path, { method: body ? "POST" : "GET", headers: signed(body ? { "Content-Type": "application/json" } : {}), body: body && JSON.stringify(body), signal });
  } catch {
    throw new Error("OneClickarr does not answer. Check your connection to the server.");
  }
  const got = await answer.json().catch(() => ({}));
  if (answer.status === 401 && path === "/api/do") {
    location.reload();
    return new Promise(() => {});
  }
  if (!answer.ok) known.mark = "";  // the page may show something that was refused, so it asks for everything again
  if (!answer.ok) throw new Error(got.error || "Something went wrong.");
  return got;
}
export const ask = (op, more = {}, signal) => send("/api/do", { ...more, op }, signal);

export function toast(text, undo) {  // undo: takes back what the message tells about
  const el = h("div", {}, text, undo && h("button", { onclick: async () => { el.remove(); try { await undo(); } catch (e) { toast(e.message); } } }, "Undo"));
  document.getElementById("toasts").append(el);
  setTimeout(() => el.remove(), undo ? 9000 : 5000);
}

// Runs something when a button is pressed, and shows its problem next to it
export function pressed(button, work, spot) {
  return async (event) => {
    event?.preventDefault();
    const el = button || event.currentTarget;
    el.disabled = true;
    if (spot) spot.replaceChildren();
    try {
      await work();
    } catch (e) {
      if (spot) spot.replaceChildren(h("div", { class: "note bad", role: "alert" }, icon("circle-alert"), e.message));
      else toast(e.message);
    }
    el.disabled = false;
  };
}

// ---- Finding the way: back to where this page belongs, and the pages next to it ----
export const back = (to, name) => h("p", {}, h("a", { class: "back", href: to }, icon("chevron-left"), name));
// On a phone the one you are on can be outside its strip
export const centered = (strip) => { requestAnimationFrame(() => { const now = strip.querySelector("[aria-current=page]"); if (now && strip.scrollWidth > strip.clientWidth) strip.scrollLeft += now.getBoundingClientRect().left - strip.getBoundingClientRect().left - (strip.clientWidth - now.offsetWidth) / 2; }); return strip; };
export const tabs = (label, now, list) => centered(h("nav", { class: "tabs", "aria-label": label }, list.filter(Boolean).map(([to, name]) => h("a", { href: to, "aria-current": to === now ? "page" : null }, name))));

// A small menu next to a button. items: { icon, name, href or run, danger, off: why it can't be used }, or null for a line
export function menuButton(props, inner, items) {
  return h("button", { "aria-haspopup": "menu", ...props, onclick: (e) => { e.preventDefault(); openMenu(e.currentTarget, items()); } }, inner);
}
let menu = null;
export function openMenu(from, items, at) {
  const again = menu?.from === from;
  menu?.close();
  if (again) return;
  const close = (focus) => { box.remove(); menu = null; for (const [name, work] of ways) removeEventListener(name, work, true); if (focus && from.isConnected) from.focus(); };
  const all = () => [...box.querySelectorAll("a, button:not(:disabled)")];
  const box = h("div", { class: "menu", role: "menu" }, items.filter((i, n) => i !== null || n && items[n - 1] !== null && n < items.length - 1).map((i) => i === null ? h("hr", {}) : i && (i.href
    ? h("a", { role: "menuitem", href: i.href, target: i.out ? "_blank" : null, rel: "noreferrer", onclick: () => close() }, icon(i.icon), i.name)
    : h("button", { role: "menuitem", class: i.danger ? "danger" : null, disabled: Boolean(i.off), title: i.off || null, onclick: () => { close(true); Promise.resolve(i.run()).catch((e) => toast(e.message)); } }, icon(i.icon), i.name))));
  const ways = [["pointerdown", (e) => { if (!box.contains(e.target) && !from.contains(e.target)) close(); }], ["hashchange", () => close()], ["resize", () => close()], ["scroll", (e) => { if (!box.contains(e.target)) close(); }],
    ["keydown", (e) => { const list = all(), n = list.indexOf(document.activeElement); if (e.key === "Escape" || e.key === "Tab") { e.preventDefault(); close(true); } else if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); list.at((n + (e.key === "ArrowDown" ? 1 : n < 0 ? 0 : -1)) % list.length).focus(); } }]];
  document.body.append(box);
  const r = from.getBoundingClientRect(), x = at ? at.x : r.right - box.offsetWidth, y = at ? at.y : r.bottom + 6;
  box.style.left = `${Math.max(10, Math.min(innerWidth - box.offsetWidth - 10, x))}px`;
  box.style.top = `${y + box.offsetHeight > innerHeight - 10 ? Math.max(10, (at ? y : r.top - 6) - box.offsetHeight) : y}px`;
  menu = { from, close };
  for (const [name, work] of ways) addEventListener(name, work, true);
  all()[0]?.focus({ preventScroll: true });
}
// Something to take over elsewhere, with a button that copies it. Without https a browser only allows the old way.
export function copyable(text, name = text) {
  const button = h("button", { class: "icon", "aria-label": `Copy ${name}`, onclick: async () => {
    try { await navigator.clipboard.writeText(text); } catch { const t = h("textarea", { style: { position: "fixed", opacity: 0 } }); t.value = text; document.body.append(t); t.select(); document.execCommand("copy"); t.remove(); button.focus(); }
    toast("Copied");
  } }, icon("copy"));
  return button;
}

export function sure(title, text, word, extra) {
  return new Promise((resolve) => {
    const box = h("dialog", { "aria-label": title }, h("div", { class: "stack" }, h("h2", {}, title), h("p", { class: "dim" }, text), extra,
      h("div", { class: "row wrap" }, h("button", { class: "end", onclick: () => done(false) }, "Cancel"), h("button", { class: "danger", onclick: () => done(true) }, word))));
    const done = (yes) => { box.close(); box.remove(); resolve(yes); };
    box.addEventListener("cancel", (e) => { e.preventDefault(); done(false); });
    document.body.append(box);
    box.showModal();
  });
}

// Asks for the password before something that can't be undone. "work" gets the password and may refuse it.
export function sureWithPassword(title, texts, word, work, more, given) {
  const field = h("input", { type: "password", autocomplete: "current-password", required: true }), spot = h("div", {});
  const go = h("button", { class: "danger" }, word);
  const form = h("form", { class: "stack" }, h("h2", {}, title), texts.map((t) => h("p", { class: "dim" }, t)), more,
    h("label", { class: "field" }, "Your OneClickarr password", h("span", { class: "hint" }, "The one you sign in to this page with."), field), spot,
    h("div", { class: "row wrap" }, h("button", { type: "button", class: "end", onclick: () => close() }, "Cancel"), go));
  const box = h("dialog", { "aria-label": title }, form);
  const close = () => { box.close(); box.remove(); given?.(false); };  // given: hears false when it was closed without doing it
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  form.addEventListener("submit", pressed(go, async () => {
    try { await work(field.value); } catch (e) { field.select(); throw e; }
    given?.(true);
    close();
  }, spot));
  document.body.append(box);
  box.showModal();
  field.focus();
}

export function size(bytes) {
  const units = ["B", "KB", "MB", "GB", "TB", "PB"];
  let n = 0;
  while (bytes >= 1000 && n < 5) { bytes /= 1000; n++; }
  return `${bytes < 10 && n > 1 ? bytes.toFixed(1) : Math.round(bytes)} ${units[n]}`;
}
export function ago(seconds) {
  const d = Math.floor(seconds / 86400), hours = Math.floor(seconds / 3600);
  if (d >= 2) return `${d} days`;
  if (hours >= 1) return `${hours} hour${hours > 1 ? "s" : ""}`;
  return `${Math.max(1, Math.floor(seconds / 60))} min`;
}

// ---- Guides: a small part of Markdown, enough for headings, steps, lists, bold, code and links ----
function inline(text, link) {
  const out = [];
  let rest = text;
  while (rest) {
    const m = /\*\*(.+?)\*\*|`([^`]+)`|\[([^\]]+)\]\(([^)\s]+)\)/.exec(rest);
    if (!m) { out.push(rest); break; }
    out.push(rest.slice(0, m.index));
    if (m[1]) out.push(h("b", {}, inline(m[1], link)));
    else if (m[2]) out.push(h("code", {}, m[2]));
    else out.push(link(m[3], m[4]));
    rest = rest.slice(m.index + m[0].length);
  }
  return out;
}
// A guide with each of its parts (Start here, Do more with it, When you need help) on a card of its own
export function guideCards(text, link) {
  const whole = guide(text, link), cards = [];
  for (const el of [...whole.children]) {
    const name = el.classList.contains("part");
    if (name || !cards.length) cards.push([name ? el : null, h("div", { class: "guide" })]);
    if (!name) cards.at(-1)[1].append(el);
  }
  return h("div", { class: "guide-parts" }, cards.map(([name, inner]) => h("section", {}, name, h("div", { class: "card sheet-text" }, inner))));
}
export function guide(text, link) {
  const box = h("div", { class: "guide" });
  let list = null;
  for (const line of text.split("\n")) {
    const step = /^(\d+\.|-) (.*)$/.exec(line);
    if (step) {
      const tag = step[1] === "-" ? "ul" : "ol";
      if (!list || list.localName !== tag) { list = h(tag, {}); box.append(list); }
      list.append(h("li", {}, inline(step[2], link)));
    } else if (line.startsWith("   ") && list) {
      list.lastChild.append(" ", ...inline(line.trim(), link).flat(3));
    } else if (line.trim()) {
      list = null;
      box.append(line.startsWith("# ") ? h("div", { class: "part", role: "heading", "aria-level": 2 }, line.slice(2)) : line.startsWith("## ") ? h("h2", {}, line.slice(3)) : h("p", {}, inline(line, link)));
    }
  }
  return box;
}
