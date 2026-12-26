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

### Scheduled APT publication

The maintainer's user timer checks the private GitHub repository every six
hours with up to five minutes of jitter. It selects the most recently published
release among the ten most recent entries, including pre-releases. Drafts are
ignored. Publishing a GitHub release with the expected assets authorizes
distribution of its Debian package to everyone. A tag alone does not trigger
distribution. This timer never creates GitHub releases.

The laptop needs a logged-in session with the Composio CLI connected to
GitHub, SSH push access to the public repository, and the archive key in
`~/.local/share/geezkey-apt-signing`. GnuPG prompts on the desktop when the
key is locked. Missed checks resume when the user timer starts again. If
authentication or signing fails, the next scheduled check retries.

Run `scripts/install_apt_publisher.sh` as the maintainer to install or refresh
the snapshot in `~/.local/lib/geezkey-apt-publisher`. The installer enables the
timer and immediately checks for a release. Switching Git branches does not
change the installed copy.

```bash
# Verify the latest release without signing or pushing
python3 scripts/publish_apt.py --dry-run
# Run now and inspect the result
systemctl --user start geezkey-apt-publish.service
journalctl --user -u geezkey-apt-publish.service -n 25
systemctl --user list-timers geezkey-apt-publish.timer
# Stop future checks
systemctl --user disable --now geezkey-apt-publish.timer
```

The publisher accepts releases by ab-pro-dev or the GitHub Actions bot.
It verifies the current signed index and checks GitHub's asset digests,
`SHA256SUMS`, package identity, architecture and version before signing.
Tags use `vX.Y.Z` or `vX.Y.Z-rcN` with Debian revision 1. Equal versions
are skipped only when the package digest matches. A changed key, downgrade
or conflicting push stops publication. GitHub Pages deploys the public
repository after the push. Check the live result with `sudo apt update`
and `apt-cache policy geezkey`.

Run `python3 scripts/test_publish_apt.py` for an isolated upgrade test
with a disposable key and local bare Git repository.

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

## Fedora and Arch release repositories

The APT timer handles Debian packages only. Stage the other two repositories
from the verified release downloads on the signing laptop. The input directory
must contain `geezkey.rpm`, `geezkey.pkg.tar.zst` and `SHA256SUMS` from one
stable release. Use an empty destination path that does not exist yet.

```bash
scripts/build_native_repos.sh dist/1.2.0 1.2.0 dist/repos-1.2.0
```

This requires RPM 6 with rpmsign and rpmkeys, createrepo_c, GnuPG, tar with
zstd support, and Docker with the Arch image. The script checks release hashes,
signs the RPM and repository metadata, and signs the Arch package and databases.
The signed RPM differs from the original release asset because it includes
the signature. Only the public key is exported.

Review the output and copy the staged files into the public package repository,
preserving older versioned packages for clients using cached indexes. Confirm
the published key and setup file hashes in index.html still match. Test the
repository in disposable clients before and after deploying GitHub Pages.
