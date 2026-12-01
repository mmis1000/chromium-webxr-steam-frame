#!/usr/bin/env python3
"""Check the patch series against a Chromium release without a full checkout."""

import argparse
import base64
from pathlib import Path
import re
import subprocess
import tempfile
import urllib.error
import urllib.request


def download_source(version, name):
    tag = f"refs/tags/{version}"
    url = f"https://chromium.googlesource.com/chromium/src/+/{tag}/{name}?format=TEXT"
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            return base64.b64decode(response.read(), validate=True)
    except urllib.error.HTTPError as error:
        if error.code not in (429, 500, 502, 503, 504):
            raise
        reason = f"HTTP {error.code}"
    except (urllib.error.URLError, TimeoutError) as error:
        reason = str(error)

    # Chromium's official mirror provides the same release tag as raw files.
    print(f"{name}: Gitiles unavailable ({reason}); using Chromium's GitHub mirror at {version}", flush=True)
    mirror = f"https://raw.githubusercontent.com/chromium/chromium/{tag}/{name}"
    with urllib.request.urlopen(mirror, timeout=60) as response:
        return response.read()


def main():
    repo = Path(__file__).resolve().parents[1]
    pinned = re.search(
        r"^CHROMIUM_VERSION=\$\{CHROMIUM_VERSION:-(.+)\}$",
        (repo / "build/build.sh").read_text(),
        re.MULTILINE,
    ).group(1)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", nargs="?", default=pinned)
    args = parser.parse_args()
    if not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", args.version):
        parser.error("version must be a four-part Chromium release number")

    patches = sorted((repo / "patches").glob("*.patch"))
    files = set()
    for patch in patches:
        files.update(re.findall(r"^--- a/(.+)$", patch.read_text(), re.MULTILINE))

    with tempfile.TemporaryDirectory(prefix="chromium-patches-") as directory:
        tree = Path(directory)
        subprocess.run(["git", "init", "-q", directory], check=True)
        for name in sorted(files):
            data = download_source(args.version, name)
            target = tree / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

        for patch in patches:
            subprocess.run(["git", "apply", "--check", str(patch)], cwd=tree, check=True)
            subprocess.run(["git", "apply", str(patch)], cwd=tree, check=True)
            print(f"{patch.name}: applies on {args.version}", flush=True)

        # prepare() checks each patch against the fully patched checkout.
        for patch in patches:
            subprocess.run(
                ["git", "apply", "--reverse", "--check", str(patch)],
                cwd=tree,
                check=True,
            )
            print(f"{patch.name}: reverse-checks with the full stack on {args.version}", flush=True)


if __name__ == "__main__":
    main()
