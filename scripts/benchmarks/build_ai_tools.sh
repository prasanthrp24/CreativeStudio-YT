#!/usr/bin/env bash
# Build whisper.cpp and llama.cpp from pinned upstream releases (CPU only).
# llama-server is the local text AI server used by CreatorStudio (make text-server).
# Used instead of Homebrew on macOS 12, where Homebrew's llama.cpp pulls in
# LLVM, Rust and Node source builds. Needs: git, cmake, a C++17 compiler.
#
# Output: $CS_TOOLS_DIR/bin (default ~/CreatorStudio/tools/bin). Add it to PATH
# before running run_all.sh:  export PATH="$HOME/CreatorStudio/tools/bin:$PATH"
set -euo pipefail

LLAMA_TAG="${LLAMA_TAG:-v1.1.1}"      # released 2026-12-04
WHISPER_TAG="${WHISPER_TAG:-v1.9.6}"  # released 2026-11-23
TOOLS="${CS_TOOLS_DIR:-$HOME/CreatorStudio/tools}"
JOBS="${JOBS:-$(sysctl -n hw.logicalcpu 2>/dev/null || nproc)}"
mkdir -p "$TOOLS/src" "$TOOLS/bin"

build() { # build <name> <repo> <tag> <targets...>
  local name=$1 repo=$2 tag=$3; shift 3
  local src="$TOOLS/src/$name-$tag"
  if [ ! -d "$src" ]; then
    git clone --quiet --depth 1 --branch "$tag" "https://github.com/$repo.git" "$src"
  fi
  echo "== $name $tag ($(git -C "$src" rev-parse --short HEAD))"
  # Metal is off: benchmark the CPU path (the HD 6000 GPU is old and shares RAM).
  cmake -S "$src" -B "$src/build" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
    -DGGML_METAL=OFF -DGGML_NATIVE=ON -DLLAMA_CURL=OFF >/dev/null
  cmake --build "$src/build" --config Release -j "$JOBS" --target "$@" >/dev/null
  for target in "$@"; do cp "$src/build/bin/$target" "$TOOLS/bin/"; done
}

build llama.cpp ggml-org/llama.cpp "$LLAMA_TAG" llama-bench llama-cli llama-server
build whisper.cpp ggml-org/whisper.cpp "$WHISPER_TAG" whisper-cli
ls -l "$TOOLS/bin"
