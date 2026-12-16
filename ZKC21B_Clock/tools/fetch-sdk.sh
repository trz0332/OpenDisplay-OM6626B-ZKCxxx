#!/bin/sh
set -eu

destination=$1
revision=$2
stamp="$destination/.freeink-revision"
if [ -d "$destination" ]; then
    if [ ! -f "$stamp" ] || [ "$(cat "$stamp")" != "$revision" ]; then
        printf 'Unexpected SDK in %s; use SDK_ROOT for a manual copy.\n' "$destination" >&2
        exit 1
    fi
    exit
fi

mkdir -p "$(dirname -- "$destination")"
stage=$(mktemp -d "${destination}.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
curl --fail --silent --show-error --location --retry 2 --max-time 180 \
    "https://codeload.github.com/zxcirr/freeink/tar.gz/$revision" -o "$stage/freeink.tar.gz"
tar -xzf "$stage/freeink.tar.gz" -C "$stage" --strip-components 1 "freeink-$revision/sdk"
printf '%s\n' "$revision" > "$stage/sdk/.freeink-revision"
mv "$stage/sdk" "$destination"
