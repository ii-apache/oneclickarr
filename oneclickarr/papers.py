"""Paperless-ngx: letters and receipts that can be found again."""
from . import connect
from .connect import key_of, rarely, strange
from .feeds import FEEDS, ago, many, seconds
from .net import Refused, ask


def talk(box, path, method="GET", data=None):
    return ask(f"{box.url('paperless')}/api/{path}", method, data, headers={"Authorization": f"Token {key_of('paperless', box)}", "Accept": "application/json; version=9"}, timeout=30).json()


def set_up(box):
    own = box.own("paperless")
    if not own.get("secrets", {}).get("api_key"):
        user, password = box.login("paperless")
        try:
            own.setdefault("secrets", {})["api_key"] = ask(f"{box.url('paperless')}/api/token/", "POST", {"username": user, "password": password}).json()["token"]
        except Refused as e:
            raise strange(e, "Paperless does not know the login that OneClickarr has for it.") from None
        box.desk.save()
    if not own.get("tagged"):  # what is new gets a tag, until somebody looked at it
        if not any(t.get("is_inbox_tag") for t in talk(box, "tags/?page_size=100")["results"]):
            talk(box, "tags/", "POST", {"name": "New", "color": "#1d6fd1", "is_inbox_tag": True, "matching_algorithm": 0})
        own["tagged"] = True


def feed(box):
    now = rarely("papers", lambda: talk(box, "statistics/"), 20)
    new = rarely("new papers", lambda: talk(box, "documents/?ordering=-added&page_size=20&fields=id,title,added,correspondent,tags,original_file_name"), 20)["results"]
    jobs = rarely("paper jobs", lambda: talk(box, "tasks/?task_type=consume_file&acknowledged=false&page_size=30"), 20)
    jobs = jobs["results"] if isinstance(jobs, dict) else jobs or []
    rows = []
    for j in jobs:
        name, state = (j.get("input_data") or {}).get("filename") or j.get("task_file_name") or "A document", str(j.get("status")).lower()
        if state == "failure":
            why = str((j.get("result_data") or {}).get("error") or j.get("result") or "")
            rows.append({"name": name, "text": "It is in there already." if "duplicate" in why.lower() else "Paperless could not read it. Open Tasks there to see why.", "word": "Not added", "state": "stopped" if "duplicate" in why.lower() else "problem", "to": "/dashboard"})
        elif state in ("started", "pending"):
            rows.append({"name": name, "text": "Being read", "word": "Now", "state": "starting"})
    inbox = {t["id"] for t in rarely("paper tags", lambda: talk(box, "tags/?page_size=200"), 300)["results"] if t.get("is_inbox_tag")}
    rows += [{"name": d["title"], "text": "New, nobody has looked at it yet" if inbox & set(d.get("tags") or []) else "", "word": ago(seconds(d["added"])), "state": "running" if inbox & set(d.get("tags") or []) else "stopped", "to": f"/documents/{d['id']}"} for d in new]
    waits = now.get("documents_inbox") or 0
    return {"text": f"{many(waits, 'document')} to look at." if waits else "Nothing new to look at." if now["documents_total"] else "Has no documents yet. Drop a PDF on its page.", "show": [("Documents", f"{now['documents_total']:,}"), ("To look at", waits)], "rows": rows}, []


connect.ALONE["paperless"] = set_up
FEEDS["paperless"] = feed
