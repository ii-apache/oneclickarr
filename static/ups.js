// The UPS: a battery that keeps the server on when the power goes out.
import { ago, ask, h, icon, logo, pressed, sure, toast } from "/ui.js";
import { desk, refresh, start } from "/app.js";

const up = (what, more = {}) => ask("ups", { ...more, what });
export const upsState = (u) => (u.away ? "problem" : u.battery ? "warn" : u.replace ? "problem" : "running");
export const upsText = (u) => (u.turning_off ? `Shuts down now, because ${u.turning_off.why}` : u.battery ? `Power is out for ${ago(Date.now() / 1000 - u.since)}. Running on its battery.` : u.away ? "Does not answer. Is its cable plugged in?" : u.replace ? "The battery is worn out. Replace it soon." : u.charging && u.charge < 100 ? "Power is on, the battery is charging" : u.charge === undefined && !u.model ? "Looking at it" : "Power is on");

export function upsCard(ring, figure) {
  const u = desk.state.ups.mine;
  const show = [u.left && [u.battery ? "Lasts another" : "Would last", ago(u.left)], u.watts && ["In use", `${u.watts} W`], u.volts && ["From the wall", `${u.volts} V`], u.off && ["Shuts down at", u.percent ? `${u.percent}%` : u.minutes ? `${u.minutes} min left` : `${u.after} min`]].filter(Boolean);
  return h("div", { class: "card panel" }, h("div", { class: "row" }, logo({ icon: u.battery ? "battery-low" : "battery-charging", color: u.battery ? "#c2410c" : "#248a3d" }), h("div", { class: "tight grow" }, h("h3", {}, u.model || "UPS"), h("p", { class: "dim small" }, upsText(u))), h("a", { class: "button icon", href: "#/settings/power", "aria-label": "Settings of the UPS" }, icon("ellipsis"))),
    !u.away && (u.charge !== undefined || u.load !== undefined) && h("div", { class: "rings" }, u.charge !== undefined && ring(u.charge / 100, u.charge <= 30 ? "var(--red)" : u.battery ? "#ff9f0a" : "#30d158", `${u.charge}%`, "Battery", true), u.load !== undefined && ring(u.load / 100, "#30b0ff", `${u.load}%`, "of what it can power")),
    !u.away && show.length > 0 && h("div", { class: "figures", style: { "grid-template-columns": "repeat(auto-fit, minmax(110px, 1fr))" } }, show.map(([label, value]) => figure(value, label))));
}
export function upsTodos() {
  const { mine, seen } = desk.state.ups;
  if (mine) return mine.away ? [["The UPS does not answer", mine.theirs ? `Look at ${mine.by}, which watches it. Until it answers, your server may not shut down in time.` : "Check its USB cable or network. Until then your server can't shut down in time."]] : mine.replace ? [["The battery of your UPS is worn out", "It may last only seconds. Most have a battery you can replace yourself."]] : [];
  return seen.map((s) => [`${s.name} is plugged in`, "Let OneClickarr watch its battery and shut down safely when the power is out."]);
}

function connect() {
  const body = h("div", { class: "stack" }), box = h("dialog", { "aria-label": "Connect a UPS" }, h("div", { class: "stack" }, h("h2", {}, "Connect a UPS"), body)), close = () => { box.close(); box.remove(); };
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  const row = (i, title, text, work) => h("button", { type: "button", class: "pack", onclick: work }, icon(i), h("span", { class: "tight grow" }, h("b", {}, title), h("span", { class: "dim small" }, text)), icon("chevron-right"));
  const cancel = () => h("button", { type: "button", class: "end", onclick: close }, "Cancel"), spot = h("div", {});
  const add = (more) => pressed(null, async () => { await start("ups", { what: "add", ...more }); close(); }, spot);
  const look = async () => {
    body.replaceChildren(h("div", { class: "row" }, h("span", { class: "spin" }), h("p", { class: "dim" }, "Looking at the USB ports")));
    let got = { usb: [], here: false };
    try { got = await up("find"); } catch (e) { toast(e.message); }
    body.replaceChildren(...[got.here && row("monitor", "The one this computer watches already", "Another program (NUT) on this computer looks after it. OneClickarr listens along.", add({ kind: "here" })),
      ...(got.here ? [] : got.usb.map((u) => row("usb", u.name, "On a USB port of this computer", add({ kind: "usb", id: u.id })))),
      !got.here && !got.usb.length && h("div", { class: "note" }, icon("info"), h("div", {}, got.by ? `${got.by} on this computer watches your UPS already, but it tells no other program about it. OneClickarr leaves it alone, because two programs on one cable would cut both off. The guide says how to let ${got.by} share it.` : "No UPS was found on a USB port. Connect the data port of the UPS to this computer with the cable that came with it. A few cheap ones have no data port.")),
      row("server", "It is connected to my NAS", "Or to another computer with NUT", far), spot, h("div", { class: "row wrap" }, h("button", { type: "button", onclick: look }, icon("refresh-cw"), "Look again"), cancel())].filter(Boolean));
  };
  const far = () => {
    const known = desk.state.nas[0]?.host || "", host = h("input", { type: "text", value: known, placeholder: "10.0.0.20", autocapitalize: "none", spellcheck: "false", autocomplete: "off" }), go = h("button", { class: "main" }, "Connect"), at = h("div", {});
    const mine = desk.state.settings.host;
    const how = (name, text) => h("details", {}, h("summary", {}, name), h("p", { class: "dim small" }, text));
    const form = h("form", { class: "stack" }, h("p", { class: "dim" }, "The NAS can tell others in the house when the power is out. Switch that on once in its settings."),
      how("Synology", `Control Panel, Hardware & Power, tab UPS. Tick “Enable UPS support” and “Enable network UPS server”, press Permitted devices and add the address of this server (${mine}).`), how("QNAP", `Control Panel, External Device, tab UPS. Tick “Enable network UPS master” and add the address of this server (${mine}).`), how("TrueNAS, Unraid or another computer", "Switch on its UPS service (NUT) and let it listen on the network, port 3493."),
      h("label", { class: "field" }, "Address of the NAS", host), at, h("div", { class: "row wrap" }, h("button", { type: "button", onclick: look }, "Back"), cancel(), go));
    form.addEventListener("submit", pressed(go, async () => { const got = await up("add", { kind: "net", host: host.value.trim() }); close(); toast(`${got.model} is connected`); await refresh(); dispatchEvent(new HashChangeEvent("hashchange")); }, at));
    body.replaceChildren(form);
  };
  document.body.append(box);
  box.showModal();
  look();
}

export function upsSection() {
  const { mine: u, seen } = desk.state.ups;
  if (!u) return h("section", { id: "ups" }, h("div", { class: "card" }, desk.state.ups.watched && h("div", { class: "facts" }, h("div", { class: "yes" }, icon("check"), h("div", { class: "tight" }, h("b", {}, `${desk.state.ups.watched} on this computer watches your UPS already`), h("span", { class: "dim small" }, "OneClickarr leaves it alone.")))), h("p", { class: "dim" }, "A UPS is a battery between the wall and your server. When the power goes out, the server stays on for a while and OneClickarr shuts it down safely before the battery is empty, so nothing gets damaged."), seen.length > 0 && h("div", { class: "note" }, icon("battery-charging"), h("div", {}, `${seen[0].name} is plugged in.`)), h("div", { class: "row wrap" }, h("button", { class: desk.state.ups.watched ? null : "main", onclick: connect }, desk.state.ups.watched ? "Connect another one" : "Connect a UPS"), h("a", { href: "#/guides/ups" }, "Read the guide"))));
  if (u.theirs) return h("section", { id: "ups" }, h("div", { class: "card" }, h("div", { class: "row" }, logo({ icon: "battery-charging", color: "#248a3d" }), h("div", { class: "tight grow" }, h("h3", {}, u.model || "UPS"), h("p", { class: "dim small" }, upsText(u)))),
    h("p", { class: "dim" }, `This computer had a UPS before OneClickarr, and ${u.by} watches it. OneClickarr listens along: it shows the battery and tells you when the power goes out. Shutting down in time stays the work of ${u.by}, with the rules you gave it there.`),
    h("div", { class: "note" }, icon("info"), h("div", {}, `Never tried it? Look in the settings of ${u.by} when it shuts down. OneClickarr can't check that for you.`)),
    h("div", { class: "row wrap" }, h("a", { class: "button", href: "#/settings/already/own_ups" }, "Stop showing it"), h("a", { href: "#/guides/ups" }, "Read the guide"))));
  const pick = (value, list) => h("select", {}, list.map(([v, name]) => h("option", { value: v, selected: v === value }, name))), spot = h("div", {}), go = h("button", { class: "main" }, "Save");
  const off = h("input", { type: "checkbox", checked: u.off, onchange: () => { rules.hidden = !off.checked; } });
  const percent = pick(u.percent, [[0, "Never"], [10, "10%"], [20, "20%"], [30, "30%"], [50, "50%"], [70, "70%"], [90, "90%"]]), minutes = pick(u.minutes, [[0, "Never"], [2, "2 minutes left"], [5, "5 minutes left"], [10, "10 minutes left"], [20, "20 minutes left"]]), after = pick(u.after, [[0, "Never"], [1, "1 minute"], [5, "5 minutes"], [15, "15 minutes"], [30, "30 minutes"], [60, "1 hour"]]);
  const rules = h("div", { class: "stack", hidden: !u.off }, h("p", { class: "dim small" }, "Whichever comes first. It always shuts down when the UPS itself says that it is almost empty."), h("label", { class: "field" }, "When the battery is at", percent), h("label", { class: "field" }, "When it lasts only", minutes), h("label", { class: "field" }, "When the power has been out for", after));
  const form = h("form", { class: "card" }, h("div", { class: "row" }, logo({ icon: "battery-charging", color: "#248a3d" }), h("div", { class: "tight grow" }, h("h3", {}, u.model || "UPS"), h("p", { class: "dim small" }, upsText(u)))),
    h("label", { class: "check" }, h("span", {}, "Shut down by itself", h("span", { class: "hint" }, "Before the battery is empty")), off), rules,
    h("div", { class: "note" }, icon("info"), h("div", {}, "Try it: pull the plug of the UPS out of the wall for half a minute. The Status page says so within seconds. You also get a message, when ntfy or outgoing e-mail is set up.")), spot,
    h("div", { class: "row wrap" }, go, h("a", { href: "#/guides/ups" }, "Read the guide"), h("button", { type: "button", class: "end", onclick: pressed(null, async () => { if (await sure("Disconnect the UPS?", "Your server no longer shuts down by itself when the power is out.", "Disconnect")) { await up("forget"); await refresh(true); dispatchEvent(new HashChangeEvent("hashchange")); } }) }, "Disconnect")));
  form.addEventListener("submit", pressed(go, async () => { await up("change", { off: off.checked, percent: +percent.value, minutes: +minutes.value, after: +after.value }); toast("Saved"); }, spot));
  return h("section", { id: "ups" }, form);
}
