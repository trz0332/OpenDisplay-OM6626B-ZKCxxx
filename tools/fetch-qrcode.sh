#!/bin/sh
set -eu

destination=$1
revision=8cf27e2d2aaea9638e26ca20ad0e630340472353
url="https://raw.githubusercontent.com/OpenDisplay/Firmware_Unified/$revision/third_party/qrcode"
checksums=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)/qrcode.sha256

if [ -d "$destination" ]; then
    (cd "$destination" && shasum -a 256 -c "$checksums")
    exit
fi

mkdir -p "$(dirname -- "$destination")"
stage=$(mktemp -d "${destination}.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
while read -r hash path; do
    curl --fail --silent --show-error --location --retry 2 --max-time 45 "$url/$path" -o "$stage/$path"
done < "$checksums"
(cd "$stage" && shasum -a 256 -c "$checksums")
mv "$stage" "$destination"
