#!/bin/sh
# Create a throwaway Git repository that contains the token-expiry bug.
set -eu
[ $# -eq 1 ] || { echo "Usage: $0 NEW_FOLDER" >&2; exit 1; }
[ ! -e "$1" ] || { echo "$1 already exists." >&2; exit 1; }
here=$(cd "$(dirname "$0")" && pwd)
cp -R "$here/repo" "$1"
cd "$1"
git init -q
git add .
git -c user.name=Example -c user.email=example@example.com commit -qm "Shop with a token-expiry bug"
echo "Created $1"
