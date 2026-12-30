#!/bin/sh
# Tests the finished Linux packages in dist/packages (build-linux-packages.sh) on several distributions in
# Docker, with a virtual screen and real mouse clicks: installs the .deb, unpacks the AppImage, opens the
# database of the previous release, downloads files through the "save as" dialog. What is checked:
# linux/test-packages.sh. Needs only Docker; takes a few minutes per distribution.
#
#   sh dmtool/desktop/test-linux-packages.sh                 all distributions
#   sh dmtool/desktop/test-linux-packages.sh debian:13       only this one
#   PACKAGES=/folder sh dmtool/desktop/test-linux-packages.sh   packages from elsewhere
set -eu
export MSYS_NO_PATHCONV=1   # Git Bash on Windows: leave the paths inside the container alone
cd "$(dirname "$0")"
hostpath() { (cd "$1" && { pwd -W 2>/dev/null || pwd; }); }
repo=$(hostpath ../..)
packages=$(hostpath "${PACKAGES:-dist/packages}")
# The oldest one the packages are built for, the current stable ones, and what comes next.
[ $# -gt 0 ] || set -- debian:12 debian:13 ubuntu:26.04 debian:sid
failed=""
for image in "$@"; do
  echo "== $image"
  docker pull -q "$image" >/dev/null || true
  docker run --rm --shm-size=1g -v "$repo:/src:ro" -v "$packages:/packages:ro" "$image" \
    bash /src/dmtool/desktop/linux/test-packages.sh || failed="$failed $image"
done
if [ -n "$failed" ]; then
  echo "FEHLER auf:$failed" >&2
  exit 1
fi
echo "Pakettest bestanden: $*"
