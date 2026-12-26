#!/usr/bin/env bash
# Exercise signature and index checks without changing system APT state.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'gpgconf --kill gpg-agent; rm -r -- "$tmp"' EXIT
export GNUPGHOME="$tmp/keys"
mkdir -m 700 "$GNUPGHOME"
gpg --batch --passphrase '' --quick-generate-key 'GeezKey temporary test' rsa2048 sign 1d
key=$(gpg --with-colons --list-keys | awk -F: '$1=="fpr"{print $10; exit}')
"$root/scripts/build_apt_repo.sh" "$1" "$2" "$key" "$tmp/repo"
cd "$tmp"
printf 'deb [signed-by=%s/repo/geezkey.gpg] file:%s/repo ./\n' "$tmp" "$tmp" > test.list
opts=(-o "Dir::Etc::sourcelist=$tmp/test.list" -o Dir::Etc::sourceparts=- -o "Dir::State::lists=$tmp/lists" -o "Dir::Cache=$tmp" -o APT::Update::Error-Mode=any)
mkdir lists
apt-get "${opts[@]}" update
apt-get "${opts[@]}" download geezkey
printf '%s  %s\n' "$2" geezkey_*_all.deb | sha256sum -c -
for file in Packages Packages.gz; do echo tampered >> "repo/$file"; done
mkdir bad
if apt-get "${opts[@]}" -o "Dir::State::lists=$tmp/bad" update >log 2>&1; then
    echo 'Accepted modified index' >&2
    exit 1
fi
grep -Ei 'hash sum mismatch|unexpected size|size mismatch' log
