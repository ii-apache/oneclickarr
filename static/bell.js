// The bell on the Status page: every message that came through ntfy, from all apps, in a sheet at the side. It is only there when ntfy is.
import { ago, ask, h, icon, logo, menuButton, pressed, toast } from "/ui.js";
import { appUrl, desk, refresh } from "/app.js";

const OWN = { name: "OneClickarr", icon: "layout-dashboard", color: "#0071e3" }, STRANGER = { name: "Something else", icon: "message-circle", color: "#5b6472" };
const who = (m) => (m.app === "oneclickarr" ? OWN : desk.catalog.apps[m.app] || STRANGER);
const news = () => (desk.state.bell?.list || []).filter((m) => m.time > desk.state.bell.seen);
function dayOf(time) {
  const d = new Date(time * 1000), start = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()), days = Math.round((start(new Date()) - start(d)) / 86400000);
  return days <= 0 ? "Today" : days === 1 ? "Yesterday" : d.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" });
}
const when = (time) => { const s = Date.now() / 1000 - time; return s < 60 ? "just now" : s < 43200 ? `${ago(s)} ago` : new Date(time * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }); };
let sheet = null;

export function bell() {
  const button = h("button", { class: "icon bell", "aria-haspopup": "dialog", onclick: () => (sheet ? sheet.close() : open(button)) }, icon("bell"), h("em", {}));
  const draw = () => {
    const there = Boolean(desk.state.bell), n = there ? news().length : 0;
    button.hidden = !there;
    button.setAttribute("aria-label", n ? `Notifications, ${n} new` : "Notifications");
    button.title = n ? `${n} new` : "Notifications";
    if (button.lastChild.textContent !== (n ? String(Math.min(n, 99)) : "")) button.lastChild.textContent = n ? String(Math.min(n, 99)) : "";
    button.lastChild.hidden = !n;
    if (sheet) { if (there) sheet.draw(); else sheet.close(); }
  };
  draw();
  return { el: button, draw, leave: () => sheet?.close() };
}

function open(from) {
  const fresh = new Set(news().map((m) => m.id)), list = h("div", { class: "rung" }), chips = h("div", { class: "chips" }), foot = h("div", { class: "row wrap" });
  let only = null, was = "", undo = false;
  const spot = document.activeElement;
  const el = h("aside", { class: "ringing", role: "dialog", "aria-label": "Notifications", tabindex: -1 }, h("div", { class: "row" }, h("h2", { class: "grow" }, "Notifications"),
    menuButton({ class: "icon", "aria-label": "More" }, icon("ellipsis"), () => [{ icon: "smartphone", name: "Your phone and topic", href: "#/settings/alerts/phone" }, { icon: "bell", name: "What sends a message", href: "#/settings/alerts" }, { icon: "list-filter", name: "Show other topics too", run: others }, ...(appUrl("ntfy") ? [{ icon: "external-link", name: "Open ntfy", href: appUrl("ntfy"), out: true }] : [])]),
    h("button", { class: "icon", "aria-label": "Close", onclick: () => close() }, icon("x"))), chips, list, foot);
  const cover = h("div", { class: "cover", onclick: () => close() });
  const close = () => { el.classList.add("off"); cover.classList.add("off"); removeEventListener("keydown", keys, true); removeEventListener("hashchange", close); sheet = null; from.setAttribute("aria-expanded", "false"); setTimeout(() => { el.remove(); cover.remove(); }, 220); if (spot?.isConnected) from.focus({ preventScroll: true }); };
  const keys = (e) => { if (e.key === "Escape" && !document.querySelector("dialog[open], .menu")) { e.preventDefault(); close(); } };
  const seen = () => { const newest = Math.max(0, ...desk.state.bell.list.map((m) => m.time)); if (newest > desk.state.bell.seen) { for (const m of news()) fresh.add(m.id); desk.state.bell.seen = newest; ask("bell", { what: "seen", upto: newest }).catch(() => {}); } };
  const line = (m) => {
    const by = who(m), to = m.link || null;
    const parts = [logo(by), h("div", { class: "tight grow" }, h("div", { class: "row said" }, h("h3", { class: "grow" }, m.title || by.name), h("time", { class: "dim small nums" }, when(m.time))), h("p", { class: "small words" }, m.text), h("p", { class: "dim small" }, [by.name, m.topic && `topic ${m.topic}`].filter(Boolean).join(", ")))];
    return h("div", { class: `heard${fresh.has(m.id) ? " new" : ""}${m.level > 3 ? " loud" : ""}`, "data-key": m.id }, to ? h("a", { href: to, target: "_blank", rel: "noreferrer" }, parts) : h("div", {}, parts),
      !desk.state.look_only && h("button", { class: "icon", "aria-label": `Remove: ${m.title || by.name}`, title: "Remove", onclick: async () => { desk.state.bell.list = desk.state.bell.list.filter((x) => x.id !== m.id); draw(); await ask("bell", { what: "gone", id: m.id }).catch((e) => toast(e.message)); } }, icon("x")));
  };
  const clear = async () => { await ask("bell", { what: "clear" }); undo = true; setTimeout(() => { undo = false; if (sheet) draw(); }, 12000); await refresh(); draw(); };
  const back = async () => { await ask("bell", { what: "back" }); undo = false; await refresh(); draw(); };
  const draw = () => {
    const all = desk.state.bell.list, apps = [...new Map(all.map((m) => [m.app, who(m)]))];
    if (only && !apps.some(([a]) => a === only.app)) only = null;
    seen();
    const shown = only ? all.filter((m) => m.app === only.app) : all, now = JSON.stringify([shown.map((m) => [m.id, m.text, when(m.time)]), only?.app, apps.length, undo]);
    if (now === was) return;
    was = now;
    const at = list.scrollTop, days = new Map();
    for (const m of shown) { const d = dayOf(m.time); if (!days.has(d)) days.set(d, []); days.get(d).push(m); }
    list.replaceChildren(...(shown.length ? [...days].flatMap(([d, some]) => [h("h4", {}, d), ...some.map(line)]) : [h("div", { class: "quiet" }, icon("bell"), h("h3", {}, "Nothing new"), h("p", { class: "dim small" }, `What OneClickarr and your apps send to your phone shows here too, for ${desk.state.bell.days} days.`))]));
    list.scrollTop = at;
    chips.hidden = apps.length < 2;
    const chip = (name, on, pick) => h("button", { "aria-pressed": String(on), onclick: () => { only = pick; was = ""; draw(); } }, name);
    chips.replaceChildren(chip("All", !only, null), ...apps.map(([a, by]) => chip(by.name, only?.app === a, { app: a })));
    foot.hidden = !all.length && !undo;
    foot.replaceChildren(...[undo && h("button", { onclick: pressed(null, back) }, icon("undo-2"), "Bring them back"), all.length > 0 && !undo && !desk.state.look_only && h("button", { onclick: pressed(null, clear) }, "Clear all"), h("span", { class: "dim small" }, "Your phone keeps its own list.")].filter(Boolean));
  };
  sheet = { draw, close };
  draw();
  document.body.append(cover, el);
  from.setAttribute("aria-expanded", "true");
  addEventListener("keydown", keys, true);
  addEventListener("hashchange", close);
  el.focus({ preventScroll: true });
}
// For an ntfy that other things write to as well
function others() {
  const also = desk.state.bell.also, field = h("input", { type: "text", value: also.join(", "), autocapitalize: "none", autocomplete: "off", spellcheck: "false", placeholder: "camera, printer" }), spot = h("div", {}), go = h("button", { class: "main" }, "Save");
  const box = h("dialog", { "aria-label": "Show other topics too" }, h("form", { class: "stack", onsubmit: (e) => save(e) }, h("h2", {}, "Show other topics too"), h("p", { class: "dim" }, "Does something else write to your ntfy, such as a camera or a script? Type its topics here, with commas in between."), h("label", { class: "field" }, "Topics", field), spot, h("div", { class: "row wrap" }, h("button", { type: "button", class: "end", onclick: () => close() }, "Cancel"), go)));
  const close = () => { box.close(); box.remove(); }, save = pressed(go, async () => { await ask("bell", { what: "topics", topics: field.value.split(",").map((t) => t.trim()).filter(Boolean) }); close(); await refresh(); toast("Saved"); }, spot);
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(box);
  box.showModal();
}
