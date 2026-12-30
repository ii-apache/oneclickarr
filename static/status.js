// The Status page with its widgets, which you can arrange.
import { theLine } from "/line.js";
import { link, looks, otherMenu, others, tile, web } from "/others.js";
import { ago, ask, h, icon, logo, menuButton, morph, openMenu, pressed, size, toast } from "/ui.js";
import { board } from "/board.js";
import { backupBox } from "/backup.js";
import { raidCard } from "/files.js";
import { upsCard } from "/ups.js";
import { found } from "/bring.js";
import { noticesCard } from "/notices.js";
import { computerCard } from "/keep.js";
import { already } from "/already.js";
import { broughtBoxes } from "/brings.js";
import { actions, bars, widgetRow } from "/widgets.js";
import { bell } from "/bell.js";
import { patchLine } from "/patches.js";
import { clock, liveSign } from "/live.js";
import { appsInOrder, links, setStyle, style } from "/looks.js";
import { appMenu, appUrl, desk, jobs, refresh, WORDS } from "/app.js";

const figure = (value, label) => h("div", { class: "figure" }, h("b", {}, value), h("span", {}, label));
const NS = "http://www.w3.org/2000/svg";
function ring(part, tone, value, label, keep) {
  const svg = document.createElementNS(NS, "svg"), round = 2 * Math.PI * 30;
  svg.setAttribute("viewBox", "0 0 68 68");
  svg.setAttribute("aria-hidden", "true");
  for (const fill of [null, Math.max(0.01, Math.min(1, part))]) {
    const c = document.createElementNS(NS, "circle");
    for (const [k, v] of [["cx", 34], ["cy", 34], ["r", 30]]) c.setAttribute(k, v);
    if (fill !== null) { c.setAttribute("stroke-dasharray", round); c.setAttribute("stroke-dashoffset", round * (1 - fill)); }
    svg.append(c);
  }
  return h("div", { class: "ring", style: { "--tone": !keep && part > 0.92 ? "var(--red)" : tone } }, svg, h("div", { class: "tight" }, h("b", {}, value), h("span", {}, label)));
}
function machineCard() {
  const m = desk.state.machine;
  if (!m.memory_all) return h("div", { class: "card" }, h("p", { class: "dim" }, "Reading this computer's numbers"));
  const more = [m.net_down !== undefined && ["Coming in", `${size(m.net_down)}/s`], m.net_up !== undefined && ["Going out", `${size(m.net_up)}/s`], m.heat && ["Processor heat", `${m.heat} °C`], ["Switched on for", ago(m.uptime)]].filter(Boolean);
  return h("div", { class: "card" }, h("div", { class: "row" }, h("h2", {}, "This computer")), h("div", { class: "rings" },
    m.cpu !== undefined && ring(m.cpu / 100, "#30b0ff", `${Math.round(m.cpu)}%`, "Processor"), ring(m.memory / m.memory_all, "#30d158", `${Math.round((100 * m.memory) / m.memory_all)}%`, `of ${size(m.memory_all)} memory`),
    (m.disks || []).map((d) => ring(1 - d.free / d.size, "#ff9f0a", size(d.free), `free for ${d.name.toLowerCase()}`))),
    h("div", { class: "figures", style: { "grid-template-columns": `repeat(auto-fit, minmax(120px, 1fr))` } }, more.map(([label, value]) => figure(value, label))), patchLine());
}
function numbersOf(id) {
  const own = desk.state.apps[id], numbers = (own.show || []).slice(0, 3);
  if (!numbers.length && own.memory !== undefined && id !== "vpn") numbers.push({ label: "Memory", value: size(own.memory) }, { label: "Processor", value: `${own.cpu}%` });
  if (id === "vpn" && desk.state.vpn_ip) numbers.push({ label: "Address others see", value: desk.state.vpn_ip });
  return numbers;
}
// The same numbers on the page of the app
export function figures(id) {
  const own = desk.state.apps[id], numbers = numbersOf(id), more = own.memory !== undefined && own.show?.length ? [{ label: "Memory", value: size(own.memory) }] : [];
  return own.state === "running" && !own.busy && numbers.length > 0 && h("div", { class: "card" }, h("div", { class: "figures wide" }, [...numbers, ...more].map((n) => figure(n.value, n.label))));
}
export function appTile(id, plain) {
  const spec = desk.catalog.apps[id], own = desk.state.apps[id], url = appUrl(id);
  const state = own.busy ? "busy" : own.state, word = own.busy ? "Setting up" : WORDS[own.state], numbers = plain ? [] : numbersOf(id);
  return h("div", { class: "card app" }, h("div", { class: "top" }, logo(spec),
    h("div", { class: "tight grow" }, h("h3", {}, h("span", { class: `dot ${state}`, title: word, role: "img", "aria-label": word }), h("a", { class: "over", href: url && own.state !== "stopped" ? url : `#/app/${id}`, target: url && own.state !== "stopped" ? "_blank" : null, rel: "noreferrer" }, spec.name)), h("p", { class: "dim small" }, own.state === "running" && !own.busy ? spec.tagline : word)),
    menuButton({ class: "icon above", "aria-label": `Manage ${spec.name}` }, icon("ellipsis"), () => appMenu(id))),
    numbers.length > 0 && h("div", { class: "figures", style: id === "vpn" ? { "grid-template-columns": "1fr" } : {} }, numbers.map((n) => figure(n.value, n.label))));
}
// What a monitoring app found out
const TONES = { good: "#30d158", use: "#30b0ff", warm: "#ff9f0a", bad: "var(--red)" };
function feedCard(id) {
  const spec = desk.catalog.apps[id], { feed } = desk.state.apps[id], url = appUrl(id);
  return h("div", { class: "card panel" }, h("div", { class: "row" }, logo(spec), h("div", { class: "tight grow" }, h("h3", {}, spec.name), h("p", { class: "dim small" }, feed.text)),
    url && h("a", { class: "button get", href: url, target: "_blank", rel: "noreferrer", "aria-label": `Open ${spec.name}` }, "Open"), menuButton({ class: "icon", "aria-label": `Manage ${spec.name}` }, icon("ellipsis"), () => appMenu(id))),
    feed.rings.length > 0 && h("div", { class: "rings" }, feed.rings.map((r) => ring(r.part, TONES[r.tone], r.value, r.label, true))),
    feed.show.length > 0 && h("div", { class: "figures", style: { "grid-template-columns": "repeat(auto-fit, minmax(120px, 1fr))" } }, feed.show.map((n) => figure(n.value, n.label))),
    feed.line?.values.length > 2 && bars(feed.line),
    feed.rows.length > 0 && h("div", { class: "rows" }, feed.rows.map((r) => widgetRow(id, r))),
    feed.more > 0 && h("p", { class: "dim small" }, `And ${feed.more} more in ${spec.name}.`), actions(id, feed.acts));
}
// Downloads that do not go on by themselves, from Sonarr, Radarr and Lidarr
const stuckRows = () => Object.entries(desk.state.apps).flatMap(([a, own]) => (own.state === "running" ? (own.stuck || []).map((r) => [a, r]) : []));
const stuckCard = () => h("div", { class: "card panel" }, h("div", { class: "row" }, h("h2", { class: "grow" }, "Stuck downloads")), h("p", { class: "dim small" }, "These do not go on by themselves. Press the dots to remove one and look for another."), h("div", { class: "rows brought" }, stuckRows().map(([a, r]) => widgetRow(a, r, logo(desk.catalog.apps[a])))));
// The person's devices in Tailscale
function devicesCard() {
  const all = desk.state.tailnet.devices, on = all.filter((d) => d.on).length;
  const look = (d) => ({ Mac: "monitor", Windows: "monitor", Linux: "server", iOS: "smartphone", android: "smartphone", tvOS: "tv" }[d.os] || "monitor"), known = { android: "Android", tvOS: "Apple TV", iOS: "iPhone or iPad" };
  return h("div", { class: "card panel" }, h("div", { class: "row" }, logo(desk.catalog.apps.tailscale), h("div", { class: "tight grow" }, h("h3", {}, "Your Tailscale devices"), h("p", { class: "dim small" }, all.length ? `${on} of ${all.length} online, besides this server` : "Only this server so far")), h("a", { class: "button get", href: "#/app/tailscale" }, all.length ? "Look" : "Add one")),
    all.length > 0 && h("div", { class: "rows" }, all.map((d) => h("div", { "data-key": `${d.name} ${d.whose}` }, h("span", { class: `sign${d.on ? " on" : ""}` }, icon(look(d))), h("div", { class: "tight grow" }, h("h3", {}, d.name), h("p", { class: "dim small" }, [known[d.os] || d.os, d.whose && `from ${d.whose}`].filter(Boolean).join(", "))), h("span", { class: `pill${d.on ? " good" : ""}` }, d.on ? "Online" : d.seen ? `${ago(Math.max(60, Date.now() / 1000 - d.seen))} ago` : "Offline")))));
}
// ---- A NAS ----
function nasCard(n) {
  const t = n.health, spot = h("div", {}), rooms = n.drives.filter((d) => d.size), seen = new Set(), stores = t?.volumes?.length ? t.volumes : rooms.filter((d) => { const k = `${d.size} ${d.free}`; return !seen.has(k) && seen.add(k); }).map((d) => ({ name: d.share, free: d.free, size: d.size }));
  const speed = n.drives.map((d) => d.speed).filter(Boolean).sort((a, b) => b.when - a.when)[0];
  const test = h("button", { class: "get", disabled: n.away }, "Test speed");
  test.addEventListener("click", pressed(test, async () => { test.replaceChildren(h("span", { class: "spin" })); try { await ask("drive", { what: "speed", id: n.drives[0].id }); await refresh(); } finally { test.replaceChildren("Test speed"); } }, spot));
  const show = [n.answer !== undefined && !n.away && ["Answers in", `${n.answer < 10 ? n.answer.toFixed(1) : Math.round(n.answer)} ms`], t?.net_down !== undefined && ["Coming in", `${size(t.net_down)}/s`], t?.net_up !== undefined && ["Going out", `${size(t.net_up)}/s`], t?.heat && ["Heat", `${t.heat} °C`], t?.uptime > 0 && ["Switched on for", ago(t.uptime)], speed && ["Read speed", `${size(speed.read)}/s`], speed && ["Write speed", `${size(speed.write)}/s`]].filter(Boolean);
  const rows = [...(t?.arrays || []).map((a) => ({ ...a, text: "Array" })), ...(t?.disks || []).map((d) => ({ ...d, text: [d.text, d.heat && `${d.heat} °C`].filter(Boolean).join(", ") }))];
  return h("div", { class: "card panel" }, h("div", { class: "row" }, logo({ icon: "server", color: n.away ? "#8a3b2f" : "#3a5a72" }), h("div", { class: "tight grow" }, h("h3", {}, n.name), h("p", { class: "dim small" }, n.away ? "Does not answer. Is it switched on?" : rows.some((r) => r.state === "problem") ? "A disk needs a look." : `Connected at ${n.host}`)), test),
    (t || stores.length > 0) && h("div", { class: "rings" }, t?.cpu !== undefined && ring(t.cpu / 100, "#30b0ff", `${t.cpu}%`, "Processor"), t?.memory_all && ring(t.memory / t.memory_all, "#30d158", `${Math.round((100 * t.memory) / t.memory_all)}%`, `of ${size(t.memory_all)} memory`), stores.slice(0, 4).map((v) => ring(1 - v.free / v.size, "#ff9f0a", size(v.free), stores.length > 1 ? `free on ${v.name}` : "free"))),
    show.length > 0 && h("div", { class: "figures", style: { "grid-template-columns": "repeat(auto-fit, minmax(120px, 1fr))" } }, show.map(([label, value]) => figure(value, label))),
    rows.length > 0 && h("div", { class: "rows" }, rows.map((r) => h("div", {}, h("span", { class: `dot ${r.state}` }), h("div", { class: "tight grow" }, h("h3", {}, r.name), r.text && h("p", { class: "dim small" }, r.text)), h("span", { class: `pill ${{ running: "good", problem: "bad" }[r.state] || "warn"}` }, r.word)))),
    spot, !n.away && !t && h("div", {}, h("button", { onclick: () => letTell(n) }, icon("gauge"), n.asks ? "It stopped telling more" : "Show its processor, memory and disks")));
}
function letTell(n) {
  const word = h("input", { type: "text", value: "public", autocapitalize: "none", spellcheck: "false", autocomplete: "off" }), spot = h("div", {}), go = h("button", { class: "main" }, "Connect");
  const how = (name, text) => h("details", {}, h("summary", {}, name), h("p", { class: "dim small" }, text));
  const form = h("form", { class: "stack" }, h("h2", {}, `Let ${n.name} tell more`), h("p", { class: "dim" }, "A NAS can tell how busy it is and how its disks are. The switch for that is called SNMP. Turn it on once in the settings of the NAS, then press Connect."),
    how("Synology", "Control Panel, Terminal & SNMP, tab SNMP. Tick “Enable SNMP service” and “SNMPv1, SNMPv2c service”, and type a community name."), how("QNAP", "Control Panel, Network & File Services, SNMP. Tick “Enable SNMP Service”, choose version V1/V2 and type a community name."), how("TrueNAS", "System, Services, SNMP. Press the pencil to type a community name, then switch the service on and tick “Start Automatically”."), how("Another one", "Look for SNMP in its settings, or in its app store. Unraid has it as a plugin. Pick version 2c."),
    h("label", { class: "field" }, "Community name", h("span", { class: "hint" }, "The same word as on the NAS. It only lets others look, but don't use a password of yours."), word), spot,
    h("div", { class: "row wrap" }, n.asks && h("button", { type: "button", onclick: async () => { await ask("drive", { what: "health", host: n.host, word: "" }); close(); await refresh(); } }, "Stop asking"), h("button", { type: "button", class: "end", onclick: () => close() }, "Cancel"), go));
  const box = h("dialog", { "aria-label": `Let ${n.name} tell more` }, form), close = () => { box.close(); box.remove(); };
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  form.addEventListener("submit", pressed(go, async () => { await ask("drive", { what: "health", host: n.host, word: word.value }); close(); toast("Connected"); await refresh(); }, spot));
  document.body.append(box);
  box.showModal();
}

// ---- Status page ----
const inOrder = () => appsInOrder(true);
function launcher() {
  const open = (id) => {
    const own = desk.state.apps[id], spec = desk.catalog.apps[id], url = appUrl(id), go = url && own.state !== "stopped", word = own.busy ? "Setting up" : WORDS[own.state], fine = own.state === "running" && !own.busy;
    return h("div", { class: `tile${own.state === "stopped" ? " off" : ""}`, oncontextmenu: (e) => { e.preventDefault(); openMenu(e.currentTarget, appMenu(id), { x: e.clientX, y: e.clientY }); } },
      h("a", { href: go ? url : `#/app/${id}`, target: go ? "_blank" : null, rel: "noreferrer" }, h("div", { class: "badged" }, logo(spec), h("span", { class: `dot ${own.busy ? "busy" : own.state}`, title: word, role: "img", "aria-label": word })), h("span", {}, spec.name), !fine && h("span", { class: "dim small" }, word)),
      menuButton({ class: "icon", "aria-label": `Manage ${spec.name}` }, icon("ellipsis"), () => appMenu(id)));
  };
  // Containers from before with a page of their own stand here too
  const from = (o) => { const it = looks(o), url = web(o), word = WORDS[o.state]; return h("div", { class: `tile${o.state === "stopped" ? " off" : ""}`, "data-key": o.name }, h("a", { href: url || link(o), target: url ? "_blank" : null, rel: "noreferrer" }, h("div", { class: "badged" }, logo(it), h("span", { class: `dot ${o.busy ? "busy" : o.state}`, title: word, role: "img", "aria-label": word })), h("span", {}, it.name)), menuButton({ class: "icon", "aria-label": `Manage ${it.name}` }, icon("ellipsis"), () => otherMenu(o))); };
  return h("div", { class: "card" }, h("div", { class: "row" }, h("h2", { class: "grow" }, "Your apps"), h("a", { href: "#/store" }, "Get more")), h("div", { class: "launcher" }, appsInOrder().filter((id) => !desk.catalog.apps[id].no_page).map(open), others().filter((o) => o.web || o.link).map(from), links().map((l) => h("div", { class: "tile" }, h("a", { href: l.url, target: "_blank", rel: "noreferrer", title: l.url }, h("div", { class: "badged" }, logo(l)), h("span", {}, l.name))))));
}
// Containers that OneClickarr did not make and does not look after
function othersBox() {
  const all = others();
  return h("div", { class: "card" }, h("div", { class: "row" }, h("h3", { class: "grow" }, "Also on this computer"), h("a", { href: "#/apps/others", class: "small" }, "See all")),
    h("div", { class: "facts" }, all.map((o) => h("div", { class: "other", "data-key": o.name }, h("span", { class: `dot ${{ running: "running", problem: "problem", starting: "starting" }[o.state] || ""}` }), h("a", { class: "grow", href: link(o) }, looks(o).name), h("span", { class: "dim nums" }, o.state === "stopped" ? "Stopped" : o.memory ? size(o.memory) : "")))));
}
// The person's own Gluetun, when the downloads go through it
function tunnelBox(v) {
  const word = { running: "Connected. Your downloads go through it.", problem: "Not connected. Your downloads wait.", starting: "Connecting", stopped: "Stopped. Your downloads wait." }[v.state];
  return h("div", { class: "card panel" }, h("div", { class: "row" }, logo(desk.catalog.apps.vpn), h("div", { class: "tight grow" }, h("h3", {}, h("span", { class: `dot ${v.state}` }), " ", v.name), h("p", { class: "dim small" }, word)), h("a", { class: "button icon", href: "#/settings/already/own_vpn", "aria-label": "Settings of the VPN" }, icon("ellipsis"))),
    v.ip && h("div", { class: "figures", style: { "grid-template-columns": "1fr" } }, figure(v.ip, "Address others see")));
}
function statusBoxes(again) {
  const { apps, nas, raid } = desk.state, ids = inOrder(), wide = innerWidth > 1100, side = wide ? 4 : 6, look = (i, color) => ({ icon: i, color });
  const tunnel = already().tunnel && already().vpn.find((v) => v.name === already().tunnel);
  return [
    // The only one whose length never follows what is in it: there can be no notice, or twenty
    { id: "notices", title: "Notices", w: wide ? 4 : 12, tall: (w) => (w > 7 ? 14 : 24), look: look("bell", "#1d6fd1"), text: "What runs, what needs you, and tips", off: !style().notices, wake: () => setStyle({ notices: true }), el: () => noticesCard(again) },
    (ids.some((i) => !desk.catalog.apps[i].no_page) || links().length > 0) && { id: "apps", title: "Your apps", w: 8, long: 52, look: look("layout-grid", "#5b6472"), el: launcher },
    { id: "machine", title: "This computer", w: ids.length ? 4 : wide && style().notices ? 8 : 12, long: 32, look: look("cpu", "#1d6fd1"), el: machineCard },
    ...broughtBoxes(side),
    stuckRows().length > 0 && { id: "stuck", title: "Stuck downloads", w: side, look: look("timer-off", "#a35c00"), el: stuckCard },
    desk.state.tailnet?.devices && { id: "devices", title: "Your Tailscale devices", w: side, look: desk.catalog.apps.tailscale, el: devicesCard },
    ...nas.map((n) => ({ id: `nas:${n.host}`, title: n.name, w: side, look: look("server", "#3a5a72"), el: () => nasCard(n) })),
    desk.state.backups.length + already().backups.length > 0 && { id: "backups", title: "Backups", w: side, look: look("archive", "#0f766e"), el: backupBox },
    tunnel && { id: "tunnel", title: "Your Gluetun", w: side, look: desk.catalog.apps.vpn, el: () => tunnelBox(tunnel) },
    desk.state.ups.mine && { id: "ups", title: "UPS", w: side, look: look("battery-charging", "#248a3d"), el: () => upsCard(ring, figure) },
    ...desk.state.computers.map((c) => ({ id: `pc:${c.id}`, title: c.name, w: side, look: look("monitor", "#3a5a72"), el: () => computerCard(c, ring) })),
    others().length > 0 && { id: "others", title: "Also on this computer", w: side, look: look("box", "#5b6472"), el: othersBox },
    raid.length > 0 && { id: "raid", title: "RAID", w: side, look: look("database", "#3a5a72"), el: raidCard },
    ...ids.filter((i) => apps[i].feed && (apps[i].state === "running" || (i === "vpn" && apps[i].state === "problem")) && !apps[i].busy).map((i) => ({ id: `feed:${i}`, title: desk.catalog.apps[i].name, w: side, look: desk.catalog.apps[i], extra: i === "ntfy", el: () => feedCard(i) })),
    ...ids.map((i) => ({ id: `app:${i}`, title: apps[i].feed ? `${desk.catalog.apps[i].name}, small` : desk.catalog.apps[i].name, w: 4, look: desk.catalog.apps[i], extra: true, el: () => appTile(i) })),
    ...others().map((o) => ({ id: `other:${o.name}`, title: looks(o).name, w: 4, look: looks(o), extra: true, el: () => tile(o) })),
  ].filter(Boolean);
}
export function statusPage() {
  const top = h("div", { class: "stack" }), title = h("div", { class: "head grow" }), when = h("p", { class: "dim nums when" }, liveSign(), style().clock && h("time", { class: "clock" }, clock())), b = board(() => statusBoxes(() => draw())), ring = bell();
  const main = h("main", { class: "status" }, h("div", { class: "row wrap" }, title, when, h("div", { class: "row wrap" }, ring.el, b.bar)), top, b.area);
  const draw = () => {
    const { settings, apps } = desk.state, ids = Object.keys(apps), bad = ids.filter((i) => apps[i].state === "problem").length;
    const work = desk.state.jobs.find((j) => j.state === "running"), line = theLine(), summary = line ? `${line.title}.` : work ? `${work.title}.` : !ids.length ? (desk.state.others.length ? `${desk.state.others.length} containers are on this computer.` : "No apps yet.") : bad ? `${bad} of ${ids.length} apps need a look.` : ids.every((i) => apps[i].state === "running") ? "Everything is running." : "Some apps are stopped or starting.";
    morph(title, h("div", { class: "head grow" }, h("h1", {}, settings.name), style().sum && h("p", {}, summary)));
    // Only what fills an empty page stands above the boxes. Everything else that has something to say is a small notice
    top.replaceChildren(...(ids.length || desk.state.look_only || desk.state.jobs.some((j) => ["waiting", "running"].includes(j.state)) ? [] : [h("div", { class: "card" }, h("h2", {}, "Install your first app"), h("p", { class: "dim" }, "Pick from the App store. Most apps need nothing but one press."), h("div", { class: "row wrap" }, h("a", { class: "button main", href: "#/store" }, "Open the App store"), h("a", { class: "button", href: "#/stacks" }, "Look at the stacks")))]));
    top.hidden = !top.childElementCount;
    ring.draw();
    if (b.area.isConnected) b.draw();
  };
  draw();
  return { main, draw, shown: b.draw, leave: () => { b.leave(); ring.leave(); } };
}
