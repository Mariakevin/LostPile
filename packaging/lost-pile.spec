Name:           lost-pile
Version:        1.0.0
Release:        1%{?dist}
Summary:        Linux desktop Dynamic Island built with Qt 6 Quick and LayerShellQt

License:        MIT
URL:            https://github.com/Mariakevin/Lost-pile
Source0:        %{url}/archive/v%{version}/%{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  python3-devel
BuildRequires:  python3-setuptools
BuildRequires:  desktop-file-utils
BuildRequires:  libappstream-glib

Requires:       python3
Requires:       python3-pyside6
Requires:       python3-gobject
Requires:       qt6-qtdeclarative
Requires:       qt6-qtwayland
Requires:       layer-shell-qt
Requires:       kf6-kwindowsystem
Requires:       gdk-pixbuf2

%description
LostPile is a top-edge Dynamic Island for Linux Wayland desktops powered by
Qt 6 Quick and LayerShellQt, with automatic artwork/desktop accents, MPRIS2
media controls, and event-driven OSD/battery/notification peeks. It is drawn as
archive card stock: a surface shader adds fine paper grain, hairline rules, and
crisp paper shadows, and Instrument Serif and IBM Plex Mono are bundled for
typography.

%prep
%autosetup -n Lost-pile-%{version}

%build
%py3_build

%install
%py3_install
install -Dm644 data/io.github.lostpile.LostPile.desktop %{buildroot}%{_datadir}/applications/io.github.lostpile.LostPile.desktop
install -Dm644 data/io.github.lostpile.LostPile.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/io.github.lostpile.LostPile.svg
install -Dm644 data/io.github.lostpile.LostPile.metainfo.xml %{buildroot}%{_datadir}/metainfo/io.github.lostpile.LostPile.metainfo.xml
install -Dm644 data/lost-pile.service %{buildroot}%{_userunitdir}/lost-pile.service

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/io.github.lostpile.LostPile.desktop
appstreamcli validate --no-net %{buildroot}%{_datadir}/metainfo/io.github.lostpile.LostPile.metainfo.xml
QT_QPA_PLATFORM=offscreen python3 -m unittest discover tests -v

%files
%license LICENSE
%doc README.md
%{_bindir}/lost-pile
%{python3_sitelib}/lostpile*
%{_datadir}/applications/io.github.lostpile.LostPile.desktop
%{_datadir}/icons/hicolor/scalable/apps/io.github.lostpile.LostPile.svg
%{_datadir}/metainfo/io.github.lostpile.LostPile.metainfo.xml
%{_userunitdir}/lost-pile.service

%changelog
* Sun Dec 06 2026 LostPile Contributors - 1.0.0-1
- Initial 1.0.0 release of LostPile
