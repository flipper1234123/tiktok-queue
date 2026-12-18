"""Läuft in GitHub Actions: schickt fällige TikToks per Telegram, auch wenn der PC aus ist.

Env: TELEGRAM_TOKEN, TELEGRAM_CHAT_ID, GITHUB_TOKEN, GITHUB_REPOSITORY
Nur Standardbibliothek.
"""
import base64
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request
import uuid

TG = os.environ["TELEGRAM_TOKEN"]
CHAT = os.environ["TELEGRAM_CHAT_ID"]
GHT = os.environ["GITHUB_TOKEN"]
REPO = os.environ["GITHUB_REPOSITORY"]
API = "https://api.github.com"


def _last_sunday(y, m):
    d = dt.date(y, m, 31)
    while d.weekday() != 6:
        d -= dt.timedelta(days=1)
    return d


def now_berlin():
    utc = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    start = dt.datetime.combine(_last_sunday(utc.year, 3), dt.time(1))
    end = dt.datetime.combine(_last_sunday(utc.year, 10), dt.time(1))
    return utc + dt.timedelta(hours=2 if start <= utc < end else 1)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def http(method, url, data=None, headers=None, follow=True):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(req, timeout=600) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def gh(method, path, body=None, accept="application/vnd.github+json", follow=True):
    h = {"Authorization": f"Bearer {GHT}", "Accept": accept, "User-Agent": "tiktok-manager",
         "X-GitHub-Api-Version": "2022-11-28"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    return http(method, API + path, data, h, follow)


def get_schedule():
    st, raw, _ = gh("GET", f"/repos/{REPO}/contents/schedule.json")
    if st != 200:
        sys.exit(f"schedule.json fehlt ({st})")
    j = json.loads(raw)
    return json.loads(base64.b64decode(j["content"]).decode()), j["sha"]


def put_schedule(s, sha, msg):
    body = {"message": msg, "sha": sha,
            "content": base64.b64encode(json.dumps(s, indent=2, ensure_ascii=False).encode()).decode()}
    st, raw, _ = gh("PUT", f"/repos/{REPO}/contents/schedule.json", body)
    return st


def download_asset(asset_id):
    st, raw, hdr = gh("GET", f"/repos/{REPO}/releases/assets/{asset_id}", accept="application/octet-stream",
                      follow=False)
    if st in (301, 302, 307, 308):
        loc = hdr.get("Location") or hdr.get("location")
        st, raw, _ = http("GET", loc)  # ohne Auth-Header (S3 mag den nicht)
    if st != 200:
        raise RuntimeError(f"Asset {asset_id}: {st}")
    return raw


def tg(method, params, files=None):
    url = f"https://api.telegram.org/bot{TG}/{method}"
    if files:
        b = "----tm" + uuid.uuid4().hex
        parts = [f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                 for k, v in params.items()]
        for k, (fn, content, ct) in files.items():
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{fn}"\r\n'
                         f"Content-Type: {ct}\r\n\r\n".encode() + content + b"\r\n")
        parts.append(f"--{b}--\r\n".encode())
        st, raw, _ = http("POST", url, b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={b}"})
    else:
        st, raw, _ = http("POST", url, json.dumps(params).encode(), {"Content-Type": "application/json"})
    j = json.loads(raw or b"{}")
    if not j.get("ok"):
        raise RuntimeError(f"Telegram {method}: {j.get('description', st)}")
    return j["result"]


def send_item(it, late):
    content = download_asset(it["asset_id"])
    head = "⏰ Nachgeholt – jetzt posten" if late else "🎬 Jetzt posten"
    cap = (f"{head} ({it['slot'][-5:]})\n{it['title']}\n\n1) Video speichern\n2) TikTok → + → Video wählen\n"
           f"3) Text unten kopieren\n\nDanach: antworte hier mit dem TikTok-Link.")
    m1 = tg("sendVideo", {"chat_id": CHAT, "caption": cap[:1000], "supports_streaming": "true"},
            {"video": (it["asset_name"], content, "video/mp4")})
    m2 = tg("sendMessage", {"chat_id": CHAT, "text": it.get("text") or it["title"]})
    return [m1["message_id"], m2["message_id"]]


def read_replies(offset):
    ups = tg("getUpdates", {"offset": offset, "timeout": 0})
    out = []
    for u in ups:
        msg = u.get("message")
        if not msg or str(msg["chat"]["id"]) != str(CHAT):
            continue
        doc = msg.get("document") or {}
        vid = msg.get("video") or (doc if doc.get("mime_type", "").startswith("video") else None)
        text = msg.get("text") or msg.get("caption") or ""
        out.append({"message_id": msg["message_id"], "text": text,
                    "reply_to": (msg.get("reply_to_message") or {}).get("message_id"),
                    "video": {"file_id": vid["file_id"], "file_size": vid.get("file_size"),
                              "file_name": vid.get("file_name")} if vid else None})
        if vid:
            tg("sendMessage", {"chat_id": CHAT, "text": "📥 Kommt in die Bibliothek, sobald dein PC an ist."})
        elif "tiktok.com" in text:
            tg("sendMessage", {"chat_id": CHAT, "text": "👍 Link gespeichert – ich werte das Video aus."})
    new_offset = ups[-1]["update_id"] + 1 if ups else offset
    return out, new_offset


def main():
    sched, sha = get_schedule()
    now = now_berlin()
    now_s = now.strftime("%Y-%m-%d %H:%M")
    sent = {}
    for it in sorted(sched.get("items", []), key=lambda i: i["slot"]):
        if it.get("status") != "pending" or it["slot"] > now_s:
            continue
        late = now - dt.datetime.strptime(it["slot"], "%Y-%m-%d %H:%M") > dt.timedelta(minutes=45)
        try:
            ids = send_item(it, late)
        except Exception as e:  # noqa: BLE001
            print("FEHLER", it["id"], e)
            continue
        sent[it["id"]] = {"tg_message_ids": ids, "sent_at": now_s, "asset_id": it["asset_id"]}
        print("gesendet", it["id"], it["title"])

    replies, offset = read_replies(sched.get("tg_offset", 0))

    if not sent and not replies:
        print("nichts zu tun")
        return
    # speichern (bei Konflikt neu laden und wieder eintragen -> nichts doppelt senden)
    for _ in range(5):
        if _:
            sched, sha = get_schedule()
        for it in sched.get("items", []):
            if it["id"] in sent:
                it.update(status="sent", sent_at=sent[it["id"]]["sent_at"],
                          tg_message_ids=sent[it["id"]]["tg_message_ids"])
        sched.setdefault("replies", []).extend(replies)
        sched["tg_offset"] = max(offset, sched.get("tg_offset", 0))
        st = put_schedule(sched, sha, f"gesendet: {', '.join(sent) or '-'}")
        if st in (200, 201):
            break
        print("Konflikt beim Speichern, nochmal", st)
    for info in sent.values():
        gh("DELETE", f"/repos/{REPO}/releases/assets/{info['asset_id']}")


if __name__ == "__main__":
    main()
