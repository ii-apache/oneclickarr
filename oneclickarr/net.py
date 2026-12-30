"""Small web calls to the apps, on the private network they share."""
import http.client
import json
import socket
import ssl
import urllib.parse


class Refused(Exception):
    def __init__(self, status, text):
        super().__init__(f"{status}: {text[:300]}")
        self.status, self.text = status, text


class Answer:
    def __init__(self, status, headers, body):
        self.status, self.headers, self.body = status, headers, body

    def json(self):
        return json.loads(self.body) if self.body.strip() else None

    def cookies(self):
        return "; ".join(v.split(";", 1)[0] for k, v in self.headers if k.lower() == "set-cookie")


class _Socket(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("local-tailscaled.sock", timeout=5)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def ask_socket(path, question):
    """One question to a program on this computer that listens on a socket file. None when nobody answers."""
    link = _Socket(path)
    try:
        link.request("GET", question)
        return json.loads(link.getresponse().read())
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        link.close()


def ask(url, method="GET", data=None, form=None, headers=None, timeout=20, ok=True, sure=False, raw=None):
    """data = sent as JSON, form = sent like a web form (a dict or a list of pairs), raw = sent as it is. sure = a website, so its certificate has to be right."""
    parts = urllib.parse.urlsplit(url)
    head = {"Accept": "application/json", **(headers or {})}
    body = None
    if data is not None:
        body, head["Content-Type"] = json.dumps(data), "application/json"
    elif form is not None:
        body, head["Content-Type"] = urllib.parse.urlencode(form), "application/x-www-form-urlencoded"
    elif method in ("POST", "PUT") or raw is not None:
        body = (raw or "").encode()
    if parts.scheme == "https":  # only for apps on this computer that were here before. They signed their certificate themselves.
        link = http.client.HTTPSConnection(parts.hostname, parts.port or 443, timeout=timeout, context=ssl.create_default_context() if sure else ssl._create_unverified_context())
    else:
        link = http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=timeout)
    try:
        link.request(method, parts.path + (f"?{parts.query}" if parts.query else ""), body, head)
        got = link.getresponse()
        answer = Answer(got.status, got.getheaders(), got.read().decode(errors="replace"))
    except (OSError, http.client.HTTPException, ValueError) as e:
        raise Refused(0, f"no answer ({e})") from e
    finally:
        link.close()
    if ok and answer.status >= 400:
        raise Refused(answer.status, answer.body)
    return answer
