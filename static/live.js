// Keeps the page up to date by itself. One question is always open: "what is new since then?", and the answer comes the moment there is
// something. So nobody has to reload the page, and while nothing changes nothing is sent. A tab in the background asks nothing.
import { ask, h, known } from "/ui.js";
import { desk } from "/app.js";

const CALM = 300000;  // after five minutes without a touch the server looks around a little less often
const LEAST = 700;  // milliseconds between two answers, so that many small changes arrive together
let touched = Date.now(), held = null, timer = 0, misses = 0, owed = false, woke = true, seen = Date.now(), first = null, paint = () => {}, busy = () => false;

const place = () => location.hash || "#/";
const on = () => desk.state.care?.live?.on !== false;
const question = () => ({ mark: known.mark, calm: Date.now() - touched > CALM, status: place() === "#/" || place() === "#", near: /^#\/(settings\/network|app\/tailscale|people)/.test(place()) });

// Puts what is new into what the page knows. Each piece comes as a whole, so getting one twice does no harm
function take(got) {
  const number = (mark) => Number(mark.split(".")[1]), same = got.since && known.mark && got.since.split(".")[0] === known.mark.split(".")[0];
  if (got.since && (!same || number(got.since) > number(known.mark))) { known.mark = ""; return; }
  if (same && number(got.mark) < number(known.mark)) return;  // a newer answer was faster
  const next = got.since ? { ...desk.state } : {}, pieces = Object.entries(got.new), old = got.since ? desk.state : { apps: {}, jobs: [], others: [] };
  const names = { apps: Object.keys(old.apps), jobs: old.jobs.map((j) => j.id), others: old.others.map((o) => o.name) };
  const all = { apps: new Map(Object.entries(old.apps)), jobs: new Map(old.jobs.map((j) => [j.id, j])), others: new Map(old.others.map((o) => [o.name, o])) };
  for (const [key, value] of pieces) {
    const at = key.indexOf("/"), kind = at < 0 ? key : key.slice(0, at);
    if (at > 0) all[kind].set(key.slice(at + 1), value); else if (names[kind]) names[kind] = value; else next[key] = value;
  }
  next.apps = Object.fromEntries(names.apps.map((a) => [a, all.apps.get(a)]));
  for (const kind of ["jobs", "others"]) next[kind] = names[kind].map((n) => all[kind].get(n));
  desk.state = next;
  joinMine();
  known.mark = got.mark;
  if (pieces.length) owed = true;
}
export const load = async () => take(await ask("state", { ...question(), mark: "" }));

// Shows what is new, unless somebody is busy in a window on this page. Then it waits until that is closed
function show() {
  if (!owed || busy()) return;
  owed = false;
  try { paint(); } catch (e) { console.error(e); }  // one box that can't be drawn does not stop the others from being up to date
}
export async function refresh(quiet) {
  take(await ask("state", question()));
  if (!quiet) show();
}

async function listen() {
  clearTimeout(timer);
  if (document.hidden || held) return;
  if (!desk.state?.ready) { timer = setTimeout(listen, 1000); return; }  // the first setup is still open
  const own = held = new AbortController(), late = setTimeout(() => own.abort(), 40000), began = Date.now(), live = on();
  try {
    take(await ask("state", { ...question(), ...(live ? { wait: 20 } : { calm: true }) }, own.signal));
    misses = 0;
  } catch { if (held === own) misses += 1; }
  clearTimeout(late);
  if (held !== own) return;  // a newer question took over
  held = null;
  mind();
  show();
  renew();
  const rest = misses ? Math.min(15000, 500 * 2 ** misses) : live ? Math.max(0, LEAST - (Date.now() - began)) : woke ? 4000 : 56000;
  woke = !live && !woke;  // switched off: once a minute. The first question wakes the server up, the second gets the fresh numbers
  timer = setTimeout(listen, Math.max(rest, 50));
}
// Asks again right now, for example because somebody came back or went to another page
export function again() {
  held?.abort();
  held = null;
  woke = true;
  if (!document.hidden) listen(); else clearTimeout(timer);
}

// After an update of OneClickarr this page is an old one
function renew() {
  const now = desk.state?.self?.version;
  first ||= now;
  if (now && now !== first && !document.querySelector("dialog[open]") && !document.activeElement?.closest?.("input, textarea, select")) location.reload();
}

// ---- What the person sees of it ----
const lost = h("div", { class: "lost", role: "status", hidden: true }, h("span", { class: "spin" }), h("span", { class: "tight" }, "No connection to your server. Trying again.", h("a", { hidden: true })));
// Opened by a name that does not answer any more: the number always works
function wayBack() {
  const { doors } = desk.state || {}, number = doors?.numbers?.[0], link = lost.querySelector("a");
  link.hidden = !number || !/[a-z]/i.test(location.hostname) || location.hostname === "localhost";
  if (!link.hidden) { link.href = `${number}/${location.hash}`; link.textContent = `Open it with its number: ${number.replace("http://", "")}`; }
}
function mind() {
  lost.hidden = misses < 2;
  if (!lost.hidden) wayBack();
  for (const el of document.querySelectorAll(".live")) dress(el);
}
const dress = (el) => {
  const gone = misses > 1, text = gone ? "Reconnecting" : on() ? "Live" : "Every minute";
  el.className = `live${gone ? " gone" : on() ? "" : " slow"}`;
  el.title = gone ? "Your server does not answer right now." : on() ? "Everything here updates by itself." : "Live is switched off, in Settings under General.";
  if (el.lastChild.data !== text) el.lastChild.data = text;
};
export const liveSign = () => { const el = h("span", {}, h("i", {}), " "); dress(el); return el; };
export const clock = () => new Date().toLocaleString([], { weekday: "long", month: "long", day: "numeric", hour: "numeric", minute: "2-digit" });

export function begin(draw, isBusy) {
  paint = draw;
  busy = isBusy;
  document.body.append(lost);
  for (const kind of ["pointermove", "pointerdown", "keydown", "wheel"]) addEventListener(kind, () => { const slept = Date.now() - touched > CALM; touched = Date.now(); if (slept) again(); }, { passive: true });
  document.addEventListener("visibilitychange", again);
  for (const kind of ["online", "pageshow"]) addEventListener(kind, again);
  addEventListener("hashchange", again);
  setInterval(() => {
    const now = Date.now(), slept = now - seen > 20000;
    seen = now;
    if (document.hidden) return;
    if (slept) again();  // the computer was asleep, and the open question went with it
    for (const el of document.querySelectorAll("time.clock")) if (el.textContent !== clock()) el.textContent = clock();
    show();
  }, 1000);
  listen();
}

// Apps that the person added join the others from the App store. They come with the state, because the list of apps is the same for everybody
let joined = "";
export function joinMine() {
  const { catalog, state } = desk, mine = state?.mine || [], mark = JSON.stringify(mine.map((a) => [a.id, a.name, a.port, a.no_page]));
  if (!catalog || mark === joined && !mine.some((a) => !catalog.apps[a.id])) return;
  joined = mark;
  for (const [id, a] of Object.entries(catalog.apps)) if (a.mine) delete catalog.apps[id];
  for (const a of mine) catalog.apps[a.id] = a;
  catalog.groups = [...catalog.groups.filter((g) => g.id !== "mine"), ...(mine.length ? [{ id: "mine", name: "Added by you", apps: mine.map((a) => a.id) }] : [])];
}
