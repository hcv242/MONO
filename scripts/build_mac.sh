#!/bin/bash
# MONO - compila o VST3 para macOS e instala-o em ~/Library/Audio/Plug-Ins/VST3
set -e
cd "$(dirname "$0")"

if ! xcode-select -p >/dev/null 2>&1; then
    echo ">> Faltam as Command Line Tools da Apple. Vai abrir uma janela para as instalar."
    xcode-select --install || true
    echo ">> Quando a instalação terminar, corre este script outra vez."
    exit 1
fi

# Procura um SDK do macOS com os headers de C++ completos (evita "'cstdarg' file not found")
printf '#include <cstdarg>\n#include <cmath>\n#include <algorithm>\nint main(){return 0;}\n' > /tmp/mono_cc_test.cpp
SDKROOT=""
CANDIDATES="$(xcrun --sdk macosx --show-sdk-path 2>/dev/null || true) $(ls -d /Library/Developer/CommandLineTools/SDKs/MacOSX*.sdk /Applications/Xcode*.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX*.sdk 2>/dev/null | sort -rV)"
for S in $CANDIDATES; do
    [ -d "$S" ] || continue
    for STD in "" "-stdlib=libc++"; do
        if clang++ -std=c++17 $STD -isysroot "$S" /tmp/mono_cc_test.cpp -o /tmp/mono_cc_test 2>/tmp/mono_cc_test.log; then
            SDKROOT="$S"; EXTRA="$STD"; break 2
        fi
    done
    echo ">> SDK sem C++ completo: $S"
done

if [ -z "$SDKROOT" ]; then
    echo ""
    echo ">> Nenhum SDK tem os headers de C++: a instalação das Command Line Tools está incompleta."
    echo ">> Diagnóstico (cola isto no chat):"
    ls -la /Library/Developer/CommandLineTools/SDKs/ 2>&1
    ls -d /Library/Developer/CommandLineTools/SDKs/*/usr/include/c++/v1 /Library/Developer/CommandLineTools/usr/include/c++/v1 2>&1
    sw_vers 2>&1 | tr '\n' ' '; echo
    pkgutil --pkg-info=com.apple.pkg.CLTools_Executables 2>&1 | grep version
    echo ""
    echo ">> Para reinstalar (o primeiro comando pede a tua password):"
    echo "     sudo rm -rf /Library/Developer/CommandLineTools"
    echo "     xcode-select --install"
    exit 1
fi
export SDKROOT
echo ">> SDK: $SDKROOT $EXTRA"

echo ">> A descompactar..."
rm -rf MONO
unzip -q MONO-source.zip
cd MONO

echo ">> A compilar (descarrega o DPF na primeira vez)..."
export CFLAGS="-isysroot $SDKROOT"
export CXXFLAGS="-isysroot $SDKROOT $EXTRA"
export LDFLAGS="-isysroot $SDKROOT"
make -j"$(sysctl -n hw.logicalcpu)" 2>&1 | grep -v "pkg-config: command not found" || true
[ -d bin/MONO.vst3 ] || { echo ">> Falhou a compilação. Cola as linhas acima no chat."; exit 1; }

echo ">> A assinar (ad-hoc) e instalar..."
codesign --force --deep -s - bin/MONO.vst3
mkdir -p ~/Library/Audio/Plug-Ins/VST3
rm -rf ~/Library/Audio/Plug-Ins/VST3/MONO.vst3 ~/Library/Audio/Plug-Ins/VST3/MONO.vst3   # MONO.vst3 = old name, removed so it does not clash
cp -R bin/MONO.vst3 ~/Library/Audio/Plug-Ins/VST3/

echo ""
echo ">> Feito: ~/Library/Audio/Plug-Ins/VST3/MONO.vst3"
echo ">> Faz um rescan de plugins na tua DAW."
