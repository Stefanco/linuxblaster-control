#!/bin/sh
# Build the AppImage in a clean Debian 12 container and smoke-test it in a
# fresh Debian 13 container with only the usual desktop libraries. Uses the
# last commit (git archive): the source and the build and test scripts come
# from the archive, not from the working tree.
# The result needs glibc 2.34 or newer: the PySide6 wheel is tagged manylinux_2_34
# and the highest GLIBC_ symbol version in the bundled files is GLIBC_2.34.
# The downloads are pinned and checked inside inside.sh.
set -eu
cd "$(dirname "$0")/../.."
mkdir -p packaging/out
git archive --format=tar HEAD | docker run --rm -i \
    -v "$PWD/packaging/out:/out" \
    debian:bookworm-slim sh -euc 'mkdir /src && cd /src && tar -x && sh packaging/appimage/inside.sh'
image=$(ls -t packaging/out/Linuxblaster_Control-*-x86_64.AppImage | head -1)
ls -l "$image"

check=$(mktemp -d)
trap 'rm -rf "$check"' EXIT
git archive HEAD packaging/smoke-test.sh | tar -x -C "$check"

# What a Qt app needs from the host: the libraries of a normal desktop (the X11
# ones are for the xcb platform plugin, libwayland-cursor0 for the Wayland one;
# libgssapi-krb5-2 is pulled in by QtNetwork).
docker run --rm \
    -v "$PWD/packaging/out:/out:ro" \
    -v "$check/packaging/smoke-test.sh:/smoke-test.sh:ro" \
    debian:trixie-slim sh -euc "
    apt-get update -qq
    apt-get install -y -qq --no-install-recommends \
        libgl1 libegl1 libxkbcommon0 libxkbcommon-x11-0 libfontconfig1 libdbus-1-3 \
        libasound2 libglib2.0-0 libgssapi-krb5-2 libwayland-cursor0 \
        libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
        libxcb-render-util0 libxcb-shape0 libxcb-xkb1 >/dev/null
    cp /out/$(basename "$image") /usr/local/bin/linuxblaster-control
    chmod +x /usr/local/bin/linuxblaster-control
    # No FUSE in a container: unpack to a temporary folder at every start.
    export APPIMAGE_EXTRACT_AND_RUN=1
    SKIP_SYSTEM_FILES=1 /smoke-test.sh
"
echo "built and checked: $image"
