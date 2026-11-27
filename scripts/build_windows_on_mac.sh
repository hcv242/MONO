#!/bin/bash
# MONO: build the WINDOWS VST3 on this Mac (cross-compile with MinGW-w64 from Homebrew)
# usage:  bash ~/tmp/build_windows_on_mac.sh
set -e

if ! command -v x86_64-w64-mingw32-g++ >/dev/null 2>&1; then
  if ! command -v brew >/dev/null 2>&1; then
    echo "ERROR: Homebrew is not installed. Install it from https://brew.sh and run this again."
    exit 1
  fi
  echo "Installing the Windows compiler (mingw-w64, about 1 GB)..."
  brew install mingw-w64
fi

WORK="$HOME/tmp/MONO-win"
rm -rf "$WORK"
mkdir -p "$WORK"
cd "$WORK"
unzip -q "$HOME/tmp/MONO-windows.zip"
cd MONO

make -C plugins/MONO vst3 -j4 \
  CC=x86_64-w64-mingw32-gcc CXX=x86_64-w64-mingw32-g++ AR=x86_64-w64-mingw32-ar

cd bin
rm -f "$HOME/tmp/MONO-vst3-windows.zip"
zip -qr "$HOME/tmp/MONO-vst3-windows.zip" MONO.vst3
echo
echo "OK: $HOME/tmp/MONO-vst3-windows.zip"
echo "On the Windows PC: unzip it and copy the MONO.vst3 folder (and delete the old MONO.vst3 there) to C:\\Program Files\\Common Files\\VST3\\"
