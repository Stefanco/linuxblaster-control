#!/bin/sh
# Build the Nix package in a container (nix flakes need the files in git:
# commit first) and smoke-test the result. Also evaluates the NixOS module.
set -eu
cd "$(dirname "$0")/../.."
git archive --format=tar HEAD | docker run --rm -i -v "$PWD:/repo" nixos/nix:latest sh -euc '
    export NIX_CONFIG="experimental-features = nix-command flakes"
    mkdir /src && cd /src && tar -x
    git init -q && git add -A && git -c user.name=build -c user.email=build@invalid commit -qm build
    nix build -L .#default
    [ -f /repo/flake.lock ] || cp flake.lock /repo/flake.lock   # first build: keep the pinned nixpkgs
    chown "$(stat -c %u:%g /repo)" /repo/flake.lock
    nix flake check --no-build
    test -f result/share/applications/linuxblaster-control.desktop
    test -f result/share/icons/hicolor/scalable/apps/linuxblaster-control.svg
    test -f result/lib/udev/rules.d/70-linuxblaster-control.rules
    echo "ok: nix outputs (menu entry, icon, udev rule)"
    # The smoke test must see the package'"'"'s own Python environment. Nix does not
    # use PYTHONPATH: the Python script result/bin/.linuxblaster-control-wrapped
    # adds the package and its dependencies with site.addsitedir(), and the C
    # wrapper result/bin/linuxblaster-control sets the Qt plugin paths. Rebuild
    # the same environment from those two files for a plain interpreter.
    python=$(head -n1 result/bin/.linuxblaster-control-wrapped | cut -c3-)
    eval "$("$python" - <<PYEOF
import re
wrapped = open("result/bin/.linuxblaster-control-wrapped").read()
cwrap = open("result/bin/linuxblaster-control", errors="replace").read()
print("python=" + wrapped.splitlines()[0][2:])
print("PYTHONPATH=" + ":".join(re.findall(r"/nix/store/[^\x27]*site-packages", wrapped.splitlines()[2])))
print("QT_PLUGIN_PATH=" + ":".join(re.findall(r"--prefix \x27QT_PLUGIN_PATH\x27 \x27:\x27 \x27([^\x27]*)", cwrap)))
PYEOF
)"
    export PYTHONPATH QT_PLUGIN_PATH PYTHONNOUSERSITE=true
    echo "python: $python"; echo "PYTHONPATH: $PYTHONPATH"
    PATH=$PWD/result/bin:$PATH SKIP_SYSTEM_FILES=1 sh packaging/smoke-test.sh "$python"
    nix path-info -Sh ./result
'
