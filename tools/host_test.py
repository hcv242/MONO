#!/usr/bin/env python3
"""Plays the built plugin in a real VST3 host (pip install pedalboard mido numpy): what the device sends to write its presets and
to call one must leave the knobs working. Usage: python3 tools/host_test.py [bin/MONO.vst3]"""
import sys
import numpy as np
from mido import Message
from pedalboard import load_plugin

p = load_plugin(sys.argv[1] if len(sys.argv) > 1 else "bin/MONO.vst3")
par = {q.name: q for q in p.parameters.values()}
def level():
    x = None
    for _ in range(2):
        x = p([Message("note_on", note=60, velocity=100, time=0), Message("note_off", note=60, time=.39)],
              duration=.4, sample_rate=48000, num_channels=2, reset=False)
    return float(np.sqrt((x[0][4800:17000] ** 2).mean()))
def knob(v): par["Osc Level"].raw_value = v; return level()
def write(v): level(); par["Preset Write"].raw_value = v / 66; level()
def load(v): par["Preset Load"].raw_value = v / 64; return level()
bad = []
def check(name, ok): print("%-44s %s" % (name, "ok" if ok else "FAIL (level %.4f, of %.4f, %.4f, %.4f)" % (level(), low, mid, full))); ok or bad.append(name)

par["Filter Mode"].raw_value = 0
full, low, mid = knob(1.0), knob(0.3), knob(0.6)
near = lambda a, b: abs(a - b) < 0.02 * max(a, b)
check("the knob works", low < mid < full)
write(1); par["Filter Mode"].raw_value = 0; par["Osc Level"].raw_value = 1.0; write(66); write(0)     # the set has loaded
check("after the presets are written", near(knob(0.3), low) and near(knob(0.6), mid))
write(1); par["Osc Level"].raw_value = 0.3; write(2); write(0)           # preset 1 saved
check("after a save", near(knob(1.0), full) and near(knob(0.6), mid))
check("a program change loads the preset", near(load(1), low))
check("and again after the knob was turned", near(knob(1.0), full) and near(load(33), low))
check("the knob works after it", near(knob(0.6), mid))
write(1)
for _ in range(8): level()                                               # the end never comes
check("they come back if the end is lost", near(knob(1.0), full))
# both channels: Spread puts the notes of a chord on their sides, and without it they are the same
def chord():
    x = p([Message("note_on", note=n, velocity=100, time=0) for n in (40, 52, 64)] + [Message("note_off", note=n, time=.39) for n in (40, 52, 64)], duration=.4, sample_rate=48000, num_channels=2, reset=False)
    return float(np.abs(x[0] - x[1]).max() / np.abs(x).max())
par["Play Mode"].raw_value = 1.0; same = chord(); par["Spread"].raw_value = 1.0; chord(); wide = chord()
print("%-44s %s" % ("Spread is heard in the plugin", "ok" if same < 1e-6 and wide > 0.1 else "FAIL (%.4f, %.4f)" % (same, wide)))
if not (same < 1e-6 and wide > 0.1): bad.append("spread")
sys.exit(1 if bad else 0)
