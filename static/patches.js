// Security updates of the server itself: its Linux, not the apps. The switch in Settings, the line on the Status page, and the restart they sometimes need.
import { ago, h, icon, pressed, sure } from "/ui.js";
import { desk, start } from "/app.js";

const now = () => desk.state.patches || {};
const since = (when) => { const s = Date.now() / 1000 - when; return s < 3600 ? "just now" : `${ago(s)} ago`; };
const working = () => desk.state.jobs.some((j) => ["waiting", "running"].includes(j.state) && /security updates|Restarting your server/.test(j.title));
const names = (all) => { const plain = [...new Set(all.map((p) => p.split(":")[0]))]; return `${plain.slice(0, 4).join(", ")}${plain.length > 4 ? ` and ${plain.length - 4} more` : ""}`; };

export const restartNeeded = () => Boolean(now().restart);
export async function restart() {
  if (await sure("Restart your server?", "Everything is away for a few minutes: this page, your apps, and whatever else runs on this computer. All of it starts again by itself. Is anybody watching something?", "Restart")) await start("patches", { what: "restart" });
}
// For "This computer" on the Status page. Only there once somebody uses it, or when something is needed
export function patchLine() {
  const p = now();
  if (!p.on && !p.restart) return null;
  const bad = p.on && p.last?.ok === false;
  const text = p.restart ? "A security update waits for a restart" : bad ? "The last security update did not work" : p.last ? `Security updates on, last looked ${since(p.last.when)}` : "Security updates on";
  return h("a", { class: `safe${p.restart || bad ? " warn" : ""}`, href: "#/settings/updates/patches" }, icon(p.restart || bad ? "shield-alert" : "shield-check"), h("span", { class: "grow" }, text), icon("chevron-right"));
}
// The card in Settings, Updates. parts: the building blocks of that page
export function patchCard({ part, choose, toggle, line, note, save, HOURS }) {
  const el = h("div", {});
  let was = "";
  const draw = () => {
    const p = now(), busy = working(), key = JSON.stringify([p, busy, desk.state.care.patches]);
    if (key === was || el.contains(document.activeElement) && document.activeElement.matches("select")) return;
    was = key;
    const spot = h("div", {}), care = desk.state.care.patches;
    const text = `The security updates of ${p.system || "your Linux"} itself, every night. Your Linux does this with its own program, so it also goes on when OneClickarr is off.`;
    if (!p.can) { el.replaceChildren(h("div", { class: "card", id: "patches" }, h("h3", {}, "Security updates for the server"), h("p", { class: "dim small" }, p.why || "OneClickarr is still looking at your Linux."))); return; }
    const box = h("input", { type: "checkbox", checked: p.on, disabled: busy || desk.state.look_only, onchange: async () => {
      box.disabled = true;
      const fine = box.checked || await sure("Switch the security updates off?", "Then nobody closes the holes that are found in your Linux, until you do it by hand.", "Switch off");
      if (fine) try { await start("patches", { what: box.checked ? "on" : "off" }); } catch (e) { box.checked = p.on; spot.replaceChildren(h("div", { class: "note bad" }, icon("circle-alert"), h("div", {}, e.message))); } else box.checked = true;
      was = ""; draw();
    } });
    const last = p.last && (p.last.ok === false ? line("The last round did not work", `${since(p.last.when)}. ${p.last.error}`) : line(p.last.what.length ? `${p.last.what.length} ${p.last.what.length > 1 ? "packages" : "package"} renewed` : "Nothing was missing", `Last looked ${since(p.last.when)}${p.last.what.length ? `. ${names(p.last.what)}` : ""}`));
    el.replaceChildren(h("div", { class: "card", id: "patches" }, h("label", { class: "check" }, h("span", {}, "Security updates for the server", h("span", { class: "hint" }, text)), busy ? h("span", { class: "spin" }) : box),
      (p.on || p.restart) && h("div", { class: "stack below" }, p.on && !p.mine && note("It was on before OneClickarr came, and it stays the way it is set up."),
        p.restart ? h("div", { class: "note warn" }, icon("shield-alert"), h("div", { class: "stack" }, h("div", {}, `A restart is needed since ${since(p.restart)}${p.for.length ? `, for ${names(p.for)}` : ""}. Until then the old version keeps running.`), h("div", {}, h("button", { disabled: busy || desk.state.look_only, onclick: pressed(null, restart, spot) }, icon("power"), "Restart now")))) : null,
        p.on && h("div", { class: "row wrap" }, h("div", { class: "grow" }, last || line("It has not looked yet", "It does so tonight, or when you press the button.")), h("button", { disabled: busy || desk.state.look_only, onclick: pressed(null, () => start("patches", { what: "now" }), spot) }, busy ? h("span", { class: "spin" }) : icon("refresh-cw"), "Update now")),
        toggle("Restart at night when one needs it", "About once a month. Only when nobody watches, no download runs and no backup is being made. Off: you get a message instead.", care.restart, (on) => save("patches", { restart: on })), care.restart && choose("patches", "hour", "At", HOURS)), spot));
  };
  draw();
  return { el, draw };
}
