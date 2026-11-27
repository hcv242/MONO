#!/bin/bash
# MONO - Windows build (run in Git Bash or the MSYS2 "MinGW x64" shell)
set -e
cd "$(dirname "$0")/MONO"

MAKE=$(command -v mingw32-make || command -v make || true)
if [ -z "$MAKE" ]; then echo "ERRO: nao encontrei mingw32-make nem make (o MinGW esta no PATH?)"; exit 1; fi
if ! command -v g++ >/dev/null; then echo "ERRO: nao encontrei g++ (o MinGW esta no PATH?)"; exit 1; fi

echo "compilador: $(g++ -dumpmachine)"
case "$(g++ -dumpmachine)" in
  x86_64-*mingw*|x86_64-*windows*) ;;
  *) echo "ERRO: preciso do MinGW-w64 de 64 bits (x86_64)"; exit 1 ;;
esac

"$MAKE" -C plugins/MONO vst3 -j4

DEST="/c/Program Files/Common Files/VST3"
echo
rm -rf "$DEST/MONO.vst3" 2>/dev/null || true   # MONO.vst3 = old name, removed so it does not clash
if cp -r bin/MONO.vst3 "$DEST/" 2>/dev/null; then
  echo "OK: instalado em C:\\Program Files\\Common Files\\VST3\\MONO.vst3"
else
  echo "Compilado em: $(pwd -W 2>/dev/null || pwd)/bin/MONO.vst3"
  echo "Copia essa pasta para C:\\Program Files\\Common Files\\VST3\\ (precisa de permissao de administrador)"
fi
