import base64
from contextlib import redirect_stdout
import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import patch
import urllib.error

spec = importlib.util.spec_from_file_location(
    "check_patches", Path(__file__).with_name("check-patches.py"))
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class DownloadSourceTests(unittest.TestCase):
    version = "158.0.8127.88"
    name = "media/gpu/BUILD.gn"

    def download(self):
        with redirect_stdout(io.StringIO()):
            return checker.download_source(self.version, self.name)

    def error(self, code):
        return urllib.error.HTTPError("https://source.invalid", code, "test", {}, None)

    def test_primary_decodes_gitiles_response(self):
        content = b"source from the release tag"
        with patch.object(checker.urllib.request, "urlopen",
                          return_value=io.BytesIO(base64.b64encode(content))) as opener:
            self.assertEqual(self.download(), content)
        self.assertEqual(opener.call_count, 1)
        self.assertIn(f"refs/tags/{self.version}/{self.name}", opener.call_args.args[0])

    def test_service_unavailable_uses_same_tag_on_official_mirror(self):
        for code in (429, 500, 502, 503, 504):
            with self.subTest(code=code), patch.object(
                checker.urllib.request, "urlopen",
                side_effect=[self.error(code), io.BytesIO(b"raw mirrored source")]
            ) as opener:
                self.assertEqual(self.download(), b"raw mirrored source")
                self.assertEqual(opener.call_count, 2)
                self.assertEqual(opener.call_args.args[0],
                    f"https://raw.githubusercontent.com/chromium/chromium/refs/tags/{self.version}/{self.name}")

    def test_connection_failure_uses_mirror(self):
        with patch.object(checker.urllib.request, "urlopen", side_effect=[
            urllib.error.URLError("connection failed"), io.BytesIO(b"source")
        ]):
            self.assertEqual(self.download(), b"source")

    def test_missing_release_or_file_fails_without_fallback(self):
        with patch.object(checker.urllib.request, "urlopen", side_effect=self.error(404)) as opener:
            with self.assertRaises(urllib.error.HTTPError):
                self.download()
            self.assertEqual(opener.call_count, 1)

    def test_both_sources_failing_propagates_error(self):
        with patch.object(checker.urllib.request, "urlopen", side_effect=[self.error(503), self.error(503)]) as opener:
            with self.assertRaises(urllib.error.HTTPError):
                self.download()
            self.assertEqual(opener.call_count, 2)

    def test_invalid_gitiles_response_is_not_hidden(self):
        with patch.object(checker.urllib.request, "urlopen", return_value=io.BytesIO(b"not base64!")) as opener:
            with self.assertRaises(ValueError):
                self.download()
            self.assertEqual(opener.call_count, 1)


if __name__ == "__main__":
    unittest.main()
