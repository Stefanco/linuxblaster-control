#!/bin/sh
# Make the PKGBUILD's source tarball from the last commit of this checkout.
# Uncommitted changes are not included, on purpose: the package is built
# from what is in git.
set -eu
cd "$(dirname "$0")"
version=$(sed -n 's/^pkgver=//p' PKGBUILD)
git -C ../.. archive --format=tar.gz --prefix="linuxblaster-control-$version/" \
    -o "$PWD/linuxblaster-control-$version.tar.gz" HEAD
echo "made linuxblaster-control-$version.tar.gz"
