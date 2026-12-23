#!/usr/bin/env bash
# RFuck bootstrap. Use a terminal so all prompts reach the operator.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
repo=federiconassi15/radio-fuck
mkdir "$tmp/src"
curl -fLsS --retry 3 --proto '=https' --proto-redir '=https' \
  "https://codeload.github.com/$repo/tar.gz/refs/heads/main" -o "$tmp/source.tar.gz"
tar -xzf "$tmp/source.tar.gz" --strip-components=1 -C "$tmp/src"
bash "$tmp/src/setup.sh" "$@" </dev/tty
