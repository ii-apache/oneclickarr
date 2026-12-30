// Stacks: everything for one purpose, installed and connected with one press.
import { h, icon, logo, pressed } from "/ui.js";
import { appUrl, desk, optionForm, start } from "/app.js";
import { fitNote } from "/install.js";
import { widgetFields } from "/widgets.js";
import { otherFor } from "/others.js";
import { already } from "/already.js";

const DOWNLOAD = ["sabnzbd", "qbittorrent"], WAYS = [
  ["usenet", ["sabnzbd"], "Usenet, with SABnzbd", "Fast and private. It needs a provider, which costs a few dollars a month."],
  ["torrents", ["qbittorrent", "unpackerr"], "Torrents, with qBittorrent", "Free, but others can see your home address. Use a VPN with it."],
  ["both", ["sabnzbd", "qbittorrent", "unpackerr"], "Both", "Looks in more places, so more is found."],
  ["later", [], "Decide later", "Everything else is set up. New things arrive once you add one."]];
const spec = (a) => desk.catalog.apps[a], nameOf = (a) => spec(a).name;
// Here already: installed, or the computer's own Tailscale
const has = (a) => Boolean(desk.state.apps[a]) || (a === "vpn" && Boolean(already().tunnel)) || (a === "tailscale" && Boolean(desk.state.tailnet?.host));
const busy = (a) => desk.state.jobs.some((j) => ["running", "waiting"].includes(j.state) && j.apps.includes(a));
const fetched = (a) => { const [, n, unit] = spec(a).download.match(/([\d.]+) (MB|GB)/) || [0, 0, "MB"]; return Number(n) * (unit === "GB" ? 1000 : 1); };
export const total = (list) => { const mb = list.reduce((sum, a) => sum + fetched(a), 0); return mb >= 1000 ? `about ${(mb / 1000).toFixed(1)} GB` : `about ${Math.max(10, Math.round(mb / 10) * 10)} MB`; };
// The apps of a stack, with the one that was picked where there is a choice
const own = (s) => s.apps.map((a) => (s.swap?.[a] || [a]).find(has) || a);
const missing = (s) => [...own(s).filter((a) => !has(a)), ...(s.download && !DOWNLOAD.some(has) ? ["download"] : [])];
export const stacks = () => desk.catalog.bundles;

export function stackCard(s) {
  const left = missing(s), list = [...own(s), ...(s.download ? DOWNLOAD.filter(has) : [])], working = list.some(busy) || (!s.download ? false : DOWNLOAD.some(busy)), begun = list.some(has);
  const todo = left.length || working ? [] : list.filter((a) => desk.state.apps[a]).flatMap((a) => [...(desk.state.apps[a].snags || []).map((t) => [a, t, "settings"]), ...(desk.state.apps[a].todo || []).map((t) => [a, t, "guide"])]);
  const chip = (a) => h("a", { class: `member${has(a) ? " have" : ""}`, href: `#/app/${a}`, title: spec(a).tagline }, logo(spec(a)), h("span", { class: "tight" }, h("b", {}, nameOf(a)), h("span", { class: "dim small" }, spec(a).tagline)), busy(a) ? h("span", { class: "spin" }) : has(a) && icon("check"));
  return h("section", { class: "feature", id: `at-${s.id}`, style: { "--tone": s.color } }, h("div", { class: "row" }, h("div", { class: "head grow" }, h("h2", {}, s.name), h("p", {}, s.text))),
    h("div", { class: "members" }, list.map(chip), s.download && !DOWNLOAD.some(has) && h("div", { class: "member" }, logo({ icon: "download", color: "#b8860b" }), h("span", { class: "tight" }, h("b", {}, "Downloads"), h("span", { class: "dim small" }, "SABnzbd, qBittorrent or both")))),
    todo.length > 0 && h("div", { class: "note" }, icon("list-checks"), h("div", { class: "tight" }, h("b", {}, "Left for you"), todo.map(([a, t, to]) => h("a", { class: "small", href: `#/app/${a}/${to}` }, `${nameOf(a)}: ${t}`)))),
    h("div", { class: "row wrap" }, working ? h("span", { class: "button", role: "status" }, h("span", { class: "spin" }), "Being set up") : left.length ? h("button", { class: "main", onclick: () => stackDialog(s) }, begun ? "Add what is missing" : "Install") : h("span", { class: "row dim" }, icon("check"), "You have all of it"),
      !left.length && !working && s.open.filter((a) => desk.state.apps[a] && appUrl(a)).slice(0, 2).map((a) => h("a", { class: "button", href: appUrl(a), target: "_blank", rel: "noreferrer" }, `Open ${nameOf(a)}`)),
      !working && left.length === 0 && s.extras.some((x) => possible(s, x, own(s))) && h("button", { onclick: () => stackDialog(s) }, "Add extras")));
}
// Extras are apps, or a plugin written as app/plugin
const possible = (s, x, chosen) => {
  const [a, plugin] = x.split("/");
  if (plugin) return (chosen.includes(a) || has(a)) && !desk.state.apps[a]?.there && !desk.state.apps[a]?.[plugin];
  return !has(a) && (spec(a).needs || []).every((oneOf) => oneOf.some((o) => chosen.includes(o) || has(o)));
};
const pluginOf = (x) => { const [a, id] = x.split("/"); return spec(a).plugins.list.find((p) => p.id === id); };

export function stackDialog(s) {
  const picked = Object.fromEntries(s.apps.map((a) => [a, (s.swap?.[a] || [a]).find(has) || a])), off = new Set(), extras = new Set(), forms = {}, twice = s.apps.filter((a) => !has(picked[a]) && otherFor(picked[a]));
  const kept = {}, note = fitNote();
  let widgets = null, way = "usenet", tunnel = null; // null: what fits the way of downloading
  for (const a of twice) off.add(a);
  const form = (a) => (forms[a] ||= optionForm(a)), choice = s.download && !DOWNLOAD.some(has), body = h("div", { class: "stack" }), spot = h("div", {}), go = h("button", { class: "main" }), sum = h("p", { class: "dim small" });
  const needsVpn = () => choice && way !== "later" && !has("vpn"), vpnOn = () => needsVpn() && (tunnel ?? way !== "usenet");
  const chosen = () => [...new Set([...(vpnOn() ? ["vpn"] : []), ...s.apps.filter((a) => !off.has(a)).map((a) => picked[a]), ...(choice ? WAYS.find(([w]) => w === way)[1] : []), ...[...extras].filter((x) => !x.includes("/"))])].filter((a) => !has(a));
  // What another app in the list can't do without stays ticked
  const held = (a) => chosen().some((o) => o !== a && (spec(o).needs || []).some((oneOf) => oneOf.includes(a) && !oneOf.some((n) => n !== a && (has(n) || chosen().includes(n)))));
  const pick = (type, name, on, look, title, text, change, more = {}) => h("label", { class: "pick" }, h("input", { type, name, class: type === "checkbox" ? "tick" : null, checked: on, onchange: change, ...more }), look, h("span", { class: "tight grow" }, h("b", {}, title), h("span", { class: "dim small" }, text)));
  const box = h("dialog", { class: "wide", "aria-label": s.name }), close = () => { box.close(); box.remove(); };
  const draw = () => {
    const at = box.scrollTop, focus = [...body.querySelectorAll("input, summary")].indexOf(document.activeElement), name = document.activeElement?.closest?.(".pick, .check, summary")?.textContent, now = chosen().concat(own(s).filter(has)), swaps = s.apps.filter((a) => s.swap?.[a] && !has(picked[a]) && !off.has(a)), can = s.extras.filter((x) => possible(s, x, now));
    for (const x of extras) if (!can.includes(x)) extras.delete(x);
    const list = chosen();
    widgets = widgetFields(kept)(list);
    const adv = list.filter((a) => !["vpn", "sabnzbd"].includes(a) && spec(a).options?.length);
    body.replaceChildren(...[
      h("p", { class: "dim" }, `${s.text} The apps get your login, and the ones that need each other are connected${s.apps.some((a) => has(picked[a])) ? ", also with what you have" : ""}.`),
      swaps.map((a) => h("div", { class: "field" }, h("span", {}, s.ask), h("div", { class: "picks", role: "radiogroup", "aria-label": s.ask }, s.swap[a].map((o, n) => pick("radio", `swap-${a}`, picked[a] === o, logo(spec(o)), nameOf(o), n ? { plex: "Well known, but it needs an account at Plex", emby: "Much like Jellyfin. Some functions cost money" }[o] || spec(o).tagline : "Free, without any account. The best start", () => { picked[a] = o; draw(); }))))),
      choice && h("div", { class: "field" }, h("span", {}, "How do you want to download?"), h("div", { class: "picks", role: "radiogroup", "aria-label": "How do you want to download?" }, WAYS.map(([id, apps, title, text]) => pick("radio", "way", way === id, apps.length ? logo(spec(apps[0])) : logo({ icon: "hourglass", color: "#5b6472" }), title, text, () => { way = id; draw(); })))),
      needsVpn() && h("div", { class: "field" }, h("label", { class: "check" }, h("span", {}, "Send downloads through a VPN", h("span", { class: "hint" }, way === "usenet" ? "Not a must, because Usenet is encrypted already." : "Hides your home address. If the VPN drops, the downloads stop.")), h("input", { type: "checkbox", checked: vpnOn(), onchange: (e) => { tunnel = e.target.checked; draw(); } })),
        vpnOn() && [form("vpn").el, h("p", { class: "dim small" }, h("a", { href: "#/guides/app/vpn", target: "_blank" }, "Where do I find this file?"), " No VPN yet? ", h("a", { href: "#/choose/vpn", target: "_blank" }, "Compare VPNs"))]),
      list.includes("sabnzbd") && h("details", { open: forms.sabnzbd?.seen }, h("summary", { onclick: () => { form("sabnzbd").seen = !form("sabnzbd").seen; } }, "Your Usenet provider, if you have one"), h("div", { class: "stack" }, form("sabnzbd").el, h("p", { class: "dim small" }, "You can also add it later. ", h("a", { href: "#/choose/usenet", target: "_blank" }, "Compare providers")))),
      can.length > 0 && h("details", { open: body.more }, h("summary", { onclick: () => { body.more = !body.more; } }, `Nice to have${extras.size ? ` (${extras.size} picked)` : ""}`), h("div", { class: "picks" }, can.map((x) => { const p = x.includes("/") ? pluginOf(x) : spec(x); return pick("checkbox", null, extras.has(x), logo(p), p.name, p.tagline, () => { if (!extras.delete(x)) extras.add(x); draw(); }); }))),
      h("details", { open: body.list }, h("summary", { onclick: () => { body.list = !body.list; } }, `What will be installed (${list.length})`), h("div", { class: "picks" }, s.apps.map((a) => { const o = picked[a], here = has(o), there = !here && otherFor(o); return pick("checkbox", null, here || !off.has(a), logo(spec(o)), nameOf(o), here ? "You have it already. It is connected to the new ones" : there ? `It runs on this computer already, as ${there.name}. Bring it in on the Apps page` : spec(o).tagline, () => { if (!off.delete(a)) off.add(a); draw(); }, { disabled: here || held(o) }); }))),
      widgets.el, note.el,
      adv.length > 0 && h("details", { open: body.adv }, h("summary", { onclick: () => { body.adv = !body.adv; } }, "More settings"), h("div", { class: "stack" }, h("p", { class: "dim small" }, "You can leave all of this as it is, and change it later."), adv.map((a) => h("div", { class: "stack" }, h("h3", {}, nameOf(a)), form(a).el, form(a).more)))),
    ].flat().filter(Boolean));
    box.scrollTop = at;
    if (focus >= 0) [...body.querySelectorAll(".pick, .check, summary")].filter((x) => x.textContent === name).map((x) => x.querySelector("input") || x)[0]?.focus({ preventScroll: true });
    note.draw(list);
    const n = list.length, plus = [...extras].some((x) => x.includes("/"));
    sum.replaceChildren(n ? `${n === 1 ? "1 app" : `${n} apps`}, ${total(list)} to download` : plus ? "Only the extra is added." : "Nothing is picked.");
    go.replaceChildren(n > 1 ? `Install ${n} apps` : n ? `Install ${nameOf(list[0])}` : "Add"); go.disabled = !n && !plus;
  };
  const work = pressed(go, async () => {
    const apps = chosen(), more = {};
    for (const a of apps) {
      more[a] = await form(a).read();
      if (more[a].port === null) delete more[a].port;
      if (spec(a).vpn && !has("vpn")) more[a].vpn = vpnOn();
    }
    if (vpnOn() && !more.vpn.options.file) throw new Error("Pick the WireGuard file of your VPN, or switch the VPN off here. You can add one later.");
    await start("install", { apps, more, stack: s.name, widgets: widgets.read(), plugins: [...extras].filter((x) => x.includes("/")) });
    close();
    scrollTo({ top: 0, behavior: "smooth" });  // where the work shows
  }, spot);
  box.append(h("form", { class: "stack", onsubmit: (e) => work(e) }, h("div", { class: "row" }, logo(s), h("h2", { class: "grow" }, s.name)), body, h("div", { class: "foot" }, spot, h("div", { class: "row" }, sum, h("button", { type: "button", class: "end", onclick: close }, "Cancel"), go))));
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  draw();
  document.body.append(box);
  box.showModal();
}

export const stackLinks = (list) => h("div", { class: "teasers" }, list.map((s) => h("a", { class: "card", href: `#/stacks/${s.id}` }, logo(s), h("span", { class: "tight" }, h("b", {}, s.name), h("span", { class: "dim small" }, missing(s).length ? `${missing(s).length} ${missing(s).length > 1 ? "apps" : "app"} in one press` : "You have all of it")))));
// On the first page of the App store
export function stackTeaser() {
  const open = stacks().filter((s) => missing(s).length).slice(0, 4);
  return open.length > 0 && stackLinks(open);
}
