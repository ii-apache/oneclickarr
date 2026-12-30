// The App store: tabs on top, the categories on the left, everything next to them. And the Apps page, with your apps on the left.
import { addTeaser } from "/mine.js";
import { back, h, icon, logo, tabs } from "/ui.js";
import { desk, hasPlugins, installButton, jobs, lockOf, pluginButton, WORDS } from "/app.js";
import { matches, things } from "/find.js";
import { fitOf, lookAtFits } from "/install.js";
import { stackCard, stacks, stackTeaser } from "/stacks.js";
import { missing } from "/able.js";
import { appTile } from "/status.js";
import { already } from "/already.js";
import { found } from "/bring.js";
import { haveAlready } from "/notices.js";
import { othersList, othersSection } from "/others.js";
import { isSet } from "/parts.js";

const GROUP = { watch: ["tv", "#7b5cc4"], read: ["book-marked", "#c07a3a"], collect: ["inbox", "#1d6fd1"], download: ["download", "#b8860b"], files: ["image", "#c4236b"], home: ["shield-check", "#0f766e"], care: ["activity", "#248a3d"], plugins: ["puzzle", "#7a4fc2"], mine: ["package-plus", "#46518c"] };
const KINDS = { vpn: "VPNs", usenet: "Usenet providers", indexer: "Indexers" };
export const groupLook = (g) => ({ icon: GROUP[g.id][0], color: GROUP[g.id][1] });
const SHORT = { watch: "Movies and music", read: "Books and comics", collect: "Request and collect", files: "Photos and files", home: "Network and privacy", care: "Watch the server", plugins: "Helpers for apps", mine: "Added by you" };
export const groupName = (g) => SHORT[g.id] || g.name;
const spec = (id) => desk.catalog.apps[id], own = (id) => desk.state.apps[id];

// ---- Which apps work together ----
// {app: state} for every app this one can be linked to. ok, later and snag were found out while linking; null: not known
export function links(id) {
  const out = new Map(), rank = { snag: 3, later: 2, ok: 1 };
  for (const [a, b, why] of desk.catalog.links) {
    if (a !== id && b !== id) continue;
    const other = a === id ? b : a, state = !own(a) || !own(b) ? undefined : why === "lock" ? (lockOf(a) ? "ok" : "later") : desk.state.links[`${a} ${b}`], had = out.get(other);
    if (state === "other") { if (!had) out.set(other, { why, state: "other" }); continue; }
    if (!had || (rank[state] || 0) > (rank[had.state] || 0)) out.set(other, { why: had?.why || why, state });
  }
  return [...out].filter(([o, l]) => l.state !== "other" && !(o === "tailscale" && !own(o) && desk.state.tailnet));
}
const listed = (list) => list.join(", ").replace(/, ([^,]*)$/, " and $1");
// On the page of an app: the apps it is linked to, as a row of chips. What each link is for is one press away
export function matesCard(id) {
  const mine = Boolean(own(id)), all = links(id), here = all.filter(([o]) => own(o)), others = all.filter(([o]) => !own(o));
  if (!all.length) return null;
  const chip = ([o, l]) => h("a", { class: `chip${l.state === "snag" ? " bad" : ""}`, href: `#/app/${o}`, title: desk.catalog.features.why[l.why] }, logo(spec(o)), spec(o).name, !mine ? null : l.state === "ok" ? h("span", { class: "good", role: "img", "aria-label": "Connected" }, icon("check")) : l.state === "snag" ? h("span", { class: "bad", role: "img", "aria-label": "Did not work" }, icon("circle-alert")) : null);
  const row = ([o, l]) => h("a", { href: `#/app/${o}` }, logo(spec(o)), h("div", { class: "tight grow" }, h("h3", {}, spec(o).name), h("p", { class: "dim small" }, desk.catalog.features.why[l.why])), !own(o) ? h("span", { class: "dim small end" }, "Not installed") : !mine ? null : l.state === "ok" ? h("span", { class: "pill good" }, "Connected") : l.state === "later" ? h("span", { class: "pill" }, "Goes on by itself later") : l.state === "snag" ? h("span", { class: "pill bad" }, "Did not work") : null);
  return h("div", { class: "card", id: "together" }, h("h2", {}, mine ? here.length ? "Connected to" : "Can connect to" : here.length ? "Connects by itself to" : "Works together with"), h("div", { class: "chiprow" }, (here.length ? here : others).map(chip)),
    h("details", {}, h("summary", {}, here.length && others.length ? `What each one is for, and ${others.length} more` : "What each one is for"), h("div", { class: "list" }, here.map(row), others.map(row))));
}

// ---- The App store: one bar on top, the categories of the open tab on the left ----
const TABS = [["apps", "Apps", "#/store"], ["stacks", "Stacks", "#/stacks"], ["plugins", "Plugins", "#/plugins"], ["compare", "Compare", "#/choose"]];
let words = "", came = null;  // came: where somebody was in a list when they opened one of its apps
const calm = () => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");
const slim = () => matchMedia("(max-width: 1079px)").matches;
// side(): [{ id, to, look, name, count, jump }]. jump: it is on this page, so the page glides there. body(): what is on the page
function shop(tab, { side, body, here, extra }) {
  const nav = h("nav", { class: "cats", "aria-label": "Categories" }), pane = h("div", { class: "pane" }), work = h("div", { class: "stack" });
  const box = h("input", { type: "search", value: words, placeholder: "Search the App store", "aria-label": "Search the App store", oninput: () => { words = box.value; draw(); scrollTo(0, 0); } });
  const main = h("main", { class: "shop" }, h("div", { class: "shopbar" }, h("h1", {}, "App store"), tabs("App store", TABS.find(([t]) => t === tab)[2], TABS.map(([, name, to]) => [to, name])), h("div", { class: "seekbox" }, icon("search"), box)), h("div", { class: "cats-side" }, nav, extra), pane);
  let at = here, was = "", gliding = 0;
  const spot = (id) => document.getElementById(`at-${id}`);
  const glide = (id, how) => { const el = spot(id); if (el) { at = id; gliding = Date.now() + (how === "auto" ? 100 : 900); el.scrollIntoView({ block: "start", behavior: how }); mark(); } };
  const mark = () => { for (const a of nav.children) { const on = !words.trim() && a.dataset.id === at; if (on === a.hasAttribute("aria-current")) continue; if (on) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current"); if (on && slim()) nav.scrollTo({ left: a.offsetLeft - 18, behavior: calm() }); else if (on) a.scrollIntoView({ block: "nearest" }); } };
  const press = (e, i) => { if (e.ctrlKey || e.metaKey || e.shiftKey || e.button) return; e.preventDefault(); if (words.trim()) { words = box.value = ""; draw(); } if (location.hash !== i.to) history.replaceState(null, "", i.to); glide(i.id, calm()); };
  const draw = () => {
    const list = side(), look = JSON.stringify(list), searching = Boolean(words.trim());
    if (look !== was) { was = look; nav.replaceChildren(...list.map((i) => h("a", { href: i.to, "data-id": i.id, onclick: i.jump ? (e) => press(e, i) : null }, logo(i.look), h("span", { class: "grow" }, i.name), i.count !== undefined && h("span", { class: "dim small nums" }, i.count)))); }
    const focus = pane.contains(document.activeElement) && document.activeElement.getAttribute("aria-label"), open = [...pane.querySelectorAll("details[open]")].map((d) => d.dataset.id).filter(Boolean);
    pane.replaceChildren(...[searching ? searched(words.trim()) : body()].flat(3).filter(Boolean));
    for (const id of open) pane.querySelector(`details[data-id="${id}"]`)?.setAttribute("open", "");
    if (focus) pane.querySelector(`[aria-label="${CSS.escape(focus)}"]`)?.focus({ preventScroll: true });
    mark();
  };
  // The category that is being looked at is marked on the left
  const watch = () => {
    if (Date.now() < gliding || words.trim()) return;
    const all = side().filter((i) => i.jump && spot(i.id)), end = innerHeight + scrollY >= document.documentElement.scrollHeight - 4, seen = all.filter((i) => spot(i.id).getBoundingClientRect().top < 200);
    const now = end && all.length ? all.at(-1) : seen.at(-1) || all[0];
    if (now && now.id !== at) { at = now.id; mark(); }
  };
  draw();
  addEventListener("scroll", watch, { passive: true });
  const go = () => { if (came?.to === location.hash) { scrollTo(0, came.y); came = null; watch(); } else if (here && !words.trim() && side()[0]?.id !== here) glide(here, "auto"); };
  return { main, pane, draw, land: go, shown: go, leave: () => removeEventListener("scroll", watch) };
}
// Leaving a list for one of its apps: the way back ends at the same place
let kept = null;
addEventListener("click", (e) => { if (e.target.closest?.("main.shop .pane a[href^='#/']")) kept = { to: location.hash || "#/", y: scrollY }; }, true);
addEventListener("hashchange", () => {
  const page = location.hash.split("/")[1];
  came = kept && location.hash === kept.to ? kept : null;
  if (came || !["app", "plugin", "guides"].includes(page)) kept = null;
  if (!["app", "plugin", "plugins", "store", "stacks", "choose"].includes(page)) words = "";
});

// ---- Search in the store ----
function searched(text) {
  const all = matches(things().filter((t) => ["App store", "Your apps", "Plugins", "Stacks"].includes(t.kind)), text), of = (...kinds) => all.filter((t) => kinds.includes(t.kind));
  const apps = of("App store", "Your apps").map((t) => t.app || t.look.id), packs = of("Stacks").map((t) => t.stack), plugins = of("Plugins").slice(0, 12), parts = [...desk.catalog.features.parts, ...desk.catalog.features.adds].filter((f) => text.toLowerCase().split(/\s+/).every((w) => `${f.name} ${f.text}`.toLowerCase().includes(w))).slice(0, 4);
  if (!apps.length && !packs.length && !plugins.length && !parts.length) return [h("div", { class: "card empty" }, icon("search"), h("h3", {}, `Nothing found for “${text}”`), h("p", { class: "dim" }, "Try another word, such as movies, photos or books.")), addTeaser(text)];
  return [...jobs(), apps.length > 0 && h("section", {}, h("h2", {}, "Apps"), tiles(apps)), packs.length > 0 && h("section", {}, h("h2", {}, "Stacks"), h("div", { class: "features stacks" }, packs.map(stackCard))),
    plugins.length > 0 && h("section", {}, h("h2", {}, "Plugins"), h("div", { class: "tiles" }, plugins.map((t) => { const [, , app, id] = t.to.split("/"), p = spec(app).plugins.list.find((x) => x.id === id); return h("div", { class: "app" }, h("div", { class: "top" }, logo(p), h("div", { class: "tight grow" }, h("h3", {}, h("a", { class: "over", href: t.to }, p.name)), h("p", { class: "dim small" }, `For ${spec(app).name}`)), pluginButton(app, p))); }))),
    parts.length > 0 && h("section", {}, h("h2", {}, "In OneClickarr"), h("div", { class: "tiles" }, parts.map((f) => h("div", { class: "app" }, h("div", { class: "top" }, logo(f), h("div", { class: "tight grow" }, h("h3", {}, h("a", { class: "over", href: "#/store/features" }, f.name)), h("p", { class: "dim small" }, f.text))))))) ];
}

// ---- Apps ----
const storeGroups = () => desk.catalog.groups.map((g) => ({ ...g, apps: g.apps.filter((a) => !spec(a).unlisted) })).filter((g) => g.apps.length);  // some are only looked after when they are here already
const hiding = { get: () => { try { return localStorage.getItem("hide-mine") === "1"; } catch { return false; } }, set: (on) => { try { localStorage.setItem("hide-mine", on ? "1" : ""); } catch { /* private window */ } } };
// One app: what it is, and the button. why: a reason in place of the line that says what it is
export const storeRow = (id, why) => { const s = spec(id), heavy = !own(id) && fitOf(id), no = !own(id) && missing(id); return h("div", { class: "app" }, h("div", { class: "top" }, logo(s), h("div", { class: "tight grow" }, h("h3", {}, h("a", { class: "over", href: `#/app/${id}` }, s.name)), h("p", { class: "dim small" }, why || s.tagline), no ? h("p", { class: "heavy warn" }, icon("circle-alert"), "Does not work on this computer") : heavy && heavy.level !== "ok" && h("p", { class: `heavy ${heavy.level}` }, icon("circle-alert"), heavy.short)), installButton(id))); };
const tiles = (ids) => h("div", { class: "tiles" }, ids.map((x) => (Array.isArray(x) ? storeRow(...x) : storeRow(x))));

// What goes with the apps that are here. At the start: a few to begin with
export function suggestions() {
  const mine = Object.keys(desk.state.apps);
  if (!mine.length) return [...new Set(desk.catalog.suggestions.flatMap((s) => s.apps))].slice(0, 6).map((a) => [a]);
  const have = (a) => own(a) || (a === "vpn" && already().tunnel) || (a === "tailscale" && desk.state.tailnet?.host);
  return desk.catalog.goes.filter((g) => spec(g.app) && !have(g.app) && !(desk.state.others || []).some((o) => o.app === g.app) && fitOf(g.app)?.level !== "bad" && !missing(g.app) && !(g.not || []).some(have))
    .map((g) => [g, g.with.filter(own)]).filter(([g, w]) => w.length >= (g.least || 1)).map(([g, w]) => [g.app, `${g.text}. Goes with ${listed(w.slice(0, 3).map((a) => spec(a).name))}`]);
}
const ABOUT = { mine: "Not from the App store. You added these yourself.", watch: "A player on every screen in the house, with your own files.", read: "Read and listen on any device, and go on where you stopped.", collect: "Say what you want. These find it, name it and put it in the right folder.", download: "One of them is enough to start. Both can go through a VPN.", files: "Your own photos, files and games, in your own house.", home: "Reach your server from outside, and keep what you do private.", care: "They watch your server and tell you when something needs you.", plugins: "Small apps that make another app better. Each needs one you have." };
let every = false;
export function storePage(which) {
  const parts = which === "features", hide = h("input", { type: "checkbox", checked: hiding.get(), onchange: () => { hiding.set(hide.checked); page.draw(); } });
  const seen = (g) => g.apps.filter((a) => !hide.checked || !own(a));
  const side = () => [...(suggestions().length ? [{ id: "suggested", to: "#/store", look: { icon: "sparkles", color: "#1d6fd1" }, name: "Suggested", jump: !parts }] : []),
    ...storeGroups().filter((g) => seen(g).length).map((g) => ({ id: g.id, to: `#/store/${g.id}`, look: groupLook(g), name: groupName(g), count: seen(g).length, jump: !parts })), { id: "features", to: "#/store/features", look: { icon: "blocks", color: "#0f766e" }, name: "More for OneClickarr" }];
  const body = () => {
    if (parts) return features();
    const ideas = suggestions(), fresh = !Object.keys(desk.state.apps).length;
    return [...jobs(), haveAlready(), ideas.length > 0 && h("section", { id: "at-suggested" }, h("div", { class: "tight" }, h("h2", {}, fresh ? "Good to start with" : "Suggested for you"), h("p", { class: "dim" }, fresh ? "Nothing is installed until you press Install. Each app is then set up and connected for you." : "What goes well with the apps you have.")), fresh && stackTeaser(), tiles(every ? ideas : ideas.slice(0, 6)), ideas.length > 6 && h("div", {}, h("button", { onclick: () => { every = !every; page.draw(); } }, every ? "Show fewer" : `Show all ${ideas.length}`))),
      ...storeGroups().filter((g) => seen(g).length).map((g) => h("section", { id: `at-${g.id}` }, h("div", { class: "tight" }, h("h2", {}, groupName(g)), h("p", { class: "dim" }, ABOUT[g.id])), tiles(seen(g)))), addTeaser()];
  };
  const page = shop("apps", { side, body, here: parts ? "features" : storeGroups().some((g) => g.id === which) ? which : "suggested", extra: !parts && Object.keys(desk.state.apps).length > 0 && h("label", { class: "check hidemine" }, h("span", {}, "Hide what I have"), hide) });
  lookAtFits().then(() => page.draw()).catch(() => {});
  return page;
}
const place = (f) => (f.to === "#/" ? "On your Status page" : "Open");
// What can be added to OneClickarr itself: parts with a container of their own, and what apps bring along
function features() {
  const { parts, adds: all } = desk.catalog.features;
  const bringer = (f) => f.by.filter(own), theirs = { tunnel: already().tunnel && "your own Gluetun", far: desk.state.tailnet?.host && "the Tailscale of this computer" }, rest = all.filter((f) => !bringer(f).length && !theirs[f.id]), have = all.filter((f) => bringer(f).length || theirs[f.id]);
  const from = (f) => h("div", { class: "row wrap from above" }, h("span", { class: "dim small" }, "Comes with"), f.by.slice(0, 4).map((a) => h("a", { class: "button small", href: `#/app/${a}` }, logo(spec(a)), spec(a).name)), f.by.length > 4 && h("span", { class: "dim small" }, `and ${f.by.length - 4} more`));
  const part = (p) => {
    const is = isSet(p.id), word = is ? "Open" : "Set up";
    return h("div", { class: "app" }, h("div", { class: "top" }, logo(p), h("div", { class: "tight grow" }, h("h3", { class: "setup" }, h("a", { class: "over", href: p.to }, p.name), is?.done && h("span", { class: "isset", role: "img", "aria-label": "Set up" }, icon("circle-check"))), h("p", { class: "dim small" }, p.text),
      is ? h("p", { class: `brings${is.warn ? " warn" : is.done ? " good" : ""}` }, icon(is.warn ? "circle-alert" : is.done ? "check" : "info"), h("span", {}, `${is.text.replace(/\.$/, "")}.`)) : h("p", { class: "dim small" }, p.with)), h("a", { class: "button get above", href: p.to, "aria-label": `${word} ${p.name}` }, word)));
  };
  const line = (f, end) => h("div", { class: "app" }, h("div", { class: "top" }, logo(f), h("div", { class: "tight grow" }, h("h3", {}, f.name), h("p", { class: "dim small" }, f.text), end)));
  return [h("div", { class: "head" }, h("h1", {}, "More for OneClickarr"), h("p", {}, "OneClickarr starts small, so it leaves your server to your apps. It learns new things from the apps you add.")),
    h("section", {}, h("h2", {}, "Parts of OneClickarr"), h("div", { class: "card applist" }, parts.map(part))),
    rest.length > 0 && h("section", {}, h("div", { class: "tight" }, h("h2", {}, "Comes with an app"), h("p", { class: "dim" }, "Install one of the apps, and it is there.")), h("div", { class: "card applist" }, rest.map((f) => line(f, from(f))))),
    have.length > 0 && h("section", {}, h("h2", {}, "You have these"), h("div", { class: "card applist" }, have.map((f) => h("div", { class: "app" }, h("div", { class: "top" }, logo(f), h("div", { class: "tight grow" }, h("h3", {}, h("a", { class: "over", href: f.to }, f.name)), h("p", { class: "dim small" }, f.text), h("p", { class: "brings" }, icon("check"), `From ${theirs[f.id] && !bringer(f).length ? theirs[f.id] : bringer(f).map((a) => spec(a).name).join(", ").replace(/, ([^,]*)$/, " and $1")}`)), h("span", { class: "dim small only-wide" }, place(f))))))),
  ].filter(Boolean);
}

// ---- Stacks ----
export function stacksPage(first) {
  return shop("stacks", { here: stacks().some((s) => s.id === first) ? first : stacks()[0].id, side: () => stacks().map((s) => ({ id: s.id, to: `#/stacks/${s.id}`, look: s, name: s.name, jump: true })),
    body: () => [...jobs(), h("p", { class: "dim lead-in" }, "One press installs everything for one purpose, with one login, and connects the apps that need each other."), h("div", { class: "features stacks" }, stacks().map(stackCard))] });
}

// ---- Plugins and Compare: their own pages, with the same bar and side ----
export function besideStore(tab, view, { side, here }) {
  const page = shop(tab, { side, here, body: () => [...jobs(), ...view.rows()] });
  return { ...page, draw: () => (view.draw ? view.draw(page.draw) : page.draw()), leave: () => { page.leave(); view.leave?.(); } };
}
export const pluginSides = () => { const all = storeGroups().flatMap((g) => g.apps).filter(hasPlugins); return [...all.filter(own), ...all.filter((a) => !own(a))]; };
export const pluginSide = (jump) => pluginSides().map((a) => ({ id: a, to: `#/plugins/${a}`, look: spec(a), name: spec(a).name, count: own(a) ? undefined : "Not installed", jump }));
export const kindSide = () => desk.catalog.choose.kinds.map((k) => ({ id: k.id, to: `#/choose/${k.id}`, look: { vpn: { icon: "shield-check", color: "#248a3d" }, usenet: { icon: "download", color: "#b8860b" }, indexer: { icon: "search", color: "#7b5cc4" } }[k.id] || { icon: "scale", color: "#0f766e" }, name: KINDS[k.id] || k.name }));
// A page of its own in the store, such as one app: the bar and the categories stay
export function inStore(tab, view, { side, here }) {
  const own_ = [...view.main.childNodes], page = shop(tab, { side, here, body: () => own_ });
  const draw = () => { if (!words.trim()) view.draw?.(); else page.draw(); };
  return { ...page, draw, land: null, shown: () => view.shown?.(), leave: () => { page.leave(); view.leave?.(); } };
}
export const appSide = () => storeGroups().map((g) => ({ id: g.id, to: `#/store/${g.id}`, look: groupLook(g), name: groupName(g), count: g.apps.length }));

// ---- The Apps page: your apps on the left ----
let typed = "", scrolled = { apps: 0 };
const now = () => location.hash || "#/";
const entry = (to, look, name, more, on, first) => h("a", { href: to, class: first ? "first" : null, "aria-current": on ? "page" : null }, logo(look), h("span", { class: "grow" }, name), more, icon("chevron-right"));
function sidePage(kind, title, { list, search, picked, body, tools }) {
  const toc = h("nav", { class: "toc", "aria-label": title, onscroll: () => { if (!typed.trim()) scrolled[kind] = toc.scrollTop; } });
  const box = h("input", { type: "search", value: typed, placeholder: search[0], "aria-label": search[0], oninput: () => { typed = box.value; draw(); toc.scrollTop = 0; }, onkeydown: (e) => { if (e.key === "Enter" && typed.trim()) toc.querySelector("a")?.click(); } });
  const pane = h("div", { class: "pane" }, body), main = h("main", { class: `panes books mine${picked ? " picked" : ""}` }, h("div", { class: "pane-list" }, h("h1", {}, title), box, tools, toc), pane);
  let last = "";
  const draw = () => {
    const words = typed.trim(), keep = toc.scrollTop, rows = (words ? search[1](words) : list()).flat(3).filter(Boolean), look = rows.map((r) => r.outerHTML).join("");
    if (look === last) return;  // nothing changed, so a press or a focus here is not disturbed
    last = look;
    toc.replaceChildren(...rows);
    toc.scrollTop = keep;
  };
  draw();
  return { main, pane, draw, shown: () => { toc.scrollTop = scrolled[kind]; const at = toc.querySelector("[aria-current]"), a = at?.getBoundingClientRect(), t = toc.getBoundingClientRect(); if (a && t.height && (a.bottom > t.bottom - 40 || a.top < t.top)) toc.scrollTop += a.top - t.top - t.height / 3; } };
}
const hits = (rows, none) => (rows.length ? h("div", { class: "found" }, rows) : h("p", { class: "dim" }, none));
const hit = (to, look, name, text, end) => h("a", { href: to, "aria-current": now() === to ? "page" : null }, logo(look), h("span", { class: "tight grow" }, h("b", {}, name), h("span", { class: "dim small" }, text)), end);

// Puts a page that was made on its own next to the list
function beside(view, page) {
  const { main } = view, narrow = [...main.childNodes];
  page.pane.replaceChildren(...narrow);
  const live = page.pane;
  return { ...view, main: page.main, pane: live, draw: () => { page.draw(); view.draw?.(); }, shown: () => { page.shown(); view.shown?.(); } };
}
const dot = (id) => { const o = own(id), word = o.busy ? "Being set up" : WORDS[o.state]; return h("span", { class: `dot ${o.busy ? "busy" : o.state}`, title: word, role: "img", "aria-label": word }); };
function appsList() {
  const [, page, a] = now().split("/"), groups = desk.catalog.groups.map((g) => [g, g.apps.filter(own)]).filter(([, l]) => l.length), others = othersList();
  return [h("section", {}, entry("#/apps", { icon: "layout-grid", color: "#5b6472" }, "All apps", h("span", { class: "dim small nums" }, Object.keys(desk.state.apps).length + others.length), page === "apps" && !a, true)),
    groups.map(([g, l]) => h("section", {}, h("h2", {}, h("a", { href: `#/apps/${g.id}`, "aria-current": page === "apps" && a === g.id ? "page" : null }, groupName(g))), l.map((id) => entry(`#/app/${id}`, spec(id), spec(id).name, dot(id), page === "app" && a === id)))),
    others.length > 0 && h("section", {}, h("h2", {}, h("a", { href: "#/apps/others", "aria-current": page === "apps" && a === "others" ? "page" : null }, "Also on this computer")), others.map((o) => entry(o.to, o.look, o.name, h("span", { class: `dot ${o.state}`, role: "img", title: o.word, "aria-label": o.word }), page === "other" && decodeURIComponent(a || "") === o.name)))];
}
function appsHits(words) {
  const each = words.toLowerCase().split(/\s+/), fits = (t) => each.every((w) => t.toLowerCase().includes(w));
  const rows = [...desk.catalog.groups.flatMap((g) => g.apps.filter(own)).filter((id) => fits(`${spec(id).name} ${spec(id).tagline}`)).map((id) => hit(`#/app/${id}`, spec(id), spec(id).name, spec(id).tagline)), ...othersList().filter((o) => fits(o.name)).map((o) => hit(o.to, o.look, o.name, "Not made by OneClickarr"))];
  return [hits(rows, "You have no app with this name."), !rows.length && h("p", {}, h("a", { href: "#/store" }, "Look in the App store"))];
}
const appsSide = (picked) => sidePage("apps", "Apps", { list: appsList, search: ["Find an app", appsHits], picked, body: [] });
export const inApps = (view) => beside(view, appsSide(true));

export function appsPage(which) {
  const page = appsSide(Boolean(which));
  const draw = () => {
    page.draw();
    const groups = desk.catalog.groups.map((g) => [g, g.apps.filter(own)]).filter(([g, l]) => l.length && (!which || g.id === which)), others = !which || which === "others", some = Object.keys(desk.state.apps).length;
    const bring = others && found().length > 0, g = groups.length === 1 && which && groups[0][0];
    page.pane.replaceChildren(...[h("div", { class: "head" }, back("#/apps", "Apps"), h("h1", {}, which === "others" ? "Also on this computer" : g ? groupName(g) : "All apps"), h("p", {}, "Press an app to open it. The dots have everything else: restart, update, settings.")), ...jobs(),
      ...groups.map(([x, l]) => h("section", {}, !g && h("h2", {}, groupName(x)), h("div", { class: "grid" }, l.map((a) => appTile(a, true))))),
      others && othersSection(() => draw(), which === "others"), bring && h("div", {}, h("a", { class: "button", href: "#/bring" }, icon("plus"), "Bring in apps you already have")),
      !some && which !== "others" && h("div", { class: "card empty" }, icon("store"), h("p", { class: "dim" }, "No apps yet."), h("a", { class: "button main", href: "#/store" }, "Open the App store"))].filter(Boolean));
  };
  draw();
  return { ...page, draw };
}
