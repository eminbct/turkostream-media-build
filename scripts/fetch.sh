#!/usr/bin/env bash
set -euo pipefail
for name in "$@"; do
  read -r url rev < <(python -c 'import json,sys; s=json.load(open("sources.lock.json"))["sources"][sys.argv[1]]; print(s["repo"],s["commit"])' "$name")
  rev=${rev%$'\r'}
  [[ "$rev" =~ ^[0-9a-f]{40}$ ]]
  git init -q "$name"
  git -C "$name" -c core.autocrlf=false fetch --quiet --depth=1 "$url" "$rev"
  git -C "$name" -c core.autocrlf=false checkout --quiet --detach FETCH_HEAD
  test "$(git -C "$name" rev-parse HEAD)" = "$rev"
  echo "$name $rev"
done
