#!/usr/bin/env bash
# Install a verified GeezKey package into a laptop-only, signed APT source.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ $EUID == 0 && $# == 2 ]] || { echo "Usage: sudo $0 PACKAGE.deb EXPECTED_SHA256" >&2; exit 2; }
[[ $2 =~ ^[0-9a-f]{64}$ ]] || exit 2
umask 022
base=/var/lib/geezkey-apt
export GNUPGHOME="$base/keys"
install -d -m 0755 "$base" /etc/apt/keyrings
install -d -m 0700 "$GNUPGHOME"
tmp=$(mktemp -d "$base/build.XXXXXXXX")
trap 'rm -r -- "$tmp"' EXIT
install -m 0644 "$1" "$tmp/input.deb"
printf '%s  %s\n' "$2" "$tmp/input.deb" | sha256sum --check --strict
keyring=/etc/apt/keyrings/geezkey-local.gpg
source_file=/etc/apt/sources.list.d/geezkey-local.sources
if [[ ! -f $base/fingerprint ]]; then
    [[ ! -e $keyring && ! -e $source_file ]]
    gpg --batch --passphrase '' --quick-generate-key 'GeezKey local APT archive' rsa3072 sign 0
    gpg --batch --with-colons --list-secret-keys | awk -F: '$1=="fpr"{print $10; exit}' > "$base/fingerprint"
fi
key=$(cat "$base/fingerprint")
"$(dirname "$0")/build_apt_repo.sh" "$tmp/input.deb" "$2" "$key" "$tmp/repo"
repo="$base/repo"
install -d -m 0755 "$repo"
for path in "$tmp/repo/"*.deb; do
    old="$repo/$(basename "$path")"
    if [[ -e $old ]]; then cmp "$old" "$path"; fi
done
if [[ -e $repo/Packages ]]; then
    dpkg --compare-versions "$(dpkg-deb -f "$tmp/input.deb" Version)" ge "$(awk '/^Version:/{print $2}' "$repo/Packages")"
fi
install -m 0644 "$tmp/repo/geezkey.gpg" "$keyring"
mv "$tmp/repo/"*.deb "$tmp/repo/Packages" "$tmp/repo/Packages.gz" "$tmp/repo/Release" "$repo/"
mv "$tmp/repo/InRelease" "$repo/"
cat > "$source_file" <<SOURCES
Types: deb
URIs: file:$repo
Suites: ./
Signed-By: $keyring
SOURCES
apt-get -o Dir::Etc::sourcelist="$source_file" -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=false -o APT::Update::Error-Mode=any update
apt-cache policy geezkey
