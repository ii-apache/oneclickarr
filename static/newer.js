// A new version of OneClickarr: what is new in it, and the buttons to put it in now or tonight.
import { ask, h, icon, pressed, toast } from "/ui.js";
import { desk, refresh, start } from "/app.js";

const bold = (text) => text.split(/\*\*(.+?)\*\*/).map((t, i) => (i % 2 ? h("b", {}, t) : t));
const plain = (text) => text.replace(/\[([^\]]+)\]\([^)]*\)/g, "$1").replace(/`([^`]+)`/g, "$1");  // links and code signs as words
const clock = (at) => new Date(at * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const versions = (news) => (news.all?.length ? news.all : [news]).filter((v) => v.notes);

// The start of each point, at most four, so the notice says at once what it is about
export function points(news) {
  const out = [];
  for (const v of versions(news)) for (const line of v.notes.split("\n")) {
    const said = plain(line).match(/^\s*[-*]\s+(.+)/)?.[1];
    if (!said) continue;
    const lead = (said.match(/^\*\*(.+?)\*\*/)?.[1] || said.replace(/\*\*/g, "").split(/(?<=[.:])\s/)[0]).replace(/[.:]$/, "");
    out.push(lead.length > 90 ? `${lead.slice(0, 88).replace(/\s\S*$/, "")} …` : lead);
  }
  return out.length > 4 ? [...out.slice(0, 3), `and ${out.length - 3} more`] : out;
}

// The whole text of each version since the one that runs here. Only words, nothing in it can do anything
export function whatsNew(news) {
  const all = versions(news), out = [];
  for (const v of all) {
    if (all.length > 1) out.push(h("h4", {}, `Version ${v.version}`));
    let list = null;
    for (const line of plain(v.notes).split("\n").map((l) => l.trimEnd())) {
      const head = line.match(/^#+\s+(.+)/), point = line.match(/^\s*[-*]\s+(.+)/);
      if (point) { if (!list) out.push(list = h("ul", {})); list.append(h("li", {}, bold(point[1]))); continue; }
      list = null;
      if (head) out.push(h("p", {}, h("b", {}, head[1].replace(/\*\*/g, "")))); else if (line.trim()) out.push(h("p", {}, bold(line)));
    }
  }
  return h("div", { class: "whats-new small" }, out);
}

export function whenText() {
  const me = desk.state.self;
  if (me.way) return `You have ${me.version}. ${me.way}`;
  if (me.night) return me.night * 1000 > Date.now() ? `It comes in tonight at ${clock(me.night)}. Your apps go on running.` : "It comes in as soon as nothing else is being done.";
  return `You have ${me.version}. Your apps go on running while it changes, and this page is away for a minute or two.`;
}

// again: draws the place with the buttons anew
export function ownButtons(spot, again) {
  const me = desk.state.self;
  if (!me.new || me.way) return null;
  const say = async (what, words) => { await ask("self", { what }); await refresh(true); again(); toast(words); };
  return h("div", { class: "row wrap" }, h("button", { class: "get", onclick: pressed(null, () => start("self", { what: "update" }), spot) }, icon("download"), "Update now"),
    me.night ? h("button", { class: "get plain", onclick: pressed(null, () => say("stay", "It stays as it is tonight"), spot) }, "Not tonight")
      : h("button", { class: "get plain", title: `At ${clock(me.tonight)}`, onclick: pressed(null, () => say("tonight", `OneClickarr updates at ${clock(me.tonight)}`), spot) }, icon("moon"), "Update tonight"));
}
