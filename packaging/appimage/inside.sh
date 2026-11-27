#!/bin/sh
# Runs in the build container (debian:bookworm-slim). build.sh unpacks the
# git archive into /src and starts this file from there; the result goes to /out.
set -eu

# --- pinned downloads (sha256 checked with sha256sum -c) ---------------------
PBS_TAG=20261124
PBS_FILE=cpython-3.13.18+${PBS_TAG}-x86_64-unknown-linux-gnu-install_only.tar.gz
PBS_SHA=86ed5fcc8f99d3d85dad7336af68e914d9ce3559dc760dd6cf1f2d06df6601d5
PBS_URL=https://github.com/astral-sh/python-build-standalone/releases/download/${PBS_TAG}/cpython-3.13.18%2B${PBS_TAG}-x86_64-unknown-linux-gnu-install_only.tar.gz

TOOL_VERSION=1.9.1
TOOL_SHA=ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0
TOOL_URL=https://github.com/AppImage/appimagetool/releases/download/${TOOL_VERSION}/appimagetool-x86_64.AppImage

# The AppImage runtime (the small program at the start of every .AppImage).
# Without --runtime-file, appimagetool downloads the moving "continuous" release
# unchecked, so we pin a numbered release and pass the file ourselves.
RUNTIME_TAG=20251108
RUNTIME_SHA=2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d
RUNTIME_URL=https://github.com/AppImage/type2-runtime/releases/download/${RUNTIME_TAG}/runtime-x86_64

PYALSA_SHA=4603736f40648684196fb826c97704c93ca80b32ec17d066b3276a9ed1a30939
PYALSA_URL=https://www.alsa-project.org/files/pub/pyalsa/pyalsa-1.2.14.tar.bz2

# PyPI wheels, pip --require-hashes (hashes from pypi.org/pypi/<name>/<version>/json)
cat > /tmp/requirements.txt <<REQ
PySide6-Essentials==6.12.0 --hash=sha256:16f4b5e41daf49235ae048458243da9efe5f3d8040f9cc5aa454ce69893d3bd9
shiboken6==6.12.0 --hash=sha256:3bde565bb0890044b5c7f63808adddede5abc241e9395a2bfed61919884d6240
setuptools==80.9.0 --hash=sha256:062d34222ad13e0cc312a4c02d73f059e86a4acbfbdea8f8f76b28c99f306922
REQ

apt-get update -qq
apt-get install -y -qq --no-install-recommends ca-certificates curl gcc libc6-dev libasound2-dev bzip2 file >/dev/null

fetch() {  # fetch URL SHA FILE
    curl -fsSL -o "$3" "$1"
    echo "$2  $3" | sha256sum -c -
}

mkdir -p /dl /work
cd /dl
fetch "$PBS_URL" "$PBS_SHA" python.tar.gz
fetch "$TOOL_URL" "$TOOL_SHA" appimagetool
fetch "$RUNTIME_URL" "$RUNTIME_SHA" runtime-x86_64
fetch "$PYALSA_URL" "$PYALSA_SHA" pyalsa.tar.bz2
chmod +x appimagetool

# --- AppDir --------------------------------------------------------------------
app=/work/AppDir
mkdir -p "$app/usr"
tar -xzf /dl/python.tar.gz -C "$app/usr"        # -> usr/python
py=$app/usr/python/bin/python3

pip_install() {
    "$py" -m pip --disable-pip-version-check install --no-deps --no-compile "$@"
}

pip_install --require-hashes -r /tmp/requirements.txt
# our package and pyalsa have no hashed source on PyPI: ours comes from the
# git archive, pyalsa from the checked tarball; setuptools is the pinned one above
pip_install --no-build-isolation /src
mkdir /work/pyalsa && tar -xjf /dl/pyalsa.tar.bz2 -C /work/pyalsa --strip-components=1
CC=gcc pip_install --no-build-isolation /work/pyalsa   # the bundled Python was built with clang
$py -m pip --disable-pip-version-check uninstall -y setuptools >/dev/null

# --- trim what a small Qt widgets app never loads -----------------------------
pyside=$($py -c 'import PySide6,os;print(os.path.dirname(PySide6.__file__))')
rm -rf "$pyside/Qt/translations" "$pyside/Qt/qml" "$pyside/examples" "$pyside/include" \
       "$pyside/typesystems" "$pyside/glue" "$pyside/scripts" "$pyside/doc"
find "$app" -name __pycache__ -type d -prune -exec rm -rf {} +
rm -rf "$app/usr/python/lib/python3.13/test" "$app/usr/python/lib/python3.13/idlelib" \
       "$app/usr/python/lib/python3.13/tkinter" "$app/usr/python/share"

cp "$app/usr/python/lib/python3.13/site-packages/linuxblaster_control/ui/icon.svg" \
   "$app/linuxblaster-control.svg"
cp /src/packaging/linuxblaster-control.desktop "$app/"
cp /src/packaging/appimage/AppRun "$app/AppRun"
chmod +x "$app/AppRun"

# --- pack ------------------------------------------------------------------------
version=$($py -c 'from importlib.metadata import version;print(version("linuxblaster-control"))')
image=/out/Linuxblaster_Control-$version-x86_64.AppImage
ARCH=x86_64 /dl/appimagetool --appimage-extract-and-run --no-appstream \
    --runtime-file /dl/runtime-x86_64 "$app" "$image"
# /out belongs to the user on the host, not to root in here
chown "$(stat -c %u:%g /out)" "$image"
