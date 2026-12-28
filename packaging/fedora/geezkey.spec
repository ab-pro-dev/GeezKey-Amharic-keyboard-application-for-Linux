Name:           geezkey
Version:        1.4.0
Release:        1%{?dist}
Summary:        Customizable Amharic keyboard for Linux
License:        MIT
URL:            https://github.com/ab-pro-dev/GeezKey-Amharic-keyboard-application-for-Linux
Source0:        %{name}-%{version}.tar.gz

BuildArch:      noarch
BuildRequires:  python3-devel
BuildRequires:  pyproject-rpm-macros
BuildRequires:  python3-setuptools

Requires:       python3 >= 3.11
Requires:       python3-gobject
Requires:       python3-ibus
Requires:       gtk4 >= 4.6
Requires:       libadwaita >= 1.4
Requires:       ibus >= 1.5
Requires:       ibus-gtk4
Recommends:     google-noto-sans-ethiopic-fonts

%description
GeezKey is a customizable Amharic keyboard implemented as an IBus input
method engine. It includes a GTK 4 and Libadwaita desktop application for
editing keyboard layouts and preferences.

%prep
%autosetup

%build
%pyproject_wheel

%install
%pyproject_install

install -Dpm 0644 packaging/ibus/geezkey.xml.in \
    %{buildroot}%{_datadir}/ibus/component/geezkey.xml
sed -i 's|@BINDIR@|%{_bindir}|g' \
    %{buildroot}%{_datadir}/ibus/component/geezkey.xml

install -Dpm 0644 packaging/org.geezkey.GeezKey.desktop \
    %{buildroot}%{_datadir}/applications/org.geezkey.GeezKey.desktop
install -Dpm 0644 packaging/icons/geezkey.png \
    %{buildroot}%{_datadir}/pixmaps/geezkey.png
install -Dpm 0644 packaging/icons/org.geezkey.GeezKey.png \
    %{buildroot}%{_datadir}/pixmaps/org.geezkey.GeezKey.png

for icon in packaging/icons/hicolor/*/apps/*.png; do
    install -Dpm 0644 "$icon" \
        "%{buildroot}%{_datadir}/icons/hicolor/${icon#packaging/icons/hicolor/}"
done

%files
%license LICENSE
%doc README.md docs/installation.md docs/user-guide.md
%{_bindir}/geezkey
%{_bindir}/geezkey-engine
%{python3_sitelib}/geezkey/
%{python3_sitelib}/geezkey-*.dist-info/
%{_datadir}/ibus/component/geezkey.xml
%{_datadir}/applications/org.geezkey.GeezKey.desktop
%{_datadir}/pixmaps/geezkey.png
%{_datadir}/pixmaps/org.geezkey.GeezKey.png
%{_datadir}/icons/hicolor/*/apps/*.png

%changelog
* Mon Dec 28 2026 GeezKey Maintainers - 1.4.0-1
- Add editable eighth forms, custom typing rules and a tabbed layout editor.

* Sun Dec 27 2026 GeezKey Maintainers - 1.3.0-1
- Redesign desktop navigation, add interactive typing practice and refresh icons.

* Sat Dec 26 2026 GeezKey Maintainers - 1.2.0-1
- Release GeezKey 1.2.0.

* Fri Dec 25 2026 GeezKey Maintainers - 1.2.0~rc4-1
- Prepare cross-distribution release candidate.

* Fri Dec 25 2026 GeezKey Maintainers - 1.2.0~rc3-1
- Add initial Fedora packaging.
