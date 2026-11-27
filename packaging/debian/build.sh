#!/bin/sh
# Build the .deb in a clean Debian 13 container and smoke-test it in another.
# Uses the last commit (git archive), like the Arch package.
set -eu
cd "$(dirname "$0")/../.."
mkdir -p packaging/out
git archive --format=tar HEAD | docker run --rm -i -v "$PWD/packaging/out:/out" debian:trixie-slim sh -euc '
    apt-get update -qq
    apt-get install -y -qq --no-install-recommends devscripts equivs >/dev/null
    mkdir /build && cd /build && tar -x
    cp -r packaging/debian debian
    mk-build-deps -i -r -t "apt-get -y -qq --no-install-recommends" debian/control >/dev/null
    dpkg-buildpackage -us -uc -b
    cp ../linuxblaster-control_*_all.deb /out/
'
deb=$(ls -t packaging/out/linuxblaster-control_*_all.deb | head -1)
docker run --rm -v "$PWD/packaging:/p:ro" debian:trixie-slim sh -euc "
    apt-get update -qq
    apt-get install -y -qq /p/out/$(basename "$deb") >/dev/null
    /p/smoke-test.sh
"
echo "built and checked: $deb"
