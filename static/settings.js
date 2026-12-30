// The Settings page: groups like on a phone, a search field, and a switch for everything that works by itself.
import { ownButtons, whatsNew, whenText } from "/newer.js";
import { asks } from "/parts.js";
import { ask, back, copyable, h, icon, keep, logo, pressed, send, sure, sureWithPassword, toast } from "/ui.js";
import { desk, getTailscale, installDialog, jobs, refresh, start, tailnetSignIn } from "/app.js";
import { mailSection } from "/mail.js";
import { upsSection } from "/ups.js";
import { spoken } from "/files.js";
import { already, foundWords, theirRow } from "/already.js";
import { foldersCard } from "/imports.js";
import { fastCard } from "/shelves.js";
import { connected, phoneCard } from "/topic.js";
import { patchCard } from "/patches.js";
import { tour } from "/tour.js";
import { widgetFields } from "/widgets.js";
import { lookPage } from "/custom.js";
import { httpsFor, ownOpens, whyNot } from "/secure.js";
import { ownStyle, style } from "/looks.js";

const care = (part) => desk.state.care[part];
const again = () => dispatchEvent(new HashChangeEvent("hashchange"));
const clock = (i) => new Date(2020, 0, 1, i).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const day = (when) => new Date(when * 1000).toLocaleDateString([], { month: "long", day: "numeric" });
const list = (names) => names.join(", ").replace(/, ([^,]*)$/, " and $1");
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const HOURS = Array.from({ length: 24 }, (_, i) => [i, clock(i)]);

// ---- Building blocks. Everything is saved the moment it is changed ----
async function save(part, values) {
  await ask("care", { what: "set", part, values });
  await refresh(true);
}
function toggle(title, hint, checked, work, redraw = true) {
  const box = h("input", { type: "checkbox", checked, onchange: async () => { box.disabled = true; try { await work(box.checked); if (redraw) again(); } catch (e) { box.checked = !box.checked; toast(e.message); } box.disabled = false; } });
  return h("label", { class: "check" }, h("span", {}, title, hint && h("span", { class: "hint" }, hint)), box);
}
const field = (label, hint, box) => h("label", { class: "field" }, label, hint && h("span", { class: "hint" }, hint), box);
function choose(part, key, label, choices, hint) {
  const now = care(part)[key], all = choices.some(([v]) => v === now) ? choices : [...choices, [now, String(now)]];
  const box = h("select", { onchange: async () => { try { await save(part, { [key]: typeof now === "number" ? Number(box.value) : box.value }); toast("Saved"); } catch (e) { box.value = care(part)[key]; toast(e.message); } } }, all.map(([v, name]) => h("option", { value: v, selected: v === now }, name)));
  return field(label, hint, box);
}
function type(part, key, label, hint, more = {}) {
  const number = typeof care(part)[key] === "number", box = h("input", { type: number ? "number" : "text", value: care(part)[key], autocapitalize: "none", autocomplete: "off", ...more });
  box.addEventListener("change", async () => { try { await save(part, { [key]: number ? Math.round(Number(box.value)) : box.value }); toast("Saved"); } catch (e) { box.value = care(part)[key]; toast(e.message); } });
  return field(label, hint, box);
}
const pair = (...fields) => h("div", { class: "pair" }, fields);
const lines = (...rows) => h("div", { class: "list" }, rows.flat().filter(Boolean));
const line = (title, text, end) => h("div", { class: "oneline" }, h("div", { class: "tight grow" }, h("h3", {}, title), text && h("p", { class: "dim small" }, text)), end);
const note = (...text) => h("div", { class: "note" }, icon("info"), h("div", {}, text));

// One thing that can be on or off, with what belongs to it below
function part(id, title, text, more, off, turn = (yes) => save(id, { on: yes })) {
  const on = care(id).on, below = on ? more?.() : off?.();
  return h("div", { class: "card", id }, toggle(title, text, on, turn), below && h("div", { class: "stack below" }, below));
}

// ---- What is in each group ----
function general() {
  const s = desk.state.settings, spot = h("div", {});
  const name = h("input", { type: "text", value: s.name, maxlength: 40 }), host = h("input", { type: "text", value: s.host }), zone = h("select", {}, (Intl.supportedValuesOf?.("timeZone") || [s.timezone]).concat(s.timezone).filter((z, i, a) => a.indexOf(z) === i).map((z) => h("option", { value: z, selected: z === s.timezone }, z.replaceAll("_", " "))));
  const go = h("button", { class: "main" }, "Save");
  go.addEventListener("click", pressed(go, async () => { const got = await start("setup", { name: name.value, host: host.value.trim(), timezone: zone.value }, "Saved"); if (got.note) spot.replaceChildren(h("div", { class: "note warn" }, icon("info"), h("div", { style: { "white-space": "pre-line" } }, got.note))); }, spot));
  return [h("section", {}, h("h2", {}, "New here?"), h("div", { class: "card", id: "tour" }, line("Take the tour", "One minute through the menu. It shows itself only once, after the first setup.", h("button", { onclick: () => tour() }, icon("sparkles"), "Start")))), h("section", {}, h("h2", {}, "Help along the way"), part("live", "Live Status page", "Numbers and widgets change by themselves the moment something happens. Off: once a minute."),
      part("bell", "The bell", "Shows the messages of all your apps at the top of the Status page. It needs ntfy. Off: the messages still go to your phone."),
      part("fits", "Warn when an app is too much", "Compares what an app needs with what is free on this computer, before you install it."),
      part("widgets", "Ask about widgets", "Asks at every install whether the widget of the app comes to the Status page. Off: it comes without asking.")),
    h("section", {}, h("h2", {}, "This server"), h("div", { class: "card" }, field("Name", null, name), field("Time zone", "Everything that happens at an hour follows it.", zone), field("Address of this server", "The name or number you type to open this page, without the port. Some apps only accept visits to this address.", host),
      h("div", { class: "field" }, "Main folder", h("span", { class: "hint" }, "Holds your media and downloads. It can't change while apps are installed. ", h("a", { href: "#/files" }, "Movies, photos and the rest can move on the Files page"), "."), h("b", {}, spoken(s.data))), h("div", {}, go), spot))];
}
function logins() {
  const s = desk.state.settings, spot = h("div", {}), pass = h("div", {});
  const user = h("input", { type: "text", value: s.user, autocapitalize: "none", autocomplete: "off" }), word = h("input", { type: "password", autocomplete: "new-password", placeholder: "Leave empty to keep it" }), email = h("input", { type: "email", value: s.email });
  const go = h("button", { class: "main" }, "Save app login"), change = h("button", { class: "main" }, "Change password");
  go.addEventListener("click", pressed(go, async () => { await start("setup", { login: { user: user.value, password: word.value, email: email.value } }, "Saved for apps you install from now on"); word.value = ""; }, spot));
  const old = h("input", { type: "password", autocomplete: "current-password" }), fresh = h("input", { type: "password", autocomplete: "new-password" });
  change.addEventListener("click", pressed(change, async () => { await send("/api/password", { old: old.value, new: fresh.value }); location.reload(); }, pass));
  const pages = h("section", {}, h("h2", {}, desk.me ? "Your password" : "OneClickarr password"), h("div", { class: "card" }, desk.me && h("p", { class: "dim" }, `You are signed in as ${desk.me.name}, an admin. Your password is the same here and in the apps, so a new one counts everywhere.`), field("Password now", null, old), field("New password", "At least 12 characters. Every device has to sign in again.", fresh), h("div", { class: "row wrap" }, change, h("button", { class: "end", onclick: async () => { await send("/api/logout", {}); keep(null); location.reload(); } }, icon("log-out"), "Sign out")), pass));
  if (desk.me) return [pages];
  return [h("section", {}, h("h2", {}, "Login for your apps"), h("div", { class: "card" }, h("p", { class: "dim" }, "OneClickarr gives this login to each app you install. Changing it here does not change apps that are installed already."), field("Username", null, user), field("Password", null, word), field("E-mail address", `Some apps want one as the sign-in name. OneClickarr sends nothing to it. Empty means ${s.user}@example.com.`, email), h("div", {}, go), spot)), h("section", {}, singlePart()), h("section", {}, part("enter", "The Open button signs you in", "You are signed in here already, so your apps don't ask again. Your password never leaves this server.")),
    pages];
}
// One login for all apps: Authelia asks, the apps believe it
function singlePart() {
  const s = desk.state.single, work = jobs("authelia"), names = (list) => list.map((a) => desk.catalog.apps[a]?.name || desk.state.apps[a]?.name || a);
  if (s.there && desk.state.apps.authelia?.there) return h("div", { class: "card", id: "single" }, line("One login for all apps", "Your own Authelia was here before OneClickarr, so its settings stay yours."));
  const later = s.can.filter((a) => desk.state.apps[a] && !desk.state.apps[a].there && !s.told.includes(a));
  return h("div", { class: "card", id: "single" }, toggle("One login for all apps", "Sign in once, and your apps open without asking again. They get a second button for it, and their own login stays, so nobody is ever locked out.", s.on, turnSingle, false), work,
    s.on && !work.length && [s.told.length ? h("div", { class: "facts cols" }, s.told.map((a) => h("div", { class: "yes" }, icon("check"), h("a", { href: `#/app/${a}` }, names([a])[0])))) : h("p", { class: "dim small" }, "None of your apps has the button yet. It comes by itself with the next app that can have one."),
      later.length > 0 && h("p", { class: "dim small" }, `Not connected yet: ${names(later).join(", ")}. Their pages say why.`),
      h("p", { class: "dim small" }, "The first time, each device has to get to know your server, or its browser shows a warning. ", h("a", { href: "/trust", target: "_blank" }, "Set up a device"), " or ", h("a", { href: "#/guides/app/authelia" }, "read the guide"), ".")]);
}
async function turnSingle(on) {
  const own = desk.state.apps.authelia;
  let more = {}, widgets = null;
  if (on && !own) {
    widgets = widgetFields()(["authelia"]);
    more = await installDialog("authelia", { title: "This needs Authelia", text: "It asks for your name and password once, and tells your apps who you are. OneClickarr installs it and connects your apps. The login is the one your apps have now.", word: "Install and switch on", more: h("div", { class: "stack" }, widgets.el) });
    if (!more) throw new Error("Nothing was changed.");
  }
  await ask("single", { on, more, ...(widgets && { widgets: widgets.read() }) });
  await refresh(true);
}
const WAYS = { ntfy: "your own ntfy", online: "ntfy.sh", discord: "Discord", mail: "e-mail" };
// Is there a way for a message to arrive?
export const reaches = () => { const a = care("alerts"); return Boolean((a.ntfy && desk.state.apps.ntfy && connected()) || a.online || (a.discord && a.hook) || (a.mail && desk.state.mail)); };
function alerts() {
  const a = care("alerts"), spot = h("div", {}), test = h("button", {}, icon("send"), "Send a test"), own = desk.state.apps.ntfy;
  test.addEventListener("click", pressed(test, async () => { const { said } = await ask("care", { what: "test" }); spot.replaceChildren(...Object.entries(said).map(([w, error]) => h("div", { class: `note${error ? " bad" : ""}` }, icon(error ? "circle-alert" : "check"), h("div", {}, error ? `It could not be sent through ${WAYS[w]}: ${error}` : `Sent through ${WAYS[w]}. It should arrive within seconds.`)))); }, spot));
  const hook = h("input", { type: "password", autocomplete: "off", placeholder: a.hook ? "Leave empty to keep it" : "https://discord.com/api/webhooks/..." });
  const add = h("button", {}, a.hook ? "Change" : "Use it");
  add.addEventListener("click", pressed(add, async () => { await save("alerts", { discord: true, hook: hook.value.trim() }); toast("Discord is connected"); again(); }, spot));
  const report = h("div", {}), show = h("button", {}, "Show me this week");
  show.addEventListener("click", pressed(show, async () => { const got = await ask("care", { what: "report" }); report.replaceChildren(h("div", { class: "note" }, h("div", { style: { "white-space": "pre-line" } }, got.text))); }, report));
  return [part("alerts", "Messages to your phone", "When something needs you. OneClickarr looks several times over a few minutes before it says that something is wrong, and again before it says that it works.", () => [
    !reaches() && h("div", { class: "note warn" }, icon("circle-alert"), h("div", {}, "Nothing can reach you yet. Pick at least one place below.")),
    h("h3", {}, "Where they go"),
    own ? toggle("Your own ntfy", desk.state.channel?.followed ? "It is connected. Messages go to the topic that your other apps use already." : "An app on your phone shows them. Below you connect it, in three steps.", a.ntfy, (on) => save("alerts", { ntfy: on })) : line("Your own ntfy", "The most private way: an app on your phone, and nothing in between.", h("a", { class: "button", href: "#/app/ntfy" }, "Get ntfy")),
    toggle("The free service ntfy.sh", "Nothing to install on this server, and it also works away from home. The messages pass a server on the internet.", a.online, (on) => save("alerts", { online: on })),
    // Apps that write to the internet. With the topic of the own ntfy, that is a mistake nobody notices, because the phone never gets those
    (already().ntfy?.online || []).filter((o) => !a.online || o.topic !== a.topic).slice(0, 2).map((o) => own?.there && o.topic === desk.state.channel?.topic
      ? h("div", { class: "note warn" }, icon("circle-alert"), h("div", { class: "stack" }, h("div", {}, h("b", {}, `${list(o.by)} ${o.by.length > 1 ? "send" : "sends"} to ntfy.sh, not to your ntfy.`), ` The topic is yours, but the server in ${o.by.length > 1 ? "their" : "its"} settings is the one on the internet. So your phone probably never gets these messages.`), o.apps.length > 0 && !desk.state.look_only && h("div", {}, h("button", { onclick: pressed(null, async () => { if (await sure("Send them to your own ntfy?", `OneClickarr changes one field in ${list(o.by)}: the server of the ntfy connection becomes ${already().ntfy.server}. A copy of the settings is kept first, and you can undo it in the history.`, "Change it")) { await ask("topic", { what: "here" }); await refresh(true); again(); } }, spot) }, "Send them to my ntfy"))))
      : !a.online && line("Your topic at ntfy.sh", `${list(o.by)} ${o.by.length > 1 ? "write" : "writes"} to ${o.topic}. ${own?.there ? "That is the service on the internet, not the ntfy on this server." : "OneClickarr can use the same one."}`, h("button", { onclick: pressed(null, async () => { await ask("topic", { what: "theirs", topic: o.topic }); await refresh(true); again(); toast("Messages come to the same topic now"); }, spot) }, "Use it"))),
    toggle("Discord", a.hook ? "They go to the channel you picked." : "In your server there: channel settings, Integrations, Webhooks, New webhook, Copy webhook URL.", a.discord && Boolean(a.hook), (on) => { if (on && !a.hook) { hook.focus(); throw new Error("Paste the address of the webhook first."); } return save("alerts", { discord: on }); }),
    h("div", { class: "row" }, hook, add),
    desk.state.mail ? toggle("E-mail", `To ${desk.state.settings.email || desk.state.mail.address}`, a.mail, (on) => save("alerts", { mail: on })) : line("E-mail", "Type once how this server can send e-mail.", h("a", { class: "button", href: "#/settings/mail" }, "Set up")),
    h("div", {}, test), spot]),
  a.on && own && a.ntfy && phoneCard(), a.on && a.online && a.topic && phoneCard(true),
  a.on && h("div", { class: "card" }, h("h3", {}, "What you want to know"), Object.entries(desk.state.care.kinds).map(([k, name]) => toggle(name, null, a[`kind_${k}`], (on) => save("alerts", { [`kind_${k}`]: on }), false)),
    desk.state.apps["uptime-kuma"] && !desk.state.apps["uptime-kuma"].there && own && toggle("Uptime Kuma says when an app stops", "It watches your apps and writes to ntfy itself, so OneClickarr does not say the same thing a second time. If Uptime Kuma itself stops, OneClickarr takes over again.", a.kuma, (on) => save("alerts", { kuma: on }), false),
    desk.state.apps["uptime-kuma"]?.there && toggle("Let your Uptime Kuma speak first", "When Uptime Kuma watches an app and tells you about it, OneClickarr stays quiet. It only reads what Uptime Kuma saw, and changes nothing there.", a.kuma, (on) => save("alerts", { kuma: on }), false)),
  a.on && own && a.ntfy && tellers(),
  part("quiet", "Quiet hours", "Messages wait until the morning and then come as one. A failing disk or a power cut is still told at once.", () => pair(choose("quiet", "from", "From", HOURS), choose("quiet", "to", "Until", HOURS))),
  part("report", "Weekly report", "Once a week: what works, how much room is left, updates, and whether your backup is fine.", () => [pair(choose("report", "day", "On", DAYS.map((d, i) => [i, d])), choose("report", "hour", "At", HOURS)), h("div", {}, show), report])].filter(Boolean);
}
// Every app that writes to ntfy, and whether its messages arrive
function tellers() {
  const mine = Object.keys(desk.state.apps).filter((a) => desk.catalog.apps[a].tells);
  if (!mine.length) return null;
  const out = h("div", {}), row = (a, said) => h("div", { class: "oneline" }, logo(desk.catalog.apps[a]), h("div", { class: "tight grow" }, h("h3", {}, desk.catalog.apps[a].name), h("p", { class: `small${said && said !== true ? " bad" : " dim"}` }, said === true ? "Its test arrived" : said || desk.catalog.apps[a].tells)), said === true && icon("check"));
  const draw = (said = {}) => out.replaceChildren(h("div", { class: "list" }, mine.map((a) => row(a, said[a])))), go = h("button", {}, icon("send"), "Send a test from every app"), spot = h("div", {});
  go.addEventListener("click", pressed(go, async () => { go.replaceChildren(h("span", { class: "spin" }), "Up to a minute"); try { draw((await ask("tellers")).said); } finally { go.replaceChildren(icon("send"), "Send a test from every app"); } }, spot));
  draw();
  return h("div", { class: "card", id: "tellers" }, h("h3", {}, "Your apps write to ntfy too"), h("p", { class: "dim small" }, "OneClickarr set this up in each of them, with the same topic. What they say shows under the bell on your Status page as well."), out, h("div", {}, go), spot);
}
let patchesNow = null;
const patches = () => (patchesNow = patchCard({ part, choose, toggle, line, note, save, HOURS }));
function updates() {
  const u = care("updates"), me = desk.state.self, apps = Object.keys(desk.state.apps), before = apps.filter((a) => desk.state.apps[a].there), spot = h("div", {}), now = apps.filter((a) => u.before || !before.includes(a));
  const look = h("button", {}, "Look now");
  look.addEventListener("click", pressed(look, async () => { const got = await ask("self", { what: "look" }); await refresh(true); if (got.new) again(); else toast("You have the newest version"); }, spot));
  const other = already().updates.filter((x) => x.does === "updates" && x.state === "running"), left = care("own_updates").on ? before.filter((a) => other.some((x) => x.covers.includes(desk.state.apps[a].there.name))) : [];
  return [part("updates", "Update your apps at night", "One after the other, when nobody watches anything. OneClickarr saves the settings first. If a new version does not start, the old one comes back and you get a message.", () => [
    choose("updates", "hour", "At", HOURS), before.length > 0 && toggle("Also the apps you had before OneClickarr", `${list(before.map((a) => desk.catalog.apps[a].name))}. Leave this off if something else updates them, such as Watchtower.`, u.before, (on) => save("updates", { before: on })),
    left.length > 0 && note(`${list(left.map((a) => desk.catalog.apps[a].name))} ${left.length > 1 ? "are" : "is"} updated by ${list([...new Set(other.map((x) => x.kind))])}, so OneClickarr leaves ${left.length > 1 ? "them" : "it"} out. `, h("a", { href: "#/settings/already/own_updates" }, "Change this")),
    h("details", { open: u.skip.length > 0 }, h("summary", {}, "Which apps"), h("div", { class: "stack" }, apps.filter((a) => !desk.state.apps[a].there || u.before).map((a) => toggle(desk.catalog.apps[a].name, null, !u.skip.includes(a), (on) => save("updates", { skip: on ? care("updates").skip.filter((x) => x !== a) : [...care("updates").skip, a] }), false))))]),
  h("div", { class: "card" }, line("Update everything now", `One app after the other, with the same way back.${before.length && !u.before ? " Without the apps you had before OneClickarr: those have a button of their own on their page." : ""}`, h("button", { disabled: !now.length, onclick: pressed(null, async () => { await start("update", { apps: now }); location.hash = "#/"; }) }, "Update all"))),
  patches().el,
  me.can ? part("self", "Look for new versions of OneClickarr", "It only looks. You decide when to update.", () => [me.new ? h("div", { class: "stack" }, h("h3", {}, `Version ${me.new.version} is available`), h("p", { class: "dim small" }, whenText()), ownButtons(spot, again)) : line(`You have version ${me.version}`, me.looked ? `Last looked ${day(me.looked)}. It is the newest.` : "", look), me.new && h("details", {}, h("summary", {}, "What is new"), whatsNew(me.new)), me.last?.ok === false && h("div", { class: "note bad" }, icon("circle-alert"), h("div", {}, me.last.text)), spot])
    : h("div", { class: "card" }, line(`OneClickarr ${me.version}`, "To update this copy, unpack the new one and run its install.sh. Your apps and settings stay."))];
}
// Each Sonarr, with what it does with anime now. Read from its files, so this also works while OneClickarr only looks
function animeCard() {
  const all = desk.state.anime.before, on = care("anime"), off = desk.state.look_only;
  const one = (x) => {
    const name = x.own ? "Sonarr" : `Your own Sonarr${all.length > 1 ? ` (${x.name})` : ""}`, spot = h("div", {}), by = (to) => x.wrong.filter((w) => w.to === to).map((w) => w.title), some = (l) => (l.length > 8 ? `${l.slice(0, 8).join(", ")} and ${l.length - 8} more` : list(l));
    if (!x.anime || !x.tv) return note(x.anime ? `${name} keeps only anime, in ${x.anime}.` : `${name} has no folder for anime. Add one there under Settings, Media Management, for example next to ${x.tv || "the one for shows"}.`);
    const row = (i, title, text) => h("div", {}, h("span", { class: "kind" }, icon(i)), h("div", { class: "tight grow" }, h("h3", {}, title), h("p", { class: "dim small address" }, text)));
    return h("div", { class: "stack" }, h("div", { class: "list" }, row("tv", `${name} puts TV shows here`, x.tv), row("sparkles", `And anime here${x.count ? `, ${x.count} ${x.count === 1 ? "show" : "shows"} now` : ""}`, x.anime)),
      x.asks === false && h("div", { class: "note warn" }, icon("circle-alert"), h("div", {}, "Seerr does not know this anime folder, so anime that somebody asks for goes to the TV shows. In Seerr, open Settings, Services, Sonarr, and pick it under Anime Root Folder.")),
      x.wrong.length ? h("div", { class: "note warn" }, icon("circle-alert"), h("div", {}, by("anime").length > 0 && h("p", {}, `Anime that is in the TV folder: ${some(by("anime"))}.`), by("tv").length > 0 && h("p", {}, `No anime, but in the anime folder: ${some(by("tv"))}.`)))
        : h("div", { class: "note" }, icon("circle-check"), h("div", {}, "Every show is in the right folder.")),
      x.wrong.length > 0 && x.in && !off && !desk.me && h("div", { class: "row wrap" }, h("button", { onclick: pressed(null, async () => { if (await sure("Move them?", `${name} moves ${x.wrong.length === 1 ? "this show" : `these ${x.wrong.length} shows`} with all files to the right folder. On a NAS that is quick when both folders are on the same share.`, "Move")) { await ask("anime", { what: "move" }); toast("They are on their way"); await refresh(true); } }, spot) }, "Move them to the right folder")), spot);
  };
  return part("anime", "Anime in a folder of its own", "New anime goes to the Anime folder, and every other new show to TV shows, whoever adds it. When you put one back yourself, it stays there.", () => [...all.map(one),
    all.some((x) => !x.own) && toggle("Also sort in your own Sonarr", off ? "Works as soon as Look only is off." : "Only new shows. What you have stays where it is.", on.theirs, (v) => save("anime", { theirs: v }))]);
}
function downloads() {
  const braked = desk.state.care.braked, slowed = desk.state.care.slowed, named = (l) => list(l.map((a) => desk.catalog.apps[a].name));
  const before = ["sabnzbd", "qbittorrent", "transmission", "nzbget"].filter((a) => desk.state.apps[a]?.there);
  const theirs = (what, text) => before.length > 0 && toggle(`Also ${named(before)}, which you had before`, `${text} Off: OneClickarr never touches ${before.length > 1 ? "them" : "it"}.`, care(what).theirs, (on) => save(what, { theirs: on }));
  return [part("brake", "Pause downloads before a disk is full", "A full disk can damage apps. Downloads go on by themselves when there is room again.", () => [type("brake", "gb", "Pause when less than this is free, in GB", null, { min: 1, max: 2000 }), braked.length > 0 && h("div", { class: "note warn" }, icon("circle-alert"), h("div", {}, `${named(braked)} ${braked.length > 1 ? "are" : "is"} paused now, because there is little room left.`)), theirs("brake", "Pauses them too. OneClickarr only lets go on what it paused itself.")]),
    part("speed", "Slower downloads when it matters", "So films play smoothly and the rest of the house can use the internet. Afterwards every app gets back the speed it had.", () => [type("speed", "mbit", "Slow means, in Mbit per second", "About a tenth to a quarter of your internet is a good start.", { min: 1, max: 10000 }),
      toggle("During the day", "Full speed at night", care("speed").clock, (on) => save("speed", { clock: on })), care("speed").clock && pair(choose("speed", "from", "Slow from", HOURS), choose("speed", "to", "Until", HOURS)),
      toggle("While somebody watches", "In Jellyfin, Emby or Plex, at any time of the day", care("speed").watching, (on) => save("speed", { watching: on })), theirs("speed", "Their speed comes back afterwards, as you had set it."), slowed.length > 0 && note(`${named(slowed)} ${slowed.length > 1 ? "are" : "is"} slow now.`)]),
    fastCard(),
    animeCard(),
    h("div", { class: "card" }, line("What takes up space", "The largest titles, what nobody watched for a year, and what is there twice.", h("a", { class: "button", href: "#/space" }, "Look")))];
}
// Both ways ask for the password. leave: containers that should stay out
export const lookOnly = (on, leave) => new Promise((done, stop) => sureWithPassword(on ? "Only look from now on?" : "Switch Look only off?", on
  ? ["OneClickarr shows how everything is doing, but changes nothing: no installing, updating, repairing or backups. A safe shutdown when the power is out still works."]
  : ["From then on OneClickarr may change things on this computer."], on ? "Only look" : "Switch it off",
  async (password) => { await send("/api/looking", { on, password, ...(leave && { leave }) }); await refresh(true); },
  !on && h("ul", { class: "dim small plainlist" }, [
    leave ? "The apps you picked come in. The others stay out." : ["Apps it knows come in by themselves after a minute. To pick them one by one, use ", h("a", { href: "#/bring", onclick: (e) => e.target.closest("dialog").querySelector("button.end").click() }, "Apps you already have"), " instead."],
    "Your containers are not moved, restarted or updated for that, and nothing is connected between two apps you already had.",
    "Missing folders are made in the media folders you picked.",
    "Downloads are paused when their disk is almost full. You can change that in Settings, Downloads and space.",
    "When a new app from the App store could work with one you have, OneClickarr asks first and copies its settings.",
    "For one hour it watches your containers. If one stops, Look only comes back on by itself."].map((t) => h("li", {}, t))),
  (yes) => (yes ? done() : stop(new Error("Nothing was changed.")))));
function safety() {
  const kept = desk.state.trash.length;
  return [h("div", { class: "card" }, toggle("Look only", "OneClickarr shows everything and changes nothing on this computer. Good for the first days on a server that is in use.", desk.state.look_only, lookOnly)),
    h("div", { class: "card" }, line("What works on this computer", "Drives, graphics chip, VPN, folders of a NAS, ports, room and firewall. Looking changes nothing.", h("a", { class: "button", href: "#/check" }, "Look around"))),
    !desk.me && part("whole", "The whole computer in Files", "The file explorer shows every drive of this computer, USB sticks and network folders. Only for looking and copying, and only for you as the owner.", () => null),
    part("history", "Remember what was changed", "With a button to undo most of it. The old version of an updated app is kept for a week for this.", () => h("div", {}, h("a", { class: "button", href: "#/history" }, "Open the history"))),
    part("trash", "Keep deleted apps for a while", "Their settings wait in the trash, so you can bring them back.", () => [choose("trash", "days", "For", [[7, "7 days"], [30, "30 days"], [90, "90 days"], [365, "1 year"]]), kept > 0 && h("div", {}, h("a", { class: "button", href: "#/history" }, `${kept} in the trash`))], () => note("Delete then deletes at once, for good.")),
    part("spare", "Small safety copies", "Every night OneClickarr keeps the settings files of each app when they changed, and its database once a week. Fix it uses them when a file is damaged. They lie on the same disk, so they are no backup.", () => null),
    part("trial", "Test the backup every month", "OneClickarr brings one app back from the backup into a corner of its own, starts it there and checks whether it answers. Your real apps are not touched.", () => (desk.state.backups.length ? null : note("There is no backup yet. ", h("a", { href: "#/backups" }, "Set one up"), "."))),
    h("div", { class: "card" }, line("Backups", desk.state.backups.length ? `To ${list(desk.state.backups.map((b) => b.name))}` : "A copy of your apps, photos and files in another place.", h("a", { class: "button", href: "#/backups" }, "Open")))];
}
function family() {
  const f = care("family"), others = desk.state.people.length;
  return [part("family", "Page for your family", "A simple page of its own: what works, their apps, and how to set up a phone or TV. They see and can change nothing of your server.", () => [
    others ? note("Each person has a link of their own, which works like a key. Send it from the ", h("a", { href: "#/people" }, "Accounts page"), " with the button Family page.") : note("First add the people on the ", h("a", { href: "#/people" }, "Accounts page"), ". Each one then gets a link."),
    type("family", "news", "News line", "Shown at the top of their page. Leave it empty for none.", { maxlength: 300, placeholder: "The server is off on Saturday morning", autocapitalize: "sentences" }),
    toggle("“Something does not work” button", "Sends you a message with their name and the app. At most 4 an hour from one person.", f.report, (on) => save("family", { report: on }), false),
    h("details", {}, h("summary", {}, "Advanced settings"), type("family", "port", "Port", "The number at the end of its address. After a change, everybody needs their link again.", { min: 1024, max: 65535 }))])];
}
// Easy addresses need AdGuard Home and Nginx Proxy Manager. Whoever has not both gets asked right here.
async function turnNames(on) {
  if (!on) return save("names", { on });
  const need = ["adguard", "proxy"], fresh = need.filter((a) => !desk.state.apps[a]), off = need.filter((a) => desk.state.apps[a]?.state === "stopped"), called = (list) => list.map((a) => desk.catalog.apps[a].name).join(" and ");
  let more = {};
  const widgets = fresh.length ? widgetFields()(fresh) : null;
  if (fresh.length || off.length) {
    more = await installDialog(fresh[0] || off[0], { also: fresh.length ? fresh.slice(1) : off.slice(1), title: fresh.length ? `This needs ${called(fresh)}` : `Start ${called(off)}?`,
      text: `AdGuard Home tells your devices where jellyfin.home and the other names are, and it blocks ads on the way. Nginx Proxy Manager leads each name to its app. OneClickarr ${fresh.length ? "installs and sets up what is missing" : "starts what is stopped"}, and then switches on the easy addresses.`, word: fresh.length ? "Install and switch on" : "Start and switch on",
      more: fresh.length ? h("div", { class: "stack" }, widgets.el, fresh.includes("adguard") && h("div", { class: "note" }, icon("info"), h("div", {}, "One thing is left for you afterwards: your router has to use AdGuard Home. ", h("a", { href: "#/guides/app/adguard/then-for-the-whole-house", target: "_blank" }, "The guide shows how"), "."))) : null });
    if (!more) throw new Error("Nothing was changed.");
  }
  await ask("names", { more, ...(widgets && { widgets: widgets.read() }) });
  await refresh(true);
}
const ADMIN = "https://login.tailscale.com/admin";
const outside = (href, text) => h("a", { class: "button", href, target: "_blank", rel: "noreferrer" }, icon("external-link"), text);
const task = (done, title, ...body) => h("div", { class: `task${done ? " done" : ""}` }, h("span", { class: "tick-off", "aria-label": done ? "Done" : "To do" }, done && icon("check")), h("div", { class: "stack" }, h("h3", {}, title), !done && body));
const value = (label, text) => h("div", { class: "value" }, h("span", { class: "dim small" }, label), h("code", {}, text), copyable(text));
// The same names away from home. What is still missing is read from Tailscale itself.
export function farSteps() {
  const n = care("names"), net = desk.state.tailnet, far = desk.state.far, name = net?.on && net.name.split(".")[0];
  if (!net) return [h("p", { class: "dim small" }, "For this you need Tailscale, a free private line between your devices and this server."), jobs("tailscale").length ? jobs("tailscale") : h("div", {}, h("button", { class: "main", onclick: pressed(null, async () => { await getTailscale(); }) }, "Get Tailscale"))];
  if (!net.on) return [h("p", { class: "dim small" }, "One step left for Tailscale itself: sign in, or make a free account there."), tailnetSignIn()];
  if (!far) return [h("p", { class: "row dim small" }, h("span", { class: "spin" }), "Looking at Tailscale")];
  if (far.route === "ok" && far.names === "ok") return [h("div", { class: "note good" }, icon("check"), h("div", {}, `Tailscale knows the names. Jellyfin.${n.ending} and the others open on every device where Tailscale is on.`.replace("Jellyfin.", "jellyfin.")))];
  const blind = !far.at;
  if (blind) return [note("OneClickarr can't read the settings of this Tailscale, so it can't say whether the names work away from home. ", h("a", { href: "#/guides/names/away-from-home" }, "The guide"), " shows the two steps.")];
  return [h("p", { class: "dim small" }, "Two steps on the website of Tailscale, once. The marks here change by themselves a few seconds after you press Save there."),
    far.route === "offer" ? task(false, "Share the address of this server", h("p", { class: "dim small" }, `This computer had Tailscale before OneClickarr, so nothing is changed there without you. This lets it pass on one address, ${far.at}, and nothing else of your home.`), h("div", {}, h("button", { class: "main", onclick: pressed(null, async () => { await ask("far", { what: "offer" }); await refresh(true); redrawNames(); }) }, "Do it")))
      : task(far.route === "ok", "Allow the address of this server", h("p", { class: "dim small" }, "On the Machines page, press the three dots next to ", h("b", {}, name), " and choose ", h("b", {}, "Edit route settings"), " (it can also be called Edit subnet routes). Tick ", h("b", {}, `${far.at}/32`), " and press ", h("b", {}, "Save"), "."), h("div", {}, outside(`${ADMIN}/machines`, "Open the Machines page"))),
    task(far.names === "ok", "Say who knows the names", far.names === "other" && note(`Tailscale asks ${far.other} for names that end in .${n.ending}. That has to be this server.`), far.names === null && note("OneClickarr can't see whether this step is done."), h("p", { class: "dim small" }, "On the DNS page, press ", h("b", {}, "Add nameserver"), ", then ", h("b", {}, "Custom"), ". Fill in the address, switch on ", h("b", {}, "Restrict to domain"), ", fill in the ending, and press ", h("b", {}, "Save"), "."), value("Nameserver", far.at), value("Domain", n.ending), h("div", {}, outside(`${ADMIN}/dns`, "Open the DNS page")))];
}
function namesFar() {
  const n = care("names");
  return [toggle("Also away from home", "The same names, on every device where Tailscale is on.", n.far, async (on) => { await save("names", { far: on }); redrawNames(); }, false), n.far && farSteps()];
}
// OneClickarr itself: its name, and the number that opens it whatever happens to the names
function ownDoor() {
  const { doors } = desk.state, link = (to) => h("a", { href: `${to}/`, target: "_blank", rel: "noreferrer" }, to.replace("http://", ""));
  if (!doors.name) return null;
  return h("div", { class: "card inner" }, h("div", { class: "row" }, h("img", { src: "/icon.svg", alt: "", width: 40, height: 40 }), h("div", { class: "tight grow" }, h("h3", {}, "OneClickarr"), h("p", {}, link(doors.name))), h("span", { class: `pill${doors.opens ? " good" : doors.opens === false ? " bad" : ""}` }, doors.opens ? "Works" : doors.opens === false ? "Does not open" : "Being checked")),
    doors.numbers.length > 0 && h("div", { class: "note" }, icon("shield-check"), h("div", {}, "You can't be locked out: ", doors.numbers.map((n, i) => [i ? " and " : "", h("b", {}, link(n))]), doors.numbers.length > 1 ? " open" : " opens", " this page even when AdGuard Home or the names have a problem. Save it as a bookmark.")));
}
// The apps open with https on devices that know this server. This says how it is with the one in front of you
function withLock() {
  const n = care("names"), { doors } = desk.state;
  return [toggle("Open apps with https", "The icons and buttons lead to https, on every device that knows this server. On others they open without, so nobody gets a warning.", n.lock, async (on) => { await save("names", { lock: on }); redrawNames(); }, false),
    n.lock && (!desk.state.seal.names ? note("Your easy addresses have no https yet. ", h("a", { href: "#/settings/network/seal" }, "See why"), ".")
      : httpsFor("x", doors.safe || []) ? h("div", { class: "note good" }, icon("lock"), h("div", {}, "This device knows your server, so your apps open with https here."))
        : whyNot() === "certificate" ? h("div", { class: "note" }, icon("info"), h("div", { class: "row wrap grow" }, h("span", { class: "grow" }, "This device does not know your server yet, so your apps open without https here."), h("a", { class: "button", href: "/trust", target: "_blank" }, "Set up this device")))
          : whyNot() === "name" ? note("This device does not find the easy addresses, so your apps open with their numbers here. It has to ask AdGuard Home, which your router can tell it. ", h("a", { href: "#/guides/app/adguard/then-for-the-whole-house" }, "Show me how"), ".") : null)];
}
// Names from before: the person's own proxy, DNS and certificate do all of this already, so nothing new is offered
function theirNames() {
  const n = already().names, list = n && !n.error ? Object.values(n.for) : [];
  return list.length && !care("names").on ? { ...n, list } : null;
}
const theirCert = (c) => `${c.title || "Your own certificate"}${c.until ? `, valid until ${new Date(`${c.until}T12:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" })}` : ""}`;
const fact = (kind, sign, head, text) => h("div", { class: kind }, icon(sign), h("div", { class: "tight" }, h("b", {}, head), text && h("span", { class: "dim small" }, text)));
function ownNamesPart(n) {
  const works = n.list.filter((x) => x.works).length, here = ownOpens(), safe = n.list.some((x) => x.url.startsWith("https:")), many = (k) => (k === 1 ? "1 name" : `${k} names`);
  return h("div", { class: "card", id: "names" }, line("Easy addresses", `You have these already, such as ${n.list[0].url.replace(/^https?:\/\//, "")}. OneClickarr uses yours and makes none of its own.`, h("a", { class: "button", href: "#/settings/already/own_names" }, "See them all")),
    h("div", { class: "facts" }, fact("yes", "check", `${n.by} leads ${many(n.list.length)} to your apps`, works === n.list.length ? "The server tried them, and all of them answer." : works ? `The server tried them, and ${works} of them answer.` : "The server has not reached them yet."),
      n.dns && fact("yes", "check", "Your own DNS", `${/ad.?guard/i.test(n.dns) ? "AdGuard Home" : /pi.?hole/i.test(n.dns) ? "Pi-hole" : n.dns} runs on this server and can tell your devices where the names lead.`),
      safe && n.cert && fact("yes", "lock", "Your own certificate", theirCert(n.cert)),
      !n.on ? fact("but", "info", "Not used right now", "Switch on Use your own names, and the Open buttons lead there.") : !safe ? null : here ? fact("yes", "check", "This device opens them", "The Open buttons and icons use the names here.") : here === false ? fact("but", "info", "This device does not open them", "It doesn't find the names, or it doesn't know your certificate. Here the apps open with their numbers instead.") : null));
}
function namesPart() {
  const own = theirNames();
  if (own) return ownNamesPart(own);
  const n = care("names"), told = Object.keys(desk.state.names || {}).sort(), work = jobs("adguard");
  return part("names", "Easy addresses", `Open your apps as jellyfin.${n.ending} and so on, without numbers. AdGuard Home tells your devices the names, so your router has to use it.`, () => [
    work, ownDoor(), told.length ? h("div", { class: "facts cols" }, told.filter((t) => `http://${t}` !== desk.state.doors.name).map((t) => h("div", { class: "yes" }, icon("check"), h("a", { href: `http://${t}/`, target: "_blank", rel: "noreferrer" }, t)))) : h("p", { class: "dim small" }, "The names are being set up."),
    choose("names", "ending", "Ending", [["home", ".home"], ["home.arpa", ".home.arpa (the official one)"], ["lan", ".lan"], ["internal", ".internal"]], "Type a / after the address the first time, or your browser may search for it instead."), withLock(), namesFar(), note("Your old addresses go on working too.")], () => (work.length ? work : null), turnNames);
}
// Encrypted DNS: one press puts in what is missing, tries it and switches it on. See dns.py
const ASKED = { quad9: ["Quad9", "Non-profit from Switzerland. Does not keep who asked, and blocks dangerous websites too"], cloudflare: ["Cloudflare", "Company from the US, very fast. Deletes its records within 25 hours"], adguard: ["AdGuard DNS", "Company from Cyprus. The one without blocking, because your AdGuard Home does that"], own: ["Another one", "Type the address your provider shows"] };
async function turnDns(on, choice = { with: "quad9" }) {
  if (!on) return save("dns", { on });
  const own = desk.state.apps.adguard, stopped = own?.state === "stopped";
  let more = {};
  const widgets = own ? null : widgetFields()(["adguard"]);
  if (!own || stopped) {
    more = await installDialog("adguard", stopped ? { title: "Start AdGuard Home?", text: "It asks for all your devices, in an encrypted way. It is installed, but stopped.", word: "Start and set up" }
      : { title: "This needs AdGuard Home", text: "It asks for all your devices, in an encrypted way, and it blocks ads as well. OneClickarr installs it, sets it up and tries it.", word: "Install and set up", more: h("div", { class: "stack" }, widgets.el) });
    if (!more) throw new Error("Nothing was changed.");
  }
  await ask("dns", { what: "on", ...choice, more, ...(widgets && { widgets: widgets.read() }) });
  await refresh(true);
}
// An AdGuard Home whose servers somebody chose already. OneClickarr shows them and leaves them alone
function ownDnsPart(t) {
  const spot = h("div", {}), some = t.to.length > 0, through = t.to.filter((x) => x.to);
  const swap = async () => { if (await sure("Replace the servers in your AdGuard Home?", `It asks ${asks(t)} now. After this it asks Quad9 in an encrypted way. Your lines for single names stay. Switching Encrypted DNS off later brings back what you have now.`, "Replace them")) { await ask("dns", { what: "on", with: "quad9", over: true }); await refresh(true); redrawDns(); } };
  return h("div", { class: "card", id: "dns" }, line("Encrypted DNS", t.safe ? "You have this already. OneClickarr changes nothing about it." : "Your AdGuard Home has its servers already. OneClickarr changes nothing about them."),
    h("div", { class: "facts" }, some ? t.to.map((x) => fact(x.safe ? "yes" : "but", x.safe ? "check" : "info", `Your AdGuard Home asks ${x.name}`, x.to ? (x.to.length ? `${x.name} sends the questions on to ${list(x.to)}${x.safe ? ", encrypted" : ", not encrypted"}.` : "It asks the address books of the internet itself. That can't be encrypted, but no company gets the whole list.") : x.safe ? "The way there is encrypted." : x.safe === false ? "The way there is not encrypted." : "OneClickarr can't see whether the way there is encrypted.")) : fact("but", "info", "OneClickarr can't see whom it asks", "Look in AdGuard Home, under Settings, DNS settings.")), spot,
    h("div", { class: "row wrap" }, h("a", { class: "button", href: "#/guides/dns" }, "Read the guide"), !t.safe && desk.state.apps.adguard && !desk.state.look_only && h("button", { onclick: pressed(null, swap, spot) }, through.length ? "Use Quad9 instead" : "Encrypt it with Quad9")));
}
function dnsPart() {
  const t = desk.state.dns?.theirs;
  if (t?.chosen && !care("dns").on && !jobs("adguard").length) return ownDnsPart(t);
  const c = care("dns"), d = desk.state.dns || {}, work = jobs("adguard"), spot = h("div", {}), failed = desk.state.jobs.filter((j) => j.state === "failed" && /encrypted DNS/.test(j.title)).at(-1);
  const address = h("input", { type: "url", value: c.address, placeholder: "https://dns.example.com/abc123", autocapitalize: "none", spellcheck: "false", autocomplete: "off" }), other = field("Address of your provider", "It starts with https:// or tls://", address);
  const who = h("select", { onchange: () => { say(); if (c.on && who.value !== "own") go(); } }, Object.entries(ASKED).map(([id, [name]]) => h("option", { value: id, selected: id === c.with }, name))), about = h("span", { class: "hint" });
  const say = () => { about.textContent = `${ASKED[who.value][1]}.`; other.hidden = who.value !== "own"; };
  const choice = () => ({ with: who.value, ...(who.value === "own" && { address: address.value.trim() }) }), button = h("button", { class: "main" }, c.on ? "Use this one" : "Set it up");
  const go = pressed(button, async () => { await turnDns(true, choice()); redrawDns(); }, spot);
  button.addEventListener("click", go);
  const pick = h("label", { class: "field" }, "Who answers", about, who);
  say();
  const why = h("details", {}, h("summary", {}, "Why it matters"), h("div", { class: "stack small" },
    h("p", {}, "Before a website opens, your device asks a server where to find it. That question is DNS. Normally it travels like a postcard: your internet provider, and everybody else on the way, can read it, keep it and even change the answer."),
    h("p", {}, "Encrypted DNS puts it in a sealed envelope, for every device in your home at once."),
    h("p", {}, "It is not a VPN. Your internet provider still sees which servers you connect to, and the one who answers sees the questions. That is why you choose who that is."), h("p", {}, h("a", { href: "#/guides/dns" }, "Read the whole guide"))));
  const devices = d.devices === undefined ? null : d.devices > 0 ? h("div", { class: "yes" }, icon("check"), h("div", { class: "tight" }, h("b", {}, `${d.devices} ${d.devices > 1 ? "devices use" : "device uses"} it`), h("span", { class: "dim small" }, "Counted over the last day in AdGuard Home")))
    : h("div", { class: "but" }, icon("info"), h("div", { class: "tight" }, h("b", {}, "None of your devices uses it yet"), h("span", { class: "dim small" }, "Your router has to send them here. That takes about five minutes, once. ", h("a", { href: "#/guides/dns/tell-your-router" }, "Show me how"))));
  const state = () => [h("div", { class: "facts" }, d.ok === undefined ? h("div", { class: "but" }, h("span", { class: "spin" }), h("span", {}, "Being checked")) : d.ok ? h("div", { class: "yes" }, icon("check"), h("div", { class: "tight" }, h("b", {}, `${c.with === "own" ? "Your provider" : ASKED[c.with][0]} answers, encrypted`), h("span", { class: "dim small" }, d.ms ? `A new website took ${d.ms} ms. OneClickarr looks every few minutes.` : "OneClickarr looks every few minutes."), h("span", { class: "dim small" }, "This is the way from your home to the internet. AdGuard Home has a switch with the same name for the way inside your home. It can stay off. ", h("a", { href: "#/guides/dns/adguard-home-says-it-is-off" }, "Why")))) : h("div", { class: "not" }, icon("x"), h("div", { class: "tight" }, h("b", {}, "It does not work right now"), h("span", { class: "dim small" }, d.why))), devices),
    h("div", { class: "row wrap" }, h("button", { onclick: pressed(null, async () => { await ask("dns", { what: "test" }); await refresh(true); redrawDns(); }, spot) }, icon("refresh-cw"), "Check now")), pick, other, c.with === "own" || who.value === "own" ? h("div", {}, button) : null, spot,
    d.can && c.with !== "own" && toggle("This computer too", "The server and all its apps ask in the same way.", c.self, async (on) => { await save("dns", { self: on }); redrawDns(); }, false),
    d.unbound && note("Unbound asks the address books of the internet itself, which can't be encrypted. It waits, and goes on when you switch this off."), why];
  if (who.value !== "own" && c.on) who.addEventListener("change", () => { if (who.value === "own" && !button.isConnected) other.after(h("div", {}, button)); });
  return part("dns", "Encrypted DNS", "Nobody on the way can read or change which websites your home looks up.", () => [work.length ? work : null, state()].flat(), () => (work.length ? work : h("div", { class: "stack" }, d.already && note("Your AdGuard Home asks in an encrypted way already. With this on, you choose who answers, and OneClickarr watches that it stays so."), why, pick, other, failed && h("div", { class: "note warn" }, icon("circle-alert"), h("div", {}, failed.error)), spot, h("div", { class: "row wrap" }, button, h("a", { class: "button", href: "#/guides/dns" }, "Read the guide")))), async (on) => { await turnDns(on, choice()); redrawDns(); });
}
let dnsSeen = "";
const dnsNow = () => JSON.stringify([care("dns"), desk.state.dns, jobs("adguard").length, desk.state.jobs.filter((j) => j.apps.includes("adguard"))]);
function redrawDns() { dnsSeen = dnsNow(); document.getElementById("dns")?.replaceWith(dnsPart()); }
const followDns = () => { const card = document.getElementById("dns"); if (card && dnsNow() !== dnsSeen && !(card.contains(document.activeElement) && ["SELECT", "INPUT"].includes(document.activeElement.tagName))) { const open = card.querySelector("details")?.open; redrawDns(); if (open) document.querySelector("#dns details").open = true; } };
// Certificates that this server makes itself, so nobody has to buy a domain for a lock
function sealPart() {
  const s = desk.state.seal, names = Object.keys(desk.state.names || {}).sort(), own = theirNames()?.cert;
  return part("seal", "Certificates made by this server", "Gives your addresses a lock (https) without buying a domain. Your apps accept these certificates by themselves.", () => [
    h("div", { class: "oneline" }, h("div", { class: "tight grow" }, h("h3", {}, "Your phones and computers"), h("p", { class: "dim small" }, "Each one learns once that it can trust your server. Until then it shows a warning when you open an address with https.")), h("a", { class: "button main", href: "/trust", target: "_blank" }, "Set up a device")),
    own ? note(`Your apps have a lock from your own certificate already (${theirCert(own)}). This one is only for the page of OneClickarr, and does not touch yours.`)
      : s.names && names.length > 0 ? h("p", { class: "dim small" }, "Your easy addresses open with a lock too, such as ", h("a", { href: `https://${names[0]}/`, target: "_blank", rel: "noreferrer" }, `https://${names[0]}`), ".")
      : care("names").on ? h("p", { class: "dim small" }, "Another program uses port 443 of this computer, so your easy addresses only open without a lock.") : h("p", { class: "dim small" }, "Switch on Easy addresses above, and every app gets a name with a lock, such as https://jellyfin.home."),
    s.until && h("p", { class: "dim small" }, `It makes a new certificate by itself long before the old one ends on ${new Date(s.until * 1000).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" })}.`)], () => own && note(`Your own certificate gives your apps a lock already (${theirCert(own)}). This one is only for the page of OneClickarr, and would not touch yours.`));
}
// With Nginx Proxy Manager from the App store and a certificate for a whole domain, every app gets a name with a lock
function locksPart() {
  const own = desk.state.apps.proxy, names = desk.state.locks || [], text = "Names such as https://jellyfin.example.com, at a web address of your own. Nginx Proxy Manager does them, so no browser warns you and apps that insist on https work too.";
  const theirs = theirNames();
  if (theirs?.cert) return null;  // Easy addresses says it all
  if (!own || own.there) return h("div", { class: "card", id: "locks" }, line("Names with a lock", own || theirs ? `Your ${theirs?.by || "Nginx Proxy Manager"} was here before OneClickarr, so its names stay yours.${!theirs || theirs.by === "Nginx Proxy Manager" ? " You give an app a name from its three dots, under Give it a name." : ""}` : text, own || theirs ? null : h("a", { class: "button", href: "#/app/proxy" }, "Get it")));
  return part("locks", "Names with a lock", text, () => [names.length ? [h("p", { class: "dim small" }, "Each name goes in front of ", h("b", {}, names[0].slice(names[0].indexOf(".") + 1)), "."), h("div", { class: "facts cols" }, names.map((n) => h("div", { class: "yes" }, icon("lock"), h("a", { href: `https://${n}/`, target: "_blank", rel: "noreferrer", title: n }, n.split(".")[0]))))] : note("One thing is missing: a certificate for your whole domain, which starts with a star, like *.example.com. As soon as Nginx Proxy Manager has it, the names appear by themselves. ", h("a", { href: "#/guides/app/proxy" }, "The guide shows how"), ".")]);
}
// This card follows what happens, without touching the rest of the page
let namesSeen = "";
const namesNow = () => JSON.stringify([care("names"), ownOpens(), already().names, whyNot(), desk.state.seal.names, desk.state.names, desk.state.doors, desk.state.far, desk.state.tailnet, desk.state.apps.adguard?.state, jobs("adguard").length, desk.state.jobs.filter((j) => j.apps.some((a) => ["adguard", "tailscale"].includes(a)))]);
function redrawNames() { namesSeen = namesNow(); document.getElementById("names")?.replaceWith(namesPart()); }
const followNames = () => { const card = document.getElementById("names"); if (card && namesNow() !== namesSeen && !(card.contains(document.activeElement) && document.activeElement.tagName === "SELECT")) redrawNames(); };
function network() {
  namesSeen = namesNow();
  const spot = h("div", {}), out = h("div", {}), code = h("input", { type: "text", placeholder: "Paste the code of the other computer", autocapitalize: "none", spellcheck: "false", autocomplete: "off", "aria-label": "Code of the other computer" }), add = h("button", { class: "main" }, "Add");
  add.addEventListener("click", pressed(add, async () => { await ask("computers", { what: "add", code: code.value }); await refresh(true); again(); toast("It is on your Status page now"); }, spot));
  const show = (fresh) => async () => { const got = await ask("computers", { what: "code", host: location.host, new: fresh }); out.replaceChildren(h("div", { class: "key" }, got.code), h("p", { class: "dim small", style: { "margin-top": "10px" } }, "Paste this on the other computer. It only lets others look at how this one is doing.")); };
  dnsSeen = dnsNow();
  return [namesPart(), dnsPart(), sealPart(), locksPart(),
  !desk.me && part("strangers", "Open this page from the internet", "Off is safe: OneClickarr and the family page then only answer at home and through Tailscale, even when a door in your router is open by mistake.", () => h("div", { class: "note warn" }, icon("circle-alert"), h("div", {}, "Anybody on the internet can now try to guess your password, if your router or a proxy leads here. Tailscale is the safe way in from outside."))),
  part("shown", "Show this computer on another one", "For more than one OneClickarr: the other one then shows how this one is doing.", () => [h("div", { class: "row wrap" }, h("button", { onclick: pressed(null, show(false), out) }, "Show the code"), h("button", { onclick: pressed(null, async () => { if (await sure("Make a new code?", "The old one stops working at once.", "Make a new one")) await show(true)(); }, out) }, "New code")), out]),
  h("div", { class: "card" }, h("h3", {}, "Computers on this page"), desk.state.computers.length > 0 && lines(desk.state.computers.map((c) => line(c.name, c.error || c.at, h("button", { "aria-label": `Remove ${c.name}`, onclick: pressed(null, async () => { await ask("computers", { what: "remove", id: c.id }); await refresh(true); again(); }) }, "Remove")))), h("p", { class: "dim small" }, "On the other computer: Settings, Network, Show this computer on another one."), h("div", { class: "row" }, code, add), spot),
  h("div", { class: "card" }, line("From anywhere", desk.state.tailnet?.on ? `Tailscale is on, as ${desk.state.tailnet.name}.` : "Tailscale lets you and your family use the apps away from home, without opening your router.", h("a", { class: "button", href: "#/app/tailscale" }, desk.state.tailnet?.on ? "Open" : "Get Tailscale")))];
}
// What was here before OneClickarr. Everything can be left alone with its switch.
function before() {
  const a = already(), look = h("button", {}, icon("refresh-cw"), "Look again"), some = foundWords(), none = (what) => h("p", { class: "dim small" }, `${what} was found on this computer. OneClickarr looks again every 15 minutes.`);
  look.addEventListener("click", pressed(look, async () => { await ask("already", { what: "look" }); await refresh(true); again(); toast("Done"); }));
  const running = a.vpn.filter((v) => v.state === "running"), v = care("own_vpn"), mine = a.vpn.find((x) => x.name === v.name), VPN = { running: "Connected", problem: "Not connected", starting: "Connecting", stopped: "Stopped" };
  const vpnLine = (x) => h("div", { class: "oneline" }, h("span", { class: `dot ${x.state}` }), h("div", { class: "tight grow" }, h("h3", {}, x.name), h("p", { class: "dim small" }, `${VPN[x.state]}${x.ip ? `. Others see ${x.ip}` : ""}${x.users.length ? `. Used by ${x.users.length > 4 ? `${x.users.length} containers` : list(x.users)}` : ""}`)), v.on && x.name === v.name ? h("span", { class: "pill good" }, icon("check"), "Used for downloads") : (v.on || running.length > 1) && x.state === "running" && !desk.state.apps.vpn && h("button", { class: "get", "aria-label": `Use ${x.name}`, onclick: pressed(null, async () => { await save("own_vpn", { on: true, name: x.name }); again(); }) }, "Use"));
  const turnVpn = (on) => save("own_vpn", { on, name: on ? v.name && mine ? v.name : running[0]?.name || a.vpn[0]?.name || "" : v.name });
  const b = care("own_backup"), folder = h("input", { type: "text", value: b.folder, placeholder: "/mnt/backups", autocapitalize: "none", spellcheck: "false", autocomplete: "off" }), spot = h("div", {}), use = h("button", {}, b.folder ? "Change" : "Watch it");
  use.addEventListener("click", pressed(use, async () => { await save("own_backup", { folder: folder.value.trim() }); await ask("already", { what: "look" }); await refresh(true); again(); toast("Saved"); }, spot));
  const n = a.names, ups = desk.state.ups.mine, named = n ? Object.entries(n.for) : [], who = (what) => { const [kind, id] = what.split(/:(.*)/); return kind === "app" ? desk.catalog.apps[id]?.name || id : id || "OneClickarr"; };
  return [h("div", { class: "card" }, h("div", { class: "row wrap" }, h("div", { class: "tight grow" }, h("h3", {}, some.length ? `Found: ${list(some)}` : "Nothing was found yet"), h("p", { class: "dim small" }, some.length ? "OneClickarr reads how these are doing. It never changes how you set them up." : "OneClickarr looks every 15 minutes for a VPN, backups, updates and names that you set up yourself.")), look)),
    !desk.me && foldersCard(),
    part("others", "Bring in containers automatically", "Apps you already had get their widgets, plugins and accounts, like the ones OneClickarr installed. They are not moved, changed or started again.", () => note("What came in already stays. You can let go of each one in its settings.")),
    h("div", { class: "card" }, h("h3", {}, "Containers that are not in the App store"), h("p", { class: "dim small" }, "They stand with your apps too. Nothing about them changes."),
      toggle("Save them in the nightly backup", "They keep running meanwhile. You can leave one out on its own page.", care("others").backup, (on) => save("others", { backup: on })),
      toggle("Give them an easy address", care("names").on ? "Such as shop.home. Only those that answer to a new name get one." : "Such as shop.home. This starts when you switch on Easy addresses under Network.", care("others").names, (on) => save("others", { names: on })),
      toggle("Tell me about new versions", "Once a day OneClickarr asks where they come from. It downloads nothing until you press Update.", care("others").news, (on) => save("others", { news: on }))),
    part("own_vpn", "Send downloads through your own Gluetun", desk.state.apps.vpn ? "OneClickarr's own Gluetun does this already." : "Download apps from the App store go through it, so you don't need a second VPN. Your Gluetun itself stays as it is.", () => [a.vpn.map(vpnLine), v.on && !mine && h("div", { class: "note bad" }, icon("circle-alert"), h("div", {}, `${v.name} is gone. The downloads wait and have no internet until it is back.`)), note("If it stops or loses its connection, the downloads stop too. Nothing goes past it.")], () => (a.vpn.length ? a.vpn.map(vpnLine) : none("No Gluetun")), turnVpn),
    part("own_backup", "Show your own backups", "Timers, cron lines and containers that make copies, such as restic, Borg, Duplicati or Kopia. They appear on the Backups page and the Status page, and you get a message when one is late.", () => [
      a.backups.length ? h("div", { class: "list" }, a.backups.map((x) => theirRow(x))) : none("No backup"),
      choose("own_backup", "days", "Say something when the last copy is older than", [[0, "What fits how often it runs"], [1, "1 day"], [2, "2 days"], [3, "3 days"], [7, "1 week"], [14, "2 weeks"], [32, "1 month"]]),
      h("div", { class: "field" }, "Watch a folder", h("span", { class: "hint" }, "For a backup OneClickarr can't find, such as one a NAS or another computer makes. It looks at how old the newest file is."), h("div", { class: "row" }, folder, use), spot),
      a.backups.length + b.skip.length > 0 && h("details", { open: b.skip.length > 0 }, h("summary", {}, "Leave some out"), h("div", { class: "stack" }, a.backups.filter((x) => x.kind !== "folder").map((x) => toggle(x.name, null, true, async () => { await save("own_backup", { skip: [...b.skip, x.id] }); await ask("already", { what: "look" }); await refresh(true); })), b.skip.map((id) => toggle(id, "Left out", false, async () => { await save("own_backup", { skip: b.skip.filter((x) => x !== id) }); await ask("already", { what: "look" }); await refresh(true); }))))]),
    part("own_ups", "Show the UPS this computer has", "When NUT or apcupsd watches a UPS already, OneClickarr listens along: battery, time left, and a message when the power goes out. Shutting down stays with the program that does it now.", () => (ups?.theirs ? line(ups.model || "UPS", `Watched by ${ups.by}`, h("a", { class: "button", href: "#/settings/power" }, "Open")) : ups ? note("OneClickarr watches a UPS itself.") : desk.state.ups.watched ? note(`${desk.state.ups.watched} watches a UPS here, but tells no other program about it. OneClickarr leaves it alone. `, h("a", { href: "#/guides/ups/if-something-goes-wrong" }, "How to let it share"), ".") : none("No UPS with NUT or apcupsd"))),
    desk.state.apps.ntfy?.there && part("own_ntfy", "Use the topics of your own ntfy", "OneClickarr reads which topics your ntfy and your apps use. Its messages come to the same place, and the bell shows them all. Nothing in your ntfy or your apps changes.", () => { const c = desk.state.channel || {}; return c.found ? [line(c.topic, c.found.length ? `Used by ${list(c.found)}` : "The one with the most messages", h("a", { class: "button", href: "#/settings/alerts/phone" }, "Open")), (desk.state.bell?.also || []).length > 0 && note(`The bell also shows ${list(desk.state.bell.also)}.`)] : c.topic ? note("You chose the topic yourself.") : none("No topic"); }),
    part("own_updates", "Leave updates to your own program", "What Watchtower or another program updates already is left out of OneClickarr's round at night, so two never work on the same app.", () => (a.updates.length ? a.updates.map((x) => line(x.name, x.state !== "running" ? `${x.kind}, stopped` : [x.kind, x.does === "tells" ? "only tells you about updates" : x.does === "updates" ? `updates ${x.covers.length === 1 ? "1 container" : `${x.covers.length} containers`}${x.when ? ` ${x.when}` : ""}` : "what it updates is not known"].join(", "), x.covers.length > 0 && h("details", {}, h("summary", {}, "Which"), h("p", { class: "dim small" }, x.covers.join(", "))))) : none("Nothing that updates containers"))),
    part("own_names", "Use your own names", "When Nginx Proxy Manager, Traefik or Caddy gives your apps names, the Open buttons use them instead of a number.", () => (!n ? none("No Nginx Proxy Manager, Traefik or Caddy") : [n.error ? h("div", { class: "note warn" }, icon("circle-alert"), h("div", {}, `${n.by}: ${n.error}`)) : h("p", { class: "dim small" }, `From ${n.by}. ${named.length ? "" : "None of its names leads to an app here."}`),
      named.length > 0 && h("div", { class: "list" }, named.sort((x, y) => who(x[0]).localeCompare(who(y[0]))).map(([what, x]) => h("a", { href: x.url, target: "_blank", rel: "noreferrer" }, h("span", { class: `dot ${x.works ? "running" : x.works === false ? "problem" : ""}` }), h("div", { class: "tight grow" }, h("h3", {}, who(what)), h("p", { class: "dim small" }, `${x.url.replace(/^https?:\/\//, "")}${x.works === false ? ". Does not answer, so the number is used" : x.works === null ? n.unsure ? ". Not checked, but used" : ". The server can't reach it, so this device tries it itself" : ""}`)), icon("external-link")))),
      toggle("Use them without a check", "OneClickarr tries the names on the server and on the device you are using, and takes the number when a name does not open there. With this on it always takes the name.", care("own_names").unsure, (on) => save("own_names", { unsure: on })),
      n.spare > 0 && h("p", { class: "dim small" }, `${n.spare === 1 ? "1 other name leads" : `${n.spare} other names lead`} to something OneClickarr does not know.`)]))];
}
const about = () => [h("div", { class: "card" }, h("div", { class: "row" }, h("img", { src: "/icon.svg", alt: "", width: 56, height: 56 }), h("div", { class: "tight" }, h("h2", {}, "OneClickarr"), h("p", { class: "dim" }, `Version ${desk.state.self.version}`))), h("p", { class: "dim" }, "Your own media server, set up by clicking. It asks nobody for permission and sends nothing about you to anyone."),
  lines(line("Your settings", `In ${desk.state.settings.folder} on this computer.`), desk.state.self.repo && line("Free software", "Anyone may use, share and change OneClickarr, under the GNU AGPL, version 3. Whoever offers a changed one to others has to share the changes too. It comes without a warranty.", h("a", { class: "button", href: `https://github.com/${desk.state.self.repo}`, target: "_blank", rel: "noreferrer" }, "Source code")), line("Licenses", "OneClickarr uses drawings from Lucide, logos from Simple Icons and the fonts Inter, Nunito, Source Serif and Atkinson Hyperlegible Next. Their licenses are in the folder licenses. Every app belongs to its makers.")))];

// words: what somebody might type who looks for it
export const GROUPS = [
  { id: "general", name: "General", icon: "settings", color: "#6b7280", text: () => "Name, time zone, tour", make: general, words: "name time zone address folder live tour" },
  { id: "look", name: "Look", icon: "palette", color: "#c2348b", text: () => (ownStyle() ? "This device has its own" : { auto: "Colors, sizes, menu, names", light: "Light", dark: "Dark" }[style().mode]), make: lookPage, words: "look dark light mode appearance theme color font size customize design background picture wallpaper menu names icons css" },
  { id: "logins", name: "Logins", icon: "key-round", color: "#8a6d1d", text: () => "For your apps and for this page", make: logins, words: "password username login account sign out email change" },
  { id: "alerts", name: "Messages", icon: "bell", color: "#c4231b", text: () => (!care("alerts").on ? "Off" : reaches() ? "On" : "Pick where they go"), make: alerts, words: "alert notification phone push ntfy discord email quiet hours night do not disturb weekly report message test" },
  { id: "updates", name: "Updates", icon: "refresh-cw", color: "#1d6fd1", text: () => (care("updates").on ? `Every night at ${clock(care("updates").hour)}` : "By hand"), make: updates, follow: () => patchesNow?.draw(), words: "automatic update night version new upgrade oneclickarr security patches linux server restart reboot unattended" },
  { id: "downloads", name: "Downloads and space", icon: "download", color: "#7a4fc2", text: () => "Speed, full disks, what is large", make: downloads, words: "speed limit slow night watching disk full space low pause brake large duplicates" },
  { id: "safety", name: "Safety", icon: "shield-check", color: "#248a3d", text: () => (desk.state.look_only ? "Look only is on" : "History, trash, backup test"), make: safety, words: "look only read history undo trash deleted restore backup test check firewall port" },
  { id: "family", name: "Family page", icon: "users", color: "#8944ab", text: () => (care("family").on ? "On" : "Off"), make: family, words: "family friends page news broken report link qr tv phone kids" },
  { id: "network", name: "Network", icon: "globe", color: "#0f766e", text: () => "Easy addresses, encrypted DNS, certificates", make: network, follow: () => { followNames(); followDns(); }, words: "easy address name domain home dns computer several second server tailscale code" },
  { id: "already", name: "Already on this computer", icon: "package-open", color: "#9a5b13", text: () => { const some = foundWords(); const said = some.slice(0, 2).join(", "); return some.length ? `${said[0].toUpperCase()}${said.slice(1)}${some.length > 2 ? " and more" : ""}` : "Gluetun, backups, UPS, names"; }, make: before, words: "already existing own gluetun vpn backup restic borg duplicati kopia cron timer ups nut apcupsd watchtower diun update nginx proxy manager traefik caddy names domain integrate found" },
  { id: "power", name: "Power cuts", icon: "battery-charging", color: "#2f7d32", text: () => (desk.state.ups.mine ? "A UPS is connected" : desk.state.ups.watched ? `${desk.state.ups.watched} watches it` : "Connect a UPS"), make: () => [upsSection()], words: "ups battery power outage shutdown nut" },
  { id: "mail", name: "Outgoing e-mail", icon: "mail", color: "#1d6fd1", text: () => (desk.state.mail ? `From ${desk.state.mail.address}` : "Not set up"), make: () => [mailSection()], words: "smtp mail gmail outgoing send server" },
  { id: "about", name: "About", icon: "info", color: "#5b6472", text: () => `Version ${desk.state.self.version}`, make: about, words: "version license about folder" },
];
// Single settings, for the search field: [what it is called, group, place on that page, more words]
export const FINDS = [["Anime in a folder of its own", "downloads", "anime", "sonarr manga japanese folder tv shows sort seerr"], ["Download to a fast drive first", "downloads", "fast", "ssd nvme cache nas unpack sabnzbd usenet speed"], ["The whole computer in Files", "safety", "whole", "explorer drives usb nas browse"], ["Open this page from the internet", "network", "strangers", "outside remote public port forward access security"], ["Encrypted DNS", "network", "dns", "doh dot https tls private secure quad9 cloudflare unbound adguard spy provider"], ["Dark or light", "look", "colors", "theme look mode appearance"], ["Ready-made looks", "look", "ready", "theme design style preset"], ["Color of buttons", "look", "colors", "accent theme"], ["Background picture", "look", "colors", "wallpaper photo"], ["Text size", "look", "sizes", "large small letters font bigger zoom"], ["App icons", "look", "icons", "shape circle size"], ["What is in the menu", "look", "places", "order hide rename sidebar dock"], ["First page", "look", "place", "start home"], ["Names and icons of your apps", "look", "names", "rename order hide"], ["Your own links", "look", "links", "bookmark router website shortcut"], ["A look for this device only", "look", "devices", "phone browser"], ["Share your look", "look", "file", "export import save"], ["Your own style sheet", "look", "code", "css custom"], ["Standard look", "look", "reset", "start over undo"], ["Take the tour", "general", "tour", "tutorial introduction start help first new show around"], ["Live Status page", "general", "live", "update by itself refresh reload automatic"], ["The bell", "general", "bell", "messages ntfy notifications icon"], ["Warn when an app is too much", "general", "fits", "hardware memory slow heavy requirements"], ["Ask about widgets", "general", "widgets", "status page install question"], ["Time zone", "general", "", "clock"], ["Name of this server", "general", "", ""], ["Address of this server", "general", "", "ip host"], ["The Open button signs you in", "logins", "enter", "automatic sign in login password open"], ["One login for all apps", "logins", "single", "sso single sign on authelia oidc once"], ["Login for your apps", "logins", "", "username password"], ["OneClickarr password", "logins", "", "change"], ["Messages to your phone", "alerts", "alerts", "alert notification push ntfy discord"], ["Security updates for the server", "updates", "patches", "linux patch unattended upgrades system ubuntu debian mint"], ["Restart the server", "updates", "patches", "reboot kernel"], ["Messages from your apps", "alerts", "tellers", "ntfy test sonarr uptime kuma scrutiny notification"], ["Quiet hours", "alerts", "quiet", "night do not disturb"], ["Connect your phone", "alerts", "phone", "ntfy topic follow subscribe server name channel"], ["Weekly report", "alerts", "report", "summary"], ["Use your own Gluetun", "already", "own_vpn", "vpn existing"], ["Your own backups", "already", "own_backup", "restic borg duplicati kopia late folder cron"], ["The UPS this computer has", "already", "own_ups", "nut apcupsd"], ["Leave updates to Watchtower", "already", "own_updates", "diun automatic"], ["Your own names", "already", "own_names", "nginx proxy manager traefik caddy domain https"], ["Update your apps at night", "updates", "updates", "automatic"], ["Look for new versions of OneClickarr", "updates", "self", "update"], ["Pause downloads before a disk is full", "downloads", "brake", "space low"], ["Slower downloads when it matters", "downloads", "speed", "limit hours watching"], ["What takes up space", "downloads", "", "duplicates large unwatched"], ["Look only", "safety", "", "read only change nothing"], ["Look around on this computer", "safety", "", "check firewall port"], ["History and undo", "safety", "history", "back"], ["Trash for deleted apps", "safety", "trash", "restore bring back"], ["Small safety copies", "safety", "spare", "fix damaged database settings copy"], ["Test the backup every month", "safety", "trial", "restore"], ["Page for your family", "family", "family", "friends link qr"], ["News line", "family", "family", ""], ["Easy addresses", "network", "names", "jellyfin.home domain"], ["Certificates made by this server", "network", "seal", "https ssl tls lock self signed trust ca certificate warning not secure device phone"], ["Names with a lock", "network", "locks", "https certificate domain ssl nginx proxy manager"], ["Several computers", "network", "shown", "second server code"], ["Tailscale", "network", "", "anywhere remote"], ["UPS", "power", "", "battery power cut shutdown"], ["Outgoing e-mail", "mail", "", "smtp gmail"]];

// On a wide screen the groups stay on the left and what you picked is next to them. On a phone it is one or the other.
let typed = "";
export function settingsPage(at) {
  const single = !GROUPS.some((g) => g.id === at) && FINDS.find((f) => f[2] === at);  // the name of one setting is enough
  const which = GROUPS.find((g) => g.id === (at === "ups" ? "power" : single ? single[1] : at)), now = which || GROUPS[0], spot = single ? at : which && location.hash.split("/")[3];
  const body = h("nav", { class: "stack", "aria-label": "Settings" }), box = h("input", { type: "search", value: typed, placeholder: "Search the settings", "aria-label": "Search the settings", oninput: () => { typed = box.value; draw(); } });
  const row = (g, title, text, to) => h("a", { href: to, "aria-current": which && to === `#/settings/${which.id}` ? "page" : null }, logo({ icon: g.icon, color: g.color }), h("div", { class: "tight grow" }, h("h3", {}, title), h("p", { class: "dim small" }, text)), icon("chevron-right"));
  const draw = () => {
    const words = typed.trim().toLowerCase().split(/\s+/).filter(Boolean), fits = (text) => words.every((w) => text.toLowerCase().includes(w)), group = (id) => GROUPS.find((g) => g.id === id);
    if (!words.length) return body.replaceChildren(...[GROUPS.slice(0, 3), GROUPS.slice(3, 6), GROUPS.slice(6, 10), GROUPS.slice(10)].map((some) => h("div", { class: "card rowsonly" }, h("div", { class: "list" }, some.map((g) => row(g, g.name, g.text(), `#/settings/${g.id}`))))));
    const single = FINDS.filter(([name, , , more]) => fits(`${name} ${more}`)), whole = GROUPS.filter((g) => fits(`${g.name} ${g.words}`) && !single.some(([, id]) => id === g.id));
    body.replaceChildren(single.length + whole.length ? h("div", { class: "card rowsonly" }, h("div", { class: "list" }, single.map(([name, id, to]) => row(group(id), name, `In ${group(id).name}`, `#/settings/${id}${to ? `/${to}` : ""}`)), whole.map((g) => row(g, g.name, g.text(), `#/settings/${g.id}`)))) : h("p", { class: "dim" }, "No setting has this word. The settings of an app are on the page of that app."));
  };
  draw();
  const main = h("main", { class: `settings panes${which ? " picked" : ""}` }, h("div", { class: "pane-list" }, h("h1", {}, "Settings"), desk.state.look_only && h("div", { class: "note" }, icon("eye"), h("div", {}, "Look only is on. OneClickarr shows everything and changes nothing. ", h("a", { href: "#/settings/safety" }, "Switch it off"))), box, body),
    h("div", { class: "pane" }, h("div", { class: "head" }, back("#/settings", "Settings"), h("h1", {}, now.name)), now.make(spot)));
  return { main, draw: () => now.follow?.(), shown: () => { if (spot) { const el = document.getElementById(spot) || document.querySelector(`[id^="${CSS.escape(spot)}-"]`); el?.scrollIntoView({ block: "center" }); el?.classList.add("shine"); } } };
}
