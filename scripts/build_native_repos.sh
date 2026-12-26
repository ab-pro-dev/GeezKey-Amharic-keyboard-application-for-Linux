#!/usr/bin/env bash
# Stage signed DNF and pacman repositories from verified release downloads.
set -euo pipefail
export LC_ALL=C
if [[ $# != 3 ]]; then
    echo "Usage: $0 RELEASE_DIR VERSION NEW_OUTPUT_DIR" >&2
    exit 2
fi
release=$(realpath "$1")
version=$2
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
out=$(realpath -m "$3")
key=8207760C4828529510B48C4044760CFA6F2C2E0A
export GNUPGHOME="$HOME/.local/share/geezkey-apt-signing"
cd "$release"
for f in geezkey.rpm geezkey.pkg.tar.zst; do
    sha256sum "$f" | diff - <(awk -v file="$f" '$2==file' SHA256SUMS)
done
[[ $(rpm -qp --qf '%{NAME} %{VERSION} %{ARCH}' geezkey.rpm) == "geezkey $version noarch" ]]
tar --zstd -xOf geezkey.pkg.tar.zst .PKGINFO | grep -Fx 'pkgname = geezkey'
tar --zstd -xOf geezkey.pkg.tar.zst .PKGINFO | grep -Fx "pkgver = $version-1"
mkdir "$out"
mkdir "$out"/{fedora,arch}
gpg --armor --export "$key" > "$out/geezkey.asc"
rpmfile="$out/fedora/geezkey-$version-1.noarch.rpm"
cp geezkey.rpm "$rpmfile"
rpmsign --define "_openpgp_sign_id $key" --addsign "$rpmfile"
db=$(mktemp -d)
trap 'rm -r -- "$db"' EXIT
rpmkeys --dbpath "$db" --import "$out/geezkey.asc"
rpmkeys --dbpath "$db" --checksig "$rpmfile" | grep -F 'digests signatures OK'
createrepo_c "$out/fedora"
gpg -u "$key" --armor --detach-sign "$out/fedora/repodata/repomd.xml"
archive="geezkey-$version-1-any.pkg.tar.zst"
cp geezkey.pkg.tar.zst "$out/arch/$archive"
cd "$out/arch"
gpg -u "$key" --detach-sign "$archive"
docker run --rm --network none -u "$(id -u):$(id -g)" -v "$PWD:/repo" -w /repo \
    archlinux:latest repo-add --include-sigs geezkey.db.tar.gz "$archive"
for f in geezkey.db geezkey.files; do
    cp --remove-destination "$f.tar.gz" "$f"
    gpg -u "$key" --detach-sign "$f"
    cp "$f.sig" "$f.tar.gz.sig"
done
cat > "$out/geezkey.repo" <<'REPO'
[geezkey]
name=GeezKey
baseurl=https://ab-pro-dev.github.io/geezkey-apt/fedora/
enabled=1
gpgcheck=1
repo_gpgcheck=1
gpgkey=file:///etc/pki/rpm-gpg/geezkey.asc
REPO
