"""Promotion Test → Stable : API simulée, aucun réseau ni jeton, aucun binaire exécuté."""
from __future__ import annotations

import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from scripts import promote_stable as promotion

VERSION = "0.20.0"
SHA = "c" * 40
REPO = promotion.REPOSITORY
FILES = {
    f"GT7-Race-Control-Ecurie-Setup-{VERSION}-test.exe": b"MZ-fixture-not-an-executable",
    f"GT7-Race-Control-Ecurie-Portable-{VERSION}-test.zip": b"PK-fixture-not-an-archive",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


class FakeGitHub:
    def __init__(self, *, files=None, stable_sha=None):
        files = dict(FILES if files is None else files)
        files["SHA256SUMS.txt"] = "".join(f"{sha(v)}  {k}\r\n" for k, v in sorted(FILES.items())).encode()
        self.content = {f"https://github.com/{REPO}/releases/download/test-v{VERSION}/{k}": v
                        for k, v in files.items()}
        self.tags = {"test-v" + VERSION: SHA}
        if stable_sha:
            self.tags["v" + VERSION] = stable_sha
        self.releases = {"test-v" + VERSION: {
            "id": 1, "tag_name": "test-v" + VERSION, "draft": False, "prerelease": True,
            "html_url": "test", "assets": [
                {"name": k, "size": len(v), "digest": "sha256:" + sha(v),
                 "browser_download_url": f"https://github.com/{REPO}/releases/download/test-v{VERSION}/{k}"}
                for k, v in files.items()]}}
        self.mutations = []

    def download(self, url, path):
        path.write_bytes(self.content[url])

    def request(self, method, path, *, body=None, file=None, missing_ok=False):
        if method != "GET":
            self.mutations.append((method, path))
        if method == "GET" and path.startswith("/git/ref/tags/"):
            tag = path.rsplit("/", 1)[1]
            return {"object": {"type": "commit", "sha": self.tags[tag]}} if tag in self.tags else None
        if method == "POST" and path == "/git/refs":
            self.tags[body["ref"].rsplit("/", 1)[1]] = body["sha"]
            return {}
        if method == "GET" and path.startswith("/releases/tags/"):
            return self.releases.get(path.rsplit("/", 1)[1])
        if method == "GET" and path == "/releases?per_page=100":
            return list(self.releases.values())
        if method == "POST" and path == "/releases":
            release = dict(body, id=2, assets=[], html_url="stable",
                           upload_url=f"https://uploads.github.com/repos/{REPO}/releases/2/assets{{?name}}")
            self.releases[body["tag_name"]] = release
            return release
        if method == "GET" and path.endswith("/assets?per_page=100"):
            number = int(path.split("/")[2])
            release = next(r for r in self.releases.values() if r["id"] == number)
            return [dict(a) for a in release["assets"]]
        if method == "POST" and path.startswith("https://uploads.github.com/"):
            data = file.read_bytes()
            item = {"name": parse_qs(urlsplit(path).query)["name"][0], "size": len(data),
                    "digest": "sha256:" + sha(data)}
            self.releases["v" + VERSION]["assets"].append(item)
            return item
        if method == "PATCH" and path == "/releases/2":
            self.releases["v" + VERSION].update(body)
            return self.releases["v" + VERSION]
        raise AssertionError(f"Requête non prévue : {method} {path}")


class PromotionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        quiet = patch("builtins.print")
        quiet.start()
        self.addCleanup(quiet.stop)

    def test_promotes_the_exact_tested_files_under_stable_names(self):
        api = FakeGitHub()
        promoted_sha, assets = promotion.promote(api, VERSION, self.dir, download=api.download)
        self.assertEqual(promoted_sha, SHA)
        self.assertEqual(api.tags["v" + VERSION], SHA)          # Même commit que la préversion.
        stable = api.releases["v" + VERSION]
        self.assertFalse(stable["draft"])
        self.assertFalse(stable["prerelease"])
        self.assertEqual(stable["make_latest"], "true")
        names = {a["name"]: a for a in stable["assets"]}
        self.assertEqual(set(names), {f"Race-Control-Ecurie-Setup-{VERSION}.exe",
                                      f"Race-Control-Ecurie-Portable-{VERSION}.zip", "SHA256SUMS.txt"})
        installer = FILES[f"GT7-Race-Control-Ecurie-Setup-{VERSION}-test.exe"]
        self.assertEqual(names[f"Race-Control-Ecurie-Setup-{VERSION}.exe"]["digest"], "sha256:" + sha(installer))
        self.assertIn(f"Race-Control-Ecurie-Setup-{VERSION}.exe", (self.dir / "SHA256SUMS.txt").read_text())

    def test_altered_download_is_refused_before_any_publication(self):
        api = FakeGitHub()
        url = next(u for u in api.content if u.endswith(".exe"))
        api.content[url] = b"MZ-something-else"
        with self.assertRaisesRegex(promotion.PublicationError, "diffère"):
            promotion.promote(api, VERSION, self.dir, download=api.download)
        self.assertEqual(api.mutations, [])

    def test_missing_test_release_or_moved_stable_tag_is_refused(self):
        api = FakeGitHub()
        api.releases.clear()
        with self.assertRaisesRegex(promotion.PublicationError, "pas publiée"):
            promotion.promote(api, VERSION, self.dir, download=api.download)
        api = FakeGitHub(stable_sha="d" * 40)
        with self.assertRaisesRegex(promotion.PublicationError, "immuable"):
            promotion.promote(api, VERSION, self.dir, download=api.download)
        self.assertEqual(api.mutations, [])

    def test_refuses_to_run_outside_the_manual_workflow(self):
        with patch.dict("os.environ", {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": REPO,
                                       "GITHUB_REF": "refs/heads/main", "GITHUB_EVENT_NAME": "push",
                                       "GH_TOKEN": "x"}), \
                patch("sys.argv", ["promote_stable.py", "--version", VERSION]), \
                patch("sys.stderr"):
            self.assertEqual(promotion.main(), 1)

    def test_public_check_reads_metadata_with_the_token(self):
        seen = []

        class Stop(Exception):
            pass

        def fake_github(token=""):
            seen.append(token)
            raise Stop

        with patch.object(promotion, "GitHub", fake_github), self.assertRaises(Stop):
            promotion.verify_public(VERSION, "a" * 40, {}, "jeton")
        self.assertEqual(seen, ["jeton"])

    def test_public_download_only_from_this_repository(self):
        with self.assertRaises(promotion.PublicationError):
            promotion.public_download("https://example.com/x.exe", self.dir / "x")


if __name__ == "__main__":
    unittest.main()
