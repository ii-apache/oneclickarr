// The Guides page: every guide in a list on the left, the open one next to it. On a phone it is one or the other.
import { back, guideCards, h, icon, logo } from "/ui.js";
import { appUrl, desk, guideLink, installButton, MORE_GUIDES, pluginButton } from "/app.js";
import { ALSO, spotOf } from "/find.js";

const START = ["start", "Start here", "From an empty server to your first movie", "compass", "#a35c00"];
const plain = (text) => text.replace(/\[([^\]]+)\]\([^)]*\)/g, "$1").replace(/[*`]/g, "").replace(/^(\d+\.|-) /gm, "");
const chaptersOf = (text) => [...text.matchAll(/^## (.+)$/gm)].map((m) => plain(m[1]));
// The parts of a guide, each with its chapters: Start here, Do more with it, When you need help
const partsOf = (text) => text.split(/^# /m).filter((t) => t.trim()).map((t, n) => ({ name: text.startsWith("# ") || n ? t.split("\n")[0] : "", chapters: chaptersOf(t) })).filter((p) => p.chapters.length);

// All guides in the order of the list: [{ name, all: [guide], fold }]
function shelves() {
  const { apps, groups } = desk.catalog, own = desk.state.apps;
  const topic = ([id, name, text, i, color]) => ({ to: `#/guides/${id}`, name, text, look: { icon: i, color }, body: desk.catalog[id], words: "" });
  const app = (id) => ({ to: `#/guides/app/${id}`, app: id, name: apps[id].name, text: apps[id].tagline, look: apps[id], body: apps[id].guide, words: ALSO[id] || "" });
  const mine = groups.flatMap((g) => g.apps).filter((a) => own[a]);
  return [{ name: "", all: [topic(START)] }, { name: "Your apps", all: mine.map(app) }, { name: "Your server", all: MORE_GUIDES.map(topic) },
    ...groups.map((g) => ({ name: g.id === "plugins" ? "Helper apps" : g.name, all: g.apps.filter((a) => !own[a] && !apps[a].unlisted).map(app), fold: true }))].filter((s) => s.all.length);
}
const pluginsOf = (id) => desk.catalog.apps[id].plugins.list.map((p) => ({ to: `#/guides/plugin/${id}/${p.id}`, app: id, plugin: p, name: p.name, text: p.tagline, look: p, body: p.guide, words: `${desk.catalog.apps[id].name} plugin` }));

// Looks into the guides themselves, chapter by chapter
function lookFor(text) {
  const words = text.toLowerCase().split(/\s+/).filter(Boolean), out = [];
  const has = (where, w) => where.startsWith(w) || where.includes(` ${w}`) || where.includes(`-${w}`);
  for (const g of [...shelves().flatMap((s) => s.all), ...Object.keys(desk.catalog.apps).flatMap(pluginsOf)]) {
    const name = g.name.toLowerCase(), about = `${g.text} ${g.words}`.toLowerCase(), first = !g.plugin && (!g.app || desk.state.apps[g.app]) ? 3 : 0;
    if (words.every((w) => has(name, w) || has(about, w))) out.push([(words.every((w) => has(name, w)) ? 60 : 40) + first, g, null, g.text]);
    for (const part of g.body.replace(/^# .+\n/gm, "").split(/^(?=## )/m)) {
      const title = plain(/^## (.+)/.exec(part)?.[1] || ""), inside = plain(part.replace(/^## .+\n?/, "")).replace(/\s+/g, " ").trim(), low = inside.toLowerCase(), top = title.toLowerCase();
      if (title.startsWith("Where to get more help") && !words.some((w) => has(name, w))) continue;  // every guide has this one
      if (!words.every((w) => has(top, w) || has(low, w) || has(name, w)) || !words.some((w) => has(top, w) || has(low, w))) continue;
      const hit = words.map((w) => (low.startsWith(w) ? 0 : low.indexOf(` ${w}`) + 1)).filter((n) => n > 0)[0] || 0, from = hit > 40 ? low.lastIndexOf(" ", hit - 26) + 1 : 0;
      out.push([(words.every((w) => has(top, w)) ? 50 : 10) + first, g, title, `${from ? "…" : ""}${inside.slice(from, from + 110).replace(/\s\S*$/, "")}…`]);
    }
  }
  return out.sort((a, b) => b[0] - a[0]).slice(0, 24);
}
// Shows the words somebody typed
function shine(text, words) {
  const safe = words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  return text.split(new RegExp(`(?<=^|[^\\p{L}\\p{N}])(${safe.join("|")})`, "giu")).map((t, n) => (n % 2 ? h("mark", {}, t) : t));
}

let typed = "", scrolled = 0;
const unfolded = new Set();
export function guidesPage(...path) {
  const all = shelves(), flat = all.flatMap((s) => s.all), spot = path[0] === "app" ? path[2] : path[0] === "plugin" ? path[3] : path[1];
  const at = `#/guides/${path.slice(0, path[0] === "app" ? 2 : path[0] === "plugin" ? 3 : 1).join("/")}`;
  const inside = path[0] === "plugin" && desk.catalog.apps[path[1]] ? pluginsOf(path[1]) : [], picked = [...flat, ...inside].find((g) => g.to === at), now = picked || flat[0];
  const chapters = chaptersOf(now.body);
  // A chapter of the open guide: glide there instead of drawing the page anew
  const chapter = (title, more) => { const to = `${now.to}/${spotOf(title)}`; return h("a", { ...more, href: to, onclick: (e) => { if (e.ctrlKey || e.metaKey || e.shiftKey || e.button) return; e.preventDefault(); if (location.hash !== to) history.pushState(null, "", to); heads.find((t) => spotOf(t.textContent) === spotOf(title))?.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); } }, title); };

  // ---- The list ----
  const toc = h("nav", { class: "toc", "aria-label": "Guides", onscroll: () => { if (!typed.trim()) scrolled = toc.scrollTop; } }), box = h("input", { type: "search", value: typed, placeholder: "Search in all guides", "aria-label": "Search in all guides", oninput: () => { typed = box.value; list(); toc.scrollTop = 0; }, onkeydown: (e) => { if (e.key === "Enter" && typed.trim()) toc.querySelector("a")?.click(); } });
  const marks = [];
  const row = (g) => {
    const open = g === now, below = !open && inside.includes(now) && g.app === now.app;
    const line = h("a", { href: g.to, class: picked || !open ? null : "first", "aria-current": open ? "page" : null }, logo(g.look), h("span", { class: "grow" }, g.name), icon("chevron-right"));
    if (below) return [line, h("div", { class: "chapters" }, h("a", { href: now.to, "aria-current": "page" }, now.name))];
    return open && chapters.length > 1 ? [line, h("div", { class: "chapters" }, partsOf(now.body).flatMap((p) => [p.name && h("p", {}, p.name), ...p.chapters.map((c) => { const a = chapter(c); marks.push(a); return a; })]))] : [line];
  };
  const list = () => {
    marks.length = 0;
    const words = typed.trim();
    if (words) {
      const hits = lookFor(words), each = words.toLowerCase().split(/\s+/);
      toc.replaceChildren(hits.length ? h("div", { class: "found" }, hits.map(([, g, title, text]) => h("a", { href: title ? `${g.to}/${spotOf(title)}` : g.to, "aria-current": g === now && !title ? "page" : null }, logo(g.look), h("span", { class: "tight grow" }, h("b", {}, shine(title || g.name, each)), (title || g.plugin) && h("span", { class: "small" }, title ? g.name : "", g.plugin && `${title ? ", for " : "For "}${desk.catalog.apps[g.app].name}`), h("span", { class: "dim small" }, shine(text, each))))))
        : h("p", { class: "dim" }, "No guide has these words. Try a single one, such as subtitles or phone."));
      return;
    }
    toc.replaceChildren(...all.map((s) => {
      if (!s.fold) return h("section", {}, s.name && h("h2", {}, s.name), s.all.map(row));
      const mine = s.all.some((g) => g === now || g.app === now.app && now.plugin);
      return h("details", { class: "fold", open: mine || unfolded.has(s.name), ontoggle: (e) => { if (e.target.open) unfolded.add(s.name); else unfolded.delete(s.name); } }, h("summary", {}, h("span", { class: "grow" }, s.name), h("span", { class: "dim small nums" }, s.all.length), icon("chevron-right")), s.all.map(row));
    }));
    const n = toc.querySelectorAll("details");
    if (n.length) n[0].before(h("h2", {}, "Apps you don't have yet"));
  };
  list();

  // ---- The open guide ----
  const acts = h("div", { class: "row wrap" }), trouble = h("div", {});
  const link = (text, to) => {
    if (to.startsWith("guide:")) return h("a", { href: `#/guides/app/${to.slice(6)}` }, text);
    return guideLink(now.app)(text, to);
  };
  const had = Object.keys(desk.state.apps).join();
  const draw = () => {
    if (Object.keys(desk.state.apps).join() !== had) return void dispatchEvent(new HashChangeEvent("hashchange"));  // an app came or went: the list is another one
    const have = now.app && desk.state.apps[now.app], url = now.app && appUrl(now.app);
    acts.replaceChildren(...(now.plugin ? [pluginButton(now.app, now.plugin, trouble, true)]
      : now.app ? [have && url && have.state !== "stopped" ? h("a", { class: "button main", href: url, target: "_blank", rel: "noreferrer" }, icon("external-link"), `Open ${now.name}`) : !have && installButton(now.app, trouble), h("a", { class: "button", href: `#/app/${now.app}` }, "App page")] : []).filter(Boolean));
  };
  draw();
  const text = guideCards(now.body, link), heads = [...text.querySelectorAll("h2")];
  const order = now.plugin ? inside : all.find((s) => s.all.includes(now)).all, next = now === flat[0] ? flat.find((g) => g.app === "jellyfin") : order[order.indexOf(now) + 1];
  const extras = now.app && !now.plugin ? pluginsOf(now.app) : [];
  const sheet = h("article", { class: "pane" }, h("div", { class: "head" }, now.plugin ? back(`#/guides/app/${now.app}`, `Guide of ${desk.catalog.apps[now.app].name}`) : h("div", { class: "only-small" }, back("#/guides", "Guides")),
      h("div", { class: "row lead" }, logo(now.look), h("div", { class: "tight grow" }, h("h1", {}, now.name), h("p", {}, now.text)))), now.app && acts, trouble,
    chapters.length > 2 && h("details", { class: "card fold parts only-small" }, h("summary", {}, h("span", { class: "grow" }, "In this guide"), h("span", { class: "dim small" }, `${chapters.length} chapters`), icon("chevron-right")), h("nav", { "aria-label": "Chapters" }, partsOf(now.body).flatMap((p) => [p.name && h("p", {}, p.name), ...p.chapters.map((c) => chapter(c))]))),
    text,
    extras.length > 0 && h("section", {}, h("h2", {}, `Plugins of ${now.name}`), h("div", { class: "shelf plugs" }, extras.map((p) => h("a", { href: p.to }, logo(p.look), h("span", { class: "tight" }, h("b", {}, p.name), h("span", { class: "dim small" }, p.text)))))),
    next && h("a", { class: "card onward", href: next.to }, logo(next.look), h("span", { class: "tight grow" }, h("span", { class: "dim small" }, "Next guide"), h("b", {}, next.name)), icon("chevron-right")));
  const side = h("div", { class: "pane-list" }, h("h1", {}, "Guides"), box, toc);

  // The chapter that is being read is marked in the list
  const watch = () => { if (!marks.length || !heads.length) return; const end = innerHeight + scrollY >= document.documentElement.scrollHeight - 4; let n = heads.findLastIndex((t) => t.getBoundingClientRect().top < 160); if (end && heads.at(-1).getBoundingClientRect().top < innerHeight) n = Math.max(n, asked()); marks.forEach((a, i) => (i === n ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current"))); };
  const asked = () => heads.findIndex((t) => spotOf(t.textContent) === location.hash.split("/").at(-1));
  addEventListener("scroll", watch, { passive: true });
  return { main: h("main", { class: `panes books${picked ? " picked" : ""}` }, side, sheet), draw,
    shown: () => {
      toc.scrollTop = scrolled;
      const line = toc.querySelector("[aria-current]");
      if (line && toc.scrollHeight > toc.clientHeight) { const a = line.getBoundingClientRect(), b = toc.getBoundingClientRect(); if (a.top < b.top || a.bottom > b.bottom) toc.scrollTop += a.top - b.top - 90; }
      const title = spot && heads.find((t) => spotOf(t.textContent) === spot);
      if (title) requestAnimationFrame(() => { title.scrollIntoView({ block: "start" }); title.classList.add("shine"); });
      watch();
    }, leave: () => removeEventListener("scroll", watch) };
}
