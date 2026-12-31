// POLY's eight voices as poly~ runs them, for tools/check_poly.py: reads what the device sent, writes stereo floats at 48 kHz.
// Lines: "time poke place value", "time all Param value", "time voice(1..8) Param value", "time voice wake", in order of time; "end seconds"
#include "poly_voice.hpp"
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>
int main(int argc, char** argv)
{
    struct Slot { PolyVoice v; bool on = true; double was = 0; };
    static float shared[BUFFER_SIZE]; std::vector<Slot> s(8); const int up = 4; const double rate = 48000;
    FILE* f = argc > 1 ? fopen(argv[1], "rb") : nullptr; if (!f || fread(shared, 4, BUFFER_SIZE, f) != BUFFER_SIZE) return 2; fclose(f);
    for (Slot& q : s) { q.v.sr = rate * up; q.v.d_lfob = { shared, BUFFER_SIZE }; }
    char line[300], who[40], what[60]; double t, x; long n = 0; int most = 0;
    while (fgets(line, sizeof line, stdin))
    {
        x = 0; const bool end = sscanf(line, "end %lf", &t) == 1;
        if (!end && sscanf(line, "%lf %39s %59s %lf", &t, who, what, &x) < 3) return 3;
        // what arrives while a block of 64 is made is heard in the next one, as in Max
        for (; n < long(t * rate); n += 64)
        {
            static float out[128]; for (float& y : out) y = 0; int on = 0;
            for (Slot& q : s)
            {
                if (!q.on) continue; ++on; double o[3];
                for (int i = 0; i < 64 * up; ++i) { q.v.process(o); out[i / up * 2] += float(o[1] / up); out[i / up * 2 + 1] += float(o[2] / up); if (q.was != 0 && o[0] == 0) q.on = false; q.was = o[0]; }
            }
            most = on > most ? on : most; fwrite(out, 4, 128, stdout);
            if (n % 48000 < 64) fprintf(stderr, "%d ", on);
        }
        if (end) break;
        if (std::string(who) == "poke") { shared[atoi(what)] = float(x); continue; }
        const int k = std::string(who) == "all" ? 0 : atoi(who);
        for (int v = k ? k : 1; v <= (k ? k : 8); ++v)
        {
            if (std::string(what) == "wake") { s[size_t(v - 1)].on = true; continue; }
            double* p = s[size_t(v - 1)].v.param(what); if (!p) { fprintf(stderr, "no Param %s\n", what); return 4; }
            *p = x;
        }
    }
    // the buffer~ as it is at the end
    if (argc > 2) { f = fopen(argv[2], "wb"); if (!f) return 5; fwrite(shared, 4, BUFFER_SIZE, f); fclose(f); }
}
