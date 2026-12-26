#!/usr/bin/env python3
"""Publish the newest GeezKey release to the signed APT archive."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import urllib.request

API = "https://api.github.com/repos/ab-pro-dev/GeezKey-Amharic-keyboard-application-for-Linux/releases"
REMOTE = "git@github.com:ab-pro-dev/geezkey-apt.git"
KEY = "8207760C4828529510B48C4044760CFA6F2C2E0A"
KEY_HASH = "1bad8f86e152568c478627d5dfe5d7a11a28951c14d2bf428ddf13021110d6fb"
BUILDER = Path(__file__).with_name("build_apt_repo.sh")


def output(*args):
    return subprocess.check_output(args, text=True, timeout=120).strip()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def proxy(path, *options):
    return json.loads(output("composio", "proxy", "-t", "github", *options, API + path))


def download(asset):
    response = proxy(f"/assets/{int(asset['id'])}", "-H", "Accept: application/octet-stream")
    url = response["binary_data"]["url"]
    check(response["status"] == 200 and url.startswith("https://"), "Asset unavailable")
    with urllib.request.urlopen(url, timeout=90) as stream:
        data = stream.read(asset["size"] + 1)
    check(len(data) == asset["size"] and "sha256:" + digest(data) == asset["digest"],
          "GitHub digest mismatch for " + asset["name"])
    return data


def verify_index(archive):
    key = archive / "geezkey.gpg"
    check(digest(key.read_bytes()) == KEY_HASH, "Unexpected archive signing key")
    release = output("gpgv", "--keyring", key, "--output", "-", archive / "InRelease")
    index = (archive / "Packages").read_bytes()
    check(any(line.split() == [digest(index), str(len(index)), "Packages"]
              for line in release.splitlines()), "Unsigned package index")
    fields = dict(line.split(": ", 1) for line in index.decode().splitlines() if ": " in line)
    check(fields["Package"] == "geezkey", "Unexpected package")
    return fields["Version"], fields["SHA256"]


def publish(release, work, dry_run):
    tag = release["tag_name"]
    check(not release["draft"] and release["published_at"], "Unpublished release")
    check(release["author"]["id"] in (236652287, 41898282), "Unexpected publisher")
    check(re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(-rc[0-9]+)?", tag), "Invalid tag")
    version = tag[1:].replace("-rc", "~rc") + "-1"
    assets = {a["name"]: a for a in release["assets"]}
    expected = assets["geezkey.deb"]["digest"].removeprefix("sha256:")
    checkout = work / "public"
    subprocess.run(["git", "clone", "-q", "--depth=1", "-b", "main", REMOTE, checkout],
                   check=True, timeout=120)
    archive = checkout / "apt"
    check(archive.is_dir() and not any(p.is_symlink() for p in checkout.rglob("*")),
          "Unexpected archive layout")
    current, previous = verify_index(archive)
    if version == current:
        check(previous == expected, "Existing version has different bytes")
        if not dry_run:
            print(tag, "already published")
            return
    else:
        check(subprocess.run(["dpkg", "--compare-versions", version, "gt", current]).returncode == 0,
              "Refusing downgrade")

    manifest = download(assets["SHA256SUMS"]).decode("ascii").splitlines()
    check([line for line in manifest if line.endswith(" geezkey.deb")] ==
          [expected + "  geezkey.deb"], "Release manifest mismatch")
    package = work / "geezkey.deb"
    package.write_bytes(download(assets["geezkey.deb"]))
    for field, value in [("Package", "geezkey"), ("Version", version), ("Architecture", "all")]:
        check(output("dpkg-deb", "-f", package, field) == value, "Invalid " + field)
    if dry_run:
        print(tag, "verified", expected, "without signing or pushing")
        return

    built = work / "signed"
    print("Signing", tag, expected, flush=True)
    subprocess.run([BUILDER, package, expected, KEY, built], check=True)
    check(verify_index(built) == (version, expected), "Generated index mismatch")
    filename = f"geezkey_{version}_all.deb"
    check(not (archive / filename).exists(), "Package filename already used")
    names = [filename, "InRelease", "Release", "Packages", "Packages.gz"]
    for name in names:
        shutil.copyfile(built / name, archive / name)
    subprocess.run(["git", "add", "--", *names], cwd=archive, check=True)
    subprocess.run(["git", "-c", "user.name=ab-pro-dev", "-c",
                    "user.email=236652287+ab-pro-dev@users.noreply.github.com",
                    "commit", "-m", f"Publish GeezKey {tag}"], cwd=checkout, check=True)
    subprocess.run(["git", "push", "origin", "HEAD:main"], cwd=checkout, check=True, timeout=120)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    os.environ["GNUPGHOME"] = str(Path.home() / ".local/share/geezkey-apt-signing")
    os.environ["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes -o ConnectTimeout=20"
    releases = proxy("?per_page=10")
    latest = max((r for r in releases if not r["draft"] and r["published_at"]),
                 key=lambda r: r["published_at"])
    with tempfile.TemporaryDirectory() as tmp:
        publish(latest, Path(tmp), args.dry_run)


if __name__ == "__main__":
    main()
