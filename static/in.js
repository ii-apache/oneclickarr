// The Open button of OneClickarr, on the name of the app itself: puts there what the app keeps about somebody who signed in, and goes on. See enter.py
const got = JSON.parse(document.getElementById("in").textContent);
try { for (const [key, value] of Object.entries(got.store)) localStorage.setItem(key, value); } catch { /* a private window: then the app asks itself */ }
location.replace(got.to);
