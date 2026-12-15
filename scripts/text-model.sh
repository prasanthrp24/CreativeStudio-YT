#!/usr/bin/env bash
# Download a pinned local text model (GGUF) and verify its SHA-256.
#
#   scripts/text-model.sh [qwen2.5-1.5b|qwen2.5-0.5b]     (or: make text-model)
#
# Models go to $CS_WORKSPACE_DIR/cache/models. An existing verified file is reused.
# Both models are Apache-2.0 (Qwen). Bash 3.2 compatible (macOS).
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/lib/load-env.sh
. scripts/lib/load-env.sh
load_env .env

NAME="${1:-${CS_TEXT_SERVER_MODEL:-qwen2.5-1.5b}}"

# name -> file, Hugging Face repo, pinned commit, size, sha256
case "$NAME" in
  qwen2.5-1.5b)
    FILE=qwen2.5-1.5b-instruct-q4_k_m.gguf
    REPO=Qwen/Qwen2.5-1.5B-Instruct-GGUF
    REV=91cad51170dc346986eccefdc2dd33a9da36ead9
    SIZE=1117320736
    SHA=6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e ;;
  qwen2.5-0.5b)
    FILE=qwen2.5-0.5b-instruct-q4_k_m.gguf
    REPO=Qwen/Qwen2.5-0.5B-Instruct-GGUF
    REV=main
    SIZE=491400032
    SHA=74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db ;;
  *) echo "Unknown model '$NAME'. Choose: qwen2.5-1.5b, qwen2.5-0.5b" >&2; exit 2 ;;
esac

DIR="${CS_WORKSPACE_DIR:-$HOME/CreatorStudio/workspace}/cache/models"
TARGET="$DIR/$FILE"
mkdir -p "$DIR"

verify() { [ "$(shasum -a 256 "$1" | cut -d' ' -f1)" = "$SHA" ]; }

if [ -f "$TARGET" ] && verify "$TARGET"; then
  echo "$NAME: already downloaded and verified ($TARGET)"
  exit 0
fi

echo "$NAME: downloading $((SIZE / 1000000)) MB to $DIR"
curl -fL --retry 3 -C - -o "$TARGET.part" "https://huggingface.co/$REPO/resolve/$REV/$FILE"
if ! verify "$TARGET.part"; then
  rm -f "$TARGET.part"
  echo "ERROR: SHA-256 mismatch for $FILE; the download was deleted." >&2
  exit 1
fi
mv "$TARGET.part" "$TARGET"
echo "$NAME: verified ($TARGET)"
