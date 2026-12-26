#!/usr/bin/env bash
# Build a flat APT repository for the architecture-independent GeezKey package.
set -euo pipefail
export LC_ALL=C
if [[ $# != 4 ]]; then
    echo "Usage: $0 PACKAGE.deb EXPECTED_SHA256 SIGNING_FINGERPRINT OUTPUT_DIR" >&2
    exit 2
fi
deb=$1
digest=$2
key=$3
out=$4
[[ $digest =~ ^[[:xdigit:]]{64}$ && $key =~ ^[A-F0-9]{40}$ ]] || exit 2
[[ $(dpkg-deb -f "$deb" Package) == geezkey ]]
[[ $(dpkg-deb -f "$deb" Architecture) == all ]]
version=$(dpkg-deb -f "$deb" Version)
[[ $version =~ ^[0-9][0-9A-Za-z.+~-]*$ ]]
mkdir "$out"
file="geezkey_${version}_all.deb"
install -m 0644 "$deb" "$out/$file"
cd "$out"
printf '%s  %s\n' "$digest" "$file" | sha256sum --check --strict
dpkg-scanpackages . /dev/null > Packages
grep -Fxq "SHA256: $digest" Packages
gzip -n -9 -c Packages > Packages.gz
{
    echo 'Origin: GeezKey'
    echo 'Label: GeezKey'
    echo "Date: $(date -Ru)"
    echo 'SHA256:'
    for index in Packages Packages.gz; do
        printf ' %s %16d %s\n' "$(sha256sum "$index" | cut -d' ' -f1)" "$(stat -c %s "$index")" "$index"
    done
} > Release
gpg --batch --export-options export-minimal --export "$key" > geezkey.gpg
gpg --local-user "$key" --clearsign -o InRelease Release
gpgv --keyring "$PWD/geezkey.gpg" InRelease
