#!/usr/bin/env bash
# Install a stable snapshot so a checkout or branch change cannot change the timer.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID != 0 ]]
for tool in composio python3 git gpg gpgv dpkg-scanpackages dpkg-deb; do
    command -v "$tool" >/dev/null
done
test -d "$HOME/.local/share/geezkey-apt-signing/private-keys-v1.d"
target="$HOME/.local/lib/geezkey-apt-publisher"
units="$HOME/.config/systemd/user"
install -d "$target" "$units"
install -m 0755 scripts/build_apt_repo.sh "$target/"
install -m 0644 scripts/publish_apt.py "$target/"
install -m 0644 packaging/systemd/geezkey-apt-publish.{service,timer} "$units/"
systemctl --user daemon-reload
systemctl --user enable --now geezkey-apt-publish.timer
systemctl --user start geezkey-apt-publish.service
