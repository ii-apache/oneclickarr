"""Numbers that the person picked from what an app offers, for its box on the Status page and its tile.

Works for any app with a web page, whoever made its container. It only ever reads: addresses that apps commonly use for their numbers,
those that the app lists in its own description (OpenAPI), and one that the person typed."""
import concurrent.futures
import json
import re
import time

from . import engine
from .connect import Snag
from .drives import No
from .net import Refused, ask

PLACES = ("api", "api/stats", "api/status", "api/info", "api/summary", "api/overview", "api/dashboard", "api/health", "api/system", "api/system/stats", "api/system/info", "api/statistics", "api/metrics", "api/widget", "api/homepage", "api/count", "api/server/stats", "api/server/statistics", "api/v1", "api/v1/stats",
          "api/v1/status", "api/v1/info", "api/v1/system", "api/v1/system/status", "api/v1/system/info", "api/v1/statistics", "api/v1/summary", "api/v1/dashboard", "api/v2/stats", "api/v2/status", "api/v3/system/status", "stats", "stats.json", "status", "status.json", "info", "health", "healthz", "metrics", "api/app/about/statistics",
          "api/groups/statistics", "api/admin/about/statistics", "api/v1/watch", "api/v1/systeminfo", "api/queue", "api/items")
BOOKS = ("openapi.json", "api/openapi.json", "api/v1/openapi.json", "docs/openapi.json", "swagger.json", "swagger/v1/swagger.json", "v3/api-docs", "api-docs", "api/schema/?format=json", "api/docs.json")
GOOD = re.compile(r"stat|count|info|status|summary|health|system|metric|total|queue|overview|dashboard|usage|library", re.I)
NEVER = re.compile(r"log_?out|delete|remove|restart|reboot|shut_?down|scan|refresh|sync|start|stop|run\b|execute|trigger|download|export|backup|restore|reset|clear|purge|test|token|secret|password|verify|confirm|callback|webhook|login|auth|send|notify", re.I)
DULL = re.compile(r"(^|_|\.)(id|port|version|major|minor|patch|build|year|pid|uid|gid|code|revision|schema|offset|page|limit|per_?page|page_?size|timeout|interval|order|index|type)$|(timestamp|created|updated|(^|_)last_\w+|modified|date|_at|(?<!up)(?<!run)time|expires|epoch)$|go_|process_|python_|promhttp|scrape_|nodejs_|_created$|_bucket|quantile", re.I)
SECRET = re.compile(r"pass|secret|token|api_?key|salt|session|cookie|hash", re.I)
MOST, EVERY = 4, 60
WAYS = {"key": lambda k: {"X-Api-Key": k}, "bearer": lambda k: {"Authorization": f"Bearer {k}"}, "token": lambda k: {"Authorization": f"Token {k}"}, "plain": lambda k: {"Authorization": k}, "": lambda k: {}}


def spoken(path):
    """['stats', 'total_watches'] -> 'Total watches'"""
    last = [p for p in path if isinstance(p, str) and p != "#"] or ["Entries"]
    word = last[-1]
    if re.fullmatch(r"(total|count|value|number|size|used|free|all|sum|length)", word, re.I) and len(last) > 1:
        word = f"{last[-2]} {word}" if not re.fullmatch(r"count|value|number|length", word, re.I) else last[-2]
    part = re.search(r'="([^"{}]{1,14})"\}$', word)  # the part that a number of Prometheus is about
    word = re.sub(r"\{.*\}", "", word) + (f" {part[1]}" if part else "")
    word = " ".join(re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", word).replace("_", " ").replace("-", " ").split()).lower()
    return (word[:1].upper() + word[1:])[:30] or "Number"


def unit(path, value):
    name = str(next((p for p in reversed(path) if isinstance(p, str) and p != "#"), "")).lower()
    if path[-1:] == ["#"]:
        return ""
    if re.search(r"bytes|size|disk_?(used|free|total)|memory|(^|_)(used|free)(_?space)?$", name) and value > 100_000:
        return "bytes"
    if re.search(r"percent|_pct$|ratio", name):
        return "percent"
    if re.search(r"uptime|duration|seconds|runtime", name) and value > 59:
        return "seconds"
    return ""


def written(value, kind=""):
    if kind == "bytes":
        for size, word in ((1e12, "TB"), (1e9, "GB"), (1e6, "MB"), (1e3, "KB")):
            if abs(value) >= size:
                return f"{value / size:.1f} {word}"
        return f"{value:.0f} B"
    if kind == "percent":
        return f"{value * 100 if 0 < value < 1 else value:.0f}%"
    if kind == "seconds":
        days, hours, minutes = int(value // 86400), int(value % 86400 // 3600), int(value % 3600 // 60)
        return f"{days} day{'s' if days != 1 else ''}" if days else f"{hours} h {minutes} min" if hours else f"{minutes} min"
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.1f}"


def number(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return value if abs(value) < 1e18 else None
    if isinstance(value, str) and re.fullmatch(r"-?\d{1,15}(\.\d+)?", value.strip()):
        return float(value)
    return None


def leaves(value, path=(), deep=0):
    """Every number in an answer, and how long its lists are."""
    if deep > 5:
        return
    if isinstance(value, dict) and value and all(re.fullmatch(r"[0-9a-f-]{16,}|\d+", str(k), re.I) for k in value):  # a list in disguise: one entry for each id
        yield [*path, "#"], len(value)
    elif isinstance(value, dict):
        for k, v in list(value.items())[:120]:
            if not SECRET.search(str(k)):
                yield from leaves(v, (*path, str(k)), deep + 1)
    elif isinstance(value, list):
        yield [*path, "#"], len(value)
    else:
        n = number(value)
        if n is not None and not (path and DULL.search(path[-1])) and not (abs(n) > 1e9 and re.search(r"time|date|seen|last|next", path[-1] if path else "", re.I)):
            yield list(path), n


def meter(text):
    """Numbers in the way of Prometheus: name{part="x"} 12"""
    for line in text.splitlines()[:4000]:
        m = re.fullmatch(r"([a-zA-Z_:][\w:]*)(\{[^}]*\})?\s+(-?[\d.eE+-]+)(\s+\d+)?", line.strip())
        if m and not DULL.search(m[1]) and not SECRET.search(m[2] or ""):
            try:
                yield [m[1] + (m[2] or "")], float(m[3])
            except ValueError:
                continue


def read(answer):
    """What is in an answer: [(path, value)]. None when it is a page for people."""
    text = answer.body[:3_000_000]
    if answer.status >= 400 or text.lstrip()[:1] == "<":
        return None
    try:
        return list(leaves(json.loads(text)))
    except ValueError:
        got = list(meter(text)) if "# TYPE" in text or "# HELP" in text else None
        return got or None


def follow(answer, path):
    """The value at the end of a path today. None when it is not there any more."""
    if len(path) == 1:
        for p, v in read(answer) or []:
            if p == path:
                return v
    try:
        at = json.loads(answer.body)
        for p in path:
            at = len(at) if p == "#" else at[p]
        return number(at)
    except (ValueError, KeyError, TypeError, IndexError):
        return None


class Pick:
    picked = {}  # {name: [{"label", "value"}]}, what they say now

    def picks(self, name):
        return self.state.get("numbers", {}).get(name) or {}

    def page_of(self, name):
        """Where an app answers, as seen from here."""
        if name in self.state["apps"]:
            return self.box().url(name).rstrip("/")
        one = self.others.get(name)
        if not one:
            raise No("This app is gone.")
        if not one["web"] or one["state"] == "stopped":
            raise No(f"{one['title'] or name} has no page that OneClickarr could ask, or it does not run.")
        return f"{'https' if one['web']['safe'] else 'http'}://{self.gateway()}:{one['web']['port']}"

    def op_numbers(self, ask_):
        name, what = str(ask_.get("name") or ""), ask_.get("what")
        if name not in self.state["apps"] and name not in self.others:
            raise No("This app is gone.")
        if what == "find":
            return self.find_numbers(name, str(ask_.get("path") or ""), str(ask_.get("key") or ""))
        if what == "off":
            with self.lock:
                self.state.get("numbers", {}).pop(name, None)
                self.save()
            self.picked.pop(name, None)
            self.due.pop(name, None)
            return {}
        if what != "set":
            raise No("Unknown request.")
        rows, found = [], (self.found_numbers or {}).get(name)
        if not found:
            raise No("This took too long. Look again.")
        for r in ask_.get("rows") or []:
            one = next((f for f in found["rows"] if f["n"] == r.get("n")), None)
            label = " ".join(str(r.get("label") or "").split())
            if not one or not re.fullmatch(r"[^<>\r\n]{1,30}", label):
                raise No("Give each number a short name.")
            rows.append({"at": one["at"], "path": one["path"], "way": one["way"], "unit": r.get("unit") if r.get("unit") in ("", "bytes", "percent", "seconds") else one["unit"], "label": label})
        if not rows or len(rows) > MOST:
            raise No(f"Choose between 1 and {MOST} numbers.")
        with self.lock:
            self.state.setdefault("numbers", {})[name] = {"rows": rows, **({"key": found["key"]} if found["key"] else {})}
            self.save()
        self.ask_picked(name)
        self.due.pop(name, None)
        self.poke.set()
        return {}

    found_numbers = None

    def find_numbers(self, name, extra, key):
        top = self.page_of(name)
        key = key or self.picks(name).get("key", "")
        if "\n" in key or "\r" in key or len(key) > 2000:
            raise No("This key has signs in it that don't belong there.")
        ways = [w for w in WAYS if w] if key else [""]
        extra = re.sub(r"^https?://[^/]+", "", extra.strip()).lstrip("/")
        if len(extra) > 300 or re.search(r"\s", extra):
            raise No("Type an address of this app, such as /api/stats.")

        def look(path, all_ways=False):
            for way in ways if all_ways else ways[:1]:
                try:
                    got = ask(f"{top}/{path}", headers={"Accept": "application/json, text/plain", **WAYS[way](key)}, timeout=4, ok=False)
                except (Refused, ValueError):
                    return path, way, None, 0
                if got.status not in (401, 403):
                    return path, way, got, got.status
            return path, way, None, 401
        with concurrent.futures.ThreadPoolExecutor(6) as many:
            if key:  # which way of showing the key does it take?
                for _, way, _, status in many.map(lambda p: look(p, True), [extra] if extra else ["api/stats", "api/status", "api/v1/stats", "api/system", "api/v1/watch", "api"]):
                    if way and status and status < 400:
                        ways = [way]
                        break
            paths = [extra] if extra else list(PLACES)
            if not extra:
                labels = self.labels_of(name)
                paths = [p for p in labels if p] + paths
                for _, _, got, _ in many.map(look, BOOKS):
                    paths += [p for p in described(got) if p not in paths][:25]
            answers = list(many.map(look, dict.fromkeys(paths)))
        rows, seen, locked = [], set(), any(status == 401 for *_, status in answers)
        for path, way, got, _ in answers:
            inside = got and read(got)
            if not inside or got.body in seen:
                continue
            seen.add(got.body)
            for at, value in inside[:200]:
                rows.append({"n": len(rows), "path": path, "way": way, "at": at, "label": spoken(at if at != ["#"] else [path.rstrip("/").rsplit("/", 1)[-1], "#"]), "unit": unit(at, value), "value": value})
        rows.sort(key=lambda r: (not re.search(r"total|count|#", " ".join(map(str, r["at"])), re.I), not r["value"], len(r["at"]), r["n"]))
        rows = rows[:80]
        self.found_numbers = {**{k: v for k, v in (self.found_numbers or {}).items() if time.time() - v["when"] < 1800}, name: {"when": time.time(), "rows": rows, "key": key}}
        now = {(r["path"], json.dumps(r["at"])): r for r in self.picks(name).get("rows", [])}
        return {"rows": [{"n": r["n"], "label": (now.get((r["path"], json.dumps(r["at"]))) or r)["label"], "unit": r["unit"], "says": written(r["value"], r["unit"]), "from": f"/{r['path']}  {' '.join('(how many)' if p == '#' else str(p) for p in r['at'])}"[:120], "on": (r["path"], json.dumps(r["at"])) in now} for r in rows], "locked": locked, "key": bool(key), "on": bool(now)}

    def labels_of(self, name):
        """Homepage's widget labels say where an app has its numbers."""
        one = self.others.get(name)
        try:
            about = engine.inspect(one["id"] if one else self.container(name))["Config"].get("Labels") or {}
        except (engine.EngineError, KeyError):
            return []
        return [re.sub(r"^https?://[^/]+/?", "", about.get("homepage.widget.url", ""))] if about.get("homepage.widget.type") == "customapi" else []

    def ask_picked(self, name):
        """What the picked numbers say now. One that does not answer keeps its place and says so."""
        mine, out, seen = self.picks(name), [], {}
        try:
            top = self.page_of(name)
        except (No, Refused, Snag, KeyError):
            return self.picked.get(name) or []
        for r in mine.get("rows", []):
            if r["path"] not in seen:
                try:
                    seen[r["path"]] = ask(f"{top}/{r['path']}", headers={"Accept": "application/json, text/plain", **WAYS[r["way"]](mine.get("key", ""))}, timeout=5)
                except (Refused, ValueError):
                    seen[r["path"]] = None
            value = follow(seen[r["path"]], r["at"]) if seen[r["path"]] else None
            out.append({"label": r["label"], "value": "?" if value is None else written(value, r["unit"])})
        self.picked[name] = out
        return out

    def ask_picked_others(self, now):
        """The ones of containers from somewhere else. Those of the own apps come along with what the app says anyway."""
        for name in list(self.state.get("numbers", {})):
            if name in self.others and self.others[name]["state"] in ("running", "starting") and now >= self.due.get(f"other {name}", 0):
                self.due[f"other {name}"] = now + EVERY * self.slow()
                self.aside(f"other {name}", self.tell_picked, name)

    def tell_picked(self, name):
        before = self.picked.get(name)
        if before != self.ask_picked(name):
            self.changed()


def described(got):
    """The addresses that an app lists in its own description, only those that read and need nothing."""
    if not got or got.status >= 400:
        return []
    try:
        book = json.loads(got.body)
        base = str(((book.get("servers") or [{}])[0] or {}).get("url") or book.get("basePath") or "")
        base = re.sub(r"^https?://[^/]+", "", base).strip("/")
        out = []
        for path, about in (book.get("paths") or {}).items():
            read_ = about.get("get") if isinstance(about, dict) else None
            if not isinstance(read_, dict) or "{" in path or NEVER.search(path) or any(p.get("required") for p in read_.get("parameters") or [] if isinstance(p, dict)):
                continue
            out.append((not GOOD.search(path), len(path), f"{base}/{path.lstrip('/')}".lstrip("/")))
        return [p for *_, p in sorted(out)]
    except (ValueError, AttributeError, TypeError, IndexError):
        return []
