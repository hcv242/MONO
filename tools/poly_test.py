#!/usr/bin/env python3
"""Compiles POLY's voice as C++ and runs poly_test.cpp with it: python3 tools/poly_test.py"""
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "m4l")]
import genexpr
import poly_spec as S

with tempfile.TemporaryDirectory() as tmp:
    at = lambda n: os.path.join(tmp, n)
    open(at("poly_voice.hpp"), "w").write(genexpr.Translator(S.voice_code()).run("PolyVoice"))
    open(at("buffer"), "wb").write(struct.pack("<%df" % S.BUFFER_SIZE, *S.buffer_start()))
    defs = ["-D%s=%s" % (n, v) for n, v in (("BUFFER_SIZE", S.BUFFER_SIZE), ("SETTINGS", S.SETTINGS), ("MATRIX", S.MATRIX), ("DESTS", len(S.DESTS)), ("CHANNELS", S.CHANNELS), ("NOTES", S.NOTES), ("TIME", S.TIME), ("TRIM", S.TRIM), ("CUTOFF_DEST", [d[0] for d in S.DESTS].index("Cutoff")), ("LFO_DEPTH", [d[0] for d in S.DESTS].index("LFO 1 Depth")), *(("DEST_" + n.upper().replace(" ", "_").replace("-", "_"), k) for k, (n, _) in enumerate(S.DESTS)), ("METERS_AT", S.METERS_AT), ("METER_COUNT", len(S.METERS)),
                                            ("BUFFER_FILE", '"%s"' % at("buffer")))]
    open(at("meters.hpp"), "w").write("static const char* const METER_NAMES[] = { %s };\n" % ", ".join('"%s"' % m[0] for m in S.METERS))
    subprocess.run(["g++", "-std=c++17", "-O2", "-I", tmp] + defs + [os.path.join(HERE, "poly_test.cpp"), "-o", at("t")], check=True)
    sys.exit(subprocess.run([at("t")]).returncode)
