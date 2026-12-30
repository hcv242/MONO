// SPDX-License-Identifier: GPL-3.0-only
// MONO - the scales the filters' cutoffs can snap to. m4l/make_amxd.py reads the table from here for the device's menu, so a scale is
// written once, one row a line. The number of a scale is kept in sets and presets: new ones go to the end, and none may move.
#pragma once
#include <cmath>

namespace mono {

struct Scale { const char *group, *name; int notes; };      // notes: bit 0 = the key, bit 1 = a semitone above it, ...
static constexpr int scaleBits(const char* s)               // "1.2.34" as on a keyboard: anything but a dot is a note
{
    int m = 0;
    for (int i = 0; i < 12 && s[i]; ++i) if (s[i] != '.') m |= 1 << i;
    return m;
}
static constexpr Scale kScales[] = {
    { "",         "Snap Off",         0 },
    { "MODES",    "Chromatic",        scaleBits("xxxxxxxxxxxx") },
    { "MODES",    "Major",            scaleBits("x.x.xx.x.x.x") },
    { "MODES",    "Dorian",           scaleBits("x.xx.x.x.xx.") },
    { "MODES",    "Phrygian",         scaleBits("xx.x.x.xx.x.") },
    { "MODES",    "Lydian",           scaleBits("x.x.x.xx.x.x") },
    { "MODES",    "Mixolydian",       scaleBits("x.x.xx.x.xx.") },
    { "MODES",    "Minor",            scaleBits("x.xx.x.xx.x.") },
    { "MODES",    "Locrian",          scaleBits("xx.x.xx.x.x.") },
    { "MODES",    "Harmonic Minor",   scaleBits("x.xx.x.xx..x") },
    { "MODES",    "Harmonic Major",   scaleBits("x.x.xx.xx..x") },
    { "JAZZ",     "Melodic Minor",    scaleBits("x.xx.x.x.x.x") },
    { "JAZZ",     "Dorian b2",        scaleBits("xx.x.x.x.xx.") },
    { "JAZZ",     "Lydian Augmented", scaleBits("x.x.x.x.xx.x") },
    { "JAZZ",     "Lydian Dominant",  scaleBits("x.x.x.xx.xx.") },
    { "JAZZ",     "Mixolydian b6",    scaleBits("x.x.xx.xx.x.") },
    { "JAZZ",     "Half Diminished",  scaleBits("x.xx.xx.x.x.") },
    { "JAZZ",     "Altered",          scaleBits("xx.xx.x.x.x.") },
    { "JAZZ",     "Phrygian Dominant", scaleBits("xx..xx.xx.x.") },
    { "JAZZ",     "Dorian #4",        scaleBits("x.xx..xx.xx.") },
    { "JAZZ",     "Lydian #2",        scaleBits("x..xx.xx.x.x") },
    { "JAZZ",     "Bebop Major",      scaleBits("x.x.xx.xxx.x") },
    { "JAZZ",     "Bebop Dominant",   scaleBits("x.x.xx.x.xxx") },
    { "JAZZ",     "Bebop Dorian",     scaleBits("x.xxxx.x.xx.") },
    { "JAZZ",     "Bebop Minor",      scaleBits("x.xx.x.xxx.x") },
    { "JAZZ",     "Dim Half-Whole",   scaleBits("xx.xx.xx.xx.") },
    { "JAZZ",     "Dim Whole-Half",   scaleBits("x.xx.xx.xx.x") },
    { "JAZZ",     "Whole Tone",       scaleBits("x.x.x.x.x.x.") },
    { "JAZZ",     "Augmented",        scaleBits("x..xx..xx..x") },
    { "JAZZ",     "Tritone",          scaleBits("xx..x.xx..x.") },
    { "BLUES + PENTATONIC", "Minor Blues",      scaleBits("x..x.xxx..x.") },
    { "BLUES + PENTATONIC", "Major Blues",      scaleBits("x.xxx..x.x..") },
    { "BLUES + PENTATONIC", "Minor Pentatonic", scaleBits("x..x.x.x..x.") },
    { "BLUES + PENTATONIC", "Major Pentatonic", scaleBits("x.x.x..x.x..") },
    { "BLUES + PENTATONIC", "Dominant Penta",   scaleBits("x.x.x..x..x.") },
    { "BLUES + PENTATONIC", "Suspended Penta",  scaleBits("x.x..x.x..x.") },
    { "WORLD",    "Double Harmonic",  scaleBits("xx..xx.xx..x") },
    { "WORLD",    "Hungarian Minor",  scaleBits("x.xx..xxx..x") },
    { "WORLD",    "Neapolitan Minor", scaleBits("xx.x.x.xx..x") },
    { "WORLD",    "Neapolitan Major", scaleBits("xx.x.x.x.x.x") },
    { "WORLD",    "Persian",          scaleBits("xx..xxx.x..x") },
    { "WORLD",    "Enigmatic",        scaleBits("xx..x.x.x.xx") },
    { "WORLD",    "Prometheus",       scaleBits("x.x.x.x..xx.") },
    { "WORLD",    "Hirajoshi",        scaleBits("x.xx...xx...") },
    { "WORLD",    "In Sen",           scaleBits("xx...x.x..x.") },
    { "WORLD",    "Iwato",            scaleBits("xx...xx...x.") },
    { "WORLD",    "Yo",               scaleBits("x.x..x.x.x..") },
    { "WORLD",    "Pelog",            scaleBits("xx.x...xx...") },
    { "CHORDS",   "Major Triad",      scaleBits("x...x..x....") },
    { "CHORDS",   "Minor Triad",      scaleBits("x..x...x....") },
    { "CHORDS",   "Major 7",          scaleBits("x...x..x...x") },
    { "CHORDS",   "Dominant 7",       scaleBits("x...x..x..x.") },
    { "CHORDS",   "Minor 7",          scaleBits("x..x...x..x.") },
    { "CHORDS",   "Minor 7 b5",       scaleBits("x..x..x...x.") },
    { "CHORDS",   "Diminished 7",     scaleBits("x..x..x..x..") },
    { "CHORDS",   "Major 9",          scaleBits("x.x.x..x...x") },
    { "CHORDS",   "Minor 9",          scaleBits("x.xx...x..x.") },
    { "CHORDS",   "Dominant 7 #9",    scaleBits("x..xx..x..x.") },
    { "CHORDS",   "Fifths",           scaleBits("x......x....") },
    { "CHORDS",   "Octaves",          scaleBits("x...........") },
};
static constexpr int kScaleCount = int(sizeof(kScales) / sizeof(kScales[0]));
static const char* const kKeyNames[12] = { "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B" };

// The nearest note of a scale, for every note and what lies between them (halfway goes up). The distances are worked out when the scale changes.
struct ScaleSnap
{
    int scale = 0, key = 0;
    signed char down[12] = {}, up[12] = {};      // from a note to the scale's next one: at or below it, and above it
    bool on() const { return scale > 0; }
    void set(int s, int k)
    {
        if (s == scale && k == key) return;
        scale = s; key = k;
        if (!on()) return;
        const auto has = [&](int note) { return kScales[scale].notes >> ((note - key + 24) % 12) & 1; };
        for (int n = 0; n < 12; ++n)
        {
            for (down[n] = 0; !has(n - down[n]); ) ++down[n];
            for (up[n] = 1; !has(n + up[n]); ) ++up[n];
        }
    }
    double note(double x) const                  // x: a MIDI note with decimals
    {
        const double at = std::floor(x < -120.0 ? -120.0 : x > 400.0 ? 400.0 : x);
        const int c = (int(at) + 120) % 12;
        const double lo = at - down[c], hi = at + up[c];
        return x - lo < hi - x ? lo : hi;
    }
    // log2 of a frequency in Hz, as the cutoffs are kept
    double octaves(double o) const { return (note((o - kA4) * 12.0 + 69.0) - 69.0) / 12.0 + kA4; }
    static constexpr double kA4 = 8.78135971352466;    // log2(440)
};

} // namespace mono
