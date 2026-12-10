#!/usr/bin/env bash
# Usage: find_image.sh <image> <tree-hash>
# Prints <image>:tree-<hash> when that tested dev build exists in the registry.
set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "Usage: find_image.sh <image> <tree-hash>" >&2
  exit 2
fi

ref="$1:tree-$2"
if docker buildx imagetools inspect "$ref" > /dev/null 2>&1; then
  echo "$ref"
else
  echo "No tested dev build matches this commit. Merge dev into this branch with a merge commit, then try again." >&2
  exit 1
fi
