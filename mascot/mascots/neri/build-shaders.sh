#!/bin/sh
# Rebuild the .qsb files after changing a shader (needs qt6-shadertools).
cd "$(dirname "$0")" || exit 1
qsb=$(command -v qsb || echo /usr/lib/qt6/bin/qsb)
for f in *.vert; do "$qsb" -b --glsl "100 es,120,150" --hlsl 50 --msl 12 -o "$f.qsb" "$f" || exit 1; done
for f in *.frag; do "$qsb" --glsl "100 es,120,150" --hlsl 50 --msl 12 -o "$f.qsb" "$f" || exit 1; done
