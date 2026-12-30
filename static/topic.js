// The topic of ntfy: what it is, and connecting a phone to it, step by step.
import { ask, copyable, h, icon, pressed, send, sureWithPassword, toast } from "/ui.js";
import { desk, refresh } from "/app.js";
import { already, ownUrl } from "/already.js";
import { qr } from "/qr.js";

const agent = navigator.userAgent, here = /Android/.test(agent) ? "android" : /iPhone|iPad/.test(agent) ? "iphone" : null;
let phone = here || "android", far = null, open = { own: false, online: false };
const channel = (online) => (online ? { topic: desk.state.care.alerts.topic, followed: desk.state.care.alerts.followed } : desk.state.channel);
export const connected = (online) => Boolean(channel(online)?.topic);

// Where the phone finds ntfy: { url, name, text }
function ways(online) {
  if (online) return [{ url: "https://ntfy.sh" }];
  const app = desk.state.apps.ntfy, net = desk.state.tailnet, host = [desk.state.settings.host, location.hostname].find((x) => x && !/^(localhost|127\.)/.test(x)) || location.hostname, named = ownUrl("app:ntfy");
  return [{ url: named || `${app.there?.safe ? "https" : "http"}://${host}:${app.port}`, name: "At home", text: "Works in your home network" },
    net?.on && { url: `http://${net.name}:${app.port}`, name: "Everywhere, with Tailscale", text: "Tailscale has to be on, on the phone" }].filter(Boolean);
}
const value = (label, text) => h("div", { class: "value" }, h("span", { class: "dim small" }, label), h("code", {}, text), copyable(text));
const step = (title, ...body) => h("li", {}, h("div", { class: "stack" }, h("h3", {}, title), body));
const choice = (label, all, now, pick) => h("div", { class: "looks", role: "group", "aria-label": label }, all.map(([id, i, name]) => h("button", { type: "button", "aria-pressed": String(id === now), onclick: () => pick(id) }, i && icon(i), name)));

function steps(online, redraw) {
  const { topic } = channel(online), all = ways(online), way = all[far === null ? 0 : Math.min(far, all.length - 1)], at = new URL(way.url), spot = h("div", {}), test = h("button", { class: "main" }, icon("send"), "Send a test");
  const link = `ntfy://${at.host}/${topic}?display=OneClickarr${at.protocol === "http:" ? "&secure=false" : ""}`, apple = phone === "iphone", store = apple ? ["https://apps.apple.com/app/ntfy/id1625396347", "App Store"] : ["https://play.google.com/store/apps/details?id=io.heckel.ntfy", "Google Play"];
  const byHand = [!online && value("Server", way.url), value("Topic", topic)];
  const arrived = h("button", {}, icon("check"), "It arrived"), nothing = h("button", { type: "button", onclick: () => { help.hidden = !help.hidden; } }, "Nothing came");
  const help = h("div", { class: "note", hidden: true }, icon("info"), h("ul", {}, h("li", {}, "Compare the topic on the phone with the one here, letter by letter."), !online && h("li", {}, far ? "Is Tailscale switched on, on the phone?" : "Is the phone in your home network, and not on mobile data?"), h("li", {}, "Does the phone let ntfy show notifications? Look in the settings of the phone."), !apple && h("li", {}, "In ntfy, hold the topic and switch on Instant delivery.")));
  const after = h("div", { class: "row wrap", hidden: true }, arrived, nothing);
  test.addEventListener("click", pressed(test, async () => {
    const error = (await ask("care", { what: "test" })).said[online ? "online" : "ntfy"];
    if (error !== null && error !== undefined && error !== "") throw new Error(error);
    spot.replaceChildren(h("div", { class: "note" }, icon("smartphone"), h("div", {}, "Sent. Look at your phone: is there a message that says “this is a test”?")));
    after.hidden = false;
  }, spot));
  arrived.addEventListener("click", pressed(arrived, async () => { await ask("topic", { what: "followed", online }); await refresh(true); open[online ? "online" : "own"] = false; toast("Your phone is connected"); redraw(); }, spot));
  return [choice("Your phone", [["android", null, "Android"], ["iphone", null, "iPhone or iPad"]], phone, (id) => { phone = id; redraw(); }),
    all.length > 1 && choice("Where it should work", all.map((w, n) => [n, null, w.name]), all.indexOf(way), (n) => { far = n; redraw(); }), all.length > 1 && h("p", { class: "dim small" }, `${way.text}.`),
    h("ol", { class: "walk" },
      step("Get the app", h("p", { class: "dim small" }, "It is called ntfy and is free."), h("div", {}, h("a", { class: "button", href: store[0], target: "_blank", rel: "noreferrer" }, icon("external-link"), `ntfy in the ${store[1]}`.replace("the Google", "Google")))),
      apple ? step("Follow your topic", h("p", { class: "dim small" }, "In ntfy, press the ", h("b", {}, "+"), " at the top. ", online ? "Put the topic in the first field" : ["Put the topic in the first field, switch on ", h("b", {}, "Use another server"), " and put the server below it"], ". Then press ", h("b", {}, "Subscribe"), "."), byHand,
        here !== "iphone" && h("div", { class: "scan" }, qr(`${location.origin}/#/settings/alerts/phone-${online ? "online" : "own"}`, "Opens this page on the phone"), h("p", { class: "dim small" }, "No need to type: scan this with the camera of the phone. It opens this page there, and you copy both with one press.")))
        : step("Follow your topic", here === "android" ? [h("p", { class: "dim small" }, "This opens ntfy with everything filled in."), h("div", {}, h("a", { class: "button main", href: link }, "Open it in ntfy"))] : h("div", { class: "scan" }, qr(link, "Follows the topic in ntfy"), h("p", { class: "dim small" }, "Scan this with the camera of the phone. ntfy opens and fills in your topic by itself, so there is nothing to type.")),
          h("details", {}, h("summary", {}, "Or type it"), h("div", { class: "stack" }, h("p", { class: "dim small" }, "In ntfy, press the ", h("b", {}, "+"), " at the bottom. Fill in the topic", online ? "" : [", tick ", h("b", {}, "Use another server"), " and fill in the server"], ". Then press ", h("b", {}, "Subscribe"), "."), byHand))),
      step("See if it works", h("div", {}, test), spot, after, help))];
}

// An ntfy from before OneClickarr: the topic that the phone follows there already
function ownTopic(redraw, first) {
  const c = desk.state.channel, spot = h("div", {}), go = h("button", { class: "main" }, "Use this topic"), input = (more) => h("input", { autocapitalize: "none", spellcheck: "false", autocomplete: "off", ...more }), name = input({ type: "text", maxlength: 64, placeholder: "The topic you follow in ntfy", list: "found-topics", value: first && already().ntfy?.topics?.[0]?.topic || "" }), token = input({ type: "password", placeholder: c.token ? "Leave empty to keep it" : "tk_…" });
  const what = () => ({ what: "set", topic: name.value.trim(), ...(token.value ? { token: token.value.trim() } : {}) });
  const form = h("form", { class: "stack" }, h("label", { class: "field" }, "Your topic", h("span", { class: "hint" }, first && already().ntfy?.topics?.length ? "OneClickarr found this one. Is it the topic you follow on your phone?" : "Exactly as it is in the ntfy app on your phone. Capital letters count."), name, h("datalist", { id: "found-topics" }, (already().ntfy?.topics || []).map((t) => h("option", { value: t.topic }, t.by.join(", "))))),
    h("label", { class: "field" }, "Access token", h("span", { class: "hint" }, first && already().ntfy?.locked ? "Your ntfy asks for a login. Make an access token in ntfy, on the page Account." : "Only when your ntfy asks for a login. You make one in ntfy, on the page Account."), token), spot,
    h("div", { class: "row wrap" }, go, first && fresh("own", redraw, "Make a random one for me")));
  form.addEventListener("submit", pressed(go, async () => {
    if (!first) return sureWithPassword("Use another topic?", ["Your apps are told by themselves. Every phone has to follow it too."], "Use it", async (password) => { await send("/api/topic", { password, ...what() }); await refresh(true); redraw(); });
    await ask("topic", what()); await refresh(true); toast("Your apps are being told"); redraw();
  }, spot));
  return form;
}
// A new random topic. It needs the password, because every phone loses the messages until it follows the new one
const fresh = (kind, redraw, word) => h("button", { type: "button", onclick: () => sureWithPassword("Make a new topic?", ["OneClickarr makes a new random one and tells all your apps.", "Nothing more comes to the old topic. Every phone has to follow the new one, with the same three steps."], "Make a new one", async (password) => { await send("/api/topic", { password, what: kind === "online" ? "online" : "new" }); await refresh(true); open[kind] = true; toast("Here is your new topic"); redraw(); }) }, icon("refresh-cw"), word || "Make a new topic");

// The whole card. online: the free service ntfy.sh instead of the ntfy on this server
export function phoneCard(online = false) {
  const kind = online ? "online" : "own", card = h("div", { class: "card", id: `phone-${kind}` });
  const draw = () => {
    const c = channel(online), what = online ? "ntfy.sh" : "your own ntfy";
    if (!c) return card.replaceChildren();
    const meaning = [h("p", { class: "dim small" }, "The topic is the name of the channel your messages go to. Your apps send to it, and every phone that follows it gets the message."), h("p", { class: "dim small" }, "It works like a password: whoever knows the name can read along. That is why OneClickarr makes a long random one that nobody can guess. You don't have to remember it, and your apps know it already.")];
    const why = h("details", {}, h("summary", {}, "What is a topic?"), h("div", { class: "stack" }, meaning));
    if (!c.topic) return card.replaceChildren(h("div", { class: "tight" }, h("h3", {}, "Which topic do you follow?"), h("p", { class: "dim small" }, "You had ntfy before OneClickarr. Type the topic your phone follows there, and the messages come to the same place.")), ownTopic(draw, true), why);
    const more = h("details", {}, h("summary", {}, "Make a new topic"), h("div", { class: "stack" }, h("p", { class: "dim small" }, "For when somebody knows the topic who should not. The new one is random again. OneClickarr tells all your apps by itself, only your phones have to follow it."), h("div", {}, fresh(kind, draw)), !online && c.before && h("details", {}, h("summary", {}, "Use a topic I follow already"), ownTopic(draw))));
    if (c.followed && !open[kind]) return card.replaceChildren(h("div", { class: "row wrap" }, h("span", { class: "dot running" }), h("div", { class: "tight grow" }, h("h3", {}, "Your phone is connected"), h("p", { class: "dim small" }, `It gets the messages through ${what}.${!online && c.found ? ` OneClickarr found your topic ${c.topic} by itself${c.found.length ? `, because ${c.found.slice(0, 3).join(", ").replace(/, ([^,]*)$/, " and $1")} ${c.found.length > 1 ? "write" : "writes"} to it` : ""}.` : ""}`)), h("button", { onclick: () => { open[kind] = true; draw(); } }, icon("plus"), "Another phone")), h("details", {}, h("summary", {}, "Show the topic"), h("div", { class: "stack" }, ways(online).map((w) => !online && value(w.name === "At home" ? "Server" : "Server, with Tailscale", w.url)), value("Topic", c.topic))), why, more);
    card.replaceChildren(h("div", { class: "tight" }, h("h3", {}, "Connect your phone"), h("p", { class: "dim small" }, `Three steps, about two minutes. The messages come through ${what}.`)),
      ...[c.moved && !c.followed && h("div", { class: "note warn" }, icon("bell"), h("div", {}, "Your topic was called ", h("b", {}, "server"), ", which was easy to guess. It has a new name now, so follow the new one on your phone and delete the old one there.")), h("div", { class: "topic" }, h("h3", {}, "Your topic"), value("Topic", c.topic), meaning), ...steps(online, draw), more].filter(Boolean));
  };
  draw();
  return card;
}
