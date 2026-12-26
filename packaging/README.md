# Distribution packaging

GeezKey's runtime engine is implemented in Python and integrates with Linux
through IBus. Distribution packages install the same two console entry points:

- `geezkey` — GTK 4 / Libadwaita configuration application
- `geezkey-engine` — IBus engine launched by `ibus-daemon`

Available packaging definitions:

- `debian/` — Debian, Ubuntu, and Debian derivatives
- `fedora/geezkey.spec` — Fedora RPM builds
- `arch/PKGBUILD` — Arch Linux and Arch-based builds

All package definitions render `packaging/ibus/geezkey.xml.in` with the system
binary directory. This keeps the IBus component registration independent of the
repository path used during development.

Run the packaging validation command from the repository root:

```bash
python3 scripts/check_packaging.py
```

It checks package files, version consistency, IBus XML, desktop metadata,
referenced assets, repository-path leakage, and Arch shell syntax. It does not
replace building the package on its target distribution.

After installation, run `geezkey --diagnose` before reporting a portability
problem. This command is dependency-light and is designed to run even when the
GTK application dependencies are incomplete.

The Fedora and Arch definitions are packaging support, not runtime certification.
Each distribution and desktop environment still needs a smoke test covering IBus
registration, input-source activation, X11/Wayland key handling, and typing in a
real application.

## Linux CI

GitHub Actions runs independent Ubuntu, Debian, Kali, Fedora and Arch jobs
on pushes, pull requests and manual dispatch. Each job builds and installs
the native package inside a disposable container, checks installed imports
and IBus registry data, then runs logic tests and GTK tests under Xvfb.
The GTK job requires a working display. A live desktop session is still
needed to verify input switching and typing.

To reproduce one job locally from the repository root, run

```bash
docker run --rm --volume "$PWD:/source:ro" fedora:44 bash /source/scripts/ci_linux.sh
```

### Release builds

A push of a tag beginning with `v` runs the Linux matrix. The workflow checks
the tag against the version in `pyproject.toml` before building. For example,
`1.2.0rc4` requires `v1.2.0-rc4`. A stable `1.2.0` requires `v1.2.0`.

For a rehearsal without creating a tag, select **Actions → Linux packages and
tests → Run workflow** and choose the branch. Tag runs, manual runs and pushes to `release/*` branches upload
each package after its own installation and test steps pass.

| Builder | File inside the workflow artifact |
| --- | --- |
| Ubuntu 24.04 | `geezkey.deb` |
| Fedora 44 | `geezkey.rpm` |
| Arch Linux | `geezkey.pkg.tar.zst` |

Download and extract the artifacts from the run summary. Wait for all five
jobs to succeed before using the files for a release. Debian and Kali build
their own test packages independently. Other branch pushes and pull requests run
tests without uploading packages. This workflow does not publish a release.

Each builder verifies the package name and version and saves a SHA256 digest
alongside the package. After all five jobs pass, the verification job downloads
the three packages, compares them with the original digests and uploads
`SHA256SUMS`. Extract all four artifacts into one directory and run
`sha256sum --check SHA256SUMS`. All three files must report `OK`.
Use packages and checksums from the same run.

## Signed APT packages

Use `scripts/test_apt_repo.sh PACKAGE.deb SHA256` with a trusted release digest.
The test uses a disposable GnuPG key and isolated APT lists, checks the
downloaded bytes and verifies that a modified package index is rejected.
The scripts require Bash, GnuPG, APT, dpkg-dev and gzip.

### Local installation by package name

On a development machine, run the following from a trusted checkout. Set
`SHA256` to the digest for the downloaded package from the verified release.

```bash
sudo scripts/setup_local_apt.sh ./geezkey.deb "$SHA256"
apt-cache policy geezkey
sudo apt install geezkey
```

This creates a local file repository under `/var/lib/geezkey-apt/repo`.
The signing key stays in a root-only directory on this machine. APT uses
`/etc/apt/keyrings/geezkey-local.gpg` only for the source specified in
`/etc/apt/sources.list.d/geezkey-local.sources`. No global trust settings
change. The setup refreshes only that source and leaves installation to you.

To offer a newer version, repeat setup with the new file and digest. APT
can then upgrade the package normally. This local source cannot discover
new GitHub releases. To disable it, remove the local .sources file and
run `sudo apt update`.

### Publishing an update to the public APT repository

The [public package repository](https://github.com/ab-pro-dev/geezkey-apt)
serves the `apt/` directory from `main` via GitHub Pages. Use only the
verified Debian release artifact and its matching SHA256 digest. Keep the
private signing key and the application checkout out of the public repository.
Back up the signing key securely. Plan rotation before 2029-12-25.

### Building an archive for hosting

Use a dedicated signing key and a new output directory. Run as an
unprivileged user and keep the private key outside the output directory.

```bash
scripts/build_apt_repo.sh ./geezkey.deb "$SHA256" "$SIGNING_FINGERPRINT" ./archive
```

Only the archive contents are intended for distribution. For a hosted
source, verify the public key fingerprint independently and use a dedicated
Signed-By keyring. Never reuse the laptop's local key for public releases.

For the GeezKey archive, use fingerprint
`8207760C4828529510B48C4044760CFA6F2C2E0A` and set `GNUPGHOME` to the
maintainer's dedicated signing directory. Compare `archive/geezkey.gpg`
with the existing public key before updating. Preserve previous versioned
packages for clients with cached indexes. Copy the new versioned package
and the four index files (`InRelease`, `Release`, `Packages`, `Packages.gz`)
into the public checkout's `apt/` directory. Review and push that change
to its main branch. After Pages deploys, run `sudo apt update` and check
`apt-cache policy geezkey` against the expected version.
