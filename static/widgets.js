// What the widgets on the Status page are made of: buttons, small charts, rows with a menu, and the question whether somebody wants one.
import { ask, h, icon, logo, menuButton, openMenu, pressed, sure, toast } from "/ui.js";
import { appUrl, desk, refresh } from "/app.js";

const spec = (a) => desk.catalog.apps[a];

// ---- Buttons ----
// These ask first, because they can't be taken back or do a lot
const ASK = {
  "maintainerr keep": null,
  "uptime-kuma remove": ["Stop watching this?", "Uptime Kuma forgets it, together with its past.", "Stop watching"],
  "vpn remove": ["Remove this server?", "Its file is deleted here. You can add it again later.", "Remove"],
  drop: ["Remove this download?", "It is deleted from your download app and does not start again by itself.", "Remove"],
  "tdarr go": ["Start shrinking your videos?", "Tdarr makes each large video again in a smaller format and then replaces the old file. That can't be undone, and it keeps the processor busy for days. Try it with one small library first, or make a backup.", "Start"],
};
async function press(app, act, key) {
  if (act.id === "update") { await ask("update", { apps: [act.app] }); await refresh(); return; }
  if (FORMS[`${app} ${act.id}`]) return FORMS[`${app} ${act.id}`](app, act);
  const words = ASK[`${app} ${act.id}`] ?? ASK[act.id];
  if (words && !(await sure(...words))) return;
  const got = await ask("monitor", { app, act: act.id, key });
  if (!got.job && act.said) toast(act.said);
  await refresh();
}
// One button. keys: [[value, name]] opens a short menu to pick from
function button(app, act, small) {
  const inside = [icon(act.icon), act.name], off = desk.state.look_only;
  if (act.keys) return menuButton({ class: small ? "get" : null, disabled: off }, inside, () => act.keys.map(([key, name]) => ({ icon: act.icon, name, run: () => press(app, act, key) })));
  return h("button", { class: small ? "get" : null, disabled: off, title: off ? "Look only is on" : null, onclick: pressed(null, () => press(app, act, act.key)) }, inside);
}
export const actions = (app, acts) => acts?.length > 0 && h("div", { class: "row wrap acts" }, acts.map((a) => button(app, a, true)));

function windowed(title, text, fields, word, work) {
  const spot = h("div", {}), go = h("button", { class: "main" }, word);
  const box = h("dialog", { "aria-label": title }, h("form", { class: "stack", onsubmit: (e) => run(e) }, h("h2", {}, title), text && h("p", { class: "dim" }, text), fields, spot, h("div", { class: "row wrap" }, h("button", { type: "button", class: "end", onclick: () => close() }, "Cancel"), go)));
  const close = () => { box.close(); box.remove(); }, run = pressed(go, async () => { await work(); close(); await refresh(); }, spot);
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(box);
  box.showModal();
}
const field = (label, hint, input) => h("label", { class: "field" }, label, hint && h("span", { class: "hint" }, hint), input);
const FORMS = {
  "uptime-kuma add": (app) => {
    const url = h("input", { type: "text", placeholder: "https://example.com", autocapitalize: "none", autocomplete: "off", spellcheck: "false", required: true }), name = h("input", { type: "text", maxlength: 60, placeholder: "My website" });
    windowed("Watch something else", "Your apps are watched already. This can be a website, your router or a camera: everything with an address that opens in a browser.", [field("Address", null, url), field("Name", null, name)], "Watch it", () => ask("monitor", { app, act: "add", url: url.value, name: name.value }));
  },
  "vpn add": (app) => {
    const file = h("input", { type: "file", accept: ".conf", required: true }), name = h("input", { type: "text", maxlength: 40, placeholder: "Netherlands" });
    file.addEventListener("change", () => { if (!name.value && file.files[0]) name.value = file.files[0].name.replace(/\.conf$/i, ""); });
    windowed("Add another server", "Download a second WireGuard file on the website of your VPN, for another country or city. Then you change between them with one press.", [field("WireGuard file", "It ends in .conf", file), field("Name", null, name)], "Add", async () => { if (!file.files[0]) throw new Error("Pick the file first."); const got = await ask("monitor", { app, act: "add", name: name.value, file: await file.files[0].text() }); toast(got.job ? "Added. Your downloads change to it now." : "Added. Press the dots next to it to use it."); });
  },
};

// ---- Small charts ----
const short = (n) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1e4 ? `${Math.round(n / 1e3)}K` : Math.round(n * 10) / 10).toLocaleString();
// Bars for a number over time, the newest on the right
export function bars({ values, label, unit = "" }) {
  const most = Math.max(...values, 1e-9), last = values.at(-1);
  return h("figure", { class: "chart", role: "img", "aria-label": `${label}. Highest ${short(most)}${unit}, newest ${short(last)}${unit}` },
    h("div", { class: "bars", "aria-hidden": "true" }, values.map((v) => h("i", { title: `${short(v)}${unit}`, style: { height: `${v ? Math.max(5, Math.round((v / most) * 100)) : 2}%` }, class: v ? null : "none" }))),
    h("figcaption", { class: "dim small" }, h("span", {}, label), h("span", { class: "nums" }, `Highest ${short(most)}${unit}`)));
}
// The same very small, in a row
const spark = (values) => { const least = Math.min(...values), most = Math.max(...values), room = most - least || 1; return h("span", { class: "spark", title: `Between ${short(least)} and ${short(most)} °C this week`, "aria-hidden": "true" }, values.map((v) => h("i", { style: { height: `${25 + Math.round((75 * (v - least)) / room)}%` } }))); };

// ---- One row ----
const beats = (list) => h("span", { class: "beats", "aria-hidden": "true" }, list.map((b) => h("i", { class: { 0: "down", 1: "up" }[b] || null })));
export function widgetRow(app, r, first) {
  const to = r.to && (r.to.startsWith("#") ? r.to : appUrl(app, r.to)), menu = [...(to ? [{ icon: r.to.startsWith("#") ? "info" : "external-link", name: r.to.startsWith("#") ? "Look at it" : `Open in ${spec(app).name}`, href: to, out: !r.to.startsWith("#") }] : []), ...(desk.state.look_only ? [] : (r.acts || []).filter((a) => a.id !== "update").map((a) => ({ icon: a.icon, name: a.name, danger: ["drop", "remove"].includes(a.id), run: () => press(app, a, a.key) })))];
  const main = (r.acts || []).find((a) => a.id === "update" || a.main);
  return h("div", { "data-key": `${app} ${r.key ?? ""} ${r.name}` }, first ?? h("span", { class: `dot ${r.state}` }), h("div", { class: "tight grow" }, h("h3", {}, r.name), r.text && h("p", { class: "dim small" }, r.text)),
    r.beats?.length > 1 && beats(r.beats), r.line?.length > 2 && spark(r.line), r.word && h("span", { class: `pill${{ running: " good", problem: " bad" }[r.state] || ""}` }, r.word), main && !desk.state.look_only && button(app, main, true),
    menu.length > 0 && menuButton({ class: "icon more", "aria-label": `More for ${r.name}` }, icon("ellipsis"), () => menu));
}

// ---- The question whether somebody wants the widget ----
const NAMES = { soon: ["Coming up", "the episodes, movies and albums of the next days"], loads: ["Downloads", "what is on its way, and for how long"], asked: ["Requests", "what your family asks for, with Yes and No"], watching: ["Watching now", "who watches what at this moment"], stuck: ["Stuck downloads", "what does not go on by itself, with a button to look for another one"], devices: ["Your Tailscale devices", "which of your devices are online"] };
const kindOf = (id) => id.split(":")[0];
const nameOf = (id) => NAMES[id]?.[0] || spec(id.split(":")[1]).name;
const board = () => desk.state.board || {};
// Is it on the page already, because another app brought it?
const there = (id) => !(board().away || []).includes(id) && Object.keys(desk.state.apps).some((a) => spec(a).widgets.includes(id));
const own = (app) => { const all = spec(app).widgets; return all.length ? all : [`app:${app}`]; };
// Switches it on and off at any time, on the page of the app
export function widgetSwitch(app) {
  const all = own(app), on = all.every((id) => (id.startsWith("app:") || id === "feed:ntfy" ? (board().also || []).includes(id) || (board().boxes || []).some((b) => b.id === id) : !(board().away || []).includes(id)));
  const box = h("input", { type: "checkbox", checked: on, onchange: async () => {
    const now = board(), rest = (list) => (list || []).filter((x) => !all.includes(x)), next = box.checked ? { away: rest(now.away), also: [...rest(now.also), ...all.filter((id) => id.startsWith("app:") || id === "feed:ntfy")] } : { away: [...rest(now.away), ...all], also: rest(now.also), boxes: (now.boxes || []).filter((b) => !all.includes(b.id)) };
    try { await ask("board", next); desk.state.board = { ...now, ...next }; toast(box.checked ? "It is on your Status page" : "Taken off your Status page"); } catch (e) { box.checked = !box.checked; toast(e.message); }
  } });
  return h("label", { class: "check" }, h("span", {}, all.length > 1 ? "Widgets on your Status page" : "Widget on your Status page", h("span", { class: "hint" }, spec(app).widgets.length ? all.map(nameOf).join(", ") : "A small one, with its state and numbers")), box);
}
const says = (a) => spec(a).widgets.map((id) => (kindOf(id) === "feed" ? spec(a).widget || "What it found out, live" : NAMES[id][0])).join(", ");
// While installing: one switch, and the list for whoever wants to choose. The bell shows the messages of ntfy already, so its widget starts switched off
export function widgetFields(kept = {}) {
  return (apps) => {
    if (kept.ntfy === undefined) kept.ntfy = false;
    const some = apps.filter((a) => spec(a).widgets.some((id) => !there(id)));
    if (!some.length || !desk.state.care.widgets.on) return { el: null, read: () => ({}) };
    const all = some.every((a) => kept[a] !== false), any = some.some((a) => kept[a] !== false);
    const box = h("input", { type: "checkbox", checked: any, onchange: () => { for (const a of some) kept[a] = box.checked; for (const t of ticks) t.checked = box.checked; } });
    const ticks = some.map((a) => h("input", { type: "checkbox", class: "tick", checked: kept[a] !== false, onchange: (e) => { kept[a] = e.target.checked; box.checked = ticks.some((t) => t.checked); } }));
    return { el: h("div", { class: "field" }, h("label", { class: "check" }, h("span", {}, some.length > 1 ? "Add their widgets to your Status page" : `Add ${apps.length > 1 ? `the widget of ${spec(some[0]).name}` : "its widget"} to your Status page`, h("span", { class: "hint" }, `${some.length > 1 ? "" : `${says(some[0])}. `}You can change this at any time with Edit & Arrange.`)), box), some.length > 1 && h("details", { open: kept.open, ontoggle: (e) => { kept.open = e.target.open; } }, h("summary", {}, all ? `Choose which (${some.length})` : "Choose which"), h("div", { class: "picks" }, some.map((a, n) => h("label", { class: "pick" }, ticks[n], logo(spec(a)), h("span", { class: "tight grow" }, h("b", {}, spec(a).name), h("span", { class: "dim small" }, says(a)))))))), read: () => Object.fromEntries(some.map((a) => [a, kept[a] !== false])) };
  };
}
// Widgets somebody took away that have nothing to tell at this moment, so the page does not know them now. shown: the ones it does know
export function widgetsAsleep(shown) {
  const out = new Map();
  for (const a of Object.keys(desk.state.apps)) for (const id of spec(a).widgets) if ((board().away || []).includes(id) && !shown.includes(id)) out.set(id, a);
  return [...out].map(([id, a]) => ({ id, title: nameOf(id), look: spec(a), text: "Has nothing to tell right now. It comes as soon as there is something." }));
}
// Widgets that come with apps nobody has here yet, for the end of "Add a widget"
export function widgetsToGet() {
  const out = new Map();
  for (const a of Object.values(desk.catalog.apps)) if (!desk.state.apps[a.id]) for (const id of a.widgets) if (!there(id) && !out.has(id) && !Object.keys(desk.state.apps).some((x) => spec(x).widgets.includes(id))) out.set(id, a);
  return [...out].map(([id, a]) => ({ id, title: nameOf(id), app: a }));
}
export { openMenu };
