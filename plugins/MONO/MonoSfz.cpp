// SPDX-License-Identifier: GPL-3.0-only
// MONO - reads SFZ files. The samples are decoded by miniaudio (WAV, AIFF, FLAC, MP3) and stb_vorbis (OGG), see miniaudio/.
#if defined(__GNUC__) || defined(__clang__)
# pragma GCC diagnostic push
# pragma GCC diagnostic ignored "-Wall"
# pragma GCC diagnostic ignored "-Wextra"
# pragma GCC diagnostic ignored "-Wunused-value"
# pragma GCC diagnostic ignored "-Wunused-function"
# if !defined(__clang__)
#  pragma GCC diagnostic ignored "-Wmaybe-uninitialized"
# endif
#endif
#define STB_VORBIS_HEADER_ONLY
#include "miniaudio/stb_vorbis.c"
#define MA_NO_DEVICE_IO
#define MA_NO_ENGINE
#define MA_NO_ENCODING
#define MA_NO_GENERATION
#define MA_NO_THREADING
#define MA_API static
#define MINIAUDIO_IMPLEMENTATION
#include "miniaudio/miniaudio.h"
#undef STB_VORBIS_HEADER_ONLY
#include "miniaudio/stb_vorbis.c"
#undef L
#undef R
#undef C
#if defined(__GNUC__) || defined(__clang__)
# pragma GCC diagnostic pop
#endif

#include "MonoSfz.hpp"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <sys/stat.h>
#include <sys/types.h>
#ifdef _WIN32
# include <direct.h>
#endif

namespace mono {

typedef std::map<std::string, std::string> Ops;
static constexpr size_t kMaxFrames = size_t(1) << 28;      // of all samples together: 1 GB

#ifdef _WIN32
static std::wstring wide(const std::string& s)
{
    const int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, nullptr, 0);
    std::wstring w(size_t(std::max(n, 1)), 0); MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, &w[0], n);
    return w;
}
static FILE* openFile(const std::string& path, bool write = false) { return _wfopen(wide(path).c_str(), write ? L"wb" : L"rb"); }
static bool moveFile(const std::string& a, const std::string& b) { return MoveFileExW(wide(a).c_str(), wide(b).c_str(), MOVEFILE_REPLACE_EXISTING) != 0; }
static void removeFile(const std::string& a) { _wremove(wide(a).c_str()); }
static void makeFolder(const std::string& a) { _wmkdir(wide(a).c_str()); }
#else
static FILE* openFile(const std::string& path, bool write = false) { return std::fopen(path.c_str(), write ? "wb" : "rb"); }
static bool moveFile(const std::string& a, const std::string& b) { return std::rename(a.c_str(), b.c_str()) == 0; }
static void removeFile(const std::string& a) { std::remove(a.c_str()); }
static void makeFolder(const std::string& a) { mkdir(a.c_str(), 0755); }
#endif
// ---- MONO's own copy of an instrument: one file with every file that was read for it (the .sfz, what it includes, the samples), as
// they are. It is made after loading, and gives the files that aren't where they were any more.
//   "MONOSFZ1", number of files, then for each: length of its path, path, size, time of change; then their contents one after the other
struct Entry { uint64_t size = 0; int64_t time = 0; uint64_t at = 0; };
typedef std::map<std::string, Entry> Index;
static constexpr char kMagic[9] = "MONOSFZ1";
static void put(std::string& s, uint64_t v) { for (int i = 0; i < 8; ++i) s += char(v >> (8 * i) & 255); }
static bool take(FILE* f, uint64_t& v) { unsigned char b[8]; if (std::fread(b, 1, 8, f) != 8) return false; v = 0; for (int i = 7; i >= 0; --i) v = v << 8 | b[i]; return true; }
static int seekTo(FILE* f, uint64_t at)
{
   #ifdef _WIN32
    return _fseeki64(f, int64_t(at), SEEK_SET);
   #else
    return fseeko(f, off_t(at), SEEK_SET);
   #endif
}
static bool statFile(const std::string& path, Entry& e)
{
   #ifdef _WIN32
    struct _stat64 st; if (_wstat64(wide(path).c_str(), &st) != 0 || !(st.st_mode & _S_IFREG)) return false;
   #else
    struct stat st; if (stat(path.c_str(), &st) != 0 || !S_ISREG(st.st_mode)) return false;
   #endif
    e.size = uint64_t(st.st_size); e.time = int64_t(st.st_mtime); return true;
}

struct Files {
    std::string copy; Index kept, used; bool fromCopy = false;

    explicit Files(const std::string& copyPath) : copy(copyPath)
    {
        FILE* const f = copy.empty() ? nullptr : openFile(copy);
        if (!f) return;
        char m[8]; uint64_t n = 0, len, size, time, at = 16; bool ok = std::fread(m, 1, 8, f) == 8 && !std::memcmp(m, kMagic, 8) && take(f, n) && n < 100000;
        std::vector<std::pair<std::string, Entry>> all;
        for (uint64_t i = 0; ok && i < n; ++i)
        {
            ok = take(f, len) && len > 0 && len < 8192;
            std::string p(ok ? size_t(len) : 0, 0);
            ok = ok && std::fread(&p[0], 1, p.size(), f) == p.size() && take(f, size) && take(f, time);
            if (ok) { Entry e; e.size = size; e.time = int64_t(time); all.push_back({p, e}); at += 24 + len; }
        }
        for (auto& a : all) { a.second.at = at; at += a.second.size; }
        Entry whole; ok = ok && statFile(copy, whole) && whole.size == at;                 // cut short: as if it weren't there
        if (ok) for (const auto& a : all) kept[a.first] = a.second;
        std::fclose(f);
    }
    bool read(const std::string& path, std::string& out, size_t most = size_t(1) << 31);

    // the copy holds the same files, unchanged; or it is written now
    bool keep(const std::atomic<bool>& stop)
    {
        if (copy.empty() || used.empty()) return false;
        bool same = used.size() == kept.size();
        for (const auto& u : used) { const auto k = kept.find(u.first); same = same && k != kept.end() && k->second.size == u.second.size && k->second.time == u.second.time; }
        if (same) return true;
        const std::string part = copy + "." + std::to_string((unsigned long long)(uintptr_t)this) + ".part";
        FILE* const f = openFile(part, true);
        if (!f) return false;
        std::string head(kMagic, 8); put(head, used.size());
        for (const auto& u : used) { put(head, u.first.size()); head += u.first; put(head, u.second.size); put(head, uint64_t(u.second.time)); }
        bool ok = std::fwrite(head.data(), 1, head.size(), f) == head.size();
        std::vector<char> buf(1 << 20);
        for (const auto& u : used)
        {
            // where it was read from: its place, or the old copy
            FILE* from = u.second.at ? openFile(copy) : openFile(u.first);
            ok = ok && from && !stop && (!u.second.at || seekTo(from, u.second.at) == 0);
            for (uint64_t left = u.second.size; ok && left > 0; )
            {
                const size_t n = std::fread(buf.data(), 1, size_t(std::min<uint64_t>(left, buf.size())), from);
                ok = n > 0 && std::fwrite(buf.data(), 1, n, f) == n && !stop; left -= n;
            }
            if (from) std::fclose(from);
            if (!ok) break;
        }
        ok = std::fclose(f) == 0 && ok;
        ok = ok && moveFile(part, copy);
        if (!ok) removeFile(part);
        return ok;
    }
};

static bool readFile(const std::string& path, std::string& out, size_t most = size_t(1) << 31)
{
    FILE* const f = openFile(path);
    if (!f) return false;
    out.clear(); char buf[65536]; size_t n;
    while (out.size() < most && (n = std::fread(buf, 1, sizeof buf, f)) > 0) out.append(buf, n);
    const bool ok = !std::ferror(f);                        // a folder opens but can't be read
    std::fclose(f);
    return ok;
}
// a file from its place; if it isn't there any more, from MONO's copy
bool Files::read(const std::string& path, std::string& out, size_t most)
{
    Entry e;
    if (statFile(path, e) && readFile(path, out, most)) { used[path] = e; return true; }
    const auto k = kept.find(path);
    if (k == kept.end() || k->second.size > most) return false;
    FILE* const f = openFile(copy);
    if (!f) return false;
    out.assign(size_t(k->second.size), 0);
    const bool ok = seekTo(f, k->second.at) == 0 && std::fread(&out[0], 1, out.size(), f) == out.size();
    std::fclose(f);
    if (ok) { used[path] = k->second; fromCopy = true; }
    return ok;
}

// where the copies are: MONO_SAMPLES, or the user's folder for application data
static std::string copyOf(const std::string& path)
{
    std::string dir;
    const auto env = [](const char* n) { const char* const v = std::getenv(n); return std::string(v ? v : ""); };
    if (!env("MONO_SAMPLES").empty()) dir = env("MONO_SAMPLES");
    else
    {
       #if defined(_WIN32)
        wchar_t w[4096]; const DWORD got = GetEnvironmentVariableW(L"APPDATA", w, 4096);
        if (got > 0 && got < 4096) { char u[8192]; if (WideCharToMultiByte(CP_UTF8, 0, w, -1, u, sizeof u, nullptr, nullptr) > 0) dir = u; }
       #elif defined(__APPLE__)
        dir = env("HOME"); if (!dir.empty()) dir += "/Library/Application Support";
       #else
        dir = env("XDG_DATA_HOME"); if (dir.empty() && !env("HOME").empty()) dir = env("HOME") + "/.local/share";
       #endif
        if (dir.empty()) return "";
        dir += "/MONO"; makeFolder(dir); dir += "/Samples";
    }
    makeFolder(dir);
    uint64_t h = 1469598103934665603ull;
    for (char c : path) h = (h ^ (unsigned char)c) * 1099511628211ull;
    std::string name = path.substr(path.find_last_of("/\\") + 1);
    for (char& c : name) if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9'))) c = '_';
    char hex[24]; std::snprintf(hex, sizeof hex, "%016llx", (unsigned long long)h);
    return dir + "/" + name.substr(0, 60) + "-" + hex + ".monosfz";
}

static std::string lower(std::string s) { for (char& c : s) if (c >= 'A' && c <= 'Z') c = char(c + 32); return s; }
static std::string ending(const std::string& p) { const size_t d = p.rfind('.'), s = p.rfind('/'); return d == std::string::npos || (s != std::string::npos && d < s) ? "" : lower(p.substr(d)); }

// Max writes "Macintosh HD:/Users/me/x.sfz"; other volumes are in /Volumes
static std::string systemPath(std::string p)
{
    if (p.compare(0, 7, "symbol ") == 0) p = p.substr(7);
    if (p.size() > 1 && p.front() == '"' && p.back() == '"') p = p.substr(1, p.size() - 2);
   #ifndef _WIN32
    const size_t c = p.find(":/");
    if (c != std::string::npos && c > 0 && p.find('/') == c + 1)
    {
        const std::string main = p.substr(c + 1), volume = "/Volumes/" + p.substr(0, c) + main;
        Entry e;
        if (statFile(main, e)) return main;
        if (statFile(volume, e)) return volume;
        return !statFile(copyOf(main), e) && statFile(copyOf(volume), e) ? volume : main;      // gone: the one there is a copy of
    }
   #endif
    return p;
}

static uint32_t le32(const std::string& d, size_t at) { uint32_t v = 0; for (int i = 3; i >= 0; --i) v = v << 8 | (unsigned char)(d[at + size_t(i)]); return v; }
static void wavLoop(const std::string& d, SfzSample& s)
{
    if (d.size() < 12 || d.compare(0, 4, "RIFF") || d.compare(8, 4, "WAVE")) return;
    for (size_t at = 12; at + 8 <= d.size(); )
    {
        const size_t len = le32(d, at + 4);
        if (!d.compare(at, 4, "smpl") && len >= 36 && at + 8 + len <= d.size())
        {
            s.root = int(std::min<uint32_t>(127, le32(d, at + 8 + 12)));
            if (le32(d, at + 8 + 28) > 0 && len >= 60) { s.loopStart = int(le32(d, at + 8 + 44)); s.loopEnd = int(le32(d, at + 8 + 48)) + 1; }
        }
        at += 8 + len + (len & 1);
    }
}
static std::unique_ptr<SfzSample> readSample(Files& files, const std::string& path, size_t& budget)
{
    std::string d;
    if (!files.read(path, d) || d.empty()) return nullptr;
    ma_decoder_config cfg = ma_decoder_config_init(ma_format_f32, 1, 0);
    ma_decoder dec;
    if (ma_decoder_init_memory(d.data(), d.size(), &cfg, &dec) != MA_SUCCESS) return nullptr;
    std::unique_ptr<SfzSample> s(new SfzSample);
    s->rate = dec.outputSampleRate;
    std::vector<float> part(65536);
    for (;;)
    {
        ma_uint64 got = 0;
        const ma_result r = ma_decoder_read_pcm_frames(&dec, part.data(), part.size(), &got);
        if (got > budget) { got = 0; s->x.clear(); }
        budget -= size_t(got); s->x.insert(s->x.end(), part.begin(), part.begin() + ptrdiff_t(got));
        if (r != MA_SUCCESS || got == 0) break;
    }
    ma_decoder_uninit(&dec);
    if (s->x.empty() || s->rate < 1000) return nullptr;
    s->x.shrink_to_fit();
    for (float& v : s->x) if (!std::isfinite(v)) v = 0.0f;
    wavLoop(d, *s);
    return s;
}

struct Parser {
    Files& files; std::string root; std::map<std::string, std::string> defines;
    Ops control, global, master, group, region; Ops* now = &global; Ops skipped;
    std::vector<Ops> regions; bool open = false;
    explicit Parser(Files& f) : files(f) {}

    void flush()
    {
        if (!open) return;
        Ops all = global;
        for (const Ops* o : { &master, &group, &region }) for (const auto& kv : *o) all[kv.first] = kv.second;
        for (const char* k : { "default_path", "note_offset", "octave_offset" }) { const auto c = control.find(k); if (c != control.end()) all[std::string("control_") + k] = c->second; }
        for (const auto& kv : control) if (kv.first.compare(0, 6, "set_cc") == 0) all[kv.first] = kv.second;
        regions.push_back(all); region.clear(); open = false;
    }
    void header(const std::string& h)
    {
        flush();
        if (h == "control") now = &control;
        else if (h == "global") { global.clear(); master.clear(); group.clear(); now = &global; }
        else if (h == "master") { master.clear(); group.clear(); now = &master; }
        else if (h == "group") { group.clear(); now = &group; }
        else if (h == "region") { region.clear(); open = true; now = &region; }
        else now = &skipped;                                // curve, effect, midi, ...
    }
    static bool word(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '#'; }
    void line(const std::string& s)
    {
        size_t i = 0;
        while (i < s.size())
        {
            if (s[i] == ' ' || s[i] == '\t') { ++i; continue; }
            if (s[i] == '<')
            {
                const size_t e = s.find('>', i);
                if (e == std::string::npos) return;
                header(lower(s.substr(i + 1, e - i - 1))); i = e + 1; continue;
            }
            const size_t eq = s.find('=', i);
            if (eq == std::string::npos) return;
            const std::string key = lower(s.substr(i, eq - i));
            // the value goes on until the next "word=" or header: names of samples have spaces in them
            size_t end = s.size(); 
            for (size_t p = eq + 1; p < s.size(); ++p)
            {
                if (s[p] == '<') { end = p; break; }
                if ((s[p] == ' ' || s[p] == '\t') && p + 1 < s.size())
                {
                    size_t q = p + 1; while (q < s.size() && word(s[q])) ++q;
                    if (q > p + 1 && q < s.size() && s[q] == '=') { end = p; break; }
                }
            }
            std::string v = s.substr(eq + 1, end - eq - 1);
            while (!v.empty() && (v.back() == ' ' || v.back() == '\t')) v.pop_back();
            (*now)[key.substr(key.find_last_of(" \t") + 1)] = v;
            i = end;
        }
    }
    void text(std::string t, int depth)
    {
        for (size_t a; (a = t.find("/*")) != std::string::npos; ) { const size_t b = t.find("*/", a + 2); t.replace(a, b == std::string::npos ? std::string::npos : b + 2 - a, " "); }
        if (t.compare(0, 3, "\xEF\xBB\xBF") == 0) t.erase(0, 3);
        for (size_t at = 0; at < t.size(); )
        {
            const size_t e = std::min(t.find_first_of("\r\n", at), t.size());
            std::string s = t.substr(at, e - at); at = e + 1;
            const size_t c = s.find("//"); if (c != std::string::npos) s.erase(c);
            const size_t f = s.find_first_not_of(" \t");
            if (f == std::string::npos) continue;
            if (s.compare(f, 7, "#define") == 0)
            {
                char k[256] = "", v[1024] = "";
                if (std::sscanf(s.c_str() + f + 7, " %255s %1023s", k, v) >= 1 && k[0] == '$' && k[1]) defines[k] = v;
                continue;
            }
            for (int guard = 0; guard < 64 && s.find('$') != std::string::npos; ++guard)
            {   // the longest name that fits wins
                bool any = false;
                for (auto d = defines.rbegin(); d != defines.rend(); ++d) { const size_t p = s.find(d->first); if (p != std::string::npos) { s.replace(p, d->first.size(), d->second); any = true; break; } }
                if (!any) break;
            }
            if (s.compare(f, 8, "#include") == 0)
            {
                const size_t a = s.find('"'), b = a == std::string::npos ? a : s.find('"', a + 1);
                std::string more, name = b == std::string::npos ? "" : s.substr(a + 1, b - a - 1);
                std::replace(name.begin(), name.end(), '\\', '/');
                if (depth < 10 && !name.empty() && files.read(root + name, more, size_t(1) << 24)) text(more, depth + 1);
                continue;
            }
            line(s);
        }
    }
};

static bool number(const Ops& o, const char* k, double& v)
{
    const auto i = o.find(k);
    if (i == o.end()) return false;
    char* e; const double x = std::strtod(i->second.c_str(), &e);
    if (e == i->second.c_str() || !std::isfinite(x)) return false;
    v = std::clamp(x, -1e9, 1e9); return true;
}
static int whole(const Ops& o, const char* k, int d) { double v; return number(o, k, v) ? int(v) : d; }
static double real(const Ops& o, const char* k, double d) { double v; return number(o, k, v) ? v : d; }
static int key(const Ops& o, const char* k, int d, int shift)       // a number or a name: c4 = 60
{
    double v;
    if (number(o, k, v)) return v < 0 ? -1 : int(v) + shift;
    const auto i = o.find(k);
    if (i == o.end() || i->second.empty()) return d;
    const std::string s = lower(i->second);
    static const int semis[] = { 9, 11, 0, 2, 4, 5, 7 };
    if (s[0] < 'a' || s[0] > 'g') return d;
    size_t p = 1; int n = semis[s[0] - 'a'];
    if (p < s.size() && s[p] == '#') { ++n; ++p; } else if (p < s.size() && s[p] == 'b') { --n; ++p; }
    if (p >= s.size()) return d;
    return n + 12 * (std::atoi(s.c_str() + p) + 1) + shift;
}
static float gainOf(double db) { return float(std::pow(10.0, std::clamp(db, -144.0, 24.0) / 20.0)); }

static bool wantsOtherControls(const Ops& o)       // regions for a controller's position that isn't the one at the start
{
    for (const auto& kv : o)
    {
        const std::string& k = kv.first;
        if (k.compare(0, 7, "on_locc") == 0 || k.compare(0, 7, "on_hicc") == 0) return true;
        if (k.compare(0, 4, "locc") && k.compare(0, 4, "hicc")) continue;
        double at = k.substr(4) == "7" ? 100 : k.substr(4) == "11" ? 127 : 0; number(o, ("set_cc" + k.substr(4)).c_str(), at);
        const double limit = std::atof(kv.second.c_str());
        if (k[0] == 'l' ? at < limit : at > limit) return true;
    }
    return false;
}

uint64_t sfzStamp(const std::string& path) { Entry e; return statFile(systemPath(path), e) ? uint64_t(e.time) * 1000003u + e.size + 1 : 0; }

std::unique_ptr<SfzInstrument> loadSfz(const std::string& asGiven, const std::atomic<bool>& stop)
{
    std::unique_ptr<SfzInstrument> in(new SfzInstrument);
    const std::string path = systemPath(asGiven);
    size_t budget = kMaxFrames;
    Files files(copyOf(path));
    if (ending(path) != ".sfz")                             // one audio file, on every key
    {
        in->wanted = 1;
        std::unique_ptr<SfzSample> s = readSample(files, path, budget);
        in->opened = !files.used.empty();
        if (!s) return in;
        SfzRegion r; r.s = s.get(); r.center = s->root > 0 ? s->root : 60; r.end = int(s->x.size());
        if (s->loopStart >= 0 && s->loopEnd <= r.end && s->loopEnd - s->loopStart >= 4) { r.loop = kSfzLoopOn; r.loopStart = s->loopStart; r.loopEnd = s->loopEnd; }
        in->regions.push_back(r); in->samples.push_back(std::move(s));
        in->fromCopy = files.fromCopy; in->kept = files.keep(stop);
        return in;
    }
    std::string text; Parser p(files);
    if (!files.read(path, text, size_t(1) << 26)) return in;
    in->opened = true;
    p.root = path.substr(0, path.rfind('/') + 1);
    p.text(text, 0); p.flush();
    std::map<std::string, const SfzSample*> have;
    for (const Ops& o : p.regions)
    {
        if (stop) return nullptr;
        const auto smp = o.find("sample");
        if (smp == o.end() || smp->second.empty() || smp->second[0] == '*') continue;      // *silence, *sine: made by the player
        const auto trig = o.find("trigger");
        if (trig != o.end() && trig->second != "attack" && trig->second != "first") continue;
        const int shift = whole(o, "control_note_offset", 0) + 12 * whole(o, "control_octave_offset", 0);
        SfzRegion r;
        const int one = key(o, "key", -2, shift);
        r.loKey = key(o, "lokey", one >= -1 ? one : 0, shift); r.hiKey = key(o, "hikey", one >= -1 ? one : 127, shift);
        r.loVel = whole(o, "lovel", 0); r.hiVel = whole(o, "hivel", 127);
        const int swLo = key(o, "sw_lokey", -1, shift), swHi = key(o, "sw_hikey", -1, shift);
        r.swLast = key(o, "sw_last", -1, shift);
        if (r.swLast >= 0 && swLo >= 0 && swHi >= swLo) { in->swLo = in->swLo < 0 ? swLo : std::min(in->swLo, swLo); in->swHi = std::max(in->swHi, swHi); }
        else if (r.swLast >= 0) { in->swLo = in->swLo < 0 ? r.swLast : std::min(in->swLo, r.swLast); in->swHi = std::max(in->swHi, r.swLast); }
        const int def = key(o, "sw_default", -1, shift); if (def >= 0 && in->swDefault < 0) in->swDefault = def;
        if (r.hiKey < 0 || r.hiKey < r.loKey || wantsOtherControls(o)) continue;

        const auto dir = o.find("control_default_path");
        std::string file = (dir == o.end() ? "" : dir->second) + smp->second;
        std::replace(file.begin(), file.end(), '\\', '/');
        const bool whole_ = file[0] == '/' || (file.size() > 2 && file[1] == ':');
        const std::string full = whole_ ? file : p.root + file;
        auto h = have.find(full);
        if (h == have.end())
        {
            ++in->wanted;
            std::unique_ptr<SfzSample> s = readSample(files, full, budget);
            h = have.emplace(full, s.get()).first;
            if (s) in->samples.push_back(std::move(s));
        }
        if (!h->second) continue;
        const SfzSample& s = *h->second; r.s = &s;
        const int n = int(s.x.size());
        const auto kc = o.find("pitch_keycenter");
        r.center = kc != o.end() && lower(kc->second) == "sample" ? (s.root > 0 ? s.root : 60) : key(o, "pitch_keycenter", one >= 0 ? one : 60, shift);
        r.keytrack = real(o, "pitch_keytrack", 100) * 0.01;
        r.semis = real(o, "tune", real(o, "pitch", 0)) * 0.01 + real(o, "transpose", 0);
        r.gain = gainOf(real(o, "volume", real(o, "gain", 0)) + real(o, "group_volume", 0) + real(o, "master_volume", 0) + real(o, "global_volume", 0)) * float(std::clamp(real(o, "amplitude", 100), 0.0, 1000.0) * 0.01);
        r.offset = std::clamp(whole(o, "offset", 0), 0, n - 1);
        const int last = whole(o, "end", n - 1);
        if (last < 0) continue;                             // end=-1: a region that is turned off
        r.end = std::clamp(last + 1, r.offset + 1, n);
        r.loopStart = whole(o, "loop_start", whole(o, "loopstart", s.loopStart >= 0 ? s.loopStart : 0));
        const int le = whole(o, "loop_end", whole(o, "loopend", -1));
        r.loopEnd = le >= 0 ? le + 1 : s.loopEnd > 0 ? s.loopEnd : r.end;
        auto lm = o.find("loop_mode"); if (lm == o.end()) lm = o.find("loopmode");
        const std::string mode = lm == o.end() ? "" : lower(lm->second);
        r.loop = mode == "one_shot" ? kSfzOneShot : mode == "loop_continuous" ? kSfzLoopOn : mode == "loop_sustain" ? kSfzLoopSustain : mode == "no_loop" || s.loopStart < 0 ? kSfzNoLoop : kSfzLoopOn;
        r.loopStart = std::clamp(r.loopStart, 0, n); r.loopEnd = std::clamp(r.loopEnd, 0, n);
        if (r.loopEnd - r.loopStart < 4) r.loop = kSfzNoLoop;
        else if (r.loop >= kSfzLoopOn) r.end = std::max(r.end, r.loopEnd);
        r.seqLength = std::clamp(whole(o, "seq_length", 1), 1, 1000); r.seqPosition = std::clamp(whole(o, "seq_position", 1), 1, r.seqLength);
        r.loRand = float(real(o, "lorand", 0)); r.hiRand = float(real(o, "hirand", 1));
        r.xfin[0][0] = key(o, "xfin_lokey", 0, shift); r.xfin[0][1] = key(o, "xfin_hikey", 0, shift); r.xfout[0][0] = key(o, "xfout_lokey", 127, shift); r.xfout[0][1] = key(o, "xfout_hikey", 127, shift);
        r.xfin[1][0] = whole(o, "xfin_lovel", 0); r.xfin[1][1] = whole(o, "xfin_hivel", 0); r.xfout[1][0] = whole(o, "xfout_lovel", 127); r.xfout[1][1] = whole(o, "xfout_hivel", 127);
        in->regions.push_back(r);
    }
    if (!in->regions.empty()) { in->fromCopy = files.fromCopy; in->kept = files.keep(stop); }
    return in;
}

} // namespace mono
