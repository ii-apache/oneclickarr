// Outgoing e-mail: the person types an address and an app password, and this knows the rest for the well-known services.
import { h, icon, pressed, sure, toast } from "/ui.js";
import { desk, start } from "/app.js";

const APP = (where, link) => ({ text: `${where} wants an app password: a password only for this. Make one, and paste it below.`, link });
const KNOWN = [
  { fits: /@(gmail|googlemail)\.com$/, name: "Gmail", host: "smtp.gmail.com", port: 465, security: "ssl", ...APP("Google", "https://myaccount.google.com/apppasswords"), more: "It only shows up when 2-Step Verification is on." },
  { fits: /@(icloud|me|mac)\.com$/, name: "iCloud", host: "smtp.mail.me.com", port: 587, security: "starttls", ...APP("Apple", "https://account.apple.com"), more: "Look for App-Specific Passwords there." },
  { fits: /@(yahoo\.[a-z.]+|ymail\.com|rocketmail\.com)$/, name: "Yahoo", host: "smtp.mail.yahoo.com", port: 465, security: "ssl", ...APP("Yahoo", "https://login.yahoo.com/account/security") },
  { fits: /@aol\.[a-z.]+$/, name: "AOL", host: "smtp.aol.com", port: 465, security: "ssl", ...APP("AOL", "https://login.aol.com/account/security") },
  { fits: /@fastmail\.[a-z]+$/, name: "Fastmail", host: "smtp.fastmail.com", port: 465, security: "ssl", ...APP("Fastmail", "https://app.fastmail.com/settings/security") },
  { fits: /@gmx\.(com|us)$/, name: "GMX", host: "mail.gmx.com", port: 587, security: "starttls", text: "First switch on POP3 and IMAP in the settings of GMX. Then use your normal password." },
  { fits: /@gmx\.(net|de|at|ch)$/, name: "GMX", host: "mail.gmx.net", port: 587, security: "starttls", text: "First switch on POP3 and IMAP in the settings of GMX. Then use your normal password." },
  { fits: /@web\.de$/, name: "WEB.DE", host: "smtp.web.de", port: 587, security: "starttls", text: "First switch on POP3 and IMAP in the settings of WEB.DE. Then use your normal password." },
  { fits: /@(outlook|hotmail|live|msn)\.[a-z.]+$/, name: "Outlook", no: true, text: "Microsoft no longer lets apps like these send with a password. Use an address from another service, for example a free Gmail address made only for this." },
  { fits: /@(proton\.me|protonmail\.com|pm\.me)$/, name: "Proton", no: true, text: "Proton only lets apps send for addresses with your own domain, on a paid plan. Use an address from another service for this." },
];
const TELLS = ["nextcloud", "vaultwarden", "seerr", "kavita", "audiobookshelf", "immich", "calibre-web"];

export function mailSection() {
  const now = desk.state.mail, spot = h("div", {}), help = h("div", {});
  const input = (value, more = {}) => h("input", { type: "text", value: value ?? "", autocapitalize: "none", spellcheck: "false", autocomplete: "off", ...more });
  const address = input(now?.address, { type: "email", placeholder: "you@example.com" }), word = input("", { type: "password", autocomplete: "new-password", placeholder: now ? "Leave empty to keep it" : "" });
  const host = input(now?.host, { placeholder: "smtp.example.com" }), port = input(now?.port, { type: "number", placeholder: "465" }), user = input(now && now.user !== now.address ? now.user : "", { placeholder: "The e-mail address" });
  const security = h("select", {}, [["ssl", "SSL, usually port 465"], ["starttls", "STARTTLS, usually port 587"], ["none", "None, only inside your own network"]].map(([v, name]) => h("option", { value: v, selected: v === (now?.security || "ssl") }, name)));
  const go = h("button", { class: "main" }, now ? "Save and send a test" : "Send a test and use it");
  const advanced = h("details", { open: false }, h("summary", {}, "Mail server"), h("div", { class: "stack" }, h("label", { class: "field" }, "Server", h("span", { class: "hint" }, "Your mail service calls it the outgoing or SMTP server."), host), h("label", { class: "field" }, "Security", security), h("label", { class: "field" }, "Port", port), h("label", { class: "field" }, "Username", h("span", { class: "hint" }, "Only when it is not the e-mail address."), user)));
  const look = (typed) => {
    const mail = address.value.trim().toLowerCase(), known = KNOWN.find((k) => k.fits.test(mail)), whole = /^[^@\s]+@[^@\s]+\.[a-z]{2,}$/.test(mail);
    go.disabled = Boolean(known?.no);
    if (typed && known && !known.no) { host.value = known.host; port.value = known.port; security.value = known.security; }
    if (typed && whole && !known) advanced.open = true;
    help.replaceChildren(known ? h("div", { class: `note${known.no ? " warn" : ""}` }, icon("info"), h("div", {}, known.text, known.link && [" ", h("a", { href: known.link, target: "_blank", rel: "noreferrer" }, `Open ${known.name}`), "."], known.more && ` ${known.more}`)) : whole && typed ? h("p", { class: "dim small" }, "Look up the outgoing (SMTP) server of your mail service and type it below.") : "");
  };
  address.addEventListener("input", () => look(true));
  security.addEventListener("change", () => { port.value = { ssl: 465, starttls: 587, none: 25 }[security.value]; });
  const form = h("form", { class: "card" }, h("p", { class: "dim" }, "Some apps send e-mail: a new password, a shared album, a book for your Kindle. Type it once here, and OneClickarr tells ", TELLS.filter((a) => desk.state.apps[a]).map((a) => desk.catalog.apps[a].name).join(", ") || "every app that can use it", TELLS.some((a) => desk.state.apps[a]) ? " and the ones you add later." : ", also the ones you add later."),
    h("label", { class: "field" }, "Send from this address", address), help, h("label", { class: "field" }, "Password", word), advanced, spot,
    h("div", { class: "row wrap" }, go, now && h("button", { type: "button", class: "end", onclick: pressed(null, async () => { if (await sure("Stop sending e-mail?", "Your apps forget these settings.", "Stop")) { await start("mail", { off: true }, "Your apps send no e-mail any more"); dispatchEvent(new HashChangeEvent("hashchange")); } }) }, "Switch off")));
  form.addEventListener("submit", pressed(go, async () => {
    const got = await start("mail", { address: address.value.trim(), password: word.value, host: host.value.trim(), port: port.value, security: security.value, user: user.value.trim() });
    word.value = "";
    spot.replaceChildren(h("div", { class: "note" }, icon("check"), h("div", {}, `It works. A test is on its way to ${address.value.trim()}.${got.apps.length ? ` OneClickarr is telling ${got.apps.join(", ")} now.` : ""}`)));
    toast("Saved");
  }, spot));
  look(false);
  return h("section", {}, form);
}
