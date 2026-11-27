#!/bin/sh
# Build the .rpm in a clean Fedora container and smoke-test it in another.
# Uses the last commit (git archive), like the Arch and Debian packages.
set -eu
cd "$(dirname "$0")/../.."
mkdir -p packaging/out
version=$(sed -n 's/^Version: *//p' packaging/rpm/linuxblaster-control.spec)
git archive --format=tar.gz --prefix="linuxblaster-control-$version/" HEAD > "packaging/out/linuxblaster-control-$version.tar.gz"
docker run --rm -v "$PWD/packaging:/p" fedora:latest sh -euc "
    dnf -y -q install rpm-build rpmdevtools 'dnf-command(builddep)' >/dev/null
    rpmdev-setuptree
    cp /p/out/linuxblaster-control-$version.tar.gz ~/rpmbuild/SOURCES/
    cp /p/rpm/linuxblaster-control.spec ~/rpmbuild/SPECS/
    spec=~/rpmbuild/SPECS/linuxblaster-control.spec
    dnf -y -q builddep \$spec >/dev/null
    # %generate_buildrequires: the first pass may stop to ask for more packages
    rpmbuild -ba \$spec || {
        [ \$? -eq 11 ] || exit 1
        dnf -y -q builddep ~/rpmbuild/SRPMS/linuxblaster-control-*.buildreqs.nosrc.rpm >/dev/null
        rpmbuild -ba \$spec
    }
    cp ~/rpmbuild/RPMS/noarch/linuxblaster-control-*.rpm /p/out/
"
rpm=$(ls -t packaging/out/linuxblaster-control-*.noarch.rpm | head -1)
docker run --rm -v "$PWD/packaging:/p:ro" fedora:latest sh -euc "
    dnf -y -q install /p/out/$(basename "$rpm") >/dev/null
    /p/smoke-test.sh
"
echo "built and checked: $rpm"
