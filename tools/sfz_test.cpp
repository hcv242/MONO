// The SFZ shape: reading .sfz files, playing them, and MONO's own copy of them.  sfz_test [files to load and describe ...]
#include "../plugins/MONO/MonoDSP.hpp"
#include "../plugins/MONO/MonoPresets.hpp"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <sys/stat.h>
#include <unistd.h>
#include <dirent.h>
using namespace mono;
typedef std::vector<float> Buf;
static int failures = 0; static char t[300]; static const double sr = 48000;
static void report(const std::string& name, bool ok, const char* info = "") { if (!ok) ++failures; printf("%-30s %-60s %s\n", name.c_str(), info, ok ? "ok" : "FAIL"); }
static std::string dir;
static void write(const std::string& name, const std::string& text) { FILE* f = fopen((dir + name).c_str(), "wb"); fwrite(text.data(), 1, text.size(), f); fclose(f); }
static void u(std::string& s, uint32_t v, int n) { for (int i = 0; i < n; ++i) s += char(v >> (8 * i) & 255); }
static void wav(const std::string& name, const Buf& x, int rate, int loopStart = -1, int loopEnd = -1)
{
    std::string d; for (float v : x) u(d, uint32_t(int(std::lround(std::clamp(v, -1.f, 1.f) * 32767))), 2);
    std::string l; if (loopEnd >= 0) { for (int v : { 0, 0, 0, 60, 0, 0, 0, 1, 0, 0, 0, loopStart, loopEnd - 1, 0, 0 }) u(l, uint32_t(v), 4); }
    std::string w = "WAVEfmt "; u(w, 16, 4); u(w, 1, 2); u(w, 1, 2); u(w, uint32_t(rate), 4); u(w, uint32_t(rate * 2), 4); u(w, 2, 2); u(w, 16, 2);
    if (!l.empty()) { w += "smpl"; u(w, uint32_t(l.size()), 4); w += l; }
    w += "data"; u(w, uint32_t(d.size()), 4); w += d;
    std::string f = "RIFF"; u(f, uint32_t(w.size()), 4); write(name, f + w);
}
static Buf sine(double hz, int rate, double secs, double amp = 0.5) { Buf x(size_t(rate * secs)); for (size_t i = 0; i < x.size(); ++i) x[i] = float(amp * std::sin(2 * 3.14159265358979 * hz * double(i) / rate)); return x; }
static std::unique_ptr<SfzInstrument> load(const std::string& name) { static const std::atomic<bool> no{false}; return loadSfz(name[0] == '/' || name.find(':') != std::string::npos ? name : dir + name, no); }
typedef std::function<void(Engine&)> Fn;
static void setup(Engine& e, const SfzInstrument* in, double rate = sr)
{
    e.setSampleRate(rate); e.params[pWave] = kWaveSfz; e.params[pFilterMode] = kFiltBypass; e.params[pAmpDecay] = kAmpDecayInf; e.params[pOscPhase] = 1; e.params[pSubLevel] = -60; e.setSfz(in);
}
static Buf play(const SfzInstrument* in, int note, int vel, double secs, const Fn& f = nullptr, double rate = sr)
{
    Engine e; setup(e, in, rate); if (f) f(e);
    Buf x(size_t(secs * rate)); e.noteOn(note, vel); e.render(x.data(), uint32_t(x.size())); return x;
}
static double rms(const Buf& x, double a, double b, double rate = sr) { double s = 0; size_t n = 0; for (size_t i = size_t(a * rate); i < size_t(b * rate) && i < x.size(); ++i, ++n) s += double(x[i]) * x[i]; return std::sqrt(s / double(std::max<size_t>(n, 1))); }
static double pitch(const Buf& x, double a, double b, double rate = sr)      // of a sine: from the rising zero crossings
{
    double first = -1, last = 0; int n = 0;
    for (size_t i = size_t(a * rate) + 1; i < size_t(b * rate) && i < x.size(); ++i) if (x[i - 1] < 0 && x[i] >= 0) { const double at = double(i - 1) + x[i - 1] / double(x[i - 1] - x[i]); if (first < 0) first = at; else ++n; last = at; }
    return n > 0 ? n * rate / (last - first) : 0;
}
static double cents(double a, double b) { return a > 0 ? 1200 * std::log2(a / b) : 9999; }
static double midi(int n) { return 440 * std::pow(2.0, (n - 69) / 12.0); }
static double jump(const Buf& x, double a, double b) { double m = 0; for (size_t i = size_t(a * sr) + 1; i < size_t(b * sr) && i < x.size(); ++i) m = std::max(m, std::fabs(double(x[i]) - x[i - 1])); return m; }

int main(int argc, char** argv)
{
    char tmp[] = "/tmp/monosfzXXXXXX"; dir = std::string(mkdtemp(tmp)) + "/"; const std::string root = dir;
    mkdir((dir + "copies").c_str(), 0755); setenv("MONO_SAMPLES", (dir + "copies").c_str(), 1);
    if (argc > 1)
    {
        for (int i = 1; i < argc; ++i) { auto in = load(argv[i]); const Buf x = play(in.get(), 60, 100, 0.5); printf("%s: opened %d, %d of %d samples, %d regions, copy %d, level %.4f, %.2f Hz\n", argv[i], in->opened, int(in->samples.size()), in->wanted, int(in->regions.size()), in->kept, rms(x, 0.1, 0.4), pitch(x, 0.1, 0.4)); }
        return 0;
    }
    mkdir((dir + "my samples").c_str(), 0755);
    wav("my samples/c4 soft.wav", sine(midi(60), 44100, 1.5, 0.1), 44100); wav("my samples/c4 loud.wav", sine(midi(60), 44100, 1.5, 0.8), 44100);
    wav("a2.wav", sine(110, 96000, 1.5), 96000);
    {   // every note in tune, at three sample rates
        write("tune.sfz", "// a comment\n<global> ampeg_release=0.5\n<control> default_path=my samples\\\n<group> lokey=c3 hikey=127 pitch_keycenter=c4 /* more\n lines */\n<region> sample=c4 soft.wav hivel=63\n<region> sample=c4 loud.wav lovel=64\n"
              "<control>\ndefault_path=\n<group><region> sample=a2.wav lokey=0 hikey=47 pitch_keycenter=45\n");
        auto in = load("tune.sfz"); double worst = 0;
        for (double rate : { 44100.0, 48000.0, 96000.0 }) for (int n : { 33, 45, 47, 48, 55, 60, 67, 72 }) { const double c = cents(pitch(play(in.get(), n, 100, 0.6, nullptr, rate), 0.1, 0.55, rate), midi(n)); if (std::fabs(c) > std::fabs(worst)) worst = c; }
        snprintf(t, sizeof t, "%d samples, %d regions, furthest %.3f cents", int(in->samples.size()), int(in->regions.size()), worst);
        report("in_tune", in->opened && in->wanted == 3 && in->samples.size() == 3 && in->regions.size() == 3 && std::fabs(worst) < 0.5, t);
        const Fn flat = [](Engine& e) { e.params[pVelSens] = 0; };
        const double r = rms(play(in.get(), 60, 64, 0.4, flat), 0.1, 0.3) / rms(play(in.get(), 60, 63, 0.4, flat), 0.1, 0.3);
        snprintf(t, sizeof t, "the loud layer is %.2f times the soft one", r); report("velocity_layers", r > 5.5 && r < 10.5, t);
        const Buf x = play(in.get(), 60, 100, 0.6, [](Engine& e) { e.params[pTune] = 7; }); report("tune_knob", std::fabs(cents(pitch(x, 0.1, 0.55), midi(67))) < 1);
        const Buf y = play(in.get(), 60, 100, 0.6), z = play(in.get(), 60, 100, 0.6); report("same_every_time", y == z);
        double other = 0; for (int i = 0; i < 24000; ++i) { const double w = 2 * 3.14159265358979 * midi(60) * i / sr; (void)w; }
        // purity: what is left of the sine after its own frequency is taken out
        double a = 0, b = 0, c = 0; const int n0 = 4800, n1 = 24000; for (int i = n0; i < n1; ++i) { const double w = 2 * 3.14159265358979 * midi(60) * i / sr; a += y[size_t(i)] * std::sin(w); b += y[size_t(i)] * std::cos(w); }
        a *= 2.0 / (n1 - n0); b *= 2.0 / (n1 - n0); for (int i = n0; i < n1; ++i) { const double w = 2 * 3.14159265358979 * midi(60) * i / sr, d = y[size_t(i)] - a * std::sin(w) - b * std::cos(w); other += d * d; c += double(y[size_t(i)]) * y[size_t(i)]; }
        snprintf(t, sizeof t, "everything but the sine: %.1f dB", 10 * std::log10(other / c)); report("clean", 10 * std::log10(other / c) < -40, t);
        Engine e; setup(e, in.get()); e.params[pOscPhase] = 1; e.params[pPlayMode] = kPlayPoly; Buf p(24000); for (int n : { 48, 55, 64 }) e.noteOn(n, 100); e.render(p.data(), 24000);
        bool all = true; for (int n : { 48, 55, 64 }) { double s = 0, q = 0; for (int i = 4800; i < 24000; ++i) { const double w = 2 * 3.14159265358979 * midi(n) * i / sr; s += p[size_t(i)] * std::sin(w); q += p[size_t(i)] * std::cos(w); } all = all && 2 * std::hypot(s, q) / 19200 > 0.02; } report("chord", all);
    }
    {   // loops: from the opcodes, from the file; until the note ends or only while it is held
        Buf x = sine(441, 44100, 0.5); wav("loop.wav", x, 44100, 4410, 8810); wav("plain.wav", x, 44100);
        write("l1.sfz", "<region> sample=loop.wav pitch_keycenter=69 tune=-4"); write("l2.sfz", "<region> sample=plain.wav pitch_keycenter=69 loop_mode=loop_sustain loop_start=4410 loop_end=8809");
        write("l3.sfz", "<region> sample=plain.wav pitch_keycenter=69"); write("l4.sfz", "<region> sample=loop.wav loop_mode=no_loop pitch_keycenter=69");
        auto a = load("l1.sfz"), b = load("l2.sfz"), c = load("l3.sfz"), d = load("l4.sfz");
        const Buf y = play(a.get(), 69, 100, 3), z = play(b.get(), 69, 100, 3);
        snprintf(t, sizeof t, "level after 2.5 s %.3f / %.3f, at first %.3f; largest step %.3f", rms(y, 2.5, 3), rms(z, 2.5, 3), rms(y, 0.1, 0.2), std::max(jump(y, 0.1, 3), jump(z, 0.1, 3)));
        report("loops", rms(y, 2.5, 3) > 0.9 * rms(y, 0.1, 0.2) && rms(z, 2.5, 3) > 0.9 * rms(z, 0.1, 0.2) && std::max(jump(y, 0.1, 3), jump(z, 0.1, 3)) < 1.2 * jump(y, 0.02, 0.09), t);
        report("loop_pitch", std::fabs(cents(pitch(z, 1, 3), 440 * 441.0 / 440)) < 0.5 || std::fabs(cents(pitch(z, 1, 3), 441)) < 0.5);
        report("no_loop_ends", rms(play(c.get(), 69, 100, 1), 0.6, 1) < 1e-4 && rms(play(d.get(), 69, 100, 1), 0.6, 1) < 1e-4);
        Engine e; setup(e, b.get()); e.params[pAmpRelease] = 5000; Buf q(48000 * 2); e.noteOn(69, 100); e.render(q.data(), 48000); e.noteOff(69); e.render(q.data() + 48000, 48000);
        report("loop_sustain_ends", rms(q, 0.9, 1) > 0.05 && rms(q, 1.6, 2) < 1e-4);
    }
    {   // round robin, random, key switches, controllers, crossfades, triggers
        std::string s; for (int i = 1; i <= 4; ++i) { wav("r" + std::to_string(i) + ".wav", sine(220 * i, 48000, 0.4), 48000); s += "<region> key=69 pitch_keycenter=69 seq_length=4 seq_position=" + std::to_string(i) + " sample=r" + std::to_string(i) + ".wav\n"; }
        write("rr.sfz", s); auto in = load("rr.sfz"); Engine e; setup(e, in.get()); std::string got;
        for (int i = 0; i < 6; ++i) { Buf x(9600); e.noteOn(69, 100); e.render(x.data(), 9600); got += std::to_string(int(pitch(x, 0.05, 0.19) / 220 + 0.5)); e.noteOff(69); Buf r(4800); e.render(r.data(), 4800); }
        report("round_robin", got == "123412", got.c_str());
        write("rnd.sfz", "<region> hirand=0.5 pitch_keycenter=69 sample=r1.wav <region> lorand=0.5 pitch_keycenter=69 sample=r2.wav"); auto rn = load("rnd.sfz"); Engine f; setup(f, rn.get()); int two = 0;
        for (int i = 0; i < 100; ++i) { Buf x(4800); f.noteOn(69, 100); f.render(x.data(), 4800); two += pitch(x, 0.03, 0.09) > 330; f.noteOff(69); f.render(x.data(), 4800); } snprintf(t, sizeof t, "%d of 100", two); report("random", two > 25 && two < 75, t);
        write("sw.sfz", "<global> sw_lokey=24 sw_hikey=25 sw_default=24\n<group> sw_last=24 <region> sample=r1.wav pitch_keycenter=69 lokey=36\n<group> sw_last=25 <region> sample=r3.wav pitch_keycenter=69 lokey=36"); auto sw = load("sw.sfz"); Engine g; setup(g, sw.get());
        auto hit = [&](int n) { Buf x(9600); g.noteOn(n, 100); g.render(x.data(), 9600); g.noteOff(n); Buf r(9600); g.render(r.data(), 9600); return rms(x, 0.05, 0.19) < 1e-4 ? 0 : int(pitch(x, 0.05, 0.19) / 220 + 0.5); };
        const int a = hit(69), b = hit(25), c = hit(69), d = hit(24), h = hit(69); snprintf(t, sizeof t, "%d %d %d %d %d", a, b, c, d, h); report("key_switch", a == 1 && b == 0 && c == 3 && d == 0 && h == 1, t);
        write("cc.sfz", "<control> set_cc1=100 <region> sample=r1.wav pitch_keycenter=69 hicc1=63 <region> sample=r3.wav pitch_keycenter=69 locc1=64 <region> sample=r2.wav trigger=release <region> sample=r4.wav on_locc64=127 on_hicc64=127"); auto cc = load("cc.sfz");
        report("controllers_and_triggers", cc->regions.size() == 1 && std::fabs(pitch(play(cc.get(), 69, 100, 0.3), 0.05, 0.28) - 660) < 2);
        write("xf.sfz", "<global> pitch_keycenter=69 <region> sample=r1.wav xfout_lovel=40 xfout_hivel=80 <region> sample=r3.wav xfin_lovel=40 xfin_hivel=80"); auto xf = load("xf.sfz");
        report("crossfade", std::fabs(pitch(play(xf.get(), 69, 20, 0.3), 0.05, 0.28) - 220) < 1 && std::fabs(pitch(play(xf.get(), 69, 120, 0.3), 0.05, 0.28) - 660) < 1);
        write("inc.txt", "<region> sample=$NAME$N.wav key=$KEY pitch_keycenter=69 transpose=12"); write("def.sfz", "\xEF\xBB\xBF#define $KEY 69\r\n#define $NAME r\r\n#define $N 2\r\n#include \"inc.txt\"\r\n"); auto df = load("def.sfz");
        report("define_include", df->regions.size() == 1 && std::fabs(pitch(play(df.get(), 69, 100, 0.2), 0.03, 0.18) - 880) < 3);
        write("drum.sfz", "<region> sample=r2.wav pitch_keytrack=0 key=40 pitch_keycenter=60 <region> sample=r2.wav key=41 end=-1"); auto dr = load("drum.sfz"); report("no_keytrack", dr->regions.size() == 1 && std::fabs(pitch(play(dr.get(), 40, 100, 0.3), 0.05, 0.28) - 440) < 2);
    }
    {   // PHASE: where a note starts
        Buf x(48000); for (int i = 0; i < 48000; ++i) x[size_t(i)] = float(0.5 * std::sin(2 * 3.14159265358979 * (i < 24000 ? 220 : 880) * i / 48000.0)); wav("two.wav", x, 48000); auto in = load("two.wav");
        const Fn half = [](Engine& e) { e.params[pOscPhase] = 188; };
        report("start_by_phase", std::fabs(cents(pitch(play(in.get(), 60, 100, 0.3), 0.05, 0.25), 220)) < 3 && std::fabs(cents(pitch(play(in.get(), 60, 100, 0.3, half), 0.05, 0.25), 880)) < 3);
        // leaving 0 during a note: the sample starts over, also when it had ended
        for (double when : { 0.2, 1.5 })
        {
            Engine e; setup(e, in.get()); e.params[pOscPhase] = 0; Buf y(size_t(when * sr)), z(9600); e.noteOn(60, 100); e.render(y.data(), uint32_t(y.size())); e.params[pOscPhase] = 188; e.render(z.data(), 9600);
            const double a = rms(y, when - 0.1, when); snprintf(t, sizeof t, "level before %.4f, after %.4f, %.1f Hz", a, rms(z, 0.05, 0.19), pitch(z, 0.05, 0.19)); report("restart_during_a_note", (when < 1 ? a > 0.1 : a < 1e-4) && std::fabs(cents(pitch(z, 0.05, 0.19), 880)) < 5, t);
        }
        // the matrix reaches it too: from the start of the note, and during it
        auto to = [&](int src) { return play(in.get(), 60, 127, 0.4, [=](Engine& e) { e.params[pWave] = kWaveSine; e.params[pMod1Src] = float(src); e.params[pMod1Dst] = kDstWave; e.params[pMod1Amt] = 100; e.params[pMAttack] = 100; e.params[pMSustain] = 100; }); };
        const Buf menu = play(in.get(), 60, 127, 0.4), later = to(kSrcModEnv); double d = 0; { const Buf q = to(kSrcVelocity); for (size_t i = 0; i < q.size(); ++i) d = std::max(d, std::fabs(double(q[i]) - menu[i])); }
        snprintf(t, sizeof t, "%.5f apart, during the note %.4f of %.4f, %.1f Hz", d, rms(later, 0.2, 0.35), rms(menu, 0.2, 0.35), pitch(later, 0.2, 0.35)); report("wave_from_the_matrix", d < 1e-4 && std::fabs(rms(later, 0.2, 0.35) / rms(menu, 0.2, 0.35) - 1) < 0.02 && std::fabs(cents(pitch(later, 0.2, 0.35), 220)) < 5, t);
        report("one_audio_file", in->opened && in->wanted == 1 && std::fabs(cents(pitch(play(in.get(), 72, 100, 0.2), 0.03, 0.18), 440)) < 3);
    }
    {   // bad files: silent, nothing breaks
        write("empty.sfz", ""); write("junk.wav", std::string(5000, 'x')); write("bad.sfz", "<region> sample=junk.wav <region> sample=missing.wav <region sample <region> = <> <region> sample= <region> sample=*sine"); write("folder.sfz", "<region> sample=my samples");
        std::string rnd; unsigned r = 1; for (int i = 0; i < 20000; ++i) { r = r * 1664525 + 1013904223; rnd += char(r >> 24); } write("rnd2.sfz", rnd + "<region>sample=" + rnd); write("self.sfz", "#include \"self.sfz\"\n<region> sample=a2.wav");
        bool ok = true; for (const char* n : { "empty.sfz", "bad.sfz", "folder.sfz", "rnd2.sfz", "junk.wav", "nothere.sfz", "nothere.wav", "my samples" }) { auto in = load(n); ok = ok && in && in->regions.empty() && !in->kept && rms(play(in.get(), 60, 100, 0.05), 0, 0.05) < 1e-6; }
        auto b = load("bad.sfz"); report("bad_files", ok && b->opened && b->wanted == 2 && b->samples.empty() && !load("nothere.sfz")->opened); report("includes_itself", !load("self.sfz")->regions.empty());
        report("nothing_loaded", rms(play(nullptr, 60, 100, 0.1), 0, 0.1) < 1e-6);
    }
    {   // MONO's own copy: made when an instrument is loaded, used once the files are gone; renewed when they change
        const Buf before = play(load("tune.sfz").get(), 60, 100, 0.3); const std::string moved = root.substr(0, root.size() - 1) + "_moved"; mkdir(moved.c_str(), 0755);
        const auto kept = load("tune.sfz"); for (const char* n : { "tune.sfz", "my samples", "a2.wav" }) rename((dir + n).c_str(), (moved + "/" + n).c_str());
        auto in = load("tune.sfz"); report("own_copy", kept->kept && !kept->fromCopy && in->opened && in->fromCopy && in->kept && in->samples.size() == 3 && play(in.get(), 60, 100, 0.3) == before);
        auto again = load("tune.sfz"); report("own_copy_stays", again->fromCopy && again->samples.size() == 3);
        auto mac = load("Macintosh HD:" + dir + "tune.sfz"); report("path_of_max", mac->opened && mac->samples.size() == 3 && load("Macintosh HD:" + dir + "rr.sfz")->samples.size() == 4);
        rename((moved + "/a2.wav").c_str(), (dir + "a2.wav").c_str()); auto part = load("tune.sfz"); report("own_copy_in_part", part->samples.size() == 3 && part->fromCopy);
        wav("a2.wav", sine(220, 96000, 1), 96000); load("tune.sfz"); rename((dir + "a2.wav").c_str(), (moved + "/a2.wav").c_str()); auto fresh = load("tune.sfz");
        report("own_copy_renewed", fresh->samples.size() == 3 && std::fabs(pitch(play(fresh.get(), 45, 100, 0.3), 0.05, 0.28) - 220) < 1);
        // a copy that was cut short counts as none
        DIR* d = opendir((dir + "copies").c_str()); int n = 0, parts = 0; while (dirent* x = readdir(d)) { const std::string f = x->d_name; n += f.find(".monosfz") != std::string::npos; parts += f.find(".part") != std::string::npos; if (f.compare(0, 4, "tune") == 0) { if (truncate((dir + "copies/" + f).c_str(), 100000)) {} } } closedir(d);
        snprintf(t, sizeof t, "%d copies, %d unfinished", n, parts); report("own_copy_broken", !load("tune.sfz")->opened && parts == 0, t); (void)!system(("rm -rf '" + moved + "'").c_str());
    }
    {   // another instrument while a note plays: taken over at once, the old one is free afterwards, and nothing breaks
        auto a = load("rr.sfz"), b = load("two.wav"); Engine e; setup(e, a.get()); Buf x(4800); e.noteOn(69, 100); e.render(x.data(), 4800); e.setSfz(b.get()); e.render(x.data(), 4800); const bool in = e.sfzInUse(b.get()) && !e.sfzInUse(a.get()); a.reset();
        e.noteOff(69); e.render(x.data(), 4800); e.noteOn(60, 100); e.render(x.data(), 4800); const double r = rms(x, 0.02, 0.1); e.setSfz(nullptr); e.render(x.data(), 4800); b.reset(); e.noteOn(62, 100); e.render(x.data(), 4800); report("swap", in && r > 0.02 && !e.sfzInUse(nullptr));
    }
    {   // another shape and back, between notes and during one that began with another shape: it plays again
        auto a = load("two.wav"); Engine e; setup(e, a.get()); Buf x(4800); const auto next = [&] { e.render(x.data(), 4800); return rms(x, 0.02, 0.1); };
        e.noteOn(60, 100); const double r = next(); e.noteOff(60); e.params[pWave] = 0; next(); e.noteOn(60, 100); next(); e.params[pWave] = kWaveSfz; next(); const double q = next();
        snprintf(t, sizeof t, "%.3f, after another shape %.3f", r, q); report("shape_and_back", r > 0.02 && q > 0.5 * r, t);
    }
    {   // the path as parameters
        float p[kSfzPathParams]; bool ok = true; for (const std::string& s : { std::string(""), std::string("a"), std::string("/Users/x/Música/Baixo é.sfz"), std::string(240, 'q'), std::string("ab") }) { sfzPack(s, p); for (float& v : p) v = float(std::lround(double(float(v / 65535.0f)) * 65535.0)); ok = ok && sfzPath(p) == s; } report("path_parameters", ok);
        PresetBank bank; float v[kParamCount]; for (int i = 0; i < kParamCount; ++i) v[i] = kParamInfo[i].def; sfzPack("/a b/c=d.sfz", v + pSfzFirst); bank.store(3, v); PresetBank two; two.deserialize(bank.serialize().c_str()); float w[kParamCount] = {}; two.recall(3, w); report("path_in_plugin_presets", sfzPath(w + pSfzFirst) == "/a b/c=d.sfz");
    }
    {
        std::string s; for (int i = 0; i < 8; ++i) s += "<region> sample=a3.wav pitch_keycenter=45 loop_mode=loop_continuous\n"; wav("a3.wav", sine(110, 48000, 1), 48000); write("big.sfz", s); auto big = load("big.sfz"), one = load("a3.wav"); double ms[2]; int k = 0;
        for (auto* in : { one.get(), big.get() }) { Engine e; setup(e, in); e.params[pPlayMode] = kPlayPoly; for (int n = 0; n < 8; ++n) e.noteOn(40 + 3 * n, 100); Buf x(48000); const auto t0 = std::chrono::steady_clock::now(); e.render(x.data(), 48000); ms[k++] = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count(); }
        printf("one second of an 8 note chord takes %.0f ms, with 8 layers each %.0f ms\n", ms[0], ms[1]);
    }
    (void)!system(("rm -rf '" + root + "'").c_str()); printf("%d failures\n", failures); return failures ? 1 : 0;
}
