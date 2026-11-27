Name:           linuxblaster-control
Version:        0.1.2
Release:        1%{?dist}
Summary:        Control the Creative Sound BlasterX G6 USB DAC/amp
License:        MIT
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  python3-devel
BuildRequires:  python3-pytest
BuildRequires:  python3-pytest-qt
BuildRequires:  python3-pyside6
BuildRequires:  qt6-qtsvg
BuildRequires:  desktop-file-utils
BuildRequires:  systemd-rpm-macros
Requires:       python3-pyside6
Requires:       qt6-qtsvg
Requires:       python3-alsa
Requires:       hicolor-icon-theme

%description
Desktop app for the Sound BlasterX G6: SBX effects, 10-band EQ with presets,
AutoEq headphone corrections, DAC filter, outputs and the G6's mixer.
Includes a udev rule that gives the logged-in user access to the device.

%prep
%autosetup

%generate_buildrequires
%pyproject_buildrequires

%build
%pyproject_wheel

%install
%pyproject_install
%pyproject_save_files -l linuxblaster_control
install -Dm644 packaging/linuxblaster-control.desktop %{buildroot}%{_datadir}/applications/linuxblaster-control.desktop
install -Dm644 linuxblaster_control/ui/icon.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/linuxblaster-control.svg
install -Dm644 packaging/70-linuxblaster-control.rules %{buildroot}%{_udevrulesdir}/70-linuxblaster-control.rules

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/linuxblaster-control.desktop
export QT_QPA_PLATFORM=offscreen
%pytest -q -p no:cacheprovider

%files -f %{pyproject_files}
%doc README.md
%{_bindir}/linuxblaster-control
%{_datadir}/applications/linuxblaster-control.desktop
%{_datadir}/icons/hicolor/scalable/apps/linuxblaster-control.svg
%{_udevrulesdir}/70-linuxblaster-control.rules

%changelog
* Fri Nov 27 2026 Linuxblaster Control <noreply@invalid> - 0.1.2-1
- Packages for other distributions, --self-test, fixes
* Fri Nov 27 2026 Linuxblaster Control <noreply@invalid> - 0.1.1-1
- First Fedora package
