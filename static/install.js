// The window before an app is installed. The same one from everywhere, and only when there is something to ask.
import { total } from "/stacks.js";
import { ask, h, icon, logo, pressed, toast } from "/ui.js";
import { blocked, desk, optionForm, start } from "/app.js";
import { already } from "/already.js";
import { widgetFields } from "/widgets.js";

const spec = (id) => desk.catalog.apps[id];
const listed = (list, word = "and") => list.join(", ").replace(/, ([^,]*)$/, ` ${word} $1`);

// ---- Does it fit on this computer? ----
let fits = {}, asked = 0;
export const fitOf = (id) => fits[id];
// What each app alone would mean for this computer, for the App store. Asked again when something came or went
export async function lookAtFits() {
  if (Date.now() - asked < 20000) return;
  asked = Date.now();
  fits = (await ask("fits")).apps;
}
// The verdict for several at once, under what they are asked for. draw(apps) again whenever another one is picked
export function fitNote() {
  const el = h("div", { hidden: true, role: "status" });
  let was = "";
  const draw = async (apps) => {
    const now = apps.join();
    if (now === was) return;
    was = now;
    if (!apps.length) { el.hidden = true; return; }
    try {
      const got = await ask("fits", { apps });
      if (was !== now) return;
      el.hidden = got.all.level === "ok";
      if (el.hidden) return;
      el.className = `note fits ${got.all.level === "bad" ? "bad" : "warn"}`;
      el.replaceChildren(icon("circle-alert"), h("div", { class: "stack" }, h("b", {}, got.all.title), got.all.why.map((w) => h("span", {}, w)), h("details", {}, h("summary", {}, "How this was worked out"), h("div", { class: "sums" }, got.all.sums.map(([k, v]) => h("div", {}, h("span", {}, k), h("b", { class: "nums" }, v)))))));
    } catch { was = ""; el.hidden = true; }
  };
  return { el, draw };
}

// ---- What is asked ----
// Download apps can run behind the VPN. Whoever installs one is asked first, unless the VPN is there already.
const asksForVpn = (id) => spec(id).vpn && !desk.state.apps.vpn && !already().tunnel;
const needed = (id) => (spec(id).options || []).some((o) => o.required);
export const asksSomething = (id) => needed(id) || asksForVpn(id) || Boolean(blocked(id)) || Boolean(widgetFields()([id]).el) || fits[id]?.level === "bad" || fits[id]?.level === "warn";

// Installs an app from any list. all: show every setting, as on its own page
export async function installApp(id, all) {
  if (!all) await lookAtFits().catch(() => {});
  if (!all && !asksSomething(id)) return start("install", { apps: [id] }, `Installing ${spec(id).name}`);
  return sheet(id);
}
const pickRow = (type, name, on, look, title, text, change) => h("label", { class: "pick" }, h("input", { type, name, checked: on, onchange: change }), look && logo(look), h("span", { class: "tight grow" }, h("b", {}, title), h("span", { class: "dim small" }, text)));

function sheet(id) {
  const s = spec(id), miss = blocked(id), mine = already().vpn.find((v) => v.state === "running"), forms = {}, kept = {}, note = fitNote(), spot = h("div", {}), body = h("div", { class: "stack" }), go = h("button", { class: "main" });
  let first = miss?.[0], tunnel = mine ? "own" : id === "qbittorrent" ? "vpn" : "none";
  const form = (a) => (forms[a] ||= optionForm(a)), vpnAsked = () => [id, first].some((a) => a && asksForVpn(a)), fresh = () => [...(vpnAsked() && tunnel === "vpn" ? ["vpn"] : []), ...(first ? [first] : []), id];
  const size = h("p", { class: "dim small" }), box = h("dialog", { class: "install", "aria-label": `Install ${s.name}` }), close = () => { box.close(); box.remove(); };
  let widgets = null;
  const part = (a) => { const f = form(a); return f.el.childElementCount > 0 && f.el; };
  const draw = () => {
    const apps = fresh(), focus = box.contains(document.activeElement) && document.activeElement.closest(".pick")?.textContent;
    widgets = widgetFields(kept)(apps);
    const vpn = spec("vpn"), ways = [...(mine ? [["own", { ...vpn, name: `Your own Gluetun (${mine.name})` }, "It is on this computer already and connected. Nothing in it changes."]] : []), ["vpn", mine ? { ...vpn, name: "A second Gluetun" } : { ...vpn, name: "Yes, with Gluetun" }, "Hides your home address. If the VPN drops, the downloads stop."], ["none", { name: "No VPN", icon: "globe", color: "#5b5b63" }, [id, first].includes("qbittorrent") ? "Others who share the same torrents can see your home address." : "Fine for most people, because Usenet downloads are encrypted already."]];
    const more = apps.map((a) => [a, form(a).more]).filter(([, m]) => m);
    body.replaceChildren(...[
      miss && h("div", { class: "field" }, h("span", {}, miss.length > 1 ? `${s.name} needs one of these. Which one do you want?` : `${s.name} needs ${spec(first).name}, so both are installed`), miss.length > 1 && h("div", { class: "picks", role: "radiogroup", "aria-label": "Which one do you want?" }, miss.map((a) => pickRow("radio", "first", first === a, spec(a), spec(a).name, spec(a).tagline, () => { first = a; draw(); })))),
      first && part(first), part(id),
      vpnAsked() && h("div", { class: "field" }, h("span", {}, "Send its downloads through a VPN?"), h("div", { class: "picks", role: "radiogroup", "aria-label": "VPN" }, ways.map(([key, look, text]) => pickRow("radio", "vpn", tunnel === key, look, look.name, text, () => { tunnel = key; draw(); }))),
        tunnel === "vpn" && [form("vpn").el, h("p", { class: "dim small" }, h("a", { href: "#/guides/app/vpn", target: "_blank" }, "Where do I find this file?"), " No VPN yet? ", h("a", { href: "#/choose/vpn", target: "_blank" }, "Compare VPNs"))]),
      widgets.el, note.el,
      more.length === 1 ? more[0][1] : more.length > 1 && h("div", { class: "stack" }, more.map(([a, m]) => { m.querySelector("summary").textContent = `Advanced settings of ${spec(a).name}`; return m; })), spot].flat().filter(Boolean));
    go.replaceChildren(apps.length > 1 ? `Install ${apps.length === 2 ? "both" : `${apps.length} apps`}` : "Install");
    note.draw(apps);
    const much = apps.length > 1 ? total(apps) : s.download;
    size.textContent = `${much[0].toUpperCase()}${much.slice(1)} to download`;
    if (focus) [...body.querySelectorAll(".pick")].find((x) => x.textContent === focus)?.querySelector("input").focus();
  };
  const work = pressed(go, async () => {
    const apps = fresh(), more = {};
    for (const a of apps) { more[a] = await form(a).read(); if (more[a].port === null) delete more[a].port; }
    if (vpnAsked()) {
      if (tunnel === "vpn" && !more.vpn.options.file) throw new Error("Pick the WireGuard file of your VPN first, or choose No VPN.");
      if (tunnel === "own") await ask("care", { what: "set", part: "own_vpn", values: { on: true, name: mine.name } });
      for (const a of apps) if (spec(a).vpn) more[a].vpn = tunnel !== "none";
    }
    await start("install", { apps, more, widgets: widgets.read() });
    close();
    toast(`Installing ${listed(apps.map((a) => spec(a).name))}`);
  }, spot);
  box.append(h("form", { class: "stack", onsubmit: (e) => work(e) }, h("div", { class: "row" }, logo(s), h("div", { class: "tight grow" }, h("h2", {}, s.name), size)), body, h("div", { class: "row install-foot" }, h("button", { type: "button", class: "end", onclick: close }, "Cancel"), go)));
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  draw();
  document.body.append(box);
  box.showModal();
}
