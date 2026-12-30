// Accounts of other people: add a person once, and they get their own login in every app that was picked.
import { ask, h, icon, logo, pressed, send, sure, toast } from "/ui.js";
import { qr } from "/qr.js";
import { appUrl, desk, getTailscale, jobs, numberUrl, refresh, tailnetSignIn } from "/app.js";

const AGES = [[0, "Everything"], [7, "Up to 7 years"], [10, "Up to 10 years"], [13, "Up to 13 years"], [16, "Up to 16 years"]];
const LIMITS = ["jellyfin", "kavita", "komga"]; // the apps that can keep things from a child
const OWN = { plex: "Plex people make their own account at plex.tv. Then share with them in Plex under Settings, Manage Library Access.", vaultwarden: "Vaultwarden people make their own account on its page, because nobody else may know their main password." };
const WORDS = "apple autumn beach bridge candle canyon castle cherry circle cloud copper cotton daisy desert dolphin dragon eagle ember falcon feather field forest garden ginger glacier harbor hazel honey island jacket jungle kettle ladder lagoon lantern lemon maple marble meadow mirror morning mountain nectar ocean olive orange orchid paper pebble pepper pillow planet pocket puzzle rabbit rainbow river rocket saddle sailor silver spring stone summer sunset thunder tiger timber tulip valley velvet violet walnut willow window winter yellow".split(" ");
const pick = (n) => { const limit = Math.floor(2 ** 32 / n) * n, box = new Uint32Array(1); do crypto.getRandomValues(box); while (box[0] >= limit); return box[0] % n; };
const makePassword = () => `${[1, 2, 3, 4].map(() => WORDS[pick(WORDS.length)]).join("-")}-${10 + pick(90)}`;
const plainName = (show) => show.normalize("NFD").replace(/[^A-Za-z0-9 ]/g, "").trim().toLowerCase().split(/\s+/)[0].replace(/^[0-9]+/, "").slice(0, 20);
const possible = () => desk.catalog.accounts.filter((a) => desk.state.apps[a]);
const nameOf = (a) => desk.catalog.apps[a].name;

function dialog(title, ...body) {
  const box = h("dialog", { "aria-label": title }, h("div", { class: "stack" }, h("h2", {}, title), body)), close = () => { box.close(); box.remove(); };
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(box);
  box.showModal();
  return { box, close };
}

// ---- Adding and changing ----
function personDialog(old) {
  const field = (label, hint, box) => h("label", { class: "field" }, label, hint && h("span", { class: "hint" }, hint), box);
  const text = (more) => h("input", { type: "text", autocapitalize: "none", spellcheck: "false", autocomplete: "off", ...more });
  const show = text({ value: old?.show || "", placeholder: "Anna", autocapitalize: "words" }), name = text({ value: old?.name || "", placeholder: "anna", disabled: Boolean(old) });
  const word = text({ value: old ? "" : makePassword(), placeholder: old ? "Leave empty to keep it" : "" }), email = text({ type: "email", value: old?.email || "", placeholder: "Optional" });
  const age = h("select", {}, (old?.found ? [[-1, "The way it is now"], ...AGES] : AGES).map(([v, t]) => h("option", { value: v, selected: v === (old?.age ?? 0) }, t))), later = h("input", { type: "checkbox", checked: old ? old.later : true });
  const boxes = Object.fromEntries(possible().map((a) => [a, h("input", { type: "checkbox", class: "tick", checked: old ? old.want.includes(a) : true, onchange: () => fit(a) })]));
  // Seerr knows its people from Jellyfin or Emby, so one of them has to be on too
  const fit = (a) => { const players = ["jellyfin", "emby"].filter((p) => boxes[p]); if (!boxes.seerr?.checked || !players.length || players.some((p) => boxes[p].checked)) return; if (a === "seerr") boxes[players[0]].checked = true; else boxes.seerr.checked = false; };
  let own = Boolean(old);
  show.addEventListener("input", () => { if (!own) name.value = plainName(show.value); });
  name.addEventListener("input", () => { own = true; });
  const away = h("input", { type: "checkbox" }); // another home needs Tailscale, so its steps come right after this window
  const spot = h("div", {}), go = h("button", { class: "main" }, old ? "Save" : "Add"), limits = LIMITS.filter((a) => boxes[a]).map(nameOf);
  const form = h("form", { class: "stack" }, field("Name", null, show), field("Username", old ? "It stays the same, because the apps know this person by it." : "What they type to sign in", name),
    h("div", { class: "field" }, h("label", { for: "person-word" }, old ? "New password" : "Password"), old?.secret && h("span", { class: "hint" }, "Apps never tell a password, so OneClickarr does not know theirs. A new one counts in all their apps, and lets you add them to more."), h("div", { class: "row" }, word, h("button", { type: "button", onclick: () => { word.value = makePassword(); } }, "Make one"))),
    field("E-mail address", ["kavita", "komga", "immich"].some((a) => boxes[a]) && "Some apps use it as the sign-in name. Without one, OneClickarr makes up a name that looks like one.", email),
    limits.length > 0 && field("May see", `For children. It works in ${limits.join(", ").replace(/, ([^,]*)$/, " and $1")}, by the age rating of each title.`, age),
    h("div", { class: "field" }, h("span", {}, "Apps"), h("div", { class: "picks" }, Object.entries(boxes).map(([a, box]) => h("label", { class: "pick" }, logo(desk.catalog.apps[a]), h("span", { class: "tight grow" }, h("b", {}, nameOf(a)), h("span", { class: "dim small" }, desk.catalog.apps[a].tagline)), box)))),
    h("label", { class: "check" }, h("span", {}, "Also apps I add later"), later), !old && h("label", { class: "check" }, h("span", {}, "They live somewhere else", h("span", { class: "hint" }, "Then the next window lets their phone, computer or TV in from their own home.")), away), spot, h("div", { class: "row wrap" }, h("button", { type: "button", class: "end", onclick: () => close() }, "Cancel"), go));
  word.id = "person-word";
  form.addEventListener("submit", pressed(go, async () => {
    const done = await ask("people", { what: old ? "change" : "add", id: old?.id, show: show.value, name: name.value, password: word.value, email: email.value, age: Number(age.value), later: later.checked, apps: Object.keys(boxes).filter((a) => boxes[a].checked) });
    close();
    toast(old ? "Saved" : `${show.value.trim()} is being added`);
    await refresh(true);
    const fresh = away.checked && desk.state.people.find((p) => p.id === done.id);
    if (fresh) await farDialog(fresh);
  }, spot));
  const { close } = dialog(old ? `Change ${old.show}` : "Add a person", form);
  if (!old) show.focus();
}

// ---- What to tell them ----
const ADMIN = "https://login.tailscale.com/admin", DOWNLOAD = "https://tailscale.com/download";
const copyText = async (text, box) => { box?.select(); if (navigator.clipboard) await navigator.clipboard.writeText(text); else document.execCommand("copy"); toast("Copied"); };
const usable = (p) => (p.invite && !p.invite.over ? p.invite.link : null);
// How somebody gets in from their own home, in plain words for a message
function wayIn(p, page) {
  const net = desk.state.tailnet, link = usable(p), farUrl = (a) => { const at = new URL(numberUrl(a)); at.hostname = net.name; return at.href; };
  if (!net?.on || !(link || p.far)) return [];
  return ["From your own home:", `1. Get the free app Tailscale on your phone, computer or TV: ${DOWNLOAD}`, link ? `2. Open this invitation, sign in with a Google, Apple or Microsoft account, and accept it: ${link}` : "2. Sign in with the account you used for Tailscale before.",
    "3. In the app, sign in with the same account and switch it on.", ...(page ? [`4. Open your page: ${page}`] : ["4. Then these addresses work everywhere:", ...p.have.filter((a) => appUrl(a)).map((a) => `${nameOf(a)}: ${farUrl(a)}`)])];
}
const pageOf = async (p) => { const got = await ask("family", { id: p.id }); return `http://${desk.state.tailnet.name}:${got.port}/${got.path}`; };

// Lets the devices of one person in through Tailscale, step by step. The window follows what happens.
async function farDialog(first) {
  const body = h("div", { class: "stack" }), who = first.show;
  let shown = "", again = false;
  const { box, close } = dialog(`${who} at their own home`, body), end = (...more) => h("div", { class: "row wrap" }, more, h("button", { class: "end", onclick: () => leave() }, "Close"));
  const draw = async () => {
    const p = desk.state.people.find((x) => x.id === first.id), net = desk.state.tailnet;
    if (!p) return leave();
    const now = JSON.stringify([p.invite, p.far, p.have, net, desk.state.care.family.on, jobs("tailscale"), again]);
    if (now === shown) return;
    shown = now;
    if (!net || !net.on) return body.replaceChildren(h("p", { class: "dim" }, `With Tailscale, ${who} can use your apps from anywhere. It is a free private line, and nothing of your home is open to strangers.`), ...jobs("tailscale"), net ? tailnetSignIn() : jobs("tailscale").length ? "" : h("div", {}, h("button", { class: "main", onclick: pressed(null, async () => { await getTailscale(); }) }, "Get Tailscale")), end());
    if (again || !(usable(p) || p.far)) {
      const link = h("input", { type: "url", placeholder: "https://login.tailscale.com/…", "aria-label": "The invitation", autocomplete: "off" }), all = h("input", { type: "checkbox" }), spot = h("div", {}), go = h("button", { class: "main" }, "Next");
      const form = h("form", { class: "stack" }, h("p", { class: "dim" }, `Make an invitation for ${who} at Tailscale. It lets their devices reach this server and nothing else of your home.`), p.invite?.over && h("div", { class: "note warn" }, icon("info"), h("div", {}, "The last invitation has run out. Tailscale ends them after 30 days.")),
        h("ol", { class: "steps" }, h("li", {}, h("div", { class: "tight" }, h("span", {}, "Open the Machines page. Press the three dots next to ", h("b", {}, net.name.split(".")[0]), ", then ", h("b", {}, "Share"), "."), h("div", {}, h("a", { class: "button", href: `${ADMIN}/machines`, target: "_blank", rel: "noreferrer" }, icon("external-link"), "Open the Machines page")))), h("li", {}, h("span", {}, "Pick ", h("b", {}, "Copy invite link"), " and press ", h("b", {}, "Copy share link"), ".")), h("li", {}, h("div", { class: "stack grow", style: { gap: "10px" } }, h("span", {}, "Paste it here."), link))),
        h("label", { class: "check" }, h("span", {}, "Use it for everybody", h("span", { class: "hint" }, "Only when you switched on Reusable link there. Then you do this once for the whole family.")), all), spot, h("div", { class: "row wrap" }, h("button", { type: "button", class: "end", onclick: () => leave() }, "Close"), go));
      form.addEventListener("submit", pressed(go, async () => { if (!link.value.trim()) throw new Error("Paste the invitation first."); await ask("far", { what: "invite", id: p.id, link: link.value, all: all.checked }); again = false; await refresh(true); shown = ""; await draw(); }, spot));
      return body.replaceChildren(form);
    }
    const family = desk.state.care.family.on, page = family && p.have.length ? await pageOf(p) : null, text = [`Hi ${who}, you can use our apps from your own home now.`, "", ...wayIn(p, page).slice(1)].join("\n"), area = h("textarea", { rows: 9, readonly: true, "aria-label": "The message" });
    area.value = text;
    const makeNew = () => { again = true; draw(); };
    body.replaceChildren(...[p.far ? h("div", { class: "note good" }, icon("check"), h("div", {}, `${who} got in through Tailscale, last on ${new Date(p.far * 1000).toLocaleDateString()}.`)) : h("p", { class: "dim" }, `Send this to ${who}. They do it once for each device.`), area,
      h("div", {}, h("button", { class: "main", onclick: pressed(null, () => copyText(text, area)) }, icon("copy"), "Copy the message")),
      !family && h("div", { class: "note" }, icon("info"), h("div", { class: "stack" }, "Easier for them: a page of their own, with these steps, their apps and help for each device.", h("div", {}, h("button", { onclick: pressed(null, async () => { await ask("care", { what: "set", part: "family", values: { on: true } }); await refresh(true); await draw(); }) }, "Switch on the family page")))),
      usable(p) && h("details", {}, h("summary", {}, `Is ${who} next to you?`), h("div", { class: "stack" }, h("p", { class: "dim small" }, "Point the camera of their phone at these, one after the other."), h("div", { class: "codes" }, [["1. The app", DOWNLOAD], ["2. The invitation", usable(p)], page && ["3. Their page", page]].filter(Boolean).map(([name, to]) => h("div", { class: "scan" }, qr(to, name), h("b", { class: "small" }, name)))))),
      h("details", {}, h("summary", {}, "Good to know"), h("div", { class: "stack" }, h("p", { class: "dim small" }, "They see only this server. To give somebody more of your network, and the easy addresses too, make them a member: on the Users page of Tailscale, press Invite external users, copy that link and use it here. The free plan has room for 6 members, and members can reach all your devices unless you limit it there."), p.invite && h("p", { class: "dim small" }, p.shared ? "This invitation is for everybody." : `This invitation is only for ${who}.`, " Tailscale ends it after 30 days if nobody uses it."), h("p", { class: "dim small" }, "To lock somebody out again, open the Machines page, press the three dots next to this server and Share, and remove them there."))),
      end(h("button", { onclick: makeNew }, "Other invitation"))].filter(Boolean));
  };
  const timer = setInterval(() => { if (!box.isConnected) clearInterval(timer); else refresh(true).then(draw).catch(() => {}); }, 2500), leave = () => { clearInterval(timer); close(); refresh().catch(() => {}); };
  box.addEventListener("cancel", () => clearInterval(timer));
  await draw();
}

async function tellDialog(p) {
  const { password, home } = await ask("people", { what: "message", id: p.id }), mails = p.have.filter((a) => ["komga", "immich"].includes(a));
  const local = ["localhost", "127.0.0.1"].includes(location.hostname), link = (a) => (local && home ? appUrl(a, "", true).replace(location.hostname, home) : appUrl(a, "", true));
  const others = p.have.filter((a) => (mails.includes(a) ? p.mails[a] : p.names[a]));
  const way = wayIn(p, desk.state.care.family.on && desk.state.tailnet?.on && (usable(p) || p.far) ? await pageOf(p) : null);
  const lines = [`Hi ${p.show}, here is your login.`, "", `Username: ${p.name}`, mails.some((a) => !others.includes(a)) && `In ${mails.filter((a) => !others.includes(a)).map(nameOf).join(" and ")}: ${p.sign_in}`, ...others.map((a) => `In ${nameOf(a)}: ${mails.includes(a) ? p.mails[a] : p.names[a]}`), `Password: ${password || "the one you already use"}`, "", ...p.have.filter((a) => appUrl(a)).map((a) => `${nameOf(a)}: ${link(a)}`), p.boss && ["", `You are an admin. This is the page of the server: ${local && home ? location.origin.replace(location.hostname, home) : location.origin}`].join("\n"), p.have.includes("jellyfin") && desk.state.apps.jellyfin?.moonfin && "On a phone or TV, get the app Moonfin. It asks for the address of Jellyfin.", "", "These addresses work on the home network.", ...(way.length ? ["", ...way] : [])].filter((l) => l || l === "");
  const box = h("textarea", { rows: Math.min(18, lines.length + 1), readonly: true, "aria-label": "The message" });
  box.value = lines.join("\n");
  const copy = async () => { box.select(); if (navigator.clipboard) await navigator.clipboard.writeText(box.value); else document.execCommand("copy"); toast("Copied"); };
  const { close } = dialog(`A message for ${p.show}`, h("p", { class: "dim" }, "Copy it and send it to them. It has their password in it, so pick a private way."), box,
    local && !home && h("div", { class: "note warn" }, icon("info"), h("div", {}, "You opened OneClickarr as localhost, and that only works on this computer. Open it with the address of this computer first, then come back for the message.")),
    h("div", { class: "row wrap" }, h("button", { class: "end", onclick: () => close() }, "Close"), h("button", { class: "main", onclick: copy }, icon("copy"), "Copy")));
}

// The link of one person to the page for the family
async function familyDialog(p) {
  if (!desk.state.care.family.on) {
    if (!(await sure("Switch on the page for your family?", "A simple page of its own: what works, their apps, and how to set up a phone or TV. They can't change or see anything of your server. You can switch it off again in Settings.", "Switch on"))) return;
    await ask("care", { what: "set", part: "family", values: { on: true } });
    await refresh(true);
  }
  const body = h("div", { class: "stack" }), draw = (got) => {
    const local = ["localhost", "127.0.0.1"].includes(location.hostname), host = local && got.home ? got.home : location.hostname, link = `http://${host}:${got.port}/${got.path}`, box = h("input", { type: "text", readonly: true, value: link, "aria-label": "The link" });
    const copy = async () => { box.select(); if (navigator.clipboard) await navigator.clipboard.writeText(link); else document.execCommand("copy"); toast("Copied"); };
    body.replaceChildren(h("p", { class: "dim" }, `This link is only for ${p.show} and works like a key. They open it once, and their phone remembers it.`), h("div", { class: "scan" }, qr(link, `The link of ${p.show}`), h("p", { class: "dim small" }, `Point the camera of ${p.show}'s phone at it, or send the link.`)), h("div", { class: "row" }, box, h("button", { class: "main", onclick: pressed(null, copy) }, icon("copy"), "Copy")),
      local && !got.home ? h("div", { class: "note warn" }, icon("info"), h("div", {}, "You opened OneClickarr as localhost, and that only works on this computer. Open it with the address of this computer, then come back for the link.")) : "",
      h("p", { class: "dim small" }, "This link works in your home. ", h("button", { class: "bare-link", onclick: () => { close(); farDialog(p).catch((e) => toast(e.message)); } }, "For their own home")), h("div", { class: "row wrap" }, h("button", { onclick: pressed(null, async () => { if (await sure("Make a new link?", "The old link stops working at once.", "Make a new one")) draw(await ask("family", { id: p.id, what: "new" })); }) }, "New link"), h("a", { class: "button", href: link.replace("/#", "/?look#"), target: "_blank", rel: "noreferrer" }, "Open"), h("button", { class: "end", onclick: () => close() }, "Close")));
  };
  draw(await ask("family", { id: p.id }));
  const { close } = dialog(`The page of ${p.show}`, body);
}

function card(p) {
  const shut = Boolean(desk.me && p.boss); // an admin can't change another one, and their own account only in Settings
  const apps = p.want.filter((a) => desk.state.apps[a]);
  const remove = async () => {
    const kept = p.have.filter((a) => ["nextcloud", "immich"].includes(a)).map(nameOf);
    if (await sure(`Remove ${p.show}?`, `Their account is deleted in ${apps.map(nameOf).join(", ")}, and what they watched and read there is forgotten.${kept.length ? ` Their files in ${kept.join(" and ")} stay, and only the login is closed.` : ""}`, "Remove")) { await ask("people", { what: "remove", id: p.id }); await refresh(true); }
  };
  return h("div", { class: "card" }, h("div", { class: "row" }, h("span", { class: "face", "aria-hidden": "true" }, p.show[0].toUpperCase()), h("div", { class: "tight grow" }, h("div", { class: "row wrap", style: { gap: "4px 8px" } }, h("h2", {}, p.show), p.boss && h("span", { class: "pill good" }, "Admin")), h("p", { class: "dim small" }, p.name, p.age > 0 ? `, up to ${p.age} years` : "", p.found ? ", was in your apps already" : ""), p.far && h("p", { class: "dim small" }, `Got in from outside on ${new Date(p.far * 1000).toLocaleDateString()}`)), !shut && p.have.length > 0 && h("button", { onclick: pressed(null, () => tellDialog(p)) }, icon("mail"), "Send login")),
    apps.length > 0 ? h("div", { class: "row wrap" }, apps.map((a) => h("span", { class: `pill ${p.snags[a] ? "warn" : p.have.includes(a) ? "good" : ""}` }, icon(p.snags[a] ? "circle-alert" : p.have.includes(a) ? "check" : "refresh-cw"), nameOf(a)))) : h("p", { class: "dim small" }, "No app is picked."),
    Object.entries(p.snags).filter(([a]) => desk.state.apps[a]).map(([a, why]) => h("div", { class: "note warn" }, icon("circle-alert"), h("div", {}, h("b", {}, `${nameOf(a)}: `), why))),
    shut ? h("p", { class: "dim small" }, p.id === desk.me.id ? "This is you. Your password is in Settings, under Logins." : "Only the owner of this server can change another admin.") : h("div", { class: "row wrap" }, h("button", { onclick: () => personDialog(p) }, "Change"), !desk.me && h("button", { onclick: p.boss ? pressed(null, () => noAdmin(p)) : () => (p.secret ? toast(`Give ${p.show} a new password first`) : adminDialog(p)) }, p.boss ? "Remove admin" : "Make admin"), p.have.length > 0 && h("button", { onclick: pressed(null, () => familyDialog(p)) }, icon("qr-code"), "Family page"), p.have.length > 0 && h("button", { onclick: pressed(null, () => farDialog(p)) }, icon("globe"), "At their home"), Object.keys(p.snags).length > 0 && h("button", { onclick: pressed(null, async () => { await ask("people", { what: "change", id: p.id, show: p.show, email: p.email, age: p.age, later: p.later, apps: p.want }); await refresh(true); }) }, "Try again"), h("button", { class: "end bad", onclick: pressed(null, remove) }, "Remove")));
}

const look = () => h("button", { onclick: pressed(null, async () => { await ask("people", { what: "look" }); toast("Looking. Accounts that are in your apps already show up here"); await refresh(true); }) }, icon("search"), "Find accounts in my apps");
// Admins: only the owner makes them, with their password
const MAY = ["Sign in to OneClickarr with their own name and password, and change everything here", "Manage your apps, films, photos and files", "Add and remove other people"];
const MAYNOT = ["Remove you, change your login or see your password", "Decide who is an admin", "Open Portainer or add apps that control the whole computer"];
const facts = (list, look, tone) => h("div", { class: "facts" }, list.map((t) => h("div", { class: tone }, icon(look), h("span", {}, t))));
function adminDialog(p) {
  const word = h("input", { type: "password", autocomplete: "current-password" }), spot = h("div", {}), go = h("button", { class: "main" }, "Make admin");
  const form = h("form", { class: "stack" }, h("p", { class: "dim" }, `Pick somebody you trust like yourself. ${p.show} can then:`), facts(MAY, "check", "yes"), h("p", { class: "dim" }, `You stay the owner. ${p.show} can't:`), facts(MAYNOT, "x", "dim"),
    h("p", { class: "dim small" }, "Should an app lose your account or your rights, OneClickarr puts them back and tells you."), h("label", { class: "field" }, "Your OneClickarr password", word), spot, h("div", { class: "row wrap" }, h("button", { type: "button", class: "end", onclick: () => close() }, "Cancel"), go));
  form.addEventListener("submit", pressed(go, async () => { await send("/api/boss", { id: p.id, password: word.value }); close(); toast(`${p.show} is becoming an admin`); await refresh(true); }, spot));
  const { close } = dialog(`Make ${p.show} an admin?`, form);
  word.focus();
}
const noAdmin = async (p) => { if (await sure(`Take the admin rights of ${p.show} back?`, `${p.show} is signed out of OneClickarr at once, and has a normal account in every app again. Their own things stay.`, "Take back")) { await ask("people", { what: "boss", id: p.id, on: false }); await refresh(true); } };

export function peoplePage() {
  const body = h("div", { class: "stack", style: { gap: "28px" } });
  const main = h("main", { class: "narrow" }, h("div", { class: "head" }, h("h1", {}, "Accounts"), h("p", {}, "Give family and friends their own login. Add a person once, and they are in every app you pick.")), body);
  const draw = () => {
    const here = [...new Set(desk.state.others.filter((o) => desk.catalog.accounts.includes(o.app) && !desk.state.apps[o.app]).map((o) => nameOf(o.app)))].slice(0, 4);
    const list = desk.state.people, own = Object.keys(OWN).filter((a) => desk.state.apps[a]);
    body.replaceChildren(...[...jobs().slice(0, 2), ...list.map(card),
      !possible().length ? h("div", { class: "card" }, h("div", { class: "head" }, h("h2", {}, "First an app"), h("p", {}, here.length ? `${here.join(" and ")} ${here.length > 1 ? "run" : "runs"} on this server already. ${desk.state.look_only ? "While Look only is on, OneClickarr leaves the accounts in there alone. Switch it off in Settings, bring the app in," : "Bring it in on the Apps page,"} and everybody who has an account there shows up here.` : `Install something to share, then come back here. These work: ${desk.catalog.accounts.map(nameOf).join(", ")}.`)), h("div", {}, h("a", { class: "button main", href: "#/store" }, "Open the App store")))
        : list.length ? h("div", { class: "row wrap" }, h("button", { onclick: () => personDialog() }, icon("plus"), "Add another person"), look())
          : h("div", { class: "card" }, h("div", { class: "head" }, h("h2", {}, "Everybody gets their own"), h("p", {}, "Their own list of what they watched, their own books and photos, and no way to change your server. You keep your own login for yourself.")), h("div", { class: "row wrap" }, h("button", { class: "main", onclick: () => personDialog() }, "Add a person"), look())),
      own.length > 0 && h("div", { class: "note" }, icon("info"), h("div", {}, own.map((a) => OWN[a]).join(" "))),
      h("p", { class: "dim small" }, "New to this? ", h("a", { href: "#/guides/people" }, "Read the guide"), ".")].filter(Boolean));
  };
  draw();
  return { main, draw };
}
