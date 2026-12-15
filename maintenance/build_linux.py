#!/usr/bin/env python3
"""Build native Linux CLI/hosts/bwrap with pinned official V8 artifacts."""

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import tomllib
from urllib.request import urlopen

repo = Path(__file__).resolve().parents[1]
TARGET = "x86_64-unknown-linux-gnu"
PROFILE = "ptrcomp_sandbox_release"
ARTIFACTS = {
    "RUSTY_V8_ARCHIVE": f"librusty_v8_{PROFILE}_{TARGET}.a.gz",
    "RUSTY_V8_SRC_BINDING_PATH": f"src_binding_{PROFILE}_{TARGET}.rs",
}


def checksum(path):
    with path.open("rb") as artifact:
        return hashlib.file_digest(artifact, "sha256").hexdigest()


def resolve_v8_env(repo_root=repo, cache_root=Path("/tmp/codex-package")):
    """Resolve only the pinned native Linux release pair; never build V8."""
    lock = tomllib.loads((repo_root / "codex-rs/Cargo.lock").read_text())
    versions = {p["version"] for p in lock["package"] if p["name"] == "v8"}
    if len(versions) != 1:
        raise RuntimeError(
            f"Expected exactly one resolved v8 version, found {versions}"
        )
    version = versions.pop()
    pin = repo_root / "third_party/v8" / f"rusty_v8_{version.replace('.', '_')}.sha256"
    expected = {}
    try:
        lines = pin.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise RuntimeError(f"Cannot read trusted V8 checksums: {pin}") from error
    for line in lines:
        parts = line.split()
        if len(parts) != 2 or parts[1] not in ARTIFACTS.values():
            continue
        digest, name = parts
        if (
            name in expected
            or len(digest) != 64
            or any(char not in "0123456789abcdef" for char in digest)
        ):
            raise RuntimeError(f"Invalid or duplicate V8 checksum for {name} in {pin}")
        expected[name] = digest
    if expected.keys() != set(ARTIFACTS.values()):
        raise RuntimeError(f"Missing trusted V8 archive/binding checksum in {pin}")

    cache = cache_root / f"rusty-v8-{version}-{TARGET}"
    cache.mkdir(parents=True, exist_ok=True)
    release = f"https://github.com/openai/codex/releases/download/rusty-v8-v{version}"
    env = {}
    for key, name in ARTIFACTS.items():
        dest = cache / name
        if not dest.is_file() or checksum(dest) != expected[name]:
            # Validate before replacing a cache entry; failed transfers leave no partial file.
            url = f"{release}/{name}?cache_bust={time.time_ns()}"
            temp_path = None
            try:
                with tempfile.NamedTemporaryFile(dir=cache, delete=False) as output:
                    temp_path = Path(output.name)
                    with urlopen(url, timeout=120) as response:
                        shutil.copyfileobj(response, output)
                if checksum(temp_path) != expected[name]:
                    raise RuntimeError(f"V8 artifact {name} failed SHA-256 validation")
                temp_path.replace(dest)
            except OSError as error:
                raise RuntimeError(
                    f"Failed to download V8 artifact {url}: {error}"
                ) from error
            finally:
                if temp_path is not None:
                    temp_path.unlink(missing_ok=True)
        env[key] = str(dest)
    env["RUSTY_V8_ARCHIVE_SHA256"] = expected[ARTIFACTS["RUSTY_V8_ARCHIVE"]]
    return env


def main():
    rust_root = repo / "codex-rs"
    rust_info = subprocess.check_output(["rustc", "-vV"], cwd=rust_root, text=True)
    if "host: x86_64-unknown-linux-gnu\n" not in rust_info:
        raise SystemExit("This workflow supports native x86_64 Linux GNU only")
    env = os.environ.copy()
    env.pop("V8_FROM_SOURCE", None)
    env.pop("RUSTY_V8_SKIP_DOWNLOAD", None)
    env.update(resolve_v8_env())
    subprocess.run(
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
        cwd=rust_root,
        env=env,
        check=True,
    )


if __name__ == "__main__":
    main()
