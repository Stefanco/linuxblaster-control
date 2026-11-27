#!/bin/sh
# Build the .deb in a clean Debian 13 container and smoke-test it in another.
# Uses the last commit (git archive), like the Arch package: the source, the
# debian/ files and the test script all come from the archive.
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
    # /out belongs to the user on the host, not to root in here
    chown "$(stat -c %u:%g /out)" /out/linuxblaster-control_*_all.deb
'
deb=$(ls -t packaging/out/linuxblaster-control_*_all.deb | head -1)

# CHECK_IMAGE=ubuntu:25.10 packaging/debian/build.sh tests it on Ubuntu instead.
check=$(mktemp -d)
trap 'rm -rf "$check"' EXIT
git archive HEAD packaging/smoke-test.sh | tar -x -C "$check"
docker run --rm \
    -v "$PWD/packaging/out:/out:ro" \
    -v "$check/packaging/smoke-test.sh:/smoke-test.sh:ro" \
    "${CHECK_IMAGE:-debian:trixie-slim}" sh -euc "
    apt-get update -qq
    apt-get install -y -qq /out/$(basename "$deb") >/dev/null
    /smoke-test.sh
"
echo "built and checked: $deb"
