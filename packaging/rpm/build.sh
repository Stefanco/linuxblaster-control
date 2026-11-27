#!/bin/sh
# Build the .rpm in a clean Fedora container and smoke-test it in another.
# Uses the last commit (git archive), like the Arch and Debian packages: the
# source, the spec and the test script all come from the archive.
set -eu
cd "$(dirname "$0")/../.."
mkdir -p packaging/out
check=$(mktemp -d)
trap 'rm -rf "$check"' EXIT
git archive HEAD packaging/rpm packaging/smoke-test.sh | tar -x -C "$check"
version=$(sed -n 's/^Version: *//p' "$check/packaging/rpm/linuxblaster-control.spec")
git archive --format=tar.gz --prefix="linuxblaster-control-$version/" HEAD > "packaging/out/linuxblaster-control-$version.tar.gz"
# Only packaging/out is writable; the spec comes in read-only.
docker run --rm \
    -v "$PWD/packaging/out:/out" \
    -v "$check/packaging/rpm:/rpm:ro" \
    fedora:45 sh -euc "
    dnf -y -q install rpm-build rpmdevtools 'dnf-command(builddep)' >/dev/null
    rpmdev-setuptree
    cp /out/linuxblaster-control-$version.tar.gz ~/rpmbuild/SOURCES/
    cp /rpm/linuxblaster-control.spec ~/rpmbuild/SPECS/
    spec=~/rpmbuild/SPECS/linuxblaster-control.spec
    dnf -y -q builddep \$spec >/dev/null
    # %generate_buildrequires: the first pass may stop to ask for more packages
    rpmbuild -ba \$spec || {
        [ \$? -eq 11 ] || exit 1
        dnf -y -q builddep ~/rpmbuild/SRPMS/linuxblaster-control-*.buildreqs.nosrc.rpm >/dev/null
        rpmbuild -ba \$spec
    }
    cp ~/rpmbuild/RPMS/noarch/linuxblaster-control-*.rpm /out/
    # /out belongs to the user on the host, not to root in here
    chown \"\$(stat -c %u:%g /out)\" /out/linuxblaster-control-*.rpm
"
rpm=$(ls -t packaging/out/linuxblaster-control-*.noarch.rpm | head -1)
docker run --rm \
    -v "$PWD/packaging/out:/out:ro" \
    -v "$check/packaging/smoke-test.sh:/smoke-test.sh:ro" \
    fedora:45 sh -euc "
    dnf -y -q install /out/$(basename "$rpm") >/dev/null
    /smoke-test.sh
"
echo "built and checked: $rpm"
