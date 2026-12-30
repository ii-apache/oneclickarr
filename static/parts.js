// What of OneClickarr is set up on this server already, by OneClickarr or by the person before it came. One place knows it, so the
// App store, the first steps and the search all say the same.
import { desk } from "/app.js";
import { already, theirName, theirState, theirText } from "/already.js";

const listed = (list) => list.join(", ").replace(/, ([^,]*)$/, " and $1");
const many = (n, one, more) => (n === 1 ? `1 ${one}` : `${n} ${more}`);
// Whom somebody's own AdGuard Home asks, in words: "Unbound, which asks dns.example.net"
export const asks = (d) => d.to.map((t) => (t.to ? `${t.name}, which asks ${t.to.length ? listed(t.to) : "the address books of the internet itself"}` : t.name)).join(" and ");

const LOOK = {
  backups() {
    const mine = desk.state.backups, theirs = already().backups, bad = theirs.find((b) => theirState(b) === "problem"), all = [...mine.map((b) => b.name), ...theirs.map(theirName)];
    if (!all.length) return null;
    if (!mine.length && bad) return { warn: true, text: `Your backup ${theirName(bad)}: ${theirText(bad)}` };
    return { done: true, text: all.length > 2 ? `${all.length} backups are set up` : `${listed(all)}${mine.length ? "" : ", which you had before"}` };
  },
  names() {
    const n = already().names, own = n && !n.error ? Object.values(n.for) : [];
    if (desk.state.care.names.on) return { done: true, text: `Your apps open with names that end in .${desk.state.care.names.ending}` };
    return own.length ? { done: true, text: `${n.by} has ${many(own.length, "name", "names")} for your apps, and OneClickarr uses ${own.length === 1 ? "it" : "them"}` } : null;
  },
  family: () => (desk.state.care.family.on ? { done: true, text: "The page is on" } : null),
  ups() {
    const { mine, watched } = desk.state.ups;
    if (mine) return mine.away ? { warn: true, text: `${mine.model || "Your UPS"} does not answer right now` } : { done: true, text: mine.theirs ? `${mine.by} watches ${mine.model || "your UPS"}, and OneClickarr listens along` : `Watches ${mine.model || "your UPS"}` };
    return watched ? { done: true, text: `${watched} on this computer watches your UPS` } : null;
  },
  dns() {
    const d = desk.state.dns || {}, t = d.theirs;
    if (desk.state.care.dns.on) return d.ok === false ? { warn: true, text: d.why } : { done: true, text: "AdGuard Home asks in an encrypted way" };
    if (!t || (!t.chosen && t.safe !== true)) return null;
    if (t.safe) return { done: true, text: `Your AdGuard Home asks ${asks(t)}, encrypted` };
    return { there: true, text: `Your AdGuard Home asks ${asks(t)}. ${t.safe === false ? "That way is not encrypted" : "OneClickarr can't see whether that way is encrypted"}` };
  },
  admins() {
    const all = desk.state.people.filter((p) => p.boss);
    return all.length ? { done: true, text: `${listed(all.slice(0, 3).map((p) => p.show))}${all.length > 3 ? " and more" : ""}` } : null;
  },
};
// { done, warn, there, text }, or null when it is not set up. done: it works. there: something of the person is in this place
export const isSet = (id) => LOOK[id]?.() || null;
