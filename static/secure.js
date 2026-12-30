// Does this very device open addresses with https? Only then an app opens that way, because otherwise its page would be a warning of the browser.
// The question goes to an app by its name (/.oneclickarr/healthz, which OneClickarr answers there), so the name, the certificate and the way are all tried at once.
const KEEP = "oneclickarr-https", EVERY = 600000;
const keep = (value) => { try { return value === undefined ? localStorage.getItem(KEEP) : localStorage.setItem(KEEP, value); } catch { return null; } };
let good = keep() || "", why = "", last = "", when = 0, busy = null;

async function answers(address) {
  try { await fetch(`${address}/.oneclickarr/healthz`, { mode: "no-cors", cache: "no-store", credentials: "omit", signal: AbortSignal.timeout(5000) }); return true; } catch { return false; }
}
// names: such as ["adguard.home"], the best first. Says whether something is different now
async function look(names) {
  const was = `${good} ${why}`;
  let found = "", reason = "";
  for (const name of names) if (await answers(`https://${name}`)) { found = name; break; }
  if (!found && names.length) reason = location.protocol === "http:" && await answers(`http://${names.at(-1)}`) ? "certificate" : "name";
  if (found !== good) keep(found);
  good = found;
  why = reason;
  return was !== `${good} ${why}`;
}
// Asks again now and then, when somebody comes back to the page, and when there are other names. changed: what to do when the answer is another one
export async function tryHttps(names, changed, now) {
  const mark = names.join(" ");
  if (busy || document.hidden || (!now && mark === last && Date.now() - when < (good ? EVERY : EVERY / 10))) return;
  last = mark;
  when = Date.now();
  busy = look(names);
  try { if (await busy) changed(); } finally { busy = null; }
}
// "" when it is fine or nothing is known yet, "certificate" when this device has to get to know the server, "name" when it does not find the easy addresses
export const whyNot = () => why;
// Somebody does not want to hear about it on this device
export const asked = () => { try { return Boolean(localStorage.getItem(`${KEEP}-later`)); } catch { return false; } };
export const stopAsking = () => { try { localStorage.setItem(`${KEEP}-later`, "yes"); } catch { /* then it comes again */ } };
// The address of an app with https, or null. names: the ones that can be asked right now
export function httpsFor(id, names) {
  return good && names.includes(good) ? `https://${id}.${good.slice(good.indexOf(".") + 1)}` : null;
}

// ---- Names from a proxy that was here before ----
// Does this device find them, and does it accept their certificate? Kept, so that the page knows it at once when it opens again
const OWN = "oneclickarr-own";
let mine = (() => { try { return localStorage.getItem(OWN); } catch { return null; } })(), tried = "", at = 0, asking = false, shut = false;
addEventListener("securitypolicyviolation", (e) => { if (e.effectiveDirective === "connect-src") shut = true; }); // the page opened before the helper knew these names. Then nothing is known
export async function tryOwn(names, changed, now) {
  const mark = names.join(" ");
  if (!mark || asking || document.hidden || (!now && mark === tried && Date.now() - at < (mine === "yes" ? EVERY : EVERY / 10))) return;
  [tried, at, asking, shut] = [mark, Date.now(), true, false];
  let found = "no";
  for (const name of names) if (await answers(`https://${name}`)) { found = "yes"; break; }
  asking = false;
  if (found === "no" && shut) found = null;
  if (found === mine) return;
  mine = found;
  try { if (found) localStorage.setItem(OWN, found); else localStorage.removeItem(OWN); } catch { /* a private window */ }
  changed();
}
// true, false, or null when nothing is known
export const ownOpens = () => (mine === "yes" ? true : mine === "no" ? false : null);
