#!/usr/bin/env bash
# Only for disposable CI containers with a read-only checkout at /source.
set -euo pipefail
[[ -f /.dockerenv && -f /source/pyproject.toml && $EUID == 0 ]] || exit 2
source /etc/os-release
case "$ID" in
    ubuntu|debian|kali)
        export DEBIAN_FRONTEND=noninteractive
        apt-get update
        apt-get install -y --no-install-recommends build-essential debhelper dh-python \
            pybuild-plugin-pyproject python3-all python3-setuptools fakeroot \
            python3-pytest xvfb xauth util-linux passwd
        ;;
    fedora)
        dnf install -y rpm-build python3-devel python3-setuptools python3-pip pyproject-rpm-macros \
            python3-pytest xorg-x11-server-Xvfb xorg-x11-xauth util-linux shadow-utils tar gzip
        ;;
    arch)
        pacman -Syu --noconfirm --needed base-devel python-build python-installer \
            python-setuptools python-wheel python-pytest xorg-server-xvfb xorg-xauth
        ;;
    *) exit 2 ;;
esac

useradd -m builder
cd /home/builder
mkdir repo
cp -R /source/{src,tests,packaging,scripts,docs,LICENSE,README.md,pyproject.toml} repo/
chown -R builder:builder repo
as_builder() {
    runuser -u builder -- "$@"
}

cd repo
as_builder python3 scripts/check_packaging.py
version=$(python3 -c 'import tomllib; print(tomllib.load(open("pyproject.toml","rb"))["project"]["version"])')
case "$ID" in
    ubuntu|debian|kali)
        as_builder bash scripts/build_deb.sh
        package=geezkey.deb
        [[ $(dpkg-deb -f "dist/$package" Package) == geezkey ]]
        [[ $(dpkg-deb -f "dist/$package" Version) == "${version/rc/~rc}-1" ]]
        apt-get install -y --no-install-recommends "./dist/$package"
        ;;
    fedora|arch)
        if [[ "$ID" == fedora ]]; then
            version=${version/rc/~rc}
        fi
        archive="geezkey-$version"
        as_builder tar -czf "../$archive.tar.gz" --transform="s,^,$archive/," \
            src packaging docs LICENSE README.md pyproject.toml
        mkdir -p dist
        cd ..
        if [[ "$ID" == fedora ]]; then
            as_builder rpmbuild -bb --define "_sourcedir $PWD" repo/packaging/fedora/geezkey.spec
            cp ./rpmbuild/RPMS/noarch/geezkey-*.rpm repo/dist/geezkey.rpm
            package=geezkey.rpm
            [[ $(rpm -qp --qf '%{NAME} %{VERSION}' "repo/dist/$package") == "geezkey $version" ]]
            dnf install -y "./repo/dist/$package"
        else
            as_builder cp repo/packaging/arch/PKGBUILD .
            # Resolve runtime dependencies at installation, after building the wheel.
            as_builder makepkg --nodeps --noconfirm
            cp ./geezkey-*.pkg.tar.zst repo/dist/geezkey.pkg.tar.zst
            package=geezkey.pkg.tar.zst
            [[ $(pacman -Qp "repo/dist/$package") == "geezkey $version-1" ]]
            pacman -U --noconfirm "./repo/dist/$package"
        fi
        cd repo
        ;;
esac

# Verify installed imports away from pytest's source-tree pythonpath.
cd /home/builder
as_builder python3 -I -c 'from geezkey.main import main; from geezkey.ibus.engine import run; from geezkey.launcher import main as launch'
as_builder geezkey --diagnose
test -x /usr/bin/geezkey-engine
test -s /usr/share/applications/org.geezkey.GeezKey.desktop
as_builder mkdir component
as_builder cp /usr/share/ibus/component/geezkey.xml component/
as_builder env IBUS_COMPONENT_PATH="$PWD/component" ibus write-cache --file="$PWD/registry"
as_builder ibus read-cache --file="$PWD/registry" | python3 -c '
import sys, xml.etree.ElementTree as ET
components = ET.parse(sys.stdin).findall("./components/component")
assert any(c.findtext("exec") == "/usr/bin/geezkey-engine" and
           c.findtext("engines/engine/name") == "geezkey" for c in components)
'

cd repo
as_builder python3 -m pytest -q -m 'not gtk'
as_builder env GDK_BACKEND=x11 GSK_RENDERER=cairo GTK_A11Y=none \
    xvfb-run -a python3 -m pytest -q -m gtk -rs --require-gtk

# The runner mounts a separate output directory only for collecting built files.
if [[ -d /output ]]; then
    cd dist
    sha256sum "$package" > "$package.sha256"
    install -m 0644 "$package" "$package.sha256" /output/
fi
