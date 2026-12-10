#!/usr/bin/env bash
# Usage: find_image.sh <image> <tree-hash>
# Prints <image>:tree-<hash> when that tested dev build exists in the registry.
set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "Usage: find_image.sh <image> <tree-hash>" >&2
  exit 2
fi

ref="$1:tree-$2"
if output="$(docker buildx imagetools inspect "$ref" 2>&1)"; then
  echo "$ref"
elif grep -qiE 'not found|no such manifest|manifest unknown' <<< "$output"; then
  echo "No tested dev build matches this commit. Merge dev into this branch with a merge commit, then try again." >&2
  echo "Or the dev build for this commit has not finished yet: wait for the publish-dev run to go green, then re-run this one." >&2
  exit 1
else
  echo "$output" >&2
  echo "Could not reach the image registry. Check the sign-in and the network, then re-run this one." >&2
  exit 1
fi
