#!/bin/sh
# Build the AppImage in a clean Debian 12 container (glibc 2.36, so it runs on
# most current distributions) and smoke-test it in a fresh Debian 13 container
# with only the usual desktop libraries. Uses the last commit (git archive).
# The downloads are pinned and checked inside inside.sh.
set -eu
cd "$(dirname "$0")/../.."
mkdir -p packaging/out
git archive --format=tar HEAD | docker run --rm -i \
    -v "$PWD/packaging/appimage/inside.sh:/inside.sh:ro" \
    -v "$PWD/packaging/out:/out" \
    debian:bookworm-slim sh -eu /inside.sh
image=$(ls -t packaging/out/Linuxblaster_Control-*-x86_64.AppImage | head -1)
ls -l "$image"

# What a Qt app needs from the host: the libraries of a normal desktop (the X11
# ones are for the xcb platform plugin, libwayland-cursor0 for the Wayland one;
# libgssapi-krb5-2 is pulled in by QtNetwork).
docker run --rm -v "$PWD/packaging:/p:ro" debian:trixie-slim sh -euc "
    apt-get update -qq
    apt-get install -y -qq --no-install-recommends \
        libgl1 libegl1 libxkbcommon0 libxkbcommon-x11-0 libfontconfig1 libdbus-1-3 \
        libasound2 libglib2.0-0 libgssapi-krb5-2 libwayland-cursor0 \
        libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
        libxcb-render-util0 libxcb-shape0 libxcb-xkb1 >/dev/null
    cp /p/out/$(basename "$image") /tmp/app
    cd /tmp
    ./app --appimage-extract-and-run --help >/dev/null
    echo 'ok: AppImage runs'
    ./app --appimage-extract >/dev/null
    printf '#!/bin/sh\nexec /tmp/squashfs-root/AppRun \"\$@\"\n' > /usr/local/bin/linuxblaster-control
    chmod +x /usr/local/bin/linuxblaster-control
    SKIP_SYSTEM_FILES=1 /p/smoke-test.sh /tmp/squashfs-root/usr/python/bin/python3
"
echo "built and checked: $image"
