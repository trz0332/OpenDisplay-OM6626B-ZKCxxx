#!/bin/sh
set -eu

destination=$1
revision=2cd03dbec89d35d208890e6ce2404faba7e01aeb
url="https://raw.githubusercontent.com/OpenDisplay/Firmware/$revision/lib/uzlib"
checksums=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)/uzlib.sha256

if [ -d "$destination" ]; then
    (cd "$destination" && shasum -a 256 -c "$checksums")
    exit
fi
mkdir -p "$(dirname -- "$destination")"
stage=$(mktemp -d "${destination}.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
mkdir "$stage/src"
while read -r hash path; do
    curl --fail --silent --show-error --location --retry 2 "$url/$path" -o "$stage/$path"
done < "$checksums"
(cd "$stage" && shasum -a 256 -c "$checksums")
mv "$stage" "$destination"
