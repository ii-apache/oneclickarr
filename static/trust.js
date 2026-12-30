// Lets a phone or computer know this server, so that its lock (https) opens without a warning. Shows the steps for the device in front of you, and tries whether it worked.
import { h, icon, copyable, pressed } from "/ui.js";
import { qr } from "/qr.js";

const root = document.getElementById("app"), told = navigator.userAgent, touch = navigator.maxTouchPoints > 1;
const HERE = /iPhone|iPad/.test(told) || (/Macintosh/.test(told) && touch) ? "iphone" : /Android/.test(told) ? "android" : /Windows/.test(told) ? "windows" : /Macintosh/.test(told) ? "mac" : "linux";
const WAYS = {
  iphone: { name: "iPhone or iPad", sign: "smartphone", file: "/trust/home-server.mobileconfig", steps: [
    "Press **Get the file**, in Safari. Press **Allow**.",
    "Open the **Settings** app. At the top it says **Profile Downloaded**. Press it, then **Install**. You find it later under **General**, **VPN & Device Management**.",
    "Still in Settings, open **General**, **About**, and at the very bottom **Certificate Trust Settings**. Switch on **My server at home**."],
    more: "Step 3 is easy to miss, and without it nothing changes. If the switch is not there, remove the profile, install the newest iOS and do it again: iOS 18.0 and 18.1 had a fault there." },
  android: { name: "Android phone or tablet", sign: "smartphone", file: "/trust/home-server.crt", steps: [
    "Press **Get the file**. It is saved under **Downloads**.",
    "Open the **Settings** app and type **CA certificate** in its search. On most phones it is under **Security**, **More security settings**, **Install from phone storage** or **Encryption & credentials**, **Install a certificate**.",
    "Choose **CA certificate**, then **Install anyway**. The warning is meant for files from strangers. Pick **home-server.crt**."],
    more: "Chrome and most apps for a home server accept it then. A few apps only accept locks of companies. Use the address with http and a number in those." },
  windows: { name: "Windows computer", sign: "laptop", file: "/trust/home-server.crt", steps: [
    "Press **Get the file** and open it. Press **Install Certificate**.",
    "Choose **Current User**, then **Place all certificates in the following store**. Press **Browse** and pick **Trusted Root Certification Authorities**.",
    "Press **Next**, **Finish** and **Yes**. Close the browser completely and open it again."] },
  mac: { name: "Mac", sign: "laptop", file: "/trust/home-server.crt", steps: [
    "Press **Get the file** and open it. The app **Keychain Access** opens. Press **Add**.",
    "Look for **home key** there and open it with two clicks. Open **Trust**, and next to **When using this certificate** choose **Always Trust**.",
    "Close the window and type the password of your Mac. Close the browser completely and open it again."] },
  linux: { name: "Linux computer", sign: "laptop", file: "/trust/home-server.crt", steps: [
    "Press **Get the file**.",
    "**Chrome, Brave, Edge:** open the settings, look for **Manage certificates**, then **Custom** and **Installed by you**. Press **Import** at **Trusted Certificates** and pick the file.",
    "**Firefox:** open the settings, look for **View Certificates**, then **Authorities**, **Import**. Pick the file and tick **Trust this CA to identify websites**."] },
};
const bold = (text) => text.split(/\*\*(.+?)\*\*/).map((t, i) => (i % 2 ? h("b", {}, t) : t));
let device = HERE, about = null, works = null;

// The browser only answers here when it accepts the lock. So this is the real thing, not a guess
async function tryIt() {
  const at = location.protocol === "https:" ? location.host : location.port ? location.host : location.hostname;
  try { await fetch(`https://${at}/healthz`, { mode: "no-cors", cache: "no-store", signal: AbortSignal.timeout(6000) }); works = true; } catch { works = false; }
  draw();
  return works;
}
function draw() {
  const way = WAYS[device], here = device === HERE, local = ["localhost", "127.0.0.1"].includes(location.hostname);
  const again = h("button", {}, icon("refresh-cw"), "Check this device");
  again.addEventListener("click", pressed(again, async () => { if (!await tryIt()) throw new Error("Not yet. This browser still does not accept the lock. Is every step done, and was the browser closed completely?"); }, null));
  root.replaceChildren(h("main", { class: "narrow" },
    h("div", { class: "head" }, h("h1", {}, "Let this device know your server"), h("p", {}, "Your server makes its own certificates. Once a device knows them, addresses that start with https open without a warning. You do this once for each device.")),
    about && !about.on ? h("div", { class: "card empty" }, icon("lock"), h("h2", {}, "Nothing to do here"), h("p", { class: "dim" }, "This server does not use its own certificates at the moment.")) : [
      works !== null && h("div", { class: `note ${works ? "good" : ""}`, role: "status" }, icon(works ? "check" : "info"), h("div", {}, works ? "This browser knows your server already. Nothing is left to do here." : "This browser does not know your server yet. The steps below change that.")),
      h("div", { class: "card stack" },
        h("div", { class: "chips wrap", role: "group", "aria-label": "Which device" }, Object.entries(WAYS).map(([id, w]) => h("button", { type: "button", "aria-pressed": String(id === device), onclick: () => { device = id; draw(); } }, w.name))),
        h("div", { class: "setup" }, h("ol", { class: "steps" }, way.steps.map((s) => h("li", {}, h("span", {}, bold(s))))),
          !here && !local && way.sign === "smartphone" && h("div", { class: "scan" }, qr(`${location.origin}/trust`, "Opens this page on the phone"), h("p", { class: "dim small" }, "Point the camera of that device at it"))),
        way.more && h("p", { class: "dim small" }, way.more),
        h("div", { class: "row wrap" }, h("a", { class: `button${works ? "" : " main"}`, href: way.file, download: here ? null : "" }, icon("download"), "Get the file"), here && again)),
      h("details", { class: "card one" }, h("summary", {}, h("b", { class: "grow" }, "Is this safe?"), icon("chevron-right")), h("div", { class: "stack" },
        h("p", {}, "Yes. The file only counts for addresses in a home, such as jellyfin.home or 192.168.1.5. It is not able to vouch for a bank or any other website, and devices check that."),
        h("p", {}, "The key that belongs to it never leaves your server. To take it back, delete the certificate in the same place in the settings of the device."),
        about?.print && h("div", { class: "stack" }, h("p", { class: "dim small" }, "Whoever wants to be very sure compares this number with the SHA-256 fingerprint the device shows:"), h("div", { class: "value" }, h("code", {}, about.print), copyable(about.print))))),
      h("details", { class: "card one" }, h("summary", {}, h("b", { class: "grow" }, "What about TVs?"), icon("chevron-right")), h("p", {}, "Most TVs can't learn a new certificate, and they don't need to. Use the address with http in their apps, such as http://192.168.1.5:8096. It goes on working next to the one with the lock."))]));
}
draw();
fetch("/trust/about").then((r) => r.json()).then((d) => { about = d; draw(); if (d.on) tryIt(); }).catch(() => {});
