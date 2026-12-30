"""The page on which a phone or computer gets to know this server, so that its lock is accepted without a warning.

What it hands out is public: the home key's certificate, never the key. So nobody has to sign in for it.
"""
import base64
import hashlib
import os
import re
import ssl
import uuid

from . import serve

FILES = {"/trust": "trust.html", "/trust.js": "trust.js", "/qr.js": "qr.js"}


def profile(der, name):
    """The same for iPhone, iPad and Mac, which show a name and a few words with it."""
    mark = hashlib.sha256(der).hexdigest()
    one, two = (str(uuid.uuid5(uuid.NAMESPACE_OID, f"{part} {mark}")).upper() for part in ("inner", "outer"))
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>PayloadContent</key><array><dict>
<key>PayloadCertificateFileName</key><string>home-server.crt</string>
<key>PayloadContent</key><data>{base64.b64encode(der).decode()}</data>
<key>PayloadDescription</key><string>Lets this device check that it really talks to your server at home.</string>
<key>PayloadDisplayName</key><string>{name}</string>
<key>PayloadIdentifier</key><string>home.oneclickarr.{mark[:12]}.key</string>
<key>PayloadType</key><string>com.apple.security.root</string>
<key>PayloadUUID</key><string>{one}</string>
<key>PayloadVersion</key><integer>1</integer>
</dict></array>
<key>PayloadDescription</key><string>Lets this device check that it really talks to your server at home. It only counts for addresses at home, not for websites.</string>
<key>PayloadDisplayName</key><string>{name}</string>
<key>PayloadIdentifier</key><string>home.oneclickarr.{mark[:12]}</string>
<key>PayloadOrganization</key><string>OneClickarr, on your own server</string>
<key>PayloadRemovalDisallowed</key><false/>
<key>PayloadType</key><string>Configuration</string>
<key>PayloadUUID</key><string>{two}</string>
<key>PayloadVersion</key><integer>1</integer>
</dict></plist>
""".encode()


def answer(path, headers, spot):
    """(status, body, kind, more headers) or None when it is about something else. spot: the folder with home.pem."""
    if path in FILES:
        status, body, kind, more = serve.file(FILES[path], headers)
        host = headers.get("Host", "")
        if path == "/trust" and re.fullmatch(r"[\w.-]+(:\d+)?|\[[0-9a-f:]+\](:\d+)?", host, re.I):  # it tries the lock of the same address
            more = [*more, ("Content-Security-Policy", f"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self' https://{host}; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")]
        return status, body, kind, more
    if path not in ("/trust/home-server.crt", "/trust/home-server.mobileconfig", "/trust/about"):
        return None
    try:
        with open(os.path.join(spot, "home.pem"), encoding="ascii") as f:
            der = ssl.PEM_cert_to_DER_cert(f.read())
        on = os.path.exists(os.path.join(spot, "seal.pem"))
    except (OSError, ValueError):
        der, on = b"", False
    if path == "/trust/about":
        text = hashlib.sha256(der).hexdigest().upper() if der else ""
        return 200, {"on": on, "print": " ".join(text[i:i + 4] for i in range(0, len(text), 4))}, "application/json", [("Cache-Control", "no-store")]
    if not der or not on:
        return 404, {"error": "This server has no certificate of its own yet."}, "application/json", []
    if path.endswith(".crt"):
        return 200, der, "application/x-x509-ca-cert", [("Content-Disposition", 'attachment; filename="home-server.crt"'), ("Cache-Control", "no-store")]
    return 200, profile(der, "My server at home"), "application/x-apple-aspen-config", [("Content-Disposition", 'attachment; filename="home-server.mobileconfig"'), ("Cache-Control", "no-store")]
