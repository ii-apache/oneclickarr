import { ago, ask, back, copyable, guide, guideCards, h, icon, keep, logo, menuButton, passed, pressed, send, size, sure, sureWithPassword, tabs, toast } from "/ui.js";
import { tour } from "/tour.js";
import { chooseView } from "/choose.js";
import { setupPage } from "/setup.js";
import { figures, statusPage } from "/status.js";
import { troubles } from "/notices.js";
import { find, spotOf } from "/find.js";
import { guidesPage } from "/guides.js";
import { begin, load, refresh, joinMine } from "/live.js";
import { filesPage } from "/files.js";
import { backupsPage } from "/backup.js";
import { peoplePage } from "/people.js";
import { addPage, appFile } from "/mine.js";
import { pickNumbers } from "/numbers.js";
import { checkPage, foundRows, historyPage, spacePage } from "/keep.js";
import { farSteps, settingsPage } from "/settings.js";
import { otherFor, otherPage } from "/others.js";
import { bringPage, thereSettings } from "/bring.js";
import { fieldFor } from "/fields.js";
import { already, canName, nameDialog, ownUrl } from "/already.js";
import { joinCard } from "/join.js";
import { appSide, appsPage, besideStore, inApps, inStore, kindSide, matesCard, pluginSide, pluginSides, stacksPage, storePage } from "/store.js";
import { installApp } from "/install.js";
import { widgetFields, widgetSwitch } from "/widgets.js";
import { httpsFor, tryHttps, tryOwn } from "/secure.js";
import { bringOver, firstOf, links, look, setStyle, style, wear } from "/looks.js";
import { editApp } from "/custom.js";
import { missing, missingNote } from "/able.js";
import { inLine, lineCard, waitCard, waitsFor } from "/line.js";

export { refresh };
export const desk = { catalog: null, state: null };
const root = document.getElementById("app");
let view = null;

// The address with its number, which works in every home
export const numberUrl = (id, path) => {
  const spec = desk.catalog.apps[id], own = desk.state.apps[id];
  if (own?.there) return own.port && !spec.no_page ? `${own.there.safe ? "https" : "http"}://${location.hostname}:${own.port}${path || (own.moonfin ? "/Moonfin/Web/" : own.there.path)}` : null;
  return own?.port && !spec.no_page ? `http${own.tls ? "s" : ""}://${location.hostname}:${own.port}${path || spec.open || "/"}` : null;
};
// Its name with a lock from Nginx Proxy Manager, if there is one
export const lockOf = (id) => { const name = (desk.state.locks || []).find((n) => n.split(".")[0] === id); return name && `https://${name}/`; };
// Its name with https, when this device opens those without a warning and the app answers there
const safeUrl = (id) => { const { doors, named = [], names, locks = [] } = desk.state, url = named.includes(id) && httpsFor(id, doors.safe || []); return url && (url.slice(8) in names || locks.includes(url.slice(8))) ? url : null; };
// The easy addresses only help on a device that finds them. The page itself was opened with one, or its own name works
const doorOpens = () => location.hostname in desk.state.names || desk.state.doors.opens;
const atHome = () => doorOpens() || fixedHost(location.hostname);
const fixedHost = (name) => Object.values(desk.state.single.fixed).some((u) => new URL(u).hostname === name);
// Where an app opens: the person's own name for it when there is one that works
// others: for a message to somebody else, whose device may not know this server yet
export const appUrl = (id, path, others) => {
  const lock = others ? null : safeUrl(id);
  if (id === "vaultwarden" && !desk.state.apps[id]?.there) {  // it refuses to work without the lock
    const name = desk.state.seal.names && Object.keys(desk.state.names).find((n) => n.startsWith("vaultwarden."));
    return (lock && `${lock}/`) || lockOf(id) || (name && doorOpens() ? `https://${name}/` : numberUrl(id, path));
  }
  const { fixed, safe } = desk.state.single;
  if (!path && fixed[id] && atHome() && !(lock && desk.state.enter.includes(id))) return fixed[id];  // the one login brings visitors back to this address only. Whoever is signed in by the Open button does not need it
  const number = numberUrl(id, path), own = number && ownUrl(`app:${id}`), named = number && (own ? (safe.includes(id) && desk.state.seal.names ? own.replace("http://", "https://") : own) : lock);
  return named ? named + new URL(number).pathname + new URL(number).search + new URL(number).hash : number;
};
// The Open button signs you in: just before a link to an app is followed, it goes past OneClickarr, which knows the login (enter.py)
function signIn(e) {
  const a = e.target instanceof Element && e.target.closest("a[href]");
  if (!a || !desk.state?.enter?.length || a.origin === location.origin || e.defaultPrevented) return;
  const id = desk.state.enter.find((x) => { const url = appUrl(x); return url && new URL(url).origin === a.origin && ownUrl(`app:${x}`) !== a.origin; });
  if (!id) return;
  const was = a.getAttribute("href");
  a.setAttribute("href", passed(`/open/${id}?to=${encodeURIComponent(a.href)}`));
  setTimeout(() => a.setAttribute("href", was), 0);
}
for (const kind of ["click", "auxclick"]) document.addEventListener(kind, signIn);
export const WORDS = { running: "Running", starting: "Starting", problem: "Needs a look", stopped: "Stopped" };

// ---- Frame ----
// The menu: where you look every day, what looks after the server, and help with settings at the end
export const PLACES = [
  [["#/", "gauge", "Status"], ["#/apps", "layout-grid", "Apps"], ["#/store", "store", "App store"], ["#/files", "folder", "Files"]],
  [["#/people", "users", "Accounts"], ["#/backups", "archive", "Backups"]],
  [["#/guides", "book-marked", "Guides"], ["#/settings", "settings", "Settings"]],
];
// The person's own menu: another order, other names, some left out, and links to other places
function places() {
  const { order = [], hide = [], names = {} } = window.look.plain ? {} : look().menu || {}, all = PLACES.flat(), here = placeOf(location.hash || "#/");
  const sorted = [...order.map((to) => all.find(([x]) => x === to)).filter(Boolean), ...all.filter(([to]) => !order.includes(to))].filter(([to]) => !hide.includes(to) || to === here).map(([to, i, name]) => [to, i, names[to] || name]);
  const own = links().filter((l) => l.menu).map((l) => [l.url, l.icon, l.name, true]);
  const groups = order.length ? [sorted.slice(0, -2), [], sorted.slice(-2)] : PLACES.map((some) => some.map(([to]) => sorted.find(([x]) => x === to)).filter(Boolean));
  return [groups[0], [...groups[1], ...own], groups[2]];
}
const onPhone = () => places().flat().filter(([to, , , out]) => !out && useful(to)).slice(0, 3).map(([to]) => to);
// Which place in the menu a page belongs to
function placeOf(hash) {
  const [, page, a] = hash.split("/");
  if (page === "app") return desk.state.apps[a] ? "#/apps" : "#/store";
  return { "": "#/", other: "#/apps", bring: "#/apps", plugins: "#/store", plugin: "#/store", stacks: "#/store", choose: "#/store", history: "#/backups", space: "#/files", check: "#/settings" }[page] || `#/${page}`;
}
export const menuOpen = { get: () => style().open, set: (on) => setStyle({ open: on }) };
const marks = new Map();
// The menu grows with the apps: backups come when there is something to keep. Accounts is always there, because admins are made on it too
const useful = (to) => {
  const { apps, backups } = desk.state, here = placeOf(location.hash || "#/") === to;
  return here || (to === "#/backups" ? Object.keys(apps).length + backups.length + already().backups.length > 0 : true);
};
// What the menu tells without opening a page: something is wrong, or something is being installed
function mark() {
  for (const [to, spot] of marks) spot.parentElement.hidden = !useful(to);
  const bad = troubles(), busy = desk.state.jobs.some((j) => ["running", "waiting"].includes(j.state));
  for (const [to, spot] of marks) spot.replaceChildren(...(to === "#/" && bad ? [h("i", { class: "count", role: "img", "aria-label": `${bad} to look at` }, String(bad))] : to === "#/store" && busy ? [h("i", { class: "spin", role: "img", "aria-label": "Working" })] : []));
}
function frame(main) {
  const here = placeOf(location.hash || "#/"), phone = onPhone();
  marks.clear();
  const place = ([to, i, name, out]) => { if (out) return h("a", { href: to, target: "_blank", rel: "noreferrer", class: "rest" }, icon(i), h("span", {}, name)); const spot = h("em", {}); marks.set(to, spot); return h("a", { href: to, class: phone.includes(to) ? null : "rest", title: style().open || style().menu === "bottom" ? null : name, "aria-current": here === to ? "page" : null }, icon(i), h("span", {}, name), spot); };
  const pin = h("button", { class: "pin", onclick: () => { menuOpen.set(!menuOpen.get()); draw(); } }), draw = () => pin.replaceChildren(icon(menuOpen.get() ? "pin-off" : "pin"), h("span", {}, menuOpen.get() ? "Close by itself" : "Keep open"));
  draw();
  root.replaceChildren(h("header", { class: "side" }, h("a", { class: "brand", href: "#/" }, h("img", { src: "/icon.svg", alt: "" }), h("span", {}, "OneClickarr")),
    h("nav", { "aria-label": "Main menu" }, h("button", { class: "seek", onclick: find, "aria-keyshortcuts": "Control+K /" }, icon("search"), h("span", {}, "Search"), h("kbd", {}, "/")), places().map((some, n) => some.length > 0 && h("div", { class: n === 2 ? "group last" : "group" }, some.map(place))),
      h("button", { class: `more${phone.includes(here) ? "" : " now"}`, onclick: more }, icon("menu"), h("span", {}, "More"))), pin), main);
  mark();
}
const open_ = (url) => window.open(url, "_blank", "noreferrer");
// A phone has room for three places, the search and this button
function more() {
  const close = () => { box.close(); box.remove(); }, here = placeOf(location.hash || "#/"), phone = onPhone();
  const box = h("dialog", { "aria-label": "More", class: "sheet", onclick: (e) => { if (e.target === box) close(); } }, h("div", { class: "browse" }, places().flat().filter(([to, , , out]) => out || (!phone.includes(to) && useful(to))).map(([to, i, name, out]) => h("button", { "aria-current": here === to ? "page" : null, onclick: () => { close(); if (out) open_(to); else location.hash = to; } }, icon(i), name))));
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(box);
  box.showModal();
}

// ---- Work in progress ----
function jobCard(job, next = []) {
  const step = job.steps.at(-1), busy = job.state === "running";
  const all = job.steps.filter((s) => s.state !== "now").map((s) => h("div", { class: s.state }, icon(s.state === "failed" ? "circle-alert" : "check"), s.text));
  const card = h("div", { class: "card" }, h("div", { class: "row" }, busy && h("span", { class: "spin" }), h("div", { class: "tight grow" }, h("h3", {}, job.title), h("p", { class: "dim small" }, busy ? step?.text || "Getting ready" : job.state === "waiting" ? "Waiting for its turn" : job.state === "done" ? "Done" : (job.found?.length && job.error) || "This did not fully work")), busy && step?.percent > 0 && h("b", { class: "nums" }, `${step.percent}%`)),
    busy && step?.percent > 0 && h("div", { class: "meter", style: { "margin-top": 0 } }, h("i", { style: { width: `${step.percent}%` } })),
    job.error && !job.found?.length && h("div", { class: "note bad" }, icon("circle-alert"), h("div", {}, job.error)), job.found?.length > 0 && foundRows(job.found),
    next.length > 0 && h("p", { class: "dim small" }, `Next: ${next.map((i) => desk.catalog.apps[i].name).join(", ")}`),
    all.length > 0 && h("details", { open: openJobs.has(job.id), ontoggle: (e) => (e.target.open ? openJobs.add(job.id) : openJobs.delete(job.id)) }, h("summary", {}, "Show details"), h("div", { class: "steps" }, all)));
  return card;
}
export const openJobs = new Set();
const hiddenJobs = new Set(JSON.parse(localStorage.getItem("hidden") || "[]"));
export function shownJobs(only, other) {
  const all = desk.state.jobs, solved = (j) => j.apps.length > 0 && all.slice(all.indexOf(j) + 1).some((n) => n.state === "done" && j.apps.every((a) => n.apps.includes(a)));  // it worked the next time
  return all.filter((j) => (other ? j.other === other : !only || j.apps.includes(only)) && !hiddenJobs.has(j.id) && (["running", "waiting"].includes(j.state) || (j.state === "failed" && Date.now() / 1000 - j.ended < 86400 && !solved(j)) || (j.state === "done" && j.found?.length > 0 && Date.now() / 1000 - j.ended < 600)));
}
export const hideJob = (id) => { hiddenJobs.add(id); localStorage.setItem("hidden", JSON.stringify([...hiddenJobs].slice(-40))); };
export function jobs(only, other) {
  if (only && waitsFor(only)) return [waitCard(only)];
  const all = shownJobs(only, other), shown = only || other ? all.filter((j) => !(inLine(j) && j.app !== only && !j.left?.includes(only) && !desk.state.apps[only])) : all.filter((j) => !inLine(j) && !(j.quiet && !j.apps.length && j.state !== "failed"));  // routine work is only on the Status page
  const busy = !only && !other && shown.find((j) => j.state === "running"), later = busy ? shown.filter((j) => j.state === "waiting") : [];
  return [!only && !other && lineCard(), ...shown.filter((j) => !later.includes(j)).map((j) => {
    const card = jobCard(j, j === busy ? [...new Set(later.flatMap((w) => w.apps))] : []);
    if (["failed", "done"].includes(j.state)) card.firstChild.append(h("button", { class: "icon", "aria-label": "Hide this message", onclick: () => { hideJob(j.id); draw(); } }, icon("x")));
    return card;
  })].filter(Boolean);
}
export async function start(op, more, word) {
  const got = await ask(op, more);
  if (word) toast(word);
  await refresh();
  return got;
}

// ---- App store ----
export const blocked = (id) => (desk.catalog.apps[id].needs || []).find((oneOf) => !oneOf.some((o) => desk.state.apps[o]));
const names = (ids, word) => ids.map((i) => desk.catalog.apps[i].name).join(` ${word} `);
export function installButton(id, spot) {
  const spec = desk.catalog.apps[id], own = desk.state.apps[id];
  const busy = desk.state.jobs.find((j) => ["running", "waiting"].includes(j.state) && j.apps.includes(id));
  if (busy && waitsFor(id)) return h("a", { class: "button get above", href: `#/app/${id}`, "aria-label": `${spec.name} waits for its turn` }, "In line");
  if (busy) return h("a", { class: "button get above", href: `#/app/${id}`, "aria-label": `${spec.name} is being set up` }, h("span", { class: "spin" }));
  if (own) {
    const url = appUrl(id);
    return url ? h("a", { class: "button get above", href: url, target: "_blank", rel: "noreferrer", "aria-label": `Open ${spec.name}` }, "Open") : h("a", { class: "button get above", href: `#/app/${id}`, "aria-label": `Manage ${spec.name}` }, "Manage");
  }
  if (otherFor(id)) return h("a", { class: "button get above", href: `#/app/${id}`, "aria-label": `${spec.name} is on this computer already` }, "Look");
  if (id === "tailscale" && desk.state.tailnet?.host) return h("a", { class: "button get above", href: "#/app/tailscale", "aria-label": "Manage Tailscale" }, "Manage");
  if (missing(id)) return h("a", { class: "button get above", href: `#/app/${id}`, "aria-label": `Why ${spec.name} does not work here` }, "Why?");
  const button = h("button", { class: "get above", "aria-label": `Install ${spec.name}` }, "Install");
  button.addEventListener("click", pressed(button, () => installApp(id), spot));
  return button;
}
// ---- Plugins ----
let added = {}; // {app: {on: [plugin], asleep: true when the app does not answer}}
export async function lookAtPlugins() { added = (await ask("plugins")).apps; }
const isOn = (app, id) => Boolean(added[app]?.on.includes(id));
const addons = (app) => Object.values(desk.catalog.apps).filter((a) => a.addon_to?.includes(app)).map((a) => a.id);
const working = (app, plugin) => desk.state.jobs.find((j) => ["running", "waiting"].includes(j.state) && j.apps.includes(app) && j.title.endsWith(plugin.name));
export function pluginButton(app, plugin, spot, wide) {
  const spec = desk.catalog.apps[app], look = wide ? "main" : "get above";
  if (!desk.state.apps[app]) return h("a", { class: `button ${look}`, href: `#/app/${app}`, "aria-label": `Get ${spec.name} first` }, wide ? `Install ${spec.name} first` : `Get ${spec.name}`);
  if (plugin.by_hand) return h("a", { class: `button ${look}`, href: wide ? appUrl(app) : `#/plugin/${app}/${plugin.id}`, target: wide ? "_blank" : null, rel: "noreferrer", "aria-label": `How to add ${plugin.name}` }, wide ? `Open ${spec.name}` : "How to");
  if (working(app, plugin)) return h("span", { class: `button ${look}`, role: "status", "aria-label": `${plugin.name} is being changed` }, h("span", { class: "spin" }));
  const on = isOn(app, plugin.id);
  const button = h("button", { class: on ? (wide ? "" : "get above") : look, "aria-label": `${on ? "Remove" : "Add"} ${plugin.name}` }, on ? "Remove" : "Add");
  button.addEventListener("click", pressed(button, async () => {
    if (on && !(await sure(`Remove ${plugin.name}?`, `${spec.name} goes on without it.`, "Remove"))) return;
    await start("plugin", { app, plugin: plugin.id, on: !on }, `${on ? "Removing" : "Adding"} ${plugin.name}`);
  }, spot));
  return button;
}
function pluginRow(app, plugin) {
  return h("div", { class: "app" }, h("div", { class: "top" }, logo(plugin), h("div", { class: "tight grow" }, h("h3", {}, h("a", { class: "over", href: `#/plugin/${app}/${plugin.id}` }, plugin.name)), h("p", { class: "dim small" }, isOn(app, plugin.id) ? "Added" : plugin.tagline)), pluginButton(app, plugin)));
}
function appRow(id) {
  const spec = desk.catalog.apps[id];
  return h("div", { class: "app" }, h("div", { class: "top" }, logo(spec), h("div", { class: "tight grow" }, h("h3", {}, h("a", { class: "over", href: `#/app/${id}` }, spec.name)), h("p", { class: "dim small" }, spec.tagline)), installButton(id)));
}
// One that is in the app, but not in OneClickarr's list
function extraRow(app, p) {
  const spec = desk.catalog.apps[app], button = h("button", { class: "get above", "aria-label": `Remove ${p.name}` }, "Remove");
  button.addEventListener("click", pressed(button, async () => { if (await sure(`Remove ${p.name}?`, `${spec.name} goes on without it. OneClickarr does not have this one in its list, so to get it back you add it in ${spec.name} itself.`, "Remove")) await start("plugin", { app, extra: p.id }, `Removing ${p.name}`); }));
  return h("div", { class: "app" }, h("div", { class: "top" }, logo({ icon: "puzzle", color: "#5b6472" }), h("div", { class: "tight grow" }, h("h3", {}, p.name), h("p", { class: "dim small" }, ["Added by you", p.version && `version ${p.version}`, p.by].filter(Boolean).join(", "))), working(app, p) ? h("span", { class: "button get above" }, h("span", { class: "spin" })) : button));
}
const pluginShelf = (app) => h("div", { class: "shelf" }, desk.catalog.apps[app].plugins.list.map((p) => pluginRow(app, p)), (added[app]?.extra || []).map((p) => extraRow(app, p)), addons(app).map(appRow));
export const hasPlugins = (app) => desk.catalog.apps[app].plugins.list.length + addons(app).length > 0;
const sleeping = (app) => added[app]?.asleep && desk.state.apps[app] && h("p", { class: "dim small" }, `${desk.catalog.apps[app].name} does not answer right now, so its plugins can't be shown correctly.`);
// Looks again as soon as a plugin job ends
function follow(draw) {
  let busy = "";
  return () => {
    const now = desk.state.jobs.filter((j) => ["running", "waiting"].includes(j.state)).map((j) => j.id).join();
    if (busy && now !== busy) lookAtPlugins().then(draw).catch(() => {});
    busy = now;
    draw();
  };
}
// Every app that can have plugins, yours first. #/plugins/<app> goes to one of them
function pluginsPage(which) {
  const shown = pluginSides(), mine = shown.filter((a) => desk.state.apps[a]), first = shown.includes(which) ? which : shown[0];
  const shelf = (a) => h("section", { id: `at-${a}` }, h("div", { class: "row" }, h("h2", { class: "grow" }, `For ${desk.catalog.apps[a].name}`), !desk.state.apps[a] && installButton(a)), sleeping(a), h("div", { class: "tiles" }, [...pluginShelf(a).childNodes]));
  const rows = () => [h("p", { class: "dim lead-in" }, mine.length ? "Small extras for the apps you have. Press Add, and OneClickarr puts them in the right place." : "Small extras for some of the apps. Install the app first, then add them with one press."), ...shown.map(shelf)];
  const page = besideStore("plugins", { rows }, { side: () => pluginSide(true), here: first });
  lookAtPlugins().then(page.draw).catch((e) => toast(e.message));
  return { ...page, draw: follow(page.draw) };
}
function pluginPage(app, id) {
  const spec = desk.catalog.apps[app], plugin = spec?.plugins.list.find((p) => p.id === id);
  if (!plugin) return pluginsPage(app);
  const top = h("div", { class: "row acts" }), spot = h("div", {}), now = h("div", { class: "stack" }), rows = h("div", { class: "tiles" });
  const main = h("main", {}, h("div", { class: "stack" }, desk.state.apps[app] ? back(`#/app/${app}/plugins`, `Plugins of ${spec.name}`) : back(`#/plugins/${app}`, "Plugins"), h("div", { class: "row title" }, logo(plugin, true), h("div", { class: "tight grow" }, h("h1", {}, plugin.name), h("p", { class: "dim" }, plugin.tagline)), top), spot, now),
    h("p", { class: "dim small" }, `For ${spec.name}. Made by ${plugin.by}. Free.`),
    plugin.with && h("section", {}, h("h2", {}, `Comes with ${plugin.name}`), h("p", { class: "dim" }, "Added together with it. You can also add each one alone."), rows),
    guideCards(plugin.guide, guideLink(app)));
  const draw = () => { rows.replaceChildren(...(plugin.with || []).map((w) => pluginRow(app, spec.plugins.list.find((p) => p.id === w)))); top.replaceChildren(...[pluginButton(app, plugin, spot, true), isOn(app, id) && h("span", { class: "pill good" }, icon("check"), "Added")].filter(Boolean)); now.replaceChildren(...[sleeping(app), ...jobs(app)].filter(Boolean)); };
  draw();
  lookAtPlugins().then(draw).catch(() => {});
  return inStore("plugins", { main, draw: follow(draw) }, { side: () => pluginSide(false), here: app });
}

// ---- One app ----
export function guideLink(id) {
  return (text, to) => {
    if (to.startsWith("app:")) {
      const url = appUrl(id, to.slice(4));
      return url ? h("a", { href: url, target: "_blank", rel: "noreferrer" }, text) : h("b", {}, text);
    }
    if (to.startsWith("guide:")) return h("a", { href: `#/app/${to.slice(6)}/guide` }, text);
    if (to.startsWith("page:")) return h("a", { href: `#/${to.slice(5)}` }, text);
    if (to.startsWith("#/")) return h("a", { href: to }, text);
    return h("a", { href: /^https:/.test(to) ? to : "#", target: "_blank", rel: "noreferrer" }, text);
  };
}
// The easy address of an app, with https when this device opens it without a warning
const easyUrl = (id) => { const name = `${id}.${desk.state.care.names.ending}`; return name in desk.state.names ? `${httpsFor(id, desk.state.doors.safe || []) === `https://${name}` || (id === "vaultwarden" && desk.state.seal.names) ? "https" : "http"}://${name}/` : null; };
// The address of a port through Tailscale, once this server is signed in there
const byNumber = (port, path = "") => (desk.state.tailnet?.on ? `http://${desk.state.tailnet.name}:${port}${path}` : null);
function tailnetCard() {
  const net = desk.state.tailnet;
  if (!net) return null;
  if (!net.on) return h("div", { class: "card" }, h("h2", {}, net.waits ? "One step left: sign in" : "Tailscale is connecting"), net.waits && h("p", { class: "dim" }, "Use your Tailscale account, or make a free one there. This page notices by itself when you are done."), tailnetSignIn());
  const { names, care, far, doors } = desk.state, easy = care.names.on && care.names.far, ready = easy && far?.route === "ok" && far.names === "ok", all = desk.catalog.groups.flatMap((g) => g.apps).filter((a) => a !== "authelia" && appUrl(a));
  const row = (item, url) => h("a", { href: url, target: "_blank", rel: "noreferrer" }, item.icon ? logo(item) : h("img", { src: "/icon.svg", alt: "", width: 56, height: 56 }), h("div", { class: "tight grow" }, h("h3", {}, item.name), h("p", { class: "dim small address" }, url.replace(/^https?:\/\//, "").replace(/\/.*/, ""))), icon("external-link"));
  const number = (a) => { const at = new URL(numberUrl(a)); at.hostname = net.name; return at.href; }, own = { name: "OneClickarr" };
  const lines = (named) => [row(own, named ? easyUrl("oneclickarr") : byNumber(doors.port)), ...all.map((a) => row(desk.catalog.apps[a], (named && easyUrl(a)) || number(a)))];
  return h("div", { class: "card" }, h("h2", {}, "Reach your apps from anywhere"),
    easy && easyUrl("oneclickarr") ? [
      h("p", { class: "dim" }, "Put Tailscale on your phone or laptop and sign in with the same account. Then the same easy addresses open there as at home. An app that you install later appears here by itself."),
      !ready && h("div", { class: "card inner" }, h("h3", {}, "So that the names work away from home"), farSteps()),
      h("div", { class: "list" }, lines(true)),
      fold("tailscale numbers", "Addresses with a number", h("p", { class: "dim small" }, `These work without the steps above, and for friends you only shared this server with.${net.ip && net.ip !== net.name ? ` If the name does not work, use ${net.ip} in its place.` : ""}`), h("div", { class: "list" }, lines(false)))]
      : [h("p", { class: "dim" }, "Put Tailscale on your phone or laptop, sign in with the same account, and use these addresses. An app that you install later appears here by itself."),
        !desk.state.look_only && !Object.keys(already().names?.for || {}).length && h("div", { class: "note" }, icon("lightbulb"), h("div", {}, "Easier to remember: with easy addresses, these become jellyfin.home and so on. ", h("a", { href: "#/settings/network/names" }, care.names.on ? "Switch on Also away from home" : "Switch on Easy addresses"), ".")),
        h("div", { class: "list" }, lines(false)), net.ip && net.ip !== net.name && h("p", { class: "dim small" }, "If the name does not work, use ", h("code", {}, net.ip), " in its place.")],
    net.host && h("p", { class: "dim small" }, "This computer already had Tailscale, so OneClickarr uses that one. There is nothing to install."),
    net.ends && h("p", { class: "dim small" }, `This sign-in ends on ${new Date(net.ends * 1000).toLocaleDateString()}. To keep it for good, press Disable key expiry for this computer on the `, h("a", { href: "https://login.tailscale.com/admin/machines", target: "_blank", rel: "noreferrer" }, "Machines page"), "."));
}
function appPage(id, tab) {
  const spec = desk.catalog.apps[id];
  const had = Boolean(desk.state.apps[id]);
  tab = had ? tab || "overview" : "about";
  const top = h("div", { class: "stack" }), body = h("div", { class: "stack" }), spot = h("div", {});
  const act = h("div", { class: "row acts" }), state = h("p", { class: "dim" });
  const main = h("main", {}, h("div", { class: "stack" }, had ? back("#/apps", "Apps") : back(`#/store/${spec.group}`, "App store"), h("div", { class: "row title" }, logo(spec, true), h("div", { class: "tight grow" }, h("h1", {}, spec.name), state), act), top), body);
  const drawTop = () => {
    const own = desk.state.apps[id];
    if (Boolean(own) !== had) return open();
    const url = appUrl(id), broken = own && !own.busy && (own.state === "problem" || own.snags.length > 0);
    state.replaceChildren(...(own ? [h("span", { class: `dot ${own.busy ? "busy" : own.state}` }), " ", own.busy || WORDS[own.state], `. ${spec.tagline}${spec.name !== firstOf(id).name ? ` This is ${firstOf(id).name}.` : ""}`] : [spec.tagline]));
    act.replaceChildren(...(own ? [
      broken && !desk.state.look_only && h("button", { class: own.state === "problem" ? "main" : null, onclick: pressed(null, () => start("fix", { app: id })) }, icon("wrench"), "Fix it"),
      own.state === "stopped" && !own.busy && h("button", { class: "main", onclick: pressed(null, () => start("power", { app: id, what: "start" })) }, icon("play"), "Start"),
      url && own.state !== "stopped" && h("a", { class: `button${own.state === "problem" ? "" : " main"}`, href: url, target: "_blank", rel: "noreferrer" }, icon("external-link"), own.moonfin ? "Open Moonfin" : "Open"),
      menuButton({ class: "icon", "aria-label": `More for ${spec.name}` }, icon("ellipsis"), () => appMenu(id, true))] : getButtons(id)).filter(Boolean));
    top.replaceChildren(...[
      own?.there && own.state === "running" && !own.busy && !appUrl(id) && !desk.catalog.apps[id].no_page && h("p", { class: "dim" }, "It was set up without an address that other devices can open, so there is no Open button here. Open it the way you did before."),
      own?.there?.asks && !own.there.signed && !own.busy && h("div", { class: "note warn" }, icon("info"), h("div", {}, "OneClickarr can't sign in here yet, so it only starts, stops and updates this app. ", h("a", { href: `#/app/${id}/settings` }, "Type its login"))),
      own && id === "vaultwarden" && !own.there && !lockOf(id) && (own.tls ? h("div", { class: "note" }, icon("lock"), h("div", {}, "It has a lock that this server made. Your browser warns about it until it knows your server, and the Bitwarden app needs that too. ", h("a", { href: "/trust", target: "_blank" }, "Set up this device")))
        : h("div", { class: "note warn" }, icon("lock"), desk.state.apps.proxy?.there ? h("div", {}, "It only works over an address with a lock. Make an entry with a certificate for it in your Nginx Proxy Manager, and the Open button uses that one.") : !desk.state.apps.proxy ? h("div", {}, "It only works over an address with a lock. Nginx Proxy Manager gives it one. OneClickarr adds it in a moment, or ", h("a", { href: "#/app/proxy" }, "install it now"), ".") : h("div", {}, "It only works over an address with a lock. Switch on Certificates made by this server, under ", h("a", { href: "#/settings/network/seal" }, "Settings, Network"), "."))),
      own?.notes?.length > 0 && h("div", { class: "note" }, icon("info"), h("div", { class: "stack" }, own.notes.map((n) => h("span", {}, n)))),
      own && id === "vpn" && desk.state.vpn_ip && h("p", {}, "Others see this address for your downloads: ", h("b", { class: "nums" }, desk.state.vpn_ip)),
      own && id === "proxy" && !own.there && !desk.state.care.names.on && h("div", { class: "note" }, icon("lightbulb"), h("div", {}, "Switch on Easy addresses, and every app gets a name with a lock, such as https://jellyfin.home. No domain is needed. ", h("a", { href: "#/settings/network/names" }, "Show me"))),
      own && locked(id) && h("p", { class: "dim small" }, locked(id)),
      id === "tailscale" && tailnetCard(),
      ...jobs(id),
      own && tabs(spec.name, `#/app/${id}${tab === "overview" ? "" : `/${tab}`}`, [["", "Overview"], ["/settings", "Settings"], ["/guide", "Guide"], hasPlugins(id) && ["/plugins", "Plugins"], ["/log", "Log"]].filter(Boolean).map(([t, name]) => [`#/app/${id}${t}`, name])),
    ].flat().filter(Boolean));
  };
  drawTop();
  let drawBody = null;
  if (had && tab === "plugins") {
    const shelf = () => body.replaceChildren(...[sleeping(id), h("div", { class: "tiles" }, [...pluginShelf(id).childNodes])].filter(Boolean));
    shelf();
    lookAtPlugins().then(shelf).catch(() => {});
    drawBody = follow(shelf);
  } else if (!had) body.append(...aboutApp(id));
  else if (tab === "settings") body.append(...(desk.state.apps[id].there ? thereSettings(id) : appSettings(id, spot)));
  else if (tab === "log") body.append(logView(id));
  else if (tab === "overview") { drawBody = () => { if (desk.state.apps[id]) body.replaceChildren(...overview(id)); }; drawBody(); }
  else body.append(desk.state.apps[id].there ? h("p", { class: "dim small" }, "This guide is written for an app that OneClickarr installed. Yours was here before, so a few names and folders can be different.") : "", guideCards(spec.guide, guideLink(id)), madeBy(spec));
  return { main, draw: () => { drawTop(); drawBody?.(); }, shown: () => { const to = tab === "guide" && location.hash.split("/")[4], title = to && [...body.querySelectorAll(".guide h2")].find((t) => spotOf(t.textContent) === to); if (title) requestAnimationFrame(() => { title.scrollIntoView({ block: "start" }); title.classList.add("shine"); }); } };
}
// What somebody needs who just wants to use the app: what is left to do, how to sign in, and what it is connected to
const folded = new Set();
const fold = (id, title, ...inside) => h("details", { open: folded.has(id), ontoggle: (e) => { if (e.target.open) folded.add(id); else folded.delete(id); } }, h("summary", {}, title), ...inside);
function overview(id) {
  const spec = desk.catalog.apps[id], own = desk.state.apps[id], url = appUrl(id), net = desk.state.tailnet, whole = desk.state.far?.route === "ok" && desk.state.far.names === "ok" && easyUrl(id), far = id !== "tailscale" && url && net?.on && (whole || byNumber(own.port)), { user, email } = desk.state.settings, short = (u) => u.replace(/\/web\/.*|\/Moonfin\/.*/, "/");
  const name = own.there ? own.there.user : { login: own.user || spec.user || user, email: own.email || email || `${user}@example.com` }[spec.signin];
  const mine = desk.me && desk.state.people.find((p) => p.id === desk.me.id && p.have.includes(id)), as = mine && (["komga", "immich"].includes(id) ? mine.mails[id] || mine.sign_in : mine.names[id] || mine.name);
  const line = (title, value, text) => h("div", {}, h("div", { class: "tight grow" }, h("p", { class: "dim small" }, title), h("b", { class: "address" }, value), text && h("p", { class: "dim small" }, text)), copyable(value));
  const more = [url && (ownUrl(`app:${id}`) || url.startsWith(safeUrl(id) || "-")) && line("With its number, at home", short(numberUrl(id))), lockOf(id) && !url?.startsWith("https") && line("With a lock", lockOf(id)), far && line("From anywhere, through Tailscale", far)].filter(Boolean);
  const ways = [url && line("Address", short(url)), as ? line("Sign in as", as, "And your own password") : desk.me ? null : name && line(spec.signin === "email" && !own.there ? "Sign in with this e-mail address" : "Sign in as", name, own.there ? "And the password you already had" : "And your app password, the one for all your apps")].filter(Boolean);
  const todo = [...(own.snags || []).map((t) => [t, "settings"]), ...(own.todo || []).map((t) => [t, "guide"])];
  return [
    todo.length > 0 && !own.busy && h("div", { class: "card" }, h("h2", {}, "Still to do"), h("div", { class: "list" }, todo.map(([t, to]) => h("a", { href: `#/app/${id}/${to}` }, icon("circle-alert"), h("span", { class: "grow" }, t), icon("chevron-right"))))),
    figures(id),
    (ways.length > 0 || spec.signin === "own") && h("div", { class: "card" }, h("h2", {}, "Sign in"), !name && spec.signin === "own" && !own.there && h("p", { class: "dim" }, spec.mine ? "Most apps ask you to make an account when you first open them. If this one wants a name and password right away, its website says which." : "This app has its own account, which you make when you first open it."), h("div", { class: "list" }, ways),
      more.length > 0 && fold(`${id} ways`, "Other addresses", h("div", { class: "list" }, more)), own.moonfin && own.state === "running" && h("p", { class: "dim small" }, "Moonfin is the page you see. ", h("a", { href: appUrl(id, "/web/index.html"), target: "_blank", rel: "noreferrer" }, "Open Jellyfin's own page"), ".")),
    joinCard(id), matesCard(id), !desk.state.look_only && h("div", { class: "card" }, widgetSwitch(id)),
  ].filter(Boolean);
}
// Everything that can be done with an installed app. The same list stands behind the dots everywhere.
export function appMenu(id, here) {
  const spec = desk.catalog.apps[id], own = desk.state.apps[id], url = appUrl(id), off = desk.state.look_only ? "Look only is on" : own.busy ? "It is being changed just now" : null;
  const power = (what, name, i) => ({ icon: i, name, off, run: () => start("power", { app: id, what }) });
  return [
    !here && Boolean(url) && own.state !== "stopped" && { icon: "external-link", name: `Open ${own.moonfin ? "Moonfin" : spec.name}`, href: url, out: true },
    Boolean(ownUrl(`app:${id}`) || (url && url.startsWith(safeUrl(id) || "-"))) && own.state !== "stopped" && { icon: "globe", name: "Open with its number", href: numberUrl(id), out: true },
    canName(id) && { icon: "at-sign", name: "Easy address", off, run: () => nameDialog(id) },
    !here && { icon: "info", name: "Overview", href: `#/app/${id}` }, !here && { icon: "book-marked", name: "Guide", href: `#/app/${id}/guide` }, !here && { icon: "settings", name: "Settings", href: `#/app/${id}/settings` },
    !here && null,
    ...(own.state === "stopped" ? [power("start", "Start", "play")] : [power("restart", "Restart", "rotate-cw"), { icon: "square", name: "Stop", off, run: async () => (!ending(id) || await sure(`Stop ${spec.name}?`, ending(id), "Stop")) && start("power", { app: id, what: "stop" }) }]),
    { icon: "palette", name: "Name and icon", run: () => editApp(id) },
    Boolean(url) && own.state !== "stopped" && { icon: "chart-column", name: "Pick a number", run: () => pickNumbers(id, spec.name) },
    { icon: "wrench", name: "Fix it", off, run: () => start("fix", { app: id }) },
    !own.there && { icon: "refresh-cw", name: "Update", off, run: () => start("update", { apps: [id] }) },
    (spec.mine || own.there) && { icon: "share-2", name: "App file", run: () => appFile(id) },
    ...(own.there ? [] : [null, { icon: "trash-2", name: "Delete", danger: true, off: locked(id) || off, run: () => deleteApp(id) }]),
  ].filter((i) => i !== false && i !== undefined && i !== "");
}
const madeBy = (spec) => h("p", { class: "dim small" }, `Comes from ${spec.maker || `${spec.name}'s own makers`}. `, h("span", {}, "Image: ", spec.images.map((i, n) => [n ? ", " : "", h("code", {}, i)])));

export function optionForm(id, own) {
  const spec = desk.catalog.apps[id], inputs = {};
  const fields = (spec.options || []).filter((o) => !(own && o.once)).map((o) => { const f = fieldFor(o, own?.options?.[o.key], Boolean(own)); inputs[o.key] = f.read; return [o, f.el]; });
  const port = h("input", { type: "number", min: 1024, max: 65535, placeholder: own ? "" : `${spec.port}, or the next free one`, value: own?.port ?? "" });
  const vpnOn = desk.state.apps.vpn || already().tunnel, vpn = h("input", { type: "checkbox", checked: own ? own.vpn : true });
  const advanced = [...fields.filter(([o]) => o.advanced).map(([, el]) => el), spec.port && h("label", { class: "field" }, "Port", h("span", { class: "hint" }, "The number at the end of the app's address. Change it only if another program needs it."), port)].filter(Boolean);
  return {
    el: h("div", { class: "stack" }, fields.filter(([o]) => !o.advanced).map(([, el]) => el),
      spec.vpn && vpnOn && h("label", { class: "check" }, h("span", {}, "Send its traffic through the VPN", h("span", { class: "hint" }, "Without the VPN, others can see your home address.")), vpn)),
    more: advanced.length > 0 && h("details", {}, h("summary", {}, "Advanced settings"), h("div", { class: "stack" }, advanced)),
    async read() {
      const options = {};
      for (const [k, read] of Object.entries(inputs)) { const v = await read(); if (v !== undefined) options[k] = v; }
      return { options, port: port.value ? Number(port.value) : null, vpn: spec.vpn && vpnOn ? vpn.checked : true };
    },
  };
}
// Something needs an app that is not there yet: its settings in a window, so nobody has to go to the App store first.
// Resolves to what was filled in, or null after Cancel.
export function installDialog(id, { title, text, word, more, also = [] }) {
  return new Promise((resolve) => {
    const spec = desk.catalog.apps[id], off = desk.state.apps[id], form = off ? null : optionForm(id), widgets = off || also.length || id === "adguard" && more ? null : widgetFields()([id]), spot = h("div", {}), go = h("button", { class: "main" }, word);
    const box = h("dialog", { "aria-label": title }, h("form", { class: "stack", onsubmit: (e) => work(e) }, h("div", { class: "row" }, logo(spec), h("div", { class: "tight grow" }, h("h2", {}, title), h("p", { class: "dim small" }, off ? `${spec.name} is stopped` : `${spec.name}, ${spec.download} to download`))), also.map((a) => h("div", { class: "row" }, logo(desk.catalog.apps[a]), h("div", { class: "tight grow" }, h("b", {}, desk.catalog.apps[a].name), h("p", { class: "dim small" }, desk.state.apps[a] ? "Is stopped" : `${desk.catalog.apps[a].download} to download`)))), h("p", { class: "dim" }, text), form?.el.childElementCount > 0 && form.el, more, widgets?.el, form?.more, spot,
      h("div", { class: "row wrap" }, h("button", { type: "button", class: "end", onclick: () => done(null) }, "Cancel"), go)));
    const done = (got) => { box.close(); box.remove(); resolve(got); };
    const work = pressed(go, async () => { const got = form ? await form.read() : {}; if (got.port === null) delete got.port; if (widgets) got.widgets = widgets.read(); done(got); }, spot);
    box.addEventListener("cancel", (e) => { e.preventDefault(); done(null); });
    document.body.append(box);
    box.showModal();
  });
}
// The same for Tailscale, which three places need
export async function getTailscale() {
  const got = await installDialog("tailscale", { title: "Get Tailscale", text: "A private line between this server and your own devices, wherever they are. It is free, and nothing is opened to the internet. After this you sign in once.", word: desk.state.apps.tailscale ? "Start it" : "Install" });
  if (got) await (desk.state.apps.tailscale ? start("power", { app: "tailscale", what: "start" }) : start("install", { apps: ["tailscale"], more: { tailscale: got }, widgets: got.widgets }));
  return Boolean(got);
}
// Tailscale is there, but not signed in: the button for it, or why there is none yet
export const tailnetSignIn = () => { const net = desk.state.tailnet; return net?.login ? h("div", {}, h("a", { class: "button main", href: net.login, target: "_blank", rel: "noreferrer" }, icon("external-link"), "Sign in to Tailscale")) : h("p", { class: "row dim small" }, h("span", { class: "spin" }), net?.waits ? "The button to sign in appears here in a moment." : "Tailscale is connecting."); };
// An app that is not installed: the button at the top, what it is, and the rest folded
function getButtons(id) {
  const spec = desk.catalog.apps[id], url = desk.state.jobs.some((j) => ["running", "waiting"].includes(j.state) && j.apps.includes(id));
  if (url && waitsFor(id)) return [];
  if (url) return [h("span", { class: "button", role: "status" }, h("span", { class: "spin" }), "Being set up")];
  if (id === "tailscale" && desk.state.tailnet?.host) return [];
  const mine = otherFor(id), button = h("button", { class: mine || missing(id) ? null : "main", "aria-label": `Install ${spec.name}` }, mine ? "Install a second one" : missing(id) ? "Install anyway" : "Install");
  button.addEventListener("click", pressed(button, () => installApp(id, true)));
  return [mine && h("a", { class: "button main", href: mine.can ? "#/bring" : `#/other/${encodeURIComponent(mine.name)}` }, mine.can ? "Bring in the one you have" : "Manage the one you have"), button];
}
function aboutApp(id) {
  const spec = desk.catalog.apps[id], miss = blocked(id), mine = otherFor(id), compare = { vpn: ["vpn", "Compare VPNs"], sabnzbd: ["usenet", "Compare Usenet providers"], prowlarr: ["indexer", "Compare indexers"] }[id];
  const facts = [["Download", spec.download.replace("about ", "")], ["Account", { login: "Made for you", email: "Made for you", own: "You make one", none: "Not needed" }[spec.signin]], ["Price", spec.price || "Free"], miss && ["Needs", names(miss, "or")]].filter(Boolean);
  return [missingNote(id, () => dispatchEvent(new HashChangeEvent("hashchange"))), h("p", { class: "about" }, spec.about), mine && !(id === "tailscale" && desk.state.tailnet?.host) && h("p", { class: "dim" }, `You have ${spec.name} on this computer already, as ${mine.name}. A second one starts empty.`),
    h("div", { class: "strip" }, facts.map(([k, v]) => h("div", {}, h("span", {}, k), h("b", {}, v)))),
    spec.risk && h("div", { class: "note warn" }, icon("circle-alert"), h("div", {}, spec.risk)), compare && h("div", {}, h("a", { class: "button", href: `#/choose/${compare[0]}` }, icon("scale"), compare[1])),
    desk.state.left.includes(id) && h("div", { class: "note" }, icon("info"), h("div", { class: "stack" }, "The settings from last time are still here. They come back when you install it again.", h("div", {}, h("button", { class: "danger", onclick: () => deleteApp(id) }, icon("trash-2"), "Delete them")))),
    joinCard(id), matesCard(id), h("details", { class: "card fold" }, h("summary", {}, h("span", { class: "grow" }, "What OneClickarr sets up for you"), icon("chevron-right")), h("div", { class: "facts" }, spec.does.map((d) => h("div", { class: "yes" }, icon("check"), h("span", {}, d))))),
    h("details", { class: "card fold" }, h("summary", {}, h("span", { class: "grow" }, "The guide"), icon("chevron-right")), guide(spec.guide, guideLink(id)), madeBy(spec))].filter(Boolean);
}
// Installed apps that can't go on without this one. As long as there are any, it can't be removed.
const users = (id) => Object.keys(desk.state.apps).filter((o) => desk.catalog.apps[id].stays_for?.includes(o) || (o !== id && (desk.catalog.apps[o].needs || []).some((oneOf) => oneOf.includes(id) && !oneOf.some((n) => n !== id && desk.state.apps[n]))));
const locked = (id) => users(id).length > 0 && `${desk.catalog.apps[id].name} can't be removed while ${names(users(id), "and")} ${users(id).length > 1 ? "are" : "is"} installed.`;
// What stops for the whole home when this app does
const ending = (id) => [desk.catalog.apps[id].ends, desk.state.care.names.on && ["adguard", "proxy"].includes(id) && `Easy addresses such as oneclickarr.${desk.state.care.names.ending} stop working. The ones with a number go on.`].filter(Boolean).join(" ");
function deleteApp(id) {
  const spec = desk.catalog.apps[id], { on, days } = desk.state.care.trash, now = h("input", { type: "checkbox", checked: !on, disabled: !on });
  sureWithPassword(`Delete ${spec.name}?`, [
    on ? `The app, its settings, its accounts and history are taken away. They wait in the trash for ${days} days, so you can bring them back on the History page.` : "This deletes the app, its settings, its accounts and history. It can't be undone.",
    ending(id), spec.loses, "Your movies, music, books, photos and downloads stay where they are."].filter(Boolean), "Delete", async (password) => {
    await send("/api/delete", { app: id, password, forever: now.checked });
    await refresh();
    location.hash = "#/";
  }, on && h("label", { class: "check" }, h("span", {}, "Delete it for good right away", h("span", { class: "hint" }, "Then nobody can bring it back.")), now));
}
function appSettings(id, spot) {
  const spec = desk.catalog.apps[id], own = desk.state.apps[id], form = optionForm(id, own);
  const save = h("button", { class: "main" }, "Save");
  save.addEventListener("click", pressed(save, async () => start("change", { app: id, ...(await form.read()) }, "Saved. The app starts again."), spot));
  const remove = async () => {
    const yes = await sure(`Remove ${spec.name}?`, `${ending(id)} Its settings are kept, so everything is back when you install it again. Your movies, music and other files stay where they are.`.trim(), "Remove");
    if (yes) { await start("remove", { app: id }); location.hash = "#/"; }
  };
  const who = h("input", { type: own.signs === "email" ? "email" : "text", value: own.signed_as || (own.signs === "email" ? own.email : own.user || desk.state.settings.user), autocapitalize: "none", spellcheck: "false", autocomplete: "off" }), word = h("input", { type: "password", autocomplete: "off" }), told = h("div", {});
  const enter = h("button", {}, "Sign in"); enter.addEventListener("click", pressed(enter, async () => { if (!word.value) throw new Error("Type the password too."); await start("login", { app: id, user: who.value, password: word.value }); word.value = ""; }, told));
  return [h("div", { class: "card" }, form.el, form.more, h("div", {}, save), spot),
    !desk.me && desk.state.owner_away?.[id] && h("div", { class: "card" }, h("h3", {}, desk.state.owner_away[id] === "word" ? `Your password does not open ${spec.name}` : `Your account in ${spec.name} is gone`), h("p", { class: "dim" }, "If you did not do this, get your usual login back. Everything else in the app stays."), h("div", {}, h("button", { class: "main", onclick: pressed(null, () => start("owner", { app: id })) }, "Give me my login back"))),
    own.signs && !desk.me && h("details", { class: "card", open: own.snags.some((s) => /login|password/i.test(s)) }, h("summary", {}, `Did you change the password in ${spec.name}?`), h("div", { class: "stack" }, h("p", { class: "dim small" }, "OneClickarr signs in there to show numbers and to connect your apps. If you changed the name or the password there, type the new one here once."), h("label", { class: "field" }, own.signs === "email" ? "E-mail address" : "Username", who), h("label", { class: "field" }, "Password", word), h("div", {}, enter), told)),
    h("div", { class: "card" }, h("div", { class: "list" },
      h("div", {}, h("div", { class: "tight grow" }, h("h3", {}, "Update"), h("p", { class: "dim small" }, own.kept ? "The last update did not work, so the older version is running. You can try again." : `Last updated ${new Date(own.updated * 1000).toLocaleDateString()}. OneClickarr saves a copy of the settings first and goes back if the new version fails.`)), h("button", { onclick: pressed(null, () => start("update", { apps: [id] })) }, "Update")),
      h("div", {}, h("div", { class: "tight grow" }, h("h3", {}, "Connect again"), h("p", { class: "dim small" }, "Repeats the automatic setup and the links to your other apps. It changes only what is missing.")), h("button", { onclick: pressed(null, () => start("connect", { app: id })) }, "Connect")),
      own.inside && h("div", {}, h("div", { class: "tight grow" }, h("h3", {}, "Address for your other apps"), h("p", { class: "dim small" }, "If another app or Nginx Proxy Manager asks where this one is, use ", h("code", {}, own.inside)))),
      h("div", {}, h("div", { class: "tight grow" }, h("h3", {}, "Remove"), h("p", { class: "dim small" }, "Takes the app away but keeps its settings for later. To get rid of everything, press the dots at the top, then Delete.")), h("button", { disabled: Boolean(locked(id)), onclick: pressed(null, remove) }, "Remove"))))].filter(Boolean);
}
function logView(id) {
  const box = h("pre", { class: "log", tabindex: 0 }, "One moment");
  const load = async () => { try { const { text } = await ask("logs", { app: id }); box.textContent = text; box.scrollTop = box.scrollHeight; } catch (e) { box.textContent = e.message; } };
  load();
  return h("div", { class: "stack" }, h("div", { class: "row wrap" }, h("p", { class: "dim grow" }, "What the app wrote down lately, newest at the bottom."), h("button", { onclick: load }, icon("refresh-cw"), "Refresh")), box);
}

// ---- Guides ----
export const MORE_GUIDES = [["help", "Getting help", "What to try first, and who to ask", "life-buoy", "#c2410c"], ["grows", "How OneClickarr grows", "What each app adds, and how they connect", "blocks", "#0f766e"], ["look", "Make it look like yours", "Colors, text size, menu, names and your own picture", "palette", "#c2348b"], ["stacks", "Stacks", "Everything for one purpose, in one press", "layers", "#7b5cc4"], ["already", "What you already have", "Your own VPN, backups, UPS, updates and names", "package-open", "#9a5b13"], ["anyapp", "Add any app", "What is not in the App store", "package-plus", "#46518c"], ["systems", "Your computer", "Linux, NAS, Windows, Mac and Raspberry Pi", "monitor", "#3a5a72"], ["signin", "Signing in", "Your two logins, one login for all, and what to do when you forgot one", "key-round", "#b07a12"], ["dns", "Encrypted DNS", "Nobody reads which websites you look up", "lock", "#1f7a4d"], ["storage", "NAS, RAID and USB disks", "Keep your movies on other drives", "server", "#3a5a72"], ["people", "Accounts for other people", "Everybody gets their own login", "users", "#8944ab"], ["family", "A page for your family", "What works, their apps, and help for a phone or TV", "smartphone", "#c4236b"], ["alerts", "Messages on your phone", "Know when something needs you", "bell", "#c4231b"], ["safety", "Safety, undo and a server in use", "Look only, Fix it, the trash and updates", "shield-check", "#248a3d"], ["names", "Easy addresses", "jellyfin.home instead of a number", "globe", "#0f766e"], ["backup", "Backups", "Copies on a USB disk, a NAS or online", "archive", "#0f766e"], ["ups", "UPS and power cuts", "Shut down safely when the power is out", "battery-charging", "#248a3d"]];
// ---- Which page ----
const comparing = (a) => { const v = chooseView(a, desk); return [v, { side: kindSide, here: v.kind }]; };
function open(fresh) { try { openPage(fresh); } catch (e) { broke(e); } }
function openPage(fresh) {
  if (!desk.state.ready) { root.replaceChildren(setupPage(async (whole) => { await refresh(true); const to = whole ? "#/" : "#/store"; if ((location.hash || "#/") === to) open(); else location.hash = to; })); view = null; return; }
  const [, page, a, b] = (location.hash || "#/").split("/");
  view?.leave?.();
  view = page === "apps" ? appsPage(a) : page === "files" ? filesPage(location.hash.split("/").slice(2)) : page === "backups" ? backupsPage() : page === "people" ? peoplePage() : page === "store" ? (a === "add" ? addPage() : storePage(a)) : page === "stacks" ? stacksPage(a) : page === "app" && desk.catalog.apps[a] ? (desk.state.apps[a] ? inApps(appPage(a, b)) : inStore("apps", appPage(a, b), { side: appSide, here: desk.catalog.apps[a].group })) : page === "app" ? storePage() : page === "other" ? inApps(otherPage(a)) : page === "bring" ? inApps(bringPage()) : page === "plugins" ? pluginsPage(a) : page === "plugin" ? pluginPage(a, b) : page === "guides" ? guidesPage(...location.hash.split("/").slice(2)) : page === "choose" ? besideStore("compare", ...comparing(a)) : page === "history" ? historyPage() : page === "space" ? spacePage() : page === "check" ? checkPage() : page === "settings" ? settingsPage(a) : statusPage();
  frame(view.main);
  if (fresh) scrollTo(0, 0);  // before a page goes to its own spot
  if (desk.state.tour) { desk.state.tour = false; tour(true); }
  view.shown?.();  // now that it has a width
}
// Whoever is here through a name that is being taken away goes on with the number
let byName = false;
function stay() {
  const { names = {}, locks = [], doors } = desk.state, here = location.hostname, now = here in names || locks.includes(here);
  if (byName && !now && doors?.numbers[0]) location.replace(`${doors.numbers[0]}/${location.hash}`);
  byName = now;
}
function draw() {
  stay();
  if (wear() && !document.querySelector("dialog[open]") && !document.activeElement?.closest?.("input, textarea, select")) return open();  // the look was changed on another device
  mark();
  view?.draw?.();
}
// Draws again what is on the page, and leaves the keyboard where it was
function redraw() {
  const focused = document.activeElement?.getAttribute?.("aria-label"), at = document.activeElement?.closest?.("#app") && focused;
  draw();
  if (at && document.activeElement === document.body) root.querySelector(`[aria-label="${CSS.escape(at)}"]`)?.focus();
}
// A page that can't be shown says so, and the menu stays, so that nobody is stuck on it
function broke(e) {
  console.error(e);
  view = null;
  frame(h("main", { class: "narrow" }, h("div", { class: "card" }, h("h2", {}, "This page can't be shown right now"), h("p", { class: "dim" }, "Your apps are not affected. Load the page again, and if it stays, send this line with your question for help."), h("code", {}, `${e.name}: ${e.message}`.slice(0, 300)), h("div", {}, h("button", { class: "main", onclick: () => location.reload() }, "Load again")))));
}
let lastPlace = "";
addEventListener("hashchange", () => { const parts = location.hash.split("/"), place = parts.slice(0, parts[1] !== "guides" ? 3 : { app: 4, plugin: 5 }[parts[2]] || 3).join("/"); open(place !== lastPlace); if (place !== lastPlace) view?.land?.(); lastPlace = place; });

function signInPage(fresh, several = false) {
  const code = h("input", { type: "text", autocomplete: "off", autocapitalize: "characters", placeholder: "XXXX-XXXX" }), word = h("input", { type: "password", autocomplete: fresh ? "new-password" : "current-password" }), spot = h("div", {});
  const button = h("button", { class: "main" }, fresh ? "Create password" : "Sign in");
  const name = several && h("input", { type: "text", autocapitalize: "none", spellcheck: "false", autocomplete: "username" });
  const form = h("form", { class: "card" }, name && h("label", { class: "field" }, "Name", h("span", { class: "hint" }, "The owner can leave this empty."), name), fresh && h("label", { class: "field" }, "Setup code", h("span", { class: "hint" }, "The installer showed it at the end."), code), h("label", { class: "field" }, fresh ? "Choose a password for OneClickarr" : "Password", fresh && h("span", { class: "hint" }, "At least 12 characters."), word), button, spot);
  form.addEventListener("submit", pressed(button, async () => { keep(await send(fresh ? "/api/create" : "/api/login", { code: code.value, password: word.value, name: name ? name.value : "" })); await enter(); }, spot));
  root.replaceChildren(h("main", { class: "narrow", style: { "max-width": "460px", "padding-top": "12vh" } }, h("div", { class: "head" }, h("img", { src: "/icon.svg", alt: "", width: 64, height: 64 }), h("h1", {}, fresh ? "Welcome to OneClickarr" : "OneClickarr"), fresh && h("p", {}, "Set up your own media server by clicking. First, choose a password for this page.")), form));
  (fresh ? code : name || word).focus();
}
async function enter() {
  const session = await send("/api/session");
  if (!session.in) return signInPage(session.new, session.several);
  desk.me = session.me; // an admin, or null for the owner
  try {
    [desk.catalog] = await Promise.all([send("/catalog.json"), load()]);
    joinMine();
  } catch (e) {
    root.replaceChildren(h("main", { class: "narrow" }, h("div", { class: "note bad" }, icon("circle-alert"), h("div", {}, e.message)), h("div", {}, h("button", { onclick: () => location.reload() }, "Try again"))));
    return;
  }
  stay();
  if (desk.state.ready) await bringOver();
  wear();
  const { start: first } = look();
  if (!location.hash && first && first !== "#/" && !window.look.plain) history.replaceState(null, "", first);
  open();
  begin(redraw, () => Boolean(root.querySelector("dialog")));
  const other = () => { if (!root.querySelector("dialog") && !document.activeElement?.closest?.("input, textarea, select")) open(); };
  const https = (now) => { tryHttps(desk.state.doors?.safe || [], other, now); tryOwn(desk.state.already?.names?.doors || [], other, now); };
  https(true);
  setInterval(https, 5000);  // it asks nothing as long as nothing is different, see secure.js
  addEventListener("focus", () => https(!httpsFor("x", desk.state.doors?.safe || [])));  // back from the page that shows how a device gets to know the server
}
enter().catch((e) => root.replaceChildren(h("main", { class: "narrow" }, h("p", { class: "bad" }, e.message))));
