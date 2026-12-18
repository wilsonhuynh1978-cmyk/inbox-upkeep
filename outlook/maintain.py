#!/usr/bin/env python3
"""Weekly Outlook.com + OneDrive upkeep through Microsoft Graph.

Dry run by default: prints what it would do. Pass --apply to act.
Nothing is ever hard-deleted: mail goes to Deleted Items, files to the OneDrive recycle bin.
"""
import argparse, datetime as dt, json, logging, pathlib, re, sys, time

import msal, requests

HERE = pathlib.Path(__file__).resolve().parent
GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES = ["Mail.ReadWrite", "Files.ReadWrite"]
log = logging.getLogger("maintain")


def token(client_id):
    cache = msal.SerializableTokenCache()
    cache_file = HERE / ".token_cache.bin"
    if cache_file.exists():
        cache.deserialize(cache_file.read_text())
    app = msal.PublicClientApplication(client_id, authority="https://login.microsoftonline.com/consumers",
                                       token_cache=cache)
    result = None
    accounts = app.get_accounts()
    if accounts:
        result = app.acquire_token_silent(SCOPES, account=accounts[0])
    if not result:
        if not sys.stdin.isatty():
            sys.exit("No cached sign-in. Run once by hand in a terminal to sign in.")
        flow = app.initiate_device_flow(scopes=SCOPES)
        print(flow["message"], flush=True)
        result = app.acquire_token_by_device_flow(flow)
    if cache.has_state_changed:
        cache_file.write_text(cache.serialize())
        cache_file.chmod(0o600)
    if "access_token" not in result:
        sys.exit(f"Sign-in failed: {result.get('error_description')}")
    return result["access_token"]


class Graph:
    def __init__(self, tok):
        self.s = requests.Session()
        self.s.headers["Authorization"] = f"Bearer {tok}"

    def _req(self, method, url, **kw):
        url = url if url.startswith("http") else GRAPH + url
        for attempt in range(6):
            r = self.s.request(method, url, timeout=60, **kw)
            if r.status_code in (429, 503, 504):
                wait = int(r.headers.get("Retry-After", 2 ** attempt * 5))
                log.info("throttled, waiting %ss", wait)
                time.sleep(wait)
                continue
            r.raise_for_status()
            return r.json() if r.content else {}
        r.raise_for_status()

    def get_all(self, url, **kw):
        while url:
            data = self._req("GET", url, **kw)
            kw = {}
            yield from data.get("value", [])
            url = data.get("@odata.nextLink")

    def post(self, url, body):
        return self._req("POST", url, json=body)

    def delete(self, url):
        return self._req("DELETE", url)


def sender_of(msg):
    return ((msg.get("from") or msg.get("sender") or {}).get("emailAddress") or {}).get("address", "").lower()


def is_safe(addr, safe):
    addr = addr.lower()
    domain = addr.split("@")[-1]
    for s in safe:
        s = s.lower()
        if "@" in s:
            if addr == s:
                return True
        elif domain == s or domain.endswith("." + s):
            return True
    return False


def is_bulk(msg):
    return any(h.get("name", "").lower() == "list-unsubscribe" for h in msg.get("internetMessageHeaders") or [])


def age_days(msg):
    received = dt.datetime.fromisoformat(msg["receivedDateTime"].replace("Z", "+00:00"))
    return (dt.datetime.now(dt.timezone.utc) - received).days


MSG_FIELDS = "id,subject,from,sender,receivedDateTime,internetMessageHeaders"


def folder_id(g, name):
    for f in g.get_all("/me/mailFolders?$top=100&includeHiddenFolders=false"):
        if f["displayName"].lower() == name.lower():
            return f["id"]
    return None


def job_junk(g, cfg, apply):
    jc, safe = cfg["junk"], cfg["safe_senders"]
    moved = deleted = kept = 0
    for m in list(g.get_all(f"/me/mailFolders/junkemail/messages?$top=50&$select={MSG_FIELDS}")):
        addr = sender_of(m)
        if jc.get("rescue_safe_senders_to_inbox") and is_safe(addr, safe):
            log.info("JUNK -> INBOX  %s | %s", addr, m.get("subject"))
            if apply:
                g.post(f"/me/messages/{m['id']}/move", {"destinationId": "inbox"})
            moved += 1
        elif is_bulk(m) and age_days(m) >= jc.get("delete_newsletters_older_than_days", 3):
            log.info("JUNK -> DELETED  %s | %s", addr, m.get("subject"))
            if apply:
                g.post(f"/me/messages/{m['id']}/move", {"destinationId": "deleteditems"})
            deleted += 1
        else:
            log.info("JUNK keep (review)  %s | %s", addr, m.get("subject"))
            kept += 1
    return f"junk: {moved} rescued to Inbox, {deleted} bulk mail deleted, {kept} left for review"


def job_inbox(g, cfg, apply):
    ic, safe = cfg["inbox"], cfg["safe_senders"]
    dest_name = ic.get("move_newsletters_to_folder", "Newsletters")
    dest = folder_id(g, dest_name)
    if not dest:
        return f"inbox: folder '{dest_name}' not found, skipped"
    cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=ic.get("newsletter_min_age_days", 14)))
    url = (f"/me/mailFolders/inbox/messages?$top=50&$select={MSG_FIELDS}"
           f"&$filter=receivedDateTime lt {cutoff.strftime('%Y-%m-%dT%H:%M:%SZ')} and flag/flagStatus ne 'flagged'")
    moved = 0
    for m in list(g.get_all(url)):
        addr = sender_of(m)
        if is_bulk(m) and not is_safe(addr, safe):
            log.info("INBOX -> %s  %s | %s", dest_name, addr, m.get("subject"))
            if apply:
                g.post(f"/me/messages/{m['id']}/move", {"destinationId": dest})
            moved += 1
    return f"inbox: {moved} newsletters moved to {dest_name}"


SUFFIX = re.compile(r"^(?P<base>.+) (?P<n>[1-9])(?P<ext>\.[^.]+)$")


def job_photos(g, cfg, apply):
    if not cfg["onedrive"].get("dedupe_camera_roll"):
        return "photos: off"
    items = [i for i in g.get_all("/me/drive/special/cameraroll/children?$top=200&$select=id,name,size,file")
             if "file" in i]
    by_name = {i["name"].lower(): i for i in items}
    removed = freed = 0
    for i in items:
        m = SUFFIX.match(i["name"])
        if not m:
            continue
        base = by_name.get((m["base"] + m["ext"]).lower())
        if not base or base["size"] != i["size"]:
            continue
        h1 = ((i.get("file") or {}).get("hashes") or {})
        h2 = ((base.get("file") or {}).get("hashes") or {})
        key = next((k for k in ("sha1Hash", "quickXorHash", "sha256Hash") if h1.get(k) and h2.get(k)), None)
        if key and h1[key] != h2[key]:
            continue
        log.info("PHOTO dup -> recycle bin  %s (same as %s, %d bytes)", i["name"], base["name"], i["size"])
        if apply:
            g.delete(f"/me/drive/items/{i['id']}")
        removed += 1
        freed += i["size"]
    return f"photos: {removed} duplicates ({freed / 1e6:.0f} MB) to recycle bin"


JOBS = {"junk": job_junk, "inbox": job_inbox, "photos": job_photos}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="act; without it this is a dry run")
    ap.add_argument("--only", nargs="+", choices=JOBS, help="run only these jobs")
    ap.add_argument("--config", default=str(HERE / "config.json"))
    args = ap.parse_args()

    logs = HERE / "logs"
    logs.mkdir(exist_ok=True)
    logfile = logs / f"{dt.date.today()}.log"
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                        handlers=[logging.FileHandler(logfile), logging.StreamHandler()])

    cfg = json.loads(pathlib.Path(args.config).read_text())
    if cfg["client_id"].startswith("PUT-"):
        sys.exit("Set client_id in config.json first.")
    g = Graph(token(cfg["client_id"]))
    log.info("=== %s ===", "APPLY" if args.apply else "DRY RUN (add --apply to act)")
    for name in args.only or JOBS:
        try:
            log.info(JOBS[name](g, cfg, args.apply))
        except requests.HTTPError as e:
            log.error("%s failed: %s %s", name, e.response.status_code, e.response.text[:300])
    log.info("log: %s", logfile)


if __name__ == "__main__":
    main()
