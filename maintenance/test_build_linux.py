import hashlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import URLError

import build_linux


class BuildLinuxTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache_root = self.root / "cache"
        self.cache = self.cache_root / f"rusty-v8-152.2.0-{build_linux.TARGET}"
        (self.root / "codex-rs").mkdir()
        (self.root / "codex-rs/Cargo.lock").write_text(
            '[[package]]\nname = "v8"\nversion = "152.2.0"\n'
        )
        self.contents = {
            name: f"trusted {name}".encode() for name in build_linux.ARTIFACTS.values()
        }
        self.pin = self.root / "third_party/v8/rusty_v8_152_2_0.sha256"
        self.pin.parent.mkdir(parents=True)
        self.pin.write_text(
            "".join(
                f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                for name, data in self.contents.items()
            )
        )

    def resolve(self):
        return build_linux.resolve_v8_env(self.root, self.cache_root)

    def download(self, url, timeout):
        self.assertEqual(timeout, 120)
        self.assertTrue(
            url.startswith(
                "https://github.com/openai/codex/releases/download/rusty-v8-v152.2.0/"
            )
        )
        name = url.rsplit("/", 1)[1].split("?", 1)[0]
        return io.BytesIO(self.contents[name])

    def test_downloads_matching_pair_and_reuses_verified_cache(self):
        with patch.object(
            build_linux, "urlopen", side_effect=self.download
        ) as download:
            env = self.resolve()
            self.assertEqual(download.call_count, 2)
        for key, name in build_linux.ARTIFACTS.items():
            self.assertEqual(env[key], str(self.cache / name))
            self.assertEqual(Path(env[key]).read_bytes(), self.contents[name])
        self.assertEqual(
            env["RUSTY_V8_ARCHIVE_SHA256"],
            hashlib.sha256(
                self.contents[build_linux.ARTIFACTS["RUSTY_V8_ARCHIVE"]]
            ).hexdigest(),
        )
        with patch.object(
            build_linux, "urlopen", side_effect=AssertionError("network")
        ):
            self.assertEqual(self.resolve(), env)

    def test_only_corrupt_cached_artifact_is_downloaded_again(self):
        self.cache.mkdir(parents=True)
        for name, data in self.contents.items():
            (self.cache / name).write_bytes(data)
        archive = self.cache / build_linux.ARTIFACTS["RUSTY_V8_ARCHIVE"]
        archive.write_bytes(b"corrupt")
        with patch.object(
            build_linux, "urlopen", side_effect=self.download
        ) as download:
            self.resolve()
            self.assertEqual(download.call_count, 1)
        self.assertEqual(archive.read_bytes(), self.contents[archive.name])

    def test_wrong_sha_for_either_artifact_is_rejected(self):
        for invalid_name in self.contents:
            with self.subTest(artifact=invalid_name):
                for cached in self.cache.glob("*"):
                    cached.unlink()

                def download(url, timeout):
                    if invalid_name in url:
                        return io.BytesIO(b"wrong bytes")
                    return self.download(url, timeout)

                with patch.object(build_linux, "urlopen", side_effect=download):
                    with self.assertRaisesRegex(RuntimeError, "SHA-256"):
                        self.resolve()
                self.assertFalse((self.cache / invalid_name).exists())
                self.assertTrue(
                    all(p.name in self.contents for p in self.cache.iterdir())
                )

    def test_missing_pin_file_or_pair_entry_prevents_download(self):
        for contents in (None, self.pin.read_text().splitlines()[0] + "\n"):
            with self.subTest(contents=contents):
                if contents is None:
                    self.pin.unlink()
                else:
                    self.pin.write_text(contents)
                with patch.object(build_linux, "urlopen") as download:
                    with self.assertRaisesRegex(RuntimeError, "trusted V8"):
                        self.resolve()
                    download.assert_not_called()

    def test_download_error_removes_partial_file(self):
        with patch.object(build_linux, "urlopen", side_effect=URLError("offline")):
            with self.assertRaisesRegex(RuntimeError, "Failed to download V8 artifact"):
                self.resolve()
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_build_uses_verified_pair_and_disables_source_build(self):
        pair = {
            "RUSTY_V8_ARCHIVE": "/verified/archive.a.gz",
            "RUSTY_V8_SRC_BINDING_PATH": "/verified/binding.rs",
            "RUSTY_V8_ARCHIVE_SHA256": "verified",
        }
        with (
            patch.dict(
                os.environ, {"V8_FROM_SOURCE": "1", "RUSTY_V8_SKIP_DOWNLOAD": "1"}
            ),
            patch.object(
                build_linux.subprocess,
                "check_output",
                return_value=f"host: {build_linux.TARGET}\n",
            ),
            patch.object(build_linux, "resolve_v8_env", return_value=pair),
            patch.object(build_linux.subprocess, "run") as cargo,
        ):
            build_linux.main()
        env = cargo.call_args.kwargs["env"]
        self.assertNotIn("V8_FROM_SOURCE", env)
        self.assertNotIn("RUSTY_V8_SKIP_DOWNLOAD", env)
        self.assertEqual({key: env[key] for key in pair}, pair)
        self.assertEqual(
            cargo.call_args.args[0],
            [
                "cargo",
                "build",
                "--locked",
                "--release",
                "--bin",
                "codex",
                "--bin",
                "codex-code-mode-host",
                "--bin",
                "codex-exec-server",
                "--bin",
                "bwrap",
            ],
        )


if __name__ == "__main__":
    unittest.main()
