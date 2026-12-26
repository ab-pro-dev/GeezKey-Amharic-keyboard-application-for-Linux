#!/usr/bin/env bash
set -euo pipefail

# Check required tools
for tool in dpkg-buildpackage dh fakeroot; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "Error: required build tool '$tool' is not installed or not in PATH." >&2
        exit 1
    fi
done

# Resolve repo root directory
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [ ! -d "packaging/debian" ]; then
    echo "Error: packaging/debian directory not found." >&2
    exit 1
fi

# Ensure debian symlink is cleaned up on exit or failure
cleanup() {
    rm -f "$REPO_ROOT/debian"
}
trap cleanup EXIT INT TERM

# Create temporary debian symlink pointing to packaging/debian
rm -f "$REPO_ROOT/debian"
ln -s packaging/debian "$REPO_ROOT/debian"

mkdir -p "$REPO_ROOT/dist"
rm -f "$REPO_ROOT"/dist/geezkey_*

echo "Building Debian binary package with dpkg-buildpackage..."
dpkg-buildpackage -us -uc -b

# Move build artifacts from parent directory to dist/
shopt -s nullglob
for f in "$REPO_ROOT"/../geezkey_*.deb "$REPO_ROOT"/../geezkey_*.buildinfo "$REPO_ROOT"/../geezkey_*.changes; do
    mv "$f" "$REPO_ROOT/dist/"
done

# Keep the original filename referenced by the Debian .changes file.
version=$(dpkg-parsechangelog -S Version)
cp "dist/geezkey_${version}_all.deb" dist/geezkey.deb

echo "Build complete. Artifacts moved to dist/:"
ls -lh "$REPO_ROOT/dist"
