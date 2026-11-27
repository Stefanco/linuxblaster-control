#!/bin/sh
# Build the Nix package in a container and smoke-test the result through its
# real launcher. Also evaluates the NixOS module. Uses the last commit (git
# archive; flakes only see files in git). The container gets nothing from the
# host but the archive: flake.lock is committed, so nothing is written back.
set -eu
cd "$(dirname "$0")/../.."
git archive --format=tar HEAD | docker run --rm -i nixos/nix:2.36.0 sh -euc '
    export NIX_CONFIG="experimental-features = nix-command flakes"
    mkdir /src && cd /src && tar -x
    git init -q && git add -A && git -c user.name=build -c user.email=build@invalid commit -qm build
    nix build -L .#default
    nix flake check --no-build
    test -f result/share/applications/linuxblaster-control.desktop
    test -f result/share/icons/hicolor/scalable/apps/linuxblaster-control.svg
    test -f result/lib/udev/rules.d/70-linuxblaster-control.rules
    echo "ok: nix outputs (menu entry, icon, udev rule)"
    PATH=$PWD/result/bin:$PATH SKIP_SYSTEM_FILES=1 sh packaging/smoke-test.sh
    nix path-info -Sh ./result
'
# NixOS module:  imports = [ linuxblaster-control.nixosModules.default ];
#                programs.linuxblaster-control.enable = true;
