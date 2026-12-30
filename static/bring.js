// Apps that were on this computer before OneClickarr: finding them, bringing them in, and letting them go again.
import { ask, back, h, icon, logo, pressed, sure } from "/ui.js";
import { desk, jobs, start } from "/app.js";
import { lookOnly } from "/settings.js";
import { widgetFields } from "/widgets.js";

export const found = () => (desk.state.others || []).filter((o) => o.can);
const spec = (o) => desk.catalog.apps[o.app];
const ASKS = { jellyfin: "name", emby: "name", qbittorrent: "name", transmission: "name", nzbget: "name", audiobookshelf: "name", kavita: "name", navidrome: "name", romm: "name", adguard: "name", portainer: "name", bindery: "name", komga: "email", immich: "email" };
const names = (list) => list.join(", ").replace(/, ([^,]*)$/, " and $1");

// Those that came in by themselves and only open with a login
export const locked = () => Object.keys(desk.state.apps).filter((a) => desk.state.apps[a].there?.waits);
export function foundNews() {
  const list = locked(), some = names(list.slice(0, 3).map((a) => desk.catalog.apps[a].name)) + (list.length > 3 ? " and more" : "");
  if (list.length) return { title: list.length === 1 ? `Sign in to ${some} once` : `Sign in to ${list.length} apps once`, text: `${list.length === 1 ? "It runs" : `${some} run`} like before. With the login you also see what goes on there, and its plugins and accounts.`.replace(/its plugins/, list.length === 1 ? "its plugins" : "their plugins") };
  const kinds = [...new Set(found().filter((o) => !o.hidden && !o.left && (o.why || !desk.state.care.others.on)).map((o) => o.app))];
  if (!kinds.length) return null;
  return { title: kinds.length === 1 ? "You already have an app" : `You already have ${kinds.length} apps`, text: `Bring in ${names(kinds.map((a) => desk.catalog.apps[a].name))}. Nothing is moved.` };
}
// For the App store: what runs here and does not come in by itself. What comes in by itself does so within two minutes, and needs no words
export function waiting() {
  const { look_only, care } = desk.state;
  return found().filter((o) => !o.hidden && !o.left && (look_only || !care.others.on || o.why || o.state === "stopped")).filter((o, i, all) => all.findIndex((x) => x.app === o.app) === i);
}
// One login for all of them, because most people use the same one, and room for those that have their own
function loginPart() {
  const list = locked(), spot = h("div", {}), go = h("button", { class: "main" }, "Sign in"), user = h("input", { type: "text", autocapitalize: "none", spellcheck: "false", autocomplete: "off", value: desk.state.settings.user }), word = h("input", { type: "password", autocomplete: "off" });
  if (!list.length) return null;
  const rows = list.map((a) => {
    const mail = ASKS[a] === "email", own = { user: h("input", { type: "text", autocapitalize: "none", spellcheck: "false", autocomplete: "off", "aria-label": `${mail ? "E-mail address" : "Username"} for ${desk.catalog.apps[a].name}`, placeholder: mail ? "E-mail address" : "Username" }), word: h("input", { type: "password", autocomplete: "off", "aria-label": `Password for ${desk.catalog.apps[a].name}`, placeholder: "Password" }) };
    const fields = h("div", { class: "row wrap" }, own.user, own.word), other = h("input", { type: "checkbox", checked: mail, onchange: () => { fields.hidden = !other.checked; } });
    fields.hidden = !mail;
    return { a, other, own, el: h("div", { class: "bring" }, h("div", { class: "pick" }, logo(desk.catalog.apps[a]), h("span", { class: "tight grow" }, h("b", {}, desk.catalog.apps[a].name), mail && h("span", { class: "dim small" }, "Signs in with an e-mail address"))), h("div", { class: "stack", style: { padding: "0 14px 14px" } }, !mail && h("label", { class: "check" }, h("span", {}, "It has another login"), other), fields)) };
  });
  const form = h("form", { class: "stack" }, h("div", { class: "head" }, h("h2", {}, "Sign in once"), h("p", { class: "dim" }, "These opened by themselves so far, but only their login shows what goes on inside. Use the one of the administrator. It stays on this computer.")),
    list.length > 1 || !ASKS[list[0]] || ASKS[list[0]] === "name" ? h("div", { class: "card" }, h("label", { class: "field" }, "Username", user), h("label", { class: "field" }, "Password", word)) : "", h("div", { class: "picks" }, rows.map((r) => r.el)), spot, h("div", { class: "row wrap" }, h("a", { class: "button", href: "#/" }, "Later"), go));
  form.addEventListener("submit", pressed(go, async () => {
    const with_ = rows.map((r) => (r.other.checked ? [r.a, r.own.user.value.trim(), r.own.word.value] : [r.a, user.value.trim(), word.value])).filter(([, , w]) => w);
    if (!with_.length) throw new Error("Type a password first.");
    for (const [a, u, w] of with_) await start("login", { app: a, user: u, password: w });
    location.hash = "#/";
  }, spot));
  return form;
}
// What to know before a login changes. Shown when it matters
const sameMore = () => h("ul", { class: "dim small plainlist", hidden: true }, !desk.state.settings.email && h("li", {}, "Your e-mail address in them stays, because you have not told OneClickarr one. Type it under ", h("a", { href: "#/settings/logins" }, "Settings, Logins"), " first if you want to change that too."), [
  "Phones, TVs and other devices may ask you to sign in once more, with the new login.",
  "Sonarr, Radarr, Lidarr and Prowlarr are told about the new login of a download app. Other programs that sign in with the old one, such as a dashboard, need the new one from you.",
  "A copy of the settings is kept first, except for Immich, Nextcloud and RomM, whose database is a container of its own. If the new login does not open the same account, the old one comes back."].map((t) => h("li", {}, t)));
// Apps that are in already: which login each one has, and one button to give them the same
function samePart() {
  const all = Object.entries(desk.state.apps).filter(([, o]) => o.there && !o.there.waits), can = all.filter(([, o]) => o.there.same === "can"), yes = all.filter(([, o]) => o.there.same === "yes"), not = all.filter(([, o]) => !["can", "yes"].includes(o.there.same));
  if (desk.me || desk.state.look_only || !can.length && !yes.length) return null;
  const { user, email } = desk.state.settings, name = (a) => desk.catalog.apps[a].name, spot = h("div", {}), go = h("button", { class: "main" }), more = sameMore();
  more.hidden = false;
  const rows = can.map(([a]) => { const says = h("span", { class: "dim small" }, "One moment"), tick = h("input", { type: "checkbox", class: "tick", disabled: true, onchange: () => draw() }); return { a, says, tick, pick: null, el: h("div", { class: "bring" }, h("label", { class: "pick" }, logo(desk.catalog.apps[a]), h("span", { class: "tight grow" }, h("b", {}, name(a)), says), tick)) }; });
  const reason = (a, text) => h("div", {}, icon("info"), h("span", {}, h("b", {}, name(a)), `: ${text}`)), why = h("div", { class: "facts" }, not.map(([a, o]) => reason(a, o.there.same))), cant = h("details", {}, h("summary", {}, "Where OneClickarr can't change it"), why), notes = h("div", { class: "card" }, more);
  const draw = () => { const on = rows.filter((r) => r.tick.checked); cant.hidden = !why.children.length; notes.hidden = go.hidden = !rows.length; go.disabled = !on.length; go.replaceChildren(on.length === 1 ? `Change my login in ${name(on[0].a)}` : `Change my login in ${on.length} apps`); };
  const others = (n) => (n > 0 ? ` ${n === 1 ? "The other account" : `The ${n} other accounts`} there ${n === 1 ? "stays" : "stay"} as ${n === 1 ? "it is" : "they are"}.` : "");
  for (const r of rows) ask("same", { what: "look", apps: [{ app: r.a }] }).then(({ apps }) => {
    const s = apps[r.a], ready = () => { r.tick.disabled = false; r.tick.checked = true; draw(); };
    if (s.why) { r.el.remove(); rows.splice(rows.indexOf(r), 1); why.append(reason(r.a, s.why)); return draw(); }
    if (s.pick) {
      r.pick = h("select", { "aria-label": `Your account in ${name(r.a)}`, onchange: () => { r.tick.disabled = !r.pick.value; r.tick.checked = Boolean(r.pick.value); draw(); } }, h("option", { value: "" }, "Which one is yours?"), s.pick.map((p) => h("option", { value: p.id }, p.name)));
      r.says.replaceChildren("More than one account there manages everything.");
      return r.el.append(h("div", { style: { padding: "0 14px 14px" } }, r.pick));
    }
    r.says.replaceChildren(`Your account ${s.now} gets ${s.keeps === "name" ? `your ${s.mail ? "e-mail address and " : ""}password. Its username can't be changed there` : s.keeps === "mail" ? "your password. Its e-mail address can't be changed there" : s.mail ? "your name, e-mail address and password" : "your name and password"}.${others(s.others)}`);
    ready();
  }).catch((e) => r.says.replaceChildren(e.message));
  const form = h("form", { class: "stack" }, h("div", { class: "head" }, h("h2", {}, "One login for the apps you had"), h("p", { class: "dim" }, `The account you have in each app gets the name ${user}${email ? `, the e-mail address ${email}` : ""} and your OneClickarr password. It stays the same account, with everything in it. No second one is made.`)),
    rows.length > 0 && h("div", { class: "picks" }, rows.map((r) => r.el)), rows.length > 0 && notes, yes.length > 0 && h("div", { class: "note" }, icon("circle-check"), h("div", {}, `${names(yes.map(([a]) => name(a)))} ${yes.length === 1 ? "opens" : "open"} with it already.`)),
    cant, spot, rows.length > 0 && h("div", {}, go));
  form.addEventListener("submit", pressed(go, async () => { await start("same", { apps: rows.filter((r) => r.tick.checked).map((r) => ({ app: r.a, account: r.pick?.value || null })) }); location.hash = "#/"; }, spot));
  draw();
  return form;
}
export function bringPage() {
  const top = h("div", { class: "stack" }), spot = h("div", {}), list = h("div", { class: "picks" }), go = h("button", { class: "main" });
  const user = h("input", { type: "text", autocapitalize: "none", spellcheck: "false", autocomplete: "off", value: desk.state.settings.user }), word = h("input", { type: "password", autocomplete: "off" });
  const rows = found().map((o) => {
    const asks = ASKS[o.app], twin = found().find((x) => x.app === o.app) !== o;
    const own = { user: h("input", { type: "text", autocapitalize: "none", spellcheck: "false", autocomplete: "off", "aria-label": `${asks === "email" ? "E-mail address" : "Username"} for ${o.name}`, placeholder: asks === "email" ? "E-mail address" : "Username" }), word: h("input", { type: "password", autocomplete: "off", "aria-label": `Password for ${o.name}`, placeholder: "Password" }) };
    const other = h("input", { type: "checkbox", onchange: () => draw() }), tick = h("input", { type: "checkbox", class: "tick", checked: !twin && (!o.left || found().every((x) => x.left)), onchange: () => { if (tick.checked) for (const r of rows) if (r.o !== o && r.o.app === o.app) r.tick.checked = false; draw(); } });
    const mail = asks === "email";
    if (mail) other.checked = true;
    const more = asks && h("div", { class: "stack", style: { padding: "0 14px 14px" } }, !mail && h("label", { class: "check" }, h("span", {}, "It has another login"), other), h("div", { class: "row wrap" }, own.user, own.word));
    return { o, asks, tick, other, own, more, el: h("div", { class: "bring" }, h("label", { class: "pick" }, logo(spec(o)), h("span", { class: "tight grow" }, h("b", {}, spec(o).name), h("span", { class: "dim small" }, `${o.name}${o.state === "stopped" ? ", stopped. It is started for this" : ""}`), o.why && h("span", { class: "dim small" }, `Not by itself, because ${o.why}.`)), tick), more) };
  });
  const shared = h("div", { class: "card" }, h("div", { class: "head" }, h("h2", {}, "The login you use in them"), h("p", { class: "dim" }, "OneClickarr signs in once, to show what is going on there and to manage plugins and accounts. Use the login of the administrator. It stays on this computer.")), h("label", { class: "field" }, "Username", user), h("label", { class: "field" }, "Password", h("span", { class: "hint" }, "You can leave it empty and type it later. OneClickarr then only starts, stops and updates them."), word));
  const me = desk.state.settings, same = h("input", { type: "checkbox" }), sameBox = h("div", { class: "card" }, h("label", { class: "check" }, h("span", {}, "Use my OneClickarr login in them", h("span", { class: "hint" }, `The account you have in each app gets the name ${me.user}${me.email ? `, the e-mail address ${me.email}` : ""} and your OneClickarr password. It stays the same account, with everything in it. No second one is made.`)), same), sameMore());
  sameBox.querySelector("ul").prepend(h("li", {}, "OneClickarr needs the login you have there now, to find your account. Where you leave it empty, the login stays as it is until you type it."));
  same.addEventListener("change", () => { sameBox.querySelector("ul").hidden = !same.checked; });
  const spotFor = h("div", {}), wants = widgetFields();
  let widgets = null;
  const draw = () => {
    const on = rows.filter((r) => r.tick.checked);
    shared.hidden = !on.some((r) => r.asks && !r.other.checked);
    for (const r of rows) if (r.more) { r.more.hidden = !r.tick.checked; r.more.lastChild.hidden = !r.other.checked; }
    widgets = wants([...new Set(on.map((r) => r.o.app))]);
    spotFor.replaceChildren(...[widgets.el].filter(Boolean));
    go.disabled = !on.length;
    const word = on.length === 1 ? spec(on[0].o).name : `${on.length} apps`;
    go.replaceChildren(desk.state.look_only ? `Switch Look only off and bring in ${word}` : `Bring in ${word}`);
  };
  list.append(...rows.map((r) => r.el));
  const form = h("form", { class: "stack", style: { gap: "28px" } }, list, shared, !desk.me && sameBox, spotFor, h("details", {}, h("summary", {}, "What happens, and what does not"), h("div", { class: "facts" }, [
    ["check", "They stay where they are, with the same settings, folders and addresses. They are not even started again."], ["check", "Their plugins show up on the Plugins page, and the accounts of other people on the Accounts page."], ["check", "New apps you install are connected to them, where both see the same folders."], ["check", "Their settings go along in your backups."], ["x", "Nothing in them is changed or deleted, apart from your login when you ask for that. How they are made stays in your own hands, for example in your compose file."], ["undo-2", "Let go at any time. They then go on as if OneClickarr had never been there."]].map(([i, t]) => h("div", { class: i === "check" ? "yes" : "" }, icon(i), h("span", {}, t))))),
    desk.state.look_only && h("div", { class: "note" }, icon("eye"), h("div", {}, "Look only is on. Bringing apps in switches it off, and from then on OneClickarr may connect your apps to each other. Before it writes into one of them for the first time, it keeps a copy of its settings. If one of your containers stops in the first hour, Look only comes back by itself.")),
    spot, h("div", { class: "row wrap" }, h("a", { class: "button", href: "#/" }, "Not now"), go));
  form.addEventListener("submit", pressed(go, async () => {
    const apps = rows.filter((r) => r.tick.checked).map((r) => ({ name: r.o.name, ...(r.asks ? (r.other.checked ? { user: r.own.user.value, password: r.own.word.value } : word.value ? { user: user.value, password: word.value } : {}) : {}) }));
    const leave = rows.filter((r) => !r.tick.checked && !apps.some((a) => a.name === r.o.name)).map((r) => r.o.name);
    if (desk.state.look_only) await lookOnly(false, leave);
    await start("bring", { apps, leave, same: same.checked && !desk.me, widgets: widgets.read() });
    location.hash = "#/apps";
  }, spot));
  const main = h("main", { class: "narrow" }, h("div", { class: "head" }, back("#/apps", "Apps"), h("h1", {}, "Apps you already have"), h("p", {}, "They stay where they are and keep their settings.")), top, loginPart(), rows.length ? [h("div", { class: "head" }, h("h2", {}, "Not looked after yet"), h("p", { class: "dim" }, "Pick the ones OneClickarr should look after. The rest stays the way it is.")), form] : !locked().length && h("div", { class: "card" }, h("p", {}, "There is nothing to bring in. Other containers are on the ", h("a", { href: "#/apps/others" }, "Apps page"), ", where you can start, stop and update them.")), samePart());
  draw();
  const drawTop = () => top.replaceChildren(...jobs().slice(0, 2));
  drawTop();
  return { main, draw: drawTop };
}

// In the settings of an app that was here before
export function thereSettings(id) {
  const own = desk.state.apps[id], t = own.there, s = desk.catalog.apps[id], spot = h("div", {});
  const user = h("input", { type: t.asks === "email" ? "email" : "text", value: t.user, autocapitalize: "none", spellcheck: "false", autocomplete: "off" }), word = h("input", { type: "password", autocomplete: "off", placeholder: t.user ? "Leave empty to keep it" : "" }), save = h("button", { class: "main" }, "Sign in");
  save.addEventListener("click", pressed(save, async () => { if (!word.value) throw new Error("Type the password too."); await start("login", { app: id, user: user.value, password: word.value }); word.value = ""; }, spot));
  const letGo = async () => {
    if (await sure(`Let go of ${s.name}?`, "It goes on running exactly like now. OneClickarr forgets its login, and people who are only in this app disappear from the Accounts page. You can bring it in again.", "Let go")) { await start("let_go", { app: id }); location.hash = "#/apps"; }
  };
  const row = (title, text, button) => h("div", {}, h("div", { class: "tight grow" }, h("h3", {}, title), h("p", { class: "dim small" }, text)), button);
  return [h("div", { class: "note" }, icon("info"), h("div", {}, `You had ${s.name} before OneClickarr, as the container `, h("b", {}, t.name), ". Its port, folders and other settings are changed where you made it, for example in your compose file. OneClickarr notices that by itself.")),
    t.asks && h("div", { class: "card" }, h("h3", {}, t.open ? "Opens without a login" : t.signed ? "Signed in" : t.shut ? "Your login is saved" : "OneClickarr needs its login"),
      t.shut ? h("div", { class: "note warn" }, icon("clock"), h("div", {}, `${s.name} lets nobody sign in from this server until ${new Date(t.shut * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}, because a wrong password was tried several times. OneClickarr tries your login then by itself. If it was mistyped, type it again now.`)) : null,
      t.open ? h("p", { class: "dim small" }, `Nobody has to sign in to ${s.name}, so there is nothing to type. If you give it a login, type it here afterwards.`) : null, h("p", { class: "dim small" }, "Of the administrator. With it, OneClickarr shows what is going on there and manages plugins and accounts."), h("label", { class: "field" }, t.asks === "email" ? "E-mail address" : "Username", user), h("label", { class: "field" }, "Password", word), h("div", {}, save), spot),
    h("div", { class: "card" }, h("div", { class: "list" },
      t.keeps ? row("Update", "OneClickarr never updates an Immich you had before. Its photos and its database have to stay together, and it can't save both first. Update it the way you set it up.") : row("Update", "Gets the newest version of the same image and starts it with the settings it has. If it does not start, the old one comes back.", h("button", { onclick: pressed(null, () => start("update", { apps: [id] })) }, "Update")),
      row("Connect again", "Looks where it answers, and repeats the links to your other apps. It changes only what is missing.", h("button", { onclick: pressed(null, () => start("connect", { app: id })) }, "Connect")),
      !desk.me && ["can", "yes"].includes(t.same) && row("Your OneClickarr login", t.same === "yes" ? "Your account there has the same name and password as OneClickarr." : "Give the account you have there the same name, e-mail address and password. No second one is made.", t.same === "can" && h("a", { class: "button", href: "#/bring" }, "Change")),
      !t.saved && row("Not in your backups", "Its database is a container of its own, and only copying the folder could give a broken copy. Use its own way to make backups.", null),
      row("Let go", "OneClickarr stops looking after it. The app itself goes on like now.", h("button", { onclick: pressed(null, letGo) }, "Let go"))))].filter(Boolean);
}
