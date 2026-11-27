# pyalsa (ALSA's Python binding) is not in nixpkgs; built from the ALSA release.
{ lib, python3Packages, fetchurl, alsa-lib }:

python3Packages.buildPythonPackage rec {
  pname = "pyalsa";
  version = "1.2.14";
  pyproject = true;
  src = fetchurl {
    url = "https://www.alsa-project.org/files/pub/pyalsa/pyalsa-${version}.tar.bz2";
    hash = "sha256-RgNzb0BkhoQZb7gmyXcEyTyoCzLsF9BmsydqntGjCTk=";
  };
  build-system = [ python3Packages.setuptools ];
  buildInputs = [ alsa-lib ];
  doCheck = false;  # its tests need a sound card
  pythonImportsCheck = [ "pyalsa.alsamixer" ];
  meta.license = lib.licenses.lgpl21Plus;
}
