{ lib, python3Packages, callPackage, qt6 }:

python3Packages.buildPythonApplication {
  pname = "linuxblaster-control";
  version = "0.1.1";
  pyproject = true;
  src = lib.cleanSource ../..;

  build-system = [ python3Packages.setuptools ];
  dependencies = [ python3Packages.pyside6 (callPackage ./pyalsa.nix { }) ];

  nativeBuildInputs = [ qt6.wrapQtAppsHook ];
  buildInputs = [ qt6.qtbase qt6.qtsvg qt6.qtwayland ];
  # One wrapper with both the Python and the Qt environment.
  dontWrapQtApps = true;
  preFixup = ''
    makeWrapperArgs+=("''${qtWrapperArgs[@]}")
  '';

  nativeCheckInputs = [ python3Packages.pytestCheckHook python3Packages.pytest-qt ];
  # The tests run before the wrapper exists, so tell Qt where the SVG plugin is.
  preCheck = ''
    export QT_QPA_PLATFORM=offscreen
    export QT_PLUGIN_PATH=${qt6.qtsvg}/${qt6.qtbase.qtPluginPrefix}
  '';

  postInstall = ''
    install -Dm644 packaging/linuxblaster-control.desktop $out/share/applications/linuxblaster-control.desktop
    install -Dm644 linuxblaster_control/ui/icon.svg $out/share/icons/hicolor/scalable/apps/linuxblaster-control.svg
    install -Dm644 packaging/70-linuxblaster-control.rules $out/lib/udev/rules.d/70-linuxblaster-control.rules
  '';

  meta = {
    description = "Control the Creative Sound BlasterX G6 USB DAC/amp";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
    mainProgram = "linuxblaster-control";
  };
}
