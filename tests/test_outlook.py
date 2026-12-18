"""Tests for outlook/maintain.py. No network, no sign-in: Microsoft Graph is faked."""
import datetime as dt
import importlib.util
import pathlib
import sys
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

# maintain.py imports msal and requests at the top. Stand-ins keep the tests offline
# and let them run without installing anything.
sys.modules.setdefault("msal", types.ModuleType("msal"))
if "requests" not in sys.modules:
    fake_requests = types.ModuleType("requests")

    class HTTPError(Exception):
        pass

    fake_requests.HTTPError = HTTPError
    fake_requests.Session = object
    sys.modules["requests"] = fake_requests

spec = importlib.util.spec_from_file_location("maintain", ROOT / "outlook" / "maintain.py")
maintain = importlib.util.module_from_spec(spec)
spec.loader.exec_module(maintain)


def iso(days_ago):
    t = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days_ago)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def msg(mid, addr, days_ago, bulk):
    headers = [{"name": "List-Unsubscribe", "value": "<mailto:x@example.com>"}] if bulk else []
    return {"id": mid, "subject": mid, "from": {"emailAddress": {"address": addr}},
            "receivedDateTime": iso(days_ago), "internetMessageHeaders": headers}


class FakeGraph:
    """Answers GET by URL prefix and records every POST and DELETE."""

    def __init__(self, pages):
        self.pages = pages
        self.posts = []
        self.deletes = []

    def get_all(self, url, **kw):
        for prefix, items in self.pages.items():
            if url.startswith(prefix):
                return iter(items)
        return iter([])

    def post(self, url, body):
        self.posts.append((url, body))

    def delete(self, url):
        self.deletes.append(url)


CFG = {
    "safe_senders": ["amazon.com", "alerts@bank.example"],
    "junk": {"rescue_safe_senders_to_inbox": True, "delete_newsletters_older_than_days": 3},
    "inbox": {"move_newsletters_to_folder": "Newsletters", "newsletter_min_age_days": 14},
    "onedrive": {"dedupe_camera_roll": True},
}


def junk_graph():
    return FakeGraph({"/me/mailFolders/junkemail/messages": [
        msg("rescue", "orders@ship.amazon.com", 1, bulk=True),   # safe sender: back to Inbox
        msg("old-bulk", "deals@shop.example", 10, bulk=True),    # bulk and old: Deleted Items
        msg("new-bulk", "deals@shop.example", 1, bulk=False),     # not bulk: left alone
        msg("fresh-bulk", "deals@shop.example", 1, bulk=True),   # bulk but too new: left alone
        msg("lookalike", "x@evilamazon.com", 10, bulk=False),    # not a safe sender, not bulk
    ]})


class SafeSenders(unittest.TestCase):
    def test_domain_and_subdomain_match(self):
        self.assertTrue(maintain.is_safe("orders@amazon.com", CFG["safe_senders"]))
        self.assertTrue(maintain.is_safe("orders@ship.amazon.com", CFG["safe_senders"]))

    def test_lookalike_domain_does_not_match(self):
        self.assertFalse(maintain.is_safe("x@evilamazon.com", CFG["safe_senders"]))

    def test_exact_address_only(self):
        self.assertTrue(maintain.is_safe("ALERTS@bank.example", CFG["safe_senders"]))
        self.assertFalse(maintain.is_safe("other@bank.example", CFG["safe_senders"]))


class JunkJob(unittest.TestCase):
    def test_dry_run_changes_nothing(self):
        g = junk_graph()
        out = maintain.job_junk(g, CFG, apply=False)
        self.assertEqual(g.posts, [])
        self.assertEqual(g.deletes, [])
        self.assertIn("1 rescued", out)
        self.assertIn("1 bulk mail deleted", out)
        self.assertIn("3 left for review", out)

    def test_apply_moves_and_never_hard_deletes(self):
        g = junk_graph()
        maintain.job_junk(g, CFG, apply=True)
        self.assertEqual(g.posts, [
            ("/me/messages/rescue/move", {"destinationId": "inbox"}),
            ("/me/messages/old-bulk/move", {"destinationId": "deleteditems"}),
        ])
        self.assertEqual(g.deletes, [])


class InboxJob(unittest.TestCase):
    def pages(self):
        return {
            "/me/mailFolders?": [{"id": "F1", "displayName": "Newsletters"}],
            "/me/mailFolders/inbox/messages": [
                msg("news", "news@paper.example", 20, bulk=True),
                msg("safe-news", "deals@amazon.com", 20, bulk=True),
                msg("person", "friend@mail.example", 20, bulk=False),
            ],
        }

    def test_moves_only_bulk_mail_from_unknown_senders(self):
        g = FakeGraph(self.pages())
        out = maintain.job_inbox(g, CFG, apply=True)
        self.assertEqual(g.posts, [("/me/messages/news/move", {"destinationId": "F1"})])
        self.assertIn("1 newsletters moved", out)

    def test_missing_folder_skips_the_job(self):
        g = FakeGraph({"/me/mailFolders?": []})
        out = maintain.job_inbox(g, CFG, apply=True)
        self.assertIn("not found, skipped", out)
        self.assertEqual(g.posts, [])


def photo(pid, name, size, sha):
    return {"id": pid, "name": name, "size": size, "file": {"hashes": {"sha1Hash": sha}}}


class PhotosJob(unittest.TestCase):
    def test_removes_only_true_copies(self):
        g = FakeGraph({"/me/drive/special/cameraroll/children": [
            photo("a", "IMG_1.jpg", 100, "h1"),
            photo("a2", "IMG_1 1.jpg", 100, "h1"),   # same size, same hash: a copy
            photo("b", "IMG_2.jpg", 100, "h2"),
            photo("b2", "IMG_2 1.jpg", 100, "hX"),   # same size, different hash: keep
            photo("c", "IMG_3.jpg", 100, "h3"),
            photo("c2", "IMG_3 1.jpg", 999, "h3"),   # different size: keep
        ]})
        out = maintain.job_photos(g, CFG, apply=True)
        self.assertEqual(g.deletes, ["/me/drive/items/a2"])
        self.assertIn("1 duplicates", out)

    def test_switched_off(self):
        cfg = dict(CFG, onedrive={"dedupe_camera_roll": False})
        self.assertEqual(maintain.job_photos(FakeGraph({}), cfg, apply=True), "photos: off")


if __name__ == "__main__":
    unittest.main()
