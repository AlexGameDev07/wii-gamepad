%global app_id io.github.alexgamedev07.WiiGamepad

Name:           wii-gamepad
Version:        2.0
Release:        1%{?dist}
Summary:        Use a Wii Remote as an Xbox 360 controller

# Code: GPL-3.0-or-later. Sounds (Kenney): CC0-1.0. Symbolic icons (GNOME): CC-BY-SA-3.0.
License:        GPL-3.0-or-later AND CC0-1.0 AND CC-BY-SA-3.0
URL:            https://github.com/AlexGameDev07/wii-gamepad
Source0:        %{url}/archive/v%{version}/%{name}-%{version}.tar.gz
Source1:        65-wii-gamepad.rules
Source2:        wii-gamepad.conf
Source3:        wii-gamepad.service
Source4:        %{app_id}.desktop
Source5:        %{app_id}.metainfo.xml
# The window only looked for the service in the user's home. Drop it in the next release.
Patch0:         detectar-servicio-del-paquete.patch

BuildArch:      noarch
BuildRequires:  python3-devel
BuildRequires:  python3-evdev
BuildRequires:  python3-gobject
BuildRequires:  systemd-rpm-macros
BuildRequires:  desktop-file-utils
BuildRequires:  libappstream-glib

Requires:       python3-evdev
Requires:       python3-gobject
Requires:       gtk4
Requires:       libadwaita >= 1.5
Requires:       bluez
Requires:       hicolor-icon-theme
Requires:       systemd-udev
# On-screen keyboard: opens in text fields and types with the user's layout
Recommends:     at-spi2-core
Recommends:     libxkbcommon
# Alerts: notify-send and pw-play
Recommends:     libnotify
Recommends:     pipewire-utils
# Classic window (WII_GAMEPAD_TK=1)
Suggests:       python3-tkinter

%description
Use a Wii Remote, alone or with a Nunchuk, Classic Controller or Classic
Controller Pro, as an Xbox 360 controller in any game. It has a window to remap
the buttons with one profile per game, rumble, gyro aiming with Motion Plus, a
mouse mode with an on-screen keyboard, and supports up to four Wii Remotes. The
bridge starts when a Wii Remote connects and stops when it turns off.

The interface is currently in Spanish only.

%prep
%autosetup -p1

%build
# Nothing to build

%install
data=%{buildroot}%{_datadir}/%{name}
install -d $data %{buildroot}%{_bindir}
install -pm 0644 wii_gamepad.py wii_gamepad_config.py wii_gamepad_adw.py wii_gamepad_gui.py \
    wii_keyboard.py wii_speaker.py wii_news.py wii_mapper.py wii_layouts.py wii_pair.py \
    wii_update.py wii_sober.py wii_pointer.py wii_aim_calib.py wii-gamepad.svg $data/
install -Dpm 0644 -t $data/sonidos sonidos/*.ogg
install -Dpm 0644 -t $data/bocina bocina/*.s8
install -Dpm 0644 -t $data/iconos iconos/*.svg
# They are run through the launchers below
sed -i '1{/^#!/d}' $data/*.py
%py_byte_compile %{python3} $data

printf '#!/bin/sh\nexec %{python3} -s %{_datadir}/%{name}/wii_gamepad.py "$@"\n' > %{buildroot}%{_bindir}/%{name}
printf '#!/bin/sh\nexec %{python3} -s %{_datadir}/%{name}/wii_gamepad_config.py "$@"\n' > %{buildroot}%{_bindir}/%{name}-config
chmod 0755 %{buildroot}%{_bindir}/*

install -Dpm 0644 %{SOURCE1} %{buildroot}%{_udevrulesdir}/65-wii-gamepad.rules
install -Dpm 0644 %{SOURCE2} %{buildroot}%{_modulesloaddir}/%{name}.conf
install -Dpm 0644 %{SOURCE3} %{buildroot}%{_userunitdir}/%{name}.service
install -Dpm 0644 %{SOURCE5} %{buildroot}%{_metainfodir}/%{app_id}.metainfo.xml
install -Dpm 0644 wii-gamepad.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg
desktop-file-install --dir=%{buildroot}%{_datadir}/applications %{SOURCE4}
cp -p sonidos/LICENSE-Kenney.txt LICENSE-sounds-CC0.txt
cp -p iconos/LICENSE-Adwaita-CC-BY-SA-3.0.txt LICENSE-icons-CC-BY-SA-3.0.txt

%check
appstream-util validate-relax --nonet %{buildroot}%{_metainfodir}/%{app_id}.metainfo.xml
# The rest of the tests need /dev/uinput, which build machines don't have
for t in update news pair sober pointer; do %{python3} tests/test_$t.py; done

%post
%systemd_user_post %{name}.service

%preun
%systemd_user_preun %{name}.service

%posttrans
# Apply the permissions now, so it works without a reboot
if [ -d /run/udev ]; then
    modprobe -q uinput || :
    udevadm control --reload || :
    udevadm trigger --subsystem-match=misc --subsystem-match=input --subsystem-match=leds --subsystem-match=hidraw || :
fi

%files
%license LICENSE LICENSE-sounds-CC0.txt LICENSE-icons-CC-BY-SA-3.0.txt
%doc README*.md
%{_bindir}/%{name}
%{_bindir}/%{name}-config
%{_datadir}/%{name}/
%{_datadir}/applications/%{app_id}.desktop
%{_metainfodir}/%{app_id}.metainfo.xml
%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg
%{_udevrulesdir}/65-wii-gamepad.rules
%{_modulesloaddir}/%{name}.conf
%{_userunitdir}/%{name}.service

%changelog
* Wed Dec 30 2026 AlexDev07 <alexgamedev07@users.noreply.github.com> - 2.0-1
- First RPM package
