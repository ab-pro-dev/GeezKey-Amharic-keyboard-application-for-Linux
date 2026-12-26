"""Exercise the publisher with disposable packages, signing key and Git remote."""
import os
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

import publish_apt as apt


def run(*args):
    subprocess.run(args, check=True)


def build(root, version):
    pkg = root / "pkg"
    (pkg / "DEBIAN").mkdir(parents=True, exist_ok=True)
    (pkg / "DEBIAN/control").write_text(
        f"Package: geezkey\nVersion: {version}-1\nArchitecture: all\n"
        "Maintainer: Test <test@example.org>\nDescription: temporary fixture\n")
    deb = root / "geezkey.deb"
    run("dpkg-deb", "--build", pkg, deb)
    return deb


def exercise(root):
    run("gpg", "--batch", "--passphrase", "", "--quick-generate-key", "Test", "rsa2048", "sign", "1d")
    key = next(line.split(":")[9] for line in apt.output(
        "gpg", "--with-colons", "--list-keys").splitlines() if line.startswith("fpr:"))
    initial = root / "initial"
    remote = root / "remote.git"
    run("git", "init", "-q", "-b", "main", initial)
    deb = build(root, "1.0.0")
    run(apt.BUILDER, deb, apt.digest(deb.read_bytes()), key, initial / "apt")
    run("git", "-C", initial, "add", "apt")
    run("git", "-C", initial, "-c", "user.name=Test", "-c", "user.email=test@example.org",
        "commit", "-qm", "Initial")
    run("git", "clone", "-q", "--bare", initial, remote)
    data = build(root, "1.1.0~rc1").read_bytes()
    checksum = apt.digest(data)
    manifest = f"{checksum}  geezkey.deb\n".encode()
    release = dict(tag_name="v1.1.0-rc1", published_at="today", draft=False,
                   author={"id": 41898282}, assets=[
                       dict(name="geezkey.deb", digest="sha256:" + checksum),
                       dict(name="SHA256SUMS")])
    key_hash = apt.digest((initial / "apt/geezkey.gpg").read_bytes())
    with patch.multiple(apt, KEY=key, KEY_HASH=key_hash, REMOTE=str(remote)), \
            patch.object(apt, "download", side_effect=[b"bad", manifest, data]):
        def attempt(name, error=None):
            work = root / name
            work.mkdir()
            try:
                apt.publish(release, work, False)
            except ValueError as exc:
                assert error and error in str(exc), exc
            else:
                assert not error, error
        attempt("mismatch", "manifest mismatch")
        attempt("upgrade")
        attempt("repeat")
        release["tag_name"] = "v1.0.0"
        attempt("older", "downgrade")
        assert apt.output("git", "-C", remote, "rev-list", "--count", "main") == "2"
        assert (root / "repeat/public/apt/geezkey_1.0.0-1_all.deb").exists()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        os.environ["GNUPGHOME"] = str(root / "keys")
        (root / "keys").mkdir(mode=0o700)
        try:
            exercise(root)
        finally:
            run("gpgconf", "--kill", "gpg-agent")
