// The page for family and friends: what works, their apps, how to set up a phone or TV, and a way to say that something is broken.
import { h, icon, logo, pressed, toast } from "/ui.js";
import { qr } from "/qr.js";
import { httpsFor, ownOpens, tryHttps, tryOwn } from "/secure.js";

const root = document.getElementById("app"), KEEP = "oneclickarr-family";
const keep = (value) => { try { return value === undefined ? localStorage.getItem(KEEP) : localStorage.setItem(KEEP, value); } catch { return null; } };
const preview = location.search === "?look"; // the owner looks at the page of somebody else
let key = location.hash.slice(1) || keep() || "", seen = null, devices = {}, drawn = "", view = "home", device = null, opened = null;
if (location.hash.length > 1 && !preview) keep(key);

async function send(path, body) {
  let answer;
  try { answer = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json", "X-OneClickarr": "1" }, body: JSON.stringify({ key, look: preview ? "yes" : "", ...body }) }); } catch { throw Object.assign(new Error("The server does not answer. Are you at home, or is your connection to it on?"), { away: true }); }
  const got = await answer.json().catch(() => ({}));
  if (!answer.ok) throw Object.assign(new Error(got.error || "That did not work."), { away: answer.status >= 500 });
  return got;
}
const host = () => (location.hostname.includes(":") ? `[${location.hostname.replace(/[[\]]/g, "")}]` : location.hostname);
// With https where this device opens that without a warning. An address for another place, or to type on a TV, has the number
const address = (a, at) => (!at && a.own && !seen.away?.here && (a.own.startsWith("https:") ? ownOpens() : true) ? `${a.own}${a.path || "/"}` : !at && a.named && httpsFor(a.id, seen.safe || []) ? `${httpsFor(a.id, seen.safe)}${a.path || "/"}` : byNumber(a, at || host()));
const byNumber = (a, at = host()) => `http${a.safe ? "s" : ""}://${at}:${a.port}${a.path}`;
const told = navigator.userAgent, touch = navigator.maxTouchPoints > 1;
const HERE = /iPhone|iPad/.test(told) || (/Macintosh/.test(told) && touch) ? "iphone" : /Android/.test(told) ? (/TV|BRAVIA/.test(told) ? "googletv" : "android") : /Windows/.test(told) ? "windows" : /Macintosh/.test(told) ? "mac" : null; // what this page is open on
const phone = ["iphone", "android"].includes(HERE) ? HERE : null;
// What each app is for, in the words of somebody who never heard its name
const GROUPS = [["Watch", "clapperboard"], ["Listen", "headphones"], ["Read", "book-open"], ["Photos and files", "image"], ["Play", "gamepad-2"], ["More", "layout-grid"]];
const WHAT = {
  jellyfin: ["Watch", "Movies and shows", "Pick something and press play"], emby: ["Watch", "Movies and shows", "Pick something and press play"], plex: ["Watch", "Movies and shows", "Pick something and press play"],
  seerr: ["Watch", "Ask for a movie or show", "Something is missing? Wish for it here"],
  navidrome: ["Listen", "Music", "Albums, songs and playlists"], audiobookshelf: ["Listen", "Audiobooks and podcasts", "It remembers where you stopped"],
  kavita: ["Read", "Books and comics", "Read them in the browser"], komga: ["Read", "Comics and manga", "Read them in the browser"], "calibre-web": ["Read", "E-books", "Read here, or send one to your e-reader"],
  bindery: ["Read", "Ask for a book", "Something is missing? Wish for it here"],
  immich: ["Photos and files", "Your photos", "Saves the pictures of your phone"], nextcloud: ["Photos and files", "Your files", "Documents, calendar and contacts"], vaultwarden: ["Photos and files", "Your passwords", "Keeps them safe and fills them in"],
  romm: ["Play", "Classic games", "Play them in the browser"] };
const what = (a) => WHAT[a.id] || ["More", a.name, a.text];
const DEVICES = [
  ["Phone or tablet", "smartphone", [["iphone", "iPhone or iPad", "Made by Apple"], ["android", "Android phone or tablet", "Samsung, Google Pixel, Motorola, OnePlus and most others"]], "phone"],
  ["TV", "tv", [["samsung", "Samsung TV", "The apps of the TV itself"], ["lg", "LG TV", "The apps of the TV itself"], ["googletv", "Google TV or Android TV", "Many Sony, TCL, Hisense and Philips TVs, and Chromecast with Google TV"], ["firetv", "Fire TV", "The stick or TV from Amazon"], ["roku", "Roku", "The stick, box or TV with the purple menu"], ["appletv", "Apple TV", "The small black box from Apple"], ["xbox", "Xbox", "The game console"]], "tv"],
  ["Computer", "laptop", [["windows", "Windows computer", "Also laptops"], ["mac", "Mac", "MacBook, iMac and Mac mini"], ["other", "Another computer", "Linux, Chromebook, or any browser"]], "computer"]];
const ALL = DEVICES.flatMap(([, sign, list, like]) => list.map(([id, name, hint]) => ({ id, name, hint, sign: id === "xbox" ? "gamepad-2" : sign, like })));
// How an app gets on a device: its own app, the browser, or not at all (null)
function wayTo(a, d) {
  const list = devices[a.moonfin ? "moonfin" : a.id] || [];
  return list.find((x) => x.id === d.id) || list.find((x) => x.id === d.like) || (d.like === "tv" ? null : { id: "browser" });
}
const STATE = { works: ["running", "Works"], busy: ["starting", "Just a moment"], broken: ["problem", "Does not work"] };
const bold = (text) => text.split(/\*\*(.+?)\*\*/).map((t, i) => (i % 2 ? h("b", {}, t) : t));

function dialog(title, ...body) {
  const box = h("dialog", { "aria-label": title }, h("div", { class: "stack" }, h("h2", {}, title), body)), close = () => { box.close(); box.remove(); };
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(box);
  box.showModal();
  return close;
}
const TROUBLE = ["It does not open", "I can't sign in", "It stops while playing", "Something is missing", "Something else"];
function broken(first) {
  let app = first?.id ?? (seen.apps.length === 1 ? seen.apps[0].id : null), trouble = null, close = null;
  const text = h("textarea", { rows: 2, maxlength: 240, placeholder: "For example: the sound is gone after a few minutes" }), spot = h("div", {}), go = h("button", { class: "main" }, "Send"), tip = h("div", {}), apps = h("div", { class: "chips all", role: "group", "aria-label": "Where" }), kinds = h("div", { class: "chips all", role: "group", "aria-label": "What happens" });
  const chips = (box, list, now, pick) => box.replaceChildren(...list.map(([id, name]) => h("button", { type: "button", "aria-pressed": String(now === id), onclick: () => { pick(id); draw(); } }, name)));
  const draw = () => {
    chips(apps, [...seen.apps.map((a) => [a.id, plain(a)]), ["", "Something else"]], app, (id) => { app = id; });
    chips(kinds, TROUBLE.map((t) => [t, t]), trouble, (t) => { trouble = t; });
    const a = seen.apps.find((x) => x.id === app), user = a && login(a);
    tip.replaceChildren(trouble === "I can't sign in" && user ? h("div", { class: "note" }, icon("lightbulb"), h("div", {}, "Your username there is ", h("b", {}, user), ". Capital letters count in the password.")) : trouble === "Something is missing" && seen.apps.some((x) => x.id === "seerr" && x.state === "works") ? h("div", { class: "note" }, icon("lightbulb"), h("div", {}, "If you miss a movie or show, you can wish for it under ", h("a", { href: address(seen.apps.find((x) => x.id === "seerr")), target: "_blank", rel: "noreferrer" }, "Ask for a movie or show"), ".")) : "");
  };
  draw();
  const form = h("form", { class: "stack" }, seen.apps.length > 1 && h("div", { class: "field" }, h("span", {}, "Where?"), apps), h("div", { class: "field" }, h("span", {}, "What happens?"), kinds), tip, h("label", { class: "field" }, "Anything else?", h("span", { class: "hint" }, "You can leave this empty."), text), spot, h("div", { class: "row wrap" }, h("button", { type: "button", class: "end", onclick: () => close() }, "Cancel"), go));
  form.addEventListener("submit", pressed(go, async () => {
    if (app === null && !trouble && !text.value.trim()) throw new Error("Pick where it is, or what happens.");
    await send("/report", { app: app || "", text: [trouble !== "Something else" && trouble, text.value.trim()].filter(Boolean).join(". ") }); close(); toast("Sent. Thank you for telling"); await look();
  }, spot));
  close = dialog("What does not work?", form);
}
// Two apps can be for the same thing. Then their names tell them apart.
const plain = (a) => (seen.apps.some((x) => x.id !== a.id && what(x)[1] === what(a)[1]) ? `${what(a)[1]} (${a.name})` : what(a)[1]);
const login = (a) => !["plex", "vaultwarden"].includes(a.id) && a.user;
const goTo = (to, more = {}) => { history.pushState({ view: to, ...more }, ""); show(to, more); };
function show(to, { on = null, app = null } = {}) { view = to; device = on; opened = app; draw(); scrollTo(0, 0); root.querySelector("h1")?.focus({ preventScroll: true }); }
const back = (text = "Back") => h("div", {}, h("button", { class: "back bare-link", onclick: () => (history.state?.view ? history.back() : show("home")) }, icon("chevron-left"), text));
const title = (text, more) => h("div", { class: "head" }, h("h1", { tabindex: "-1" }, text), more && h("p", {}, more));
function copyButton(value, what) {
  return h("button", { "aria-label": `Copy ${what}`, onclick: async () => {
    try { await navigator.clipboard.writeText(value); } catch { const t = h("textarea", { class: "away" }); t.value = value; document.body.append(t); t.select(); document.execCommand("copy"); t.remove(); }
    toast("Copied");
  } }, icon("copy"), "Copy");
}

// ---- Setting up a device: first which one, then everything that can be on it ----
function pickDevice() {
  const row = (d) => h("button", { class: "choice", onclick: () => goTo("device", { on: d.id, app: opened }) }, h("span", { class: "sign" }, icon(d.sign)), h("span", { class: "tight grow" }, h("b", {}, d.name), h("span", { class: "dim small" }, d.hint)), icon("chevron-right"));
  const here = ALL.find((d) => d.id === HERE);
  return [back(), title("Which device?", "Pick the one you want to set up. The next page shows what to do, step by step."),
    here && h("section", {}, h("h2", {}, "The one in front of you"), h("div", { class: "card choices" }, row(here))),
    DEVICES.map(([name, , list]) => { const left = ALL.filter((d) => list.some(([id]) => id === d.id) && d !== here); return left.length > 0 && h("section", {}, h("h2", {}, here && list.some(([id]) => id === here.id) ? `Another ${name.toLowerCase()}` : name), h("div", { class: "card choices" }, left.map(row)), name === "TV" && h("p", { class: "dim small" }, "Not sure? Look at the remote or at the start screen of the TV. The name is usually there. If a small box or stick is plugged in, pick that one.")); })];
}
function setUp() {
  const d = ALL.find((x) => x.id === device), here = d.id === HERE, all = seen.apps.map((a) => [a, wayTo(a, d)]), can = all.filter(([, way]) => way), not = all.filter(([, way]) => !way);
  const first = can.some(([a]) => a.id === opened) ? opened : can.length === 1 || can[0]?.[0].moonfin ? can[0]?.[0].id : null;
  return [back(), title(here ? `On this ${d.id === "iphone" ? (/iPhone/.test(told) ? "iPhone" : "iPad") : d.id === "mac" ? "Mac" : d.like === "phone" ? "phone or tablet" : d.like === "tv" ? "TV" : "computer"}` : `On your ${d.name.replace("Another", "other")}`, can.length > 1 ? "Open what you want to use. Each one is set up once." : null),
    can.length ? h("div", { class: "stack" }, can.map(([a, way]) => oneApp(a, way, d, here, a.id === first))) : h("div", { class: "card empty" }, icon("tv"), h("p", { class: "dim" }, "None of your apps can be on this device. Use a phone or a computer.")),
    can.length > 0 && not.length > 0 && h("p", { class: "dim small" }, `Not for a TV: ${not.map(([a]) => plain(a)).join(", ")}. Use a phone or a computer for ${not.length > 1 ? "those" : "that"}.`),
    h("div", {}, h("button", { onclick: () => goTo("device") }, "Another device"))];
}
function oneApp(a, way, d, here, open) {
  const inBrowser = way.id === "browser", at = inBrowser && d.id === HERE ? address(a) : byNumber(a), far = seen.away && !seen.away.here && address(a, seen.away.host), user = login(a), tv = d.like === "tv";
  const signIn = a.id === "plex" ? "Sign in with your own Plex account." : a.id === "vaultwarden" ? "Sign in, or press **Create account** the first time." : "Sign in with your username and password.";
  const steps = way.steps || (inBrowser
    ? [here ? "Press **Open**." : "Open the address below in the browser.", signIn, d.id === "iphone" ? "For an icon like an app, press the share sign and choose **Add to Home Screen**." : d.id === "android" ? "For an icon like an app, open the menu with the three dots and choose **Add to Home screen**." : "Save it as a bookmark, so you find it again."]
    : [tv ? `On the TV, open its app store and look for **${way.app}**. Install it.` : `Get the app **${way.app}**.`, way.app === "Moonfin" ? "Open it. If it does not find this server by itself, type the address below." : "Open it. When it asks for the server, type the address below.", signIn]);
  const code = way.link || (inBrowser ? at : null), value = (label, text, name) => h("div", {}, h("div", { class: "tight grow" }, h("span", { class: "dim small" }, label), h("b", {}, text)), copyButton(text, name));
  return h("details", { class: "card one", open }, h("summary", {}, logo(a), h("span", { class: "tight grow" }, h("b", {}, plain(a)), h("span", { class: "dim small" }, inBrowser ? "In the browser, nothing to install" : `With the app ${way.app}`)), icon("chevron-right")),
    h("div", { class: "stack" }, h("div", { class: "setup" }, h("ol", { class: "steps" }, steps.map((s) => h("li", {}, h("span", {}, bold(s))))),
      code && h("div", { class: "scan" }, !here && !tv && d.like === "phone" && [qr(code, way.link ? `Opens ${way.app} in the store` : "Opens the address"), h("p", { class: "dim small" }, "Point the camera of that phone at it")], (here || d.like !== "phone") && !(tv && !way.link) && h("a", { class: `button${here ? " main" : ""}`, href: code, target: "_blank", rel: "noreferrer" }, way.link ? (tv ? "See it in the store" : `Get ${way.app}`) : "Open"))),
    !(a.id === "plex" && !inBrowser) && h("div", { class: "know" }, value(far ? "Address in the home of this server" : "Address", at, "the address"), far && value("Address anywhere else, with Tailscale on", far, "the address for anywhere else"), user && value("Username", user, "the username")),
    a.safe && h("div", { class: "note" }, icon("lock"), h("div", {}, "The first time, your device has to get to know this server. Otherwise it warns you, or the app does not connect. ", h("a", { href: "/trust", target: "_blank" }, "Show me how"))),
    user && h("p", { class: "dim small" }, "The password is the one you were given with it. Lost it? Ask the person who runs this server."), way.more && h("p", { class: "dim small" }, way.more)));
}

// ---- From their own home ----
const TAILSCALE = { iphone: "https://apps.apple.com/app/id1470499037", android: "https://play.google.com/store/apps/details?id=com.tailscale.ipn" };
function awayFrom() {
  const { host: at, here, been, invite } = seen.away, mine = `http://${at}:${location.port || 80}/#${key}`, out = (href, text, main) => h("a", { class: `button${main ? " main" : ""}`, href, target: "_blank", rel: "noreferrer" }, text);
  const more = h("details", {}, h("summary", {}, "What about a TV?"), h("p", { class: "dim small" }, "Apple TV and Google TV have Tailscale in their app store. Sign in there with the same account. Roku, Samsung and LG TVs can't run it. Connect a small box with Google TV or an Apple TV to those."));
  if (here) return h("section", {}, title("Use it anywhere"), h("div", { class: "card" }, h("div", { class: "row" }, h("span", { class: "dot running" }), h("h3", {}, "This device works away from home")), h("p", { class: "dim small" }, "Leave Tailscale switched on. For another phone, computer or TV: put Tailscale on it and sign in with the same account."), more));
  const step = (text, ...ends) => h("li", {}, h("div", { class: "tight" }, h("span", {}, text), h("div", { class: "row wrap" }, ends)));
  return h("section", {}, title("Use it at your own home", "A free app called Tailscale makes a private line to this server. You do this once for each device."), h("div", { class: "card" },
    h("div", { class: "setup" }, h("ol", { class: "steps" }, step("Get the app Tailscale.", out(TAILSCALE[phone] || "https://tailscale.com/download", phone ? "Open the store" : "Get Tailscale")),
      invite && !been ? step("Open your invitation. Sign in with a Google, Apple or Microsoft account and accept it. Use the same account in the app.", out(invite, "Open the invitation")) : step("Sign in with the account you used for Tailscale before."),
      step("Switch Tailscale on, then open your page this way. Keep this address, it works everywhere.", out(mine, "Open my page", true))),
    !phone && h("div", { class: "scan" }, qr(location.href.split("#")[0].split("?")[0] + `#${key}`, "Opens this page on a phone"), h("p", { class: "dim small" }, "For a phone, point its camera at this"))), more));
}

// ---- The first page ----
let lastError = null;
function home(error) {
  const bad = seen.apps.filter((a) => a.state === "broken"), wait = seen.apps.filter((a) => a.state === "busy"), names = (list) => list.map(plain).join(" and "), moon = seen.apps.find((a) => a.moonfin && a.state !== "broken");
  const door = (a) => h("a", { class: "card", href: address(a), target: "_blank", rel: "noreferrer" }, logo(a), h("div", { class: "tight grow" }, h("h3", {}, what(a)[1]), h("p", { class: "dim small" }, what(a)[2]), WHAT[a.id] && h("p", { class: "dim tiny" }, `Opens ${a.name}`)), !error && a.state !== "works" && h("span", { class: `pill ${a.state === "broken" ? "warn" : ""}` }, STATE[a.state][1]));
  const groups = GROUPS.map(([name]) => [name, seen.apps.filter((a) => what(a)[0] === name)]).filter(([, list]) => list.length), apart = seen.apps.length > 3 && groups.length > 1;
  const row = (sign, name, text, press) => h("button", { class: "choice", onclick: press }, h("span", { class: "sign" }, icon(sign)), h("span", { class: "tight grow" }, h("b", {}, name), h("span", { class: "dim small" }, text)), icon("chevron-right"));
  const gone = "oneclickarr-moonfin", have = (() => { try { return localStorage.getItem(gone); } catch { return null; } })();
  return [h("div", { class: "head" }, h("p", { class: "small" }, seen.server), h("h1", { tabindex: "-1" }, `Hi ${seen.name}`),
    seen.apps.length > 0 && h("p", { class: "row" }, h("span", { class: `dot ${error ? "" : bad.length ? "problem" : wait.length ? "starting" : "running"}` }), error ? "Not known. The server does not answer just now." : bad.length ? `Not working just now: ${names(bad)}.` : wait.length ? `Ready in a moment: ${names(wait)}.` : "Everything works.")),
  seen.news && h("div", { class: "note" }, icon("info"), h("div", {}, seen.news)),
  moon && !have && h("div", { class: "card" }, h("div", { class: "oneline" }, logo(moon), h("div", { class: "tight grow" }, h("h3", {}, "Install the Moonfin app"), h("p", { class: "dim small" }, "It is the nicest way to watch here, on your phone, TV and computer.")), h("button", { class: "main", onclick: () => goTo("device", { on: HERE, app: moon.id }) }, "Show me how"), h("button", { onclick: () => { try { localStorage.setItem(gone, "yes"); } catch { /* it asks again next time */ } draw(); } }, "I have it"))),
  !seen.apps.length ? h("div", { class: "card empty" }, icon("users"), h("p", { class: "dim" }, "Your apps are being set up. Look again in a few minutes.")) : apart ? groups.map(([name, list]) => h("section", {}, h("h2", {}, name), h("div", { class: "doors" }, list.map(door)))) : h("div", { class: "doors" }, seen.apps.map(door)),
  seen.apps.length > 0 && h("section", {}, h("h2", {}, "Help"), h("div", { class: "card choices" }, row("monitor-smartphone", "Set up a phone, TV or computer", "Get your apps on it, step by step", () => goTo("device")),
    seen.away && row("globe", seen.away.here ? "Use it on more devices away from home" : "Use it away from home", seen.away.here ? "This one works already" : "On the road, or in your own home", () => goTo("away")),
    seen.report && row("life-buoy", "Something does not work", seen.told.length ? "Your last message has arrived and is being looked at" : "Tell the person who runs this server", () => broken(bad[0]))))];
}
function draw(error = lastError) {
  lastError = error;
  const tight = (name, text, sign = "users") => root.replaceChildren(h("main", { class: "narrow" }, h("div", { class: "card empty" }, icon(sign), h("h2", {}, name), h("p", { class: "dim" }, text), error?.away && h("div", {}, h("button", { onclick: look }, "Try again")))));
  if (!key) return tight("You need your link", "The person who runs this server can send you one. It opens this page for you.");
  if (!seen) return error ? tight(error.away ? "No answer" : "This link does not work", error.message, error.away ? "globe" : "circle-alert") : root.replaceChildren(h("main", {}, h("span", { class: "spin" })));
  document.title = seen.server;
  const open = [...root.querySelectorAll("details.one")].map((x) => x.open); // what is open stays open when something changed
  root.replaceChildren(h("main", { class: "narrow", "data-view": view }, view === "device" && seen.apps.length ? (device ? setUp() : pickDevice()) : view === "away" && seen.away ? [back(), awayFrom()] : home(error)));
  return open;
}
function redraw(error) {
  const open = draw(error) || [], now = root.querySelectorAll("details.one");
  if (open.length === now.length) now.forEach((x, i) => { x.open = open[i]; });
}
addEventListener("popstate", (e) => { if (seen) show(e.state?.view || "home", e.state || {}); });
async function look() {
  let error = null;
  try { seen = await send("/look", {}); } catch (e) { error = e; if (!e.away) seen = null; }
  const now = JSON.stringify([seen, error?.message]);
  const other = () => { if (seen && !document.querySelector("dialog")) redraw(); };
  if (seen) { tryHttps(seen.safe || [], other); tryOwn(seen.own_doors || [], other); }
  if (now !== drawn) { drawn = now; if (seen) window.look.apply({ style: seen.style || {}, css: "", picture: "" }); redraw(error); }
}
addEventListener("hashchange", () => { key = location.hash.slice(1) || key; if (!preview) keep(key); seen = null; drawn = ""; look(); });
document.addEventListener("visibilitychange", () => { if (!document.hidden && key) look(); });
draw();
fetch("/devices.json").then((r) => r.json()).then((d) => { devices = d; if (seen) draw(); }).catch(() => {});
if (key) { look(); setInterval(() => { if (!document.hidden && !document.querySelector("dialog")) look(); }, 20000); }
