// Zombie Cafe on the route B host: the original libZombieCafeAndroid.so (the user's own copy, read from
// original/) runs through Dynarmic; this file is the game's Java half: the CC_Android stand-ins and the
// calls a phone's GLSurfaceView makes (CreateGame, resize, render each frame, touches, dialog answers).
//
//   zc_host <game folder> [--frames N] [--shots f,f] [--taps "f:x,y;..."] [--name run] [--window]
//           [--keys "f:F11;..."] [--spawn F,K,N[,B]] [--chunk 600] [--play] [--trace F]   (F: write every import call of that frame's render)
//
// Writes build/host/<name>.json (per-frame timings and draw counts) and PNG screenshots. Silent: sounds are
// recorded, never played. The window opens on the second monitor when there is one.
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <map>
#include <set>
#include <sstream>
#include <thread>

#include "gles.h"
#include "javavm.h"
#include "md5.h"
#include "audio.h"
#include "zc_quit.h"
#include "zc_options.h"
#include "zc_page.h"
#include <deque>
#include "machine.h"
#include "remote.h"

#ifdef __APPLE__
#include <mach-o/dyld.h>                                 // _NSGetExecutablePath: where the app's program is
#endif
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>                                     // GetModuleFileNameA; WinMain for the windowed app
#include <direct.h>
#define MKDIR(p) _mkdir(p)
#else
#include <sys/stat.h>
#define MKDIR(p) mkdir(p, 0755)
#endif

using namespace rb;
using Clock = std::chrono::steady_clock;
// The player's own folder on a PC: Windows %APPDATA%, macOS ~/Library/Application Support, else $XDG_DATA_HOME or
// ~/.local/share; then "Zombie Cafe Remaster"
static std::string user_folder() {
    auto env = [](const char* k) { const char* v = std::getenv(k); return std::string(v ? v : ""); };
#if defined(_WIN32)
    std::string base = env("APPDATA");
#elif defined(__APPLE__)
    std::string base = env("HOME").empty() ? "" : env("HOME") + "/Library/Application Support";
#else
    std::string base = !env("XDG_DATA_HOME").empty() ? env("XDG_DATA_HOME") : env("HOME").empty() ? "" : env("HOME") + "/.local/share";
#endif
    return base.empty() ? "." : base + "/Zombie Cafe Remaster";
}

static const std::string PKG = "com/capcom/zombiecafeandroid/CC_Android.";
static const std::string J = "Java_com_capcom_zombiecafeandroid_";

static std::vector<u8> slurp(const std::string& p) {
    std::ifstream f(p, std::ios::binary);
    if (!f) throw Error("cannot read " + p);
    return {std::istreambuf_iterator<char>(f), {}};
}

struct Args {
    std::string game, name = "run";
    int frames = 600, chunk = 600, trace = -1;
    std::set<int> shots;
    std::vector<std::string> peek;   // symbols whose first bytes are printed at the end (game constants)
    std::map<int, std::vector<std::pair<float, float>>> taps;
    struct Drag { float x0, y0, x1, y1; int frames; };
    std::map<int, Drag> drags;
    std::map<int, std::vector<std::string>> keys;   // --keys "f:F11;f:M;...": keys pressed at these frames (names: Window::keys)
    std::map<int, std::vector<std::string>> calls;
    std::set<int> back;                     // --back f,f: press Back at these frames              // --drag "f:x0,y0,x1,y1,n;...": press at f, move over n frames, release
    bool window = true, play = false, busy = false, real_clock = false;
    bool pace = false;
    bool named = false;                     // --name given: a test run, which writes its JSON even with --play
    bool second_monitor = false;
    bool hint = false;                      // --hint: paced runs report each frame's work time (not yet shown to help)
    double hint_ms = 16.667;                // its target            // --second-monitor: a --play window on the second monitor (tests)                      // --pace: 60 frames a second as in play, but a test run (fixed length)
    std::string hd_dir, dump_textures; int hd_room = -1;     // --hd-room MB: as if the app might take this much for HD pictures (a phone's limit)
    bool cover = false, remote = false;     // --cover: which functions, animations and sounds ran; --remote: remote.h
    std::string record;                     // --record-sound F.wav: the mix goes to a file instead of a device
    std::vector<std::string> count;
    std::string save_dir;                   // --save-dir D: keep saves there (across runs). Default: with --play the
                                            // player's own folder (user_dir/save), else a fresh folder per test run
    std::string user_dir;                   // --user-dir D (the phone passes its files folder); PC: see user_folder()
    int sound = 0;                       // 0 silent (null audio device), 1 audible (--sound), -1 none at all (--no-sound)
    bool pauses = false, fastmem = false;
    int calibrate = -1;
    double compile_us = 0;   // JIT compile cost per 4-byte word, when not calibrated in this run
    int spawn_from = -1, spawn_every = 30, spawn_max = 0, spawn_arg = 1, open_at = -1, tutorial_steps = 90;
    int w = 480, h = 320;
    int win_w = 0, win_h = 0;
    bool finish = false, no_fit = false;   // --finish: wait for the GPU each frame (its time lands in "swap"); --no-fit: draw 1:1            // --window-size: the window, when not the game's own size (PC)
};

static Args parse(int argc, char** argv) {
    Args a;
    if (argc < 2) throw Error("usage: zc_host <game folder> [options]");
    a.game = argv[1];
    for (int i = 2; i < argc; i++) {
        std::string k = argv[i];
        auto next = [&]() -> std::string { if (i + 1 >= argc) throw Error(k + " needs a value"); return argv[++i]; };
        if (k == "--frames") a.frames = std::stoi(next());
        else if (k == "--name") { a.name = next(); a.named = true; }
        else if (k == "--second-monitor") a.second_monitor = true;
        else if (k == "--hint") a.hint = true;               // report each paced frame's work to the system (frame_work_hint)
        else if (k == "--no-hint") a.hint = false;
        else if (k == "--hint-ms") a.hint_ms = std::stod(next());   // the work time the system aims each frame at
        else if (k == "--chunk") a.chunk = std::stoi(next());
        else if (k == "--trace") { std::string v = next(); a.trace = v == "all" ? -2 : std::stoi(v); }   // F, or all (the whole run)
        else if (k == "--play") a.play = a.real_clock = true;
        else if (k == "--real-clock") a.real_clock = true;
        else if (k == "--hd-room") a.hd_room = std::stoi(next());
        else if (k == "--pace") a.pace = true;
        else if (k == "--sound") a.sound = 1;
        else if (k == "--no-sound") a.sound = -1;
        else if (k == "--busy") a.busy = true;
        else if (k == "--pauses") a.pauses = true;          // time picture loading (entry/return probes) and JIT compile work
        else if (k == "--calibrate") a.calibrate = std::stoi(next());   // at frame F: drop all compiled code first
        else if (k == "--fastmem") a.fastmem = true;
        else if (k == "--compile-us") a.compile_us = std::stod(next());
        else if (k == "--save-dir") a.save_dir = next();
        else if (k == "--user-dir") a.user_dir = next();
        else if (k == "--count") { std::stringstream s(next()); std::string t; while (std::getline(s, t, ',')) a.count.push_back(t); }   // calls of these guest functions
        else if (k == "--peek") { std::stringstream s(next()); std::string t; while (std::getline(s, t, ',')) a.peek.push_back(t); }
        else if (k == "--open") a.open_at = std::stoi(next());   // at frame F: every tutorial step done, cafe door open
        else if (k == "--spawn") {   // F,K,N[,B]: from frame F, every K frames, up to N calls of GameStateCafe::spawnCustomer(B)
            std::string v = next(); std::sscanf(v.c_str(), "%d,%d,%d,%d", &a.spawn_from, &a.spawn_every, &a.spawn_max, &a.spawn_arg);
        }
        else if (k == "--shots") { std::stringstream s(next()); std::string t; while (std::getline(s, t, ',')) if (!t.empty()) a.shots.insert(std::stoi(t)); }
        else if (k == "--finish") a.finish = true;
        else if (k == "--no-fit") a.no_fit = true;
        else if (k == "--window-size") std::sscanf(next().c_str(), "%dx%d", &a.win_w, &a.win_h);
        else if (k == "--back") { std::stringstream s(next()); std::string t; while (std::getline(s, t, ',')) if (!t.empty()) a.back.insert(std::stoi(t)); }
        else if (k == "--keys") {
            std::stringstream s(next()); std::string t;
            while (std::getline(s, t, ';')) if (auto c = t.find(':'); c != std::string::npos) a.keys[std::stoi(t.substr(0, c))].push_back(t.substr(c + 1));
        }
        else if (k == "--cover") a.cover = true;
        else if (k == "--remote") a.remote = a.cover = true;
        else if (k == "--record-sound") a.record = next();
        else if (k == "--hd-dir") a.hd_dir = next();
        else if (k == "--dump-textures") a.dump_textures = next();
        else if (k == "--call") {   // tests: "f:symbol,arg,...;..." calls a game function before frame f ("cafe" = the open GameStateCafe)
            std::stringstream s(next()); std::string t;
            while (std::getline(s, t, ';')) if (auto c = t.find(':'); c != std::string::npos) a.calls[std::stoi(t.substr(0, c))].push_back(t.substr(c + 1));
        }
        else if (k == "--drag") {
            std::stringstream s(next()); std::string t;
            while (std::getline(s, t, ';')) { int f; Args::Drag d; if (std::sscanf(t.c_str(), "%d:%f,%f,%f,%f,%d", &f, &d.x0, &d.y0, &d.x1, &d.y1, &d.frames) == 6) a.drags[f] = d; }
        }
        else if (k == "--taps") {
            std::stringstream s(next()); std::string t;
            while (std::getline(s, t, ';')) {
                if (t.empty()) continue;
                int f; float x, y;
                if (std::sscanf(t.c_str(), "%d:%f,%f", &f, &x, &y) == 3) a.taps[f].push_back({x, y});
            }
        } else throw Error("unknown option " + k);
    }
    return a;
}

static long long skipped = 0;                             // tests: seconds the remote control let go by (Remote "clock")

// ---------------------------------------------------------------- the Java half: CC_Android stand-ins
struct Java {
    JavaVM& vm; Files& fs;
    std::map<std::string, i64> iprefs; std::map<std::string, std::string> sprefs;
    std::vector<std::vector<std::string>> dialogs;
    std::vector<std::string> sounds;
    int frame = 0;
    struct SoundEvent { int frame; std::string what; int id; std::string file; float vol; };
    std::vector<SoundEvent> events;                      // what should be heard, for the sound checks (--record-sound)
    std::map<std::string, std::string> options_read;
    int saves_written = 0;
    bool real_clock = false;                             // --play (or --real-clock): the computer's clock
    static std::tm local_now() {
        std::time_t n = std::time(nullptr); std::tm t{};
#if defined(_WIN32)
        localtime_s(&t, &n);
#else
        localtime_r(&n, &t);
#endif
        return t;
    }     // option key -> default the game passed (first read)
    // sound, as CC_Android and SoundManager do it (read from classes.dex): effects by number from the table that
    // ZombieCafeAndroid.addSounds builds (data/sounds.tsv), one player per effect, restarted when played again, at
    // most 8 alive (the oldest is stopped); music by id from assets/, looping, stopMusic only pauses.
    rb::Audio* audio = nullptr;
    bool sound_ready = false;                            // the game called initSound: its sound manager exists
    std::string root;                                    // the unpacked APK folder, for real file paths
    std::map<int, std::string> effect_files;
    std::map<int, int> effect_player; std::deque<int> effect_order;
    std::map<int, int> music_player; std::map<int, std::string> music_name;
    int facebook_calls = 0;
    // the web view over the Help screen's board: LaunchURL's page, and whether it shows (zc_page.h draws it)
    std::string page_url = "data/help_google.html"; bool page_shown = false; int page_loads = 1;
    std::vector<int> buys;                               // BuyStuff(product): the toxin shop's price buttons, for the driver
    std::vector<std::string> toasts;                     // ShowToast texts, for the driver to show
    void load_music(int id, std::string name) {
        // the Java: ".mp3" becomes ".ogg"; a ".wav" is read from assets/sounds/, anything else from assets/Music/
        if (auto k = name.find(".mp3"); k != std::string::npos) name.replace(k, 4, ".ogg");
        music_name[id] = name;
        std::string folder = name.find(".wav") != std::string::npos ? "sounds/" : "Music/";
        if (!audio) return;
        if (auto it = music_player.find(id); it != music_player.end()) { audio->close(it->second); music_player.erase(it); }
        std::string n = name; while (!n.empty() && n[0] == '/') n.erase(0, 1);
        int p = audio->open(root + "/assets/" + folder + n, true);
        if (p < 0) { sounds.push_back("music missing " + name); return; }
        audio->loop(p, true);
        music_player[id] = p;
    }
    void start_effect(int id, float vol) {
        if (!audio) { if (auto f = effect_files.find(id); f != effect_files.end()) events.push_back({frame, "effect", id, f->second, vol}); return; }   // asked for, not played
        auto it = effect_player.find(id);
        int p;
        if (it != effect_player.end()) {
            p = it->second; audio->pause(p); audio->rewind(p);
            effect_order.erase(std::find(effect_order.begin(), effect_order.end(), id));
        } else {
            auto f = effect_files.find(id);
            if (f == effect_files.end()) { sounds.push_back("effect without file " + std::to_string(id)); return; }
            if (effect_order.size() >= 8) {                  // SoundManager keeps 8 players: drop the oldest
                int old = effect_order.front(); effect_order.pop_front();
                audio->close(effect_player[old]); effect_player.erase(old);
            }
            p = audio->open(root + "/" + f->second, false);
            if (p < 0) { sounds.push_back("effect file failed " + f->second); return; }
            effect_player[id] = p;
        }
        effect_order.push_back(id);
        audio->loop(p, false); audio->volume(p, vol); audio->play(p);
        events.push_back({frame, "effect", id, effect_files[id], vol});
    }

    // CC_Android's file rule (read from classes.dex): a name containing one of these is the app's own saved file
    // (openFileInput, the files folder) and is never looked for in the APK; any other name is read from the APK's
    // assets only. Every write goes to the saved files.
    static bool is_saved(const std::string& n) {
        for (const char* k : {".smurfmap", ".smurfsmap", ".dat", ".jpg", ".caf", "2011", "2012", "2013", ".mkt", ".crmhvr"})
            if (n.find(k) != std::string::npos) return true;
        return false;
    }
    std::vector<u8>* asset(const std::string& p0, std::vector<u8>& buf) {
        std::string p = p0; while (!p.empty() && p[0] == '/') p.erase(0, 1);
        if (is_saved(p)) return fs.read(p, buf, Files::Saved) ? &buf : nullptr;
        if (fs.read(p, buf, Files::Packaged) || fs.read("assets/" + p, buf, Files::Packaged)) return &buf;
        return nullptr;
    }
    long long size(const std::string& p0) {
        std::string p = p0; while (!p.empty() && p[0] == '/') p.erase(0, 1);
        if (is_saved(p)) return fs.size(p, Files::Saved);
        long long n = fs.size(p, Files::Packaged); return n >= 0 ? n : fs.size("assets/" + p, Files::Packaged);
    }
    // SharedPreferences, kept in <save>/options.txt (one "key<TAB>i|s<TAB>value" a line) so options survive a restart
    std::string options_file;
    void save_options() {
        if (options_file.empty()) return;
        std::string t;
        for (auto& [k, v] : iprefs) t += k + "\ti\t" + std::to_string(v) + "\n";
        for (auto& [k, v] : sprefs) t += k + "\ts\t" + v + "\n";
        fs.write("options.txt", std::vector<u8>(t.begin(), t.end()));
    }
    void load_options() {
        std::vector<u8> b;
        if (!fs.read("options.txt", b, Files::Saved)) return;
        std::stringstream in(std::string(b.begin(), b.end())); std::string line;
        while (std::getline(in, line)) {
            auto t1 = line.find('\t'), t2 = line.find('\t', t1 + 1);
            if (t1 == std::string::npos || t2 == std::string::npos) continue;
            std::string k = line.substr(0, t1), v = line.substr(t2 + 1);
            if (line[t1 + 1] == 'i') iprefs[k] = std::stoll(v); else sprefs[k] = v;
        }
    }
    void install() {
        auto& M = vm.methods;
        auto S = [this](JArg a) { return vm.text(a.h); };
        // files: the game's own data files (assets) and its saves (in memory, plus build/host/<name>_save when set)
        M[PKG + "fromNative_doesFileExist"] = [this, S](JavaVM&, std::vector<JArg>& a) { return JavaVM::I(size(S(a[0])) >= 0); };
        M[PKG + "fromNative_fileGetSize"] = [this, S](JavaVM&, std::vector<JArg>& a) { return JavaVM::I(size(S(a[0]))); };
        M[PKG + "fromNative_fileRead"] = [this, S](JavaVM& v, std::vector<JArg>& a) {
            std::vector<u8> b; if (!asset(S(a[0]), b)) return JArg{}; return v.B(std::move(b));
        };
        M[PKG + "fromNative_fileWrite"] = [this, S](JavaVM& v, std::vector<JArg>& a) {
            // fileWrite(name, at, length, bytes): openFileOutput(name, MODE_PRIVATE) empties the file, the channel moves
            // to `at`, then the first `length` bytes are written: `at` zero bytes, then the data
            auto o = v.obj(a[3].h);
            size_t at = size_t(std::max<i64>(0, a[1].i)), n = o ? std::min<size_t>(o->bytes.size(), size_t(std::max<i64>(0, a[2].i))) : 0;
            std::vector<u8> data(at, 0);
            if (n) data.insert(data.end(), o->bytes.begin(), o->bytes.begin() + n);
            fs.write(S(a[0]), data);
            saves_written++;
            return JavaVM::I(1);
        };
        M[PKG + "fromNative_fileDelete"] = [this, S](JavaVM&, std::vector<JArg>& a) { fs.remove(S(a[0])); return JavaVM::I(1); };
        M[PKG + "fromNative_fileRename"] = [this, S](JavaVM&, std::vector<JArg>& a) {
            std::vector<u8> b; if (fs.read(S(a[0]), b, Files::Saved)) { fs.write(S(a[1]), b); fs.remove(S(a[0])); } return JavaVM::I(1);
        };
        // options (SharedPreferences)
        M[PKG + "fromNative_CCOptionsInit"] = [](JavaVM&, std::vector<JArg>&) { return JArg{}; };
        for (auto n : {"Int", "Bool", "UInt", "UInt64"}) {
            M[PKG + "fromNative_CCOptionsGet" + n] = [this, S](JavaVM&, std::vector<JArg>& a) {
                options_read.emplace(S(a[0]), std::to_string(a[1].i));
                auto it = iprefs.find(S(a[0])); return JavaVM::I(it == iprefs.end() ? a[1].i : it->second);
            };
            M[PKG + "fromNative_CCOptionsSet" + n] = [this, S](JavaVM&, std::vector<JArg>& a) { iprefs[S(a[0])] = a[1].i; save_options(); return JArg{}; };
        }
        M[PKG + "fromNative_CCOptionsGetFloat"] = [this, S](JavaVM&, std::vector<JArg>& a) {
            options_read.emplace(S(a[0]), std::to_string(a[1].d));
            auto it = iprefs.find(S(a[0])); double d; if (it == iprefs.end()) return JavaVM::F(a[1].d);
            std::memcpy(&d, &it->second, 8); return JavaVM::F(d);
        };
        M[PKG + "fromNative_CCOptionsSetFloat"] = [this, S](JavaVM&, std::vector<JArg>& a) {
            i64 v; std::memcpy(&v, &a[1].d, 8); iprefs[S(a[0])] = v; save_options(); return JArg{};
        };
        M[PKG + "fromNative_CCOptionsSetString"] = [this, S](JavaVM&, std::vector<JArg>& a) { sprefs[S(a[0])] = S(a[1]); save_options(); return JArg{}; };
        M[PKG + "fromNative_CCOptionsGetString"] = [this, S](JavaVM& v, std::vector<JArg>& a) {
            auto it = sprefs.find(S(a[0])); if (it == sprefs.end() && !a[1].h) return JArg{};
            return text_bytes(v, it == sprefs.end() ? S(a[1]) : it->second);
        };
        // time: as the spike answered (a fixed day), so runs repeat
        // seconds since 1970: fixed (repeatable runs); open with the clock question (RECON.md section 9)
        // The clock (owner, 2026-12-22: the real clock, as the original). Real play reads the computer's clock; test
        // runs keep the fixed values below so they repeat exactly. As the Java (classes.dex):
        //   CCSecondsSince1970 = System.currentTimeMillis() / 1000
        //   GetDate(k) = Calendar field k: 0 year, 1 month (1-12), 2 day, 3 hour (0-23), 4 minute, 5 second; else 99
        //   GetDateString(k) = now as "yyyy-MM-dd HH:mm:ss" (k is only logged), local time
        M[PKG + "fromNative_CCSecondsSince1970"] = [this](JavaVM&, std::vector<JArg>&) {
            return JavaVM::I(real_clock ? i64(std::time(nullptr)) : 1734800000 + skipped);
        };
        M[PKG + "fromNative_GetDate"] = [this](JavaVM&, std::vector<JArg>& a) {
            if (!real_clock) return JavaVM::I(0);
            std::tm t = local_now();
            switch (a[0].i) {
            case 0: return JavaVM::I(t.tm_year + 1900); case 1: return JavaVM::I(t.tm_mon + 1);
            case 2: return JavaVM::I(t.tm_mday);         case 3: return JavaVM::I(t.tm_hour);
            case 4: return JavaVM::I(t.tm_min);          case 5: return JavaVM::I(t.tm_sec);
            default: return JavaVM::I(99);
            }
        };
        M[PKG + "fromNative_GetDateString"] = [this](JavaVM& v, std::vector<JArg>&) {
            if (!real_clock) return text_bytes(v, "2026-12-21");
            std::tm t = local_now(); char b[32]; std::strftime(b, sizeof b, "%Y-%m-%d %H:%M:%S", &t);
            return text_bytes(v, b);
        };
        // ZombieCafeAndroid.md5Data / md5String: MessageDigest("MD5"), lowercase hex text, returned as its bytes
        M[PKG + "fromNative_MD5Data"] = [this](JavaVM& v, std::vector<JArg>& a) {
            auto o = v.obj(a[0].h);
            size_t n = o ? std::min<size_t>(o->bytes.size(), size_t(std::max<i64>(0, a[1].i))) : 0;
            std::string h = rb::md5_hex(o ? o->bytes.data() : nullptr, n);
            return v.B(std::vector<u8>(h.begin(), h.end()));            // String.getBytes(): no trailing zero
        };
        M[PKG + "fromNative_MD5String"] = [this, S](JavaVM& v, std::vector<JArg>& a) {
            std::string t = S(a[0]);
            std::string h = rb::md5_hex(t.data(), t.size());
            return v.B(std::vector<u8>(h.begin(), h.end()));
        };
        // device
        for (auto n : {"GetGraphicSet", "GetAndroidDevice", "IsAmazon", "IsKindle", "IsConnected", "Connected", "LoggedIn",
                       })
            M[PKG + "fromNative_" + n] = [](JavaVM&, std::vector<JArg>&) { return JavaVM::I(0); };
        M[PKG + "fromNative_GetDeviceID"] = [this](JavaVM& v, std::vector<JArg>&) { return text_bytes(v, "0000000000000000"); };
        M[PKG + "fromNative_GetAndroidID"] = [this](JavaVM& v, std::vector<JArg>&) { return text_bytes(v, "0000000000000000"); };
        M[PKG + "fromNative_GetProductID"] = [this](JavaVM& v, std::vector<JArg>&) { return text_bytes(v, "zombiecafe"); };
        M[PKG + "fromNative_GetCountryCode"] = [this](JavaVM& v, std::vector<JArg>&) { return text_bytes(v, "US"); };
        // sound (see the Java struct's sound part); every call is also logged
        for (auto n : {"showDialog", "freeDialog", "UpdateWidget", "ProgressBar"})
            M[PKG + "fromNative_" + n] = [](JavaVM&, std::vector<JArg>&) { return JavaVM::I(1); };
        // these four do nothing in the Java and return true (isEffectPlaying too: the game is told an effect plays)
        for (auto n : {"loadEffect", "unloadEffect", "stopEffect", "isEffectPlaying"})
            M[PKG + "fromNative_" + n] = [this, n](JavaVM&, std::vector<JArg>& a) {
                if (std::string(n) == "loadEffect") sounds.push_back("load " + std::to_string(a[0].i));
                return JavaVM::I(1);
            };
        M[PKG + "fromNative_initSound"] = [this](JavaVM&, std::vector<JArg>&) { sound_ready = true; return JavaVM::I(1); };
        M[PKG + "fromNative_SoundsLoaded"] = [](JavaVM&, std::vector<JArg>&) { return JavaVM::I(1); };
        M[PKG + "fromNative_startEffect"] = [this](JavaVM&, std::vector<JArg>& a) {
            sounds.push_back("play " + std::to_string(a[0].i));
            start_effect(int(a[0].i), float(a[1].d));
            return JavaVM::I(1);
        };
        M[PKG + "fromNative_setEffectVolume"] = [this](JavaVM&, std::vector<JArg>& a) {
            sounds.push_back("effect volume " + std::to_string(a[0].i) + " " + std::to_string(a[1].d));
            if (auto it = effect_player.find(int(a[0].i)); audio && it != effect_player.end()) audio->volume(it->second, float(a[1].d));
            return JavaVM::I(1);
        };
        M[PKG + "fromNative_loadMusic"] = [this, S](JavaVM&, std::vector<JArg>& a) {
            sounds.push_back("music " + S(a[1])); load_music(int(a[0].i), S(a[1])); return JavaVM::I(1);
        };
        M[PKG + "fromNative_startMusic"] = [this](JavaVM&, std::vector<JArg>& a) {
            int id = int(a[0].i);
            sounds.push_back("start music " + std::to_string(id));
            // the Java: when that music is not loaded, fromNative_loadMusic(0, "Zombie Theme V1.ogg")
            if (audio && !music_player.count(id)) load_music(id, music_name.count(id) ? music_name[id] : "Zombie Theme V1.ogg");
            if (auto it = music_player.find(id); audio && it != music_player.end() && !audio->playing(it->second)) {
                audio->play(it->second); events.push_back({frame, "music", id, music_name[id], 1});
            }
            return JavaVM::I(1);
        };
        M[PKG + "fromNative_stopMusic"] = [this](JavaVM&, std::vector<JArg>& a) {
            if (auto it = music_player.find(int(a[0].i)); audio && it != music_player.end()) { if (audio->playing(it->second)) events.push_back({frame, "music stop", int(a[0].i), "", 0}); audio->pause(it->second); }
            return JavaVM::I(1);
        };
        M[PKG + "fromNative_setMusicVolume"] = [this](JavaVM&, std::vector<JArg>& a) {
            sounds.push_back("music volume " + std::to_string(a[0].i) + " " + std::to_string(a[1].d));
            events.push_back({frame, "music volume", int(a[0].i), "", float(a[1].d)});
            if (auto it = music_player.find(int(a[0].i)); audio && it != music_player.end()) audio->volume(it->second, float(a[1].d));
            return JavaVM::I(1);
        };
        M[PKG + "fromNative_setMusicLoop"] = [](JavaVM&, std::vector<JArg>&) { return JavaVM::I(1); };   // Java only logs
        M[PKG + "fromNative_isMusicPlaying"] = [this](JavaVM&, std::vector<JArg>& a) {
            auto it = music_player.find(int(a[0].i));
            return JavaVM::I(audio && it != music_player.end() && audio->playing(it->second));
        };
        M[PKG + "fromNative_unloadMusic"] = [this](JavaVM&, std::vector<JArg>& a) {
            if (auto it = music_player.find(int(a[0].i)); audio && it != music_player.end()) { audio->close(it->second); music_player.erase(it); }
            return JavaVM::I(1);
        };
        M[PKG + "fromNative_freeSound"] = [this](JavaVM&, std::vector<JArg>&) {
            if (audio) audio->close_all();
            effect_player.clear(); effect_order.clear(); music_player.clear();
            return JavaVM::I(1);
        };
        // the web view (classes.dex): LaunchURL loads file:///android_asset/<name> into it, Show/HideWebView; hiding
        // scrolls it back to the top. LaunchURL2 opens the phone's browser: nothing here (the sites are gone, no network)
        M[PKG + "fromNative_LaunchURL"] = [this, S](JavaVM&, std::vector<JArg>& a) { page_url = S(a[0]); page_loads++; return JArg{}; };
        M[PKG + "fromNative_ShowWebView"] = [this](JavaVM&, std::vector<JArg>&) { page_shown = true; return JArg{}; };
        M[PKG + "fromNative_HideWebView"] = [this](JavaVM&, std::vector<JArg>&) { page_shown = false; page_loads++; return JArg{}; };
        M[PKG + "fromNative_Facebook2"] = [this](JavaVM&, std::vector<JArg>&) {      // Share, Invite Friends, the options' button
            if (facebook_calls++) toasts.push_back("Facebook is not part of this version");      // the first is the game's own, at start
            return JArg{}; };
        M[PKG + "fromNative_LaunchURL2"] = [this, S](JavaVM&, std::vector<JArg>& a) { std::printf("web site not opened: %s\n", S(a[0]).c_str()); toasts.push_back("This web site is gone"); return JArg{}; };
        M[PKG + "fromNative_BuyStuff"] = [this](JavaVM&, std::vector<JArg>& a) { buys.push_back(int(a[0].i)); return JArg{}; };
        M[PKG + "fromNative_ShowToast"] = [this, S](JavaVM&, std::vector<JArg>& a) { toasts.push_back(S(a[0])); return JArg{}; };
        // dialogs: remembered; the driver answers the first button next frame
        M[PKG + "fromNative_initDialog"] = [this, S](JavaVM&, std::vector<JArg>& a) {
            std::vector<std::string> d = {std::to_string(a[0].i)};
            for (size_t i = 1; i < a.size(); i++) d.push_back(S(a[i]));
            dialogs.push_back(d); return JArg{};
        };
        M[PKG + "fromNative_initDialogNoCallBack"] = [this, S](JavaVM&, std::vector<JArg>& a) {
            std::vector<std::string> d = {"nocallback"};
            for (size_t i = 1; i < a.size(); i++) d.push_back(S(a[i]));
            dialogs.push_back(d); return JArg{};
        };
    }
    // a Java byte[] holding text plus its NUL, readable both as a String and as an array
    static JArg text_bytes(JavaVM& v, const std::string& s) {
        auto o = std::make_shared<JObj>(); o->kind = JObj::Bytes; o->s = s; o->bytes.assign(s.begin(), s.end()); o->bytes.push_back(0);
        JArg r; r.h = v.ref(o); return r;
    }
};

static std::string jstr(const std::string& s) {
    std::string o = "\"";
    for (char c : s) { if (c == '"' || c == '\\') o += '\\'; if (u8(c) >= 32) o += c; }
    return o + "\"";
}

static double pct(std::vector<double> v, double p) {
    if (v.empty()) return 0;
    std::sort(v.begin(), v.end());
    return v[std::min(v.size() - 1, size_t(p * (v.size() - 1) + 0.5))];
}

// The folder of this program: the game's files sit beside it in an installed app.
static std::string exe_dir(const char* argv0) {
#if defined(_WIN32)
    char p[1024]; DWORD n = GetModuleFileNameA(nullptr, p, sizeof p);
    std::string s(p, n);
#elif defined(__APPLE__)
    char p[4096]; uint32_t n = sizeof p;
    std::string s = _NSGetExecutablePath(p, &n) == 0 ? std::string(p) : std::string(argv0 ? argv0 : ".");
#else
    std::string s = argv0 ? argv0 : ".";
#endif
    auto k = s.find_last_of("/\\");
    std::string dir = k == std::string::npos ? "." : s.substr(0, k);
    // a Mac app keeps the program in Zombie Cafe.app/Contents/MacOS and its files in Contents/Resources
    const std::string mac = "/Contents/MacOS";
    if (dir.size() > mac.size() && dir.compare(dir.size() - mac.size(), mac.size(), mac) == 0)
        return dir.substr(0, dir.size() - mac.size()) + "/Contents/Resources";
    return dir;
}

static const int RESTART = 77;                            // zc_run's answer when another save slot was picked

static int zc_run(int argc, char** argv, bool restarted) {
    try {
        // no options: the installed app, playing from its own folder
        std::string self = exe_dir(argc > 0 ? argv[0] : nullptr);
        std::vector<char*> app_argv;
        std::string play_flag = "--play", sound_flag = "--sound";   // a player hears the game (tests stay silent)
        if (argc < 2) {
            app_argv = {argv[0], self.data(), play_flag.data(), sound_flag.data()}; argc = 4; argv = app_argv.data();
#if defined(__APPLE__)
            // started from Finder: nobody reads the terminal, so the log goes to the player's folder (as on Windows)
            std::string dir = user_folder();
            std::error_code ec; std::filesystem::create_directories(dir, ec);
            std::freopen((dir + "/log.txt").c_str(), "w", stdout);
            std::freopen((dir + "/log.txt").c_str(), "a", stderr);
            std::setvbuf(stdout, nullptr, _IONBF, 0);
#endif
        }
        Args a = parse(argc, argv);
        if (restarted) { a.keys.clear(); a.back.clear(); }   // a test's keys count for the first start only
        bool player = a.play && !a.named;                 // a player's run: no test files in the game's folder
        std::string G = a.game, out = G + "/build/host";
        if (!player || !a.shots.empty()) { MKDIR((G + "/build").c_str()); MKDIR(out.c_str()); }
        auto t0 = Clock::now();
        Machine m;
        m.fastmem = a.fastmem;
        m.clock_us = 1356998400LL * 1000000;            // the oracle's FakeClock start (2013-01-01), as the spike
        auto& fs = files(m);
        std::string assets = G + "/original/unpacked/assets", raw = G + "/original/unpacked/res/raw";
        fs.roots = {{"assets/", assets}, {"", assets}, {"res/raw/", raw}};
        if (a.trace == -2) m.trace = std::fopen((G + "/build/host/" + a.name + "_trace.txt").c_str(), "w");
        install_libc(m);
        install_zlib(m);
        JavaVM vm(m);
        Java java{vm, fs};
        java.install();
        java.root = G + "/original/unpacked";
        java.real_clock = a.real_clock;
        if (a.real_clock)       // libc's time() and gettimeofday() follow the computer's clock too
            m.clock_us = std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::system_clock::now().time_since_epoch()).count();
        PcOptions pc; std::string pc_file; std::vector<std::string> slot_dirs;
        {   // the app's saved files: a folder that outlives the run (tests: a new one each run unless --save-dir)
            namespace sfs = std::filesystem;
            bool fresh = a.save_dir.empty() && !a.play;           // a test run: its own empty folder, never the player's
            std::string sd = !a.save_dir.empty() ? a.save_dir
                           : a.play ? (a.user_dir.empty() ? user_folder() : a.user_dir) + "/save"
                           : out + "/" + a.name + "_save";
            std::error_code ec;
            if (fresh && !restarted) for (const char* x : {"", "_2", "_3"}) sfs::remove_all(sd + x, ec);
            sfs::create_directories(sd, ec);
            pc_file = sd + "/pc_options.txt";
            slot_dirs = {sd, sd + "_2", sd + "_3"};      // the first slot is the folder used before there were slots
#ifndef RB_PHONE
            pc.load(pc_file);                            // none kept (every test run by default): the defaults
            sd = slot_dirs[size_t(pc.slot - 1)];
            sfs::create_directories(sd, ec);
#endif
            fs.save_dir = sd;
            java.options_file = "options.txt";
            java.load_options();
            std::printf("saves: %s (%zu options kept)\n", sd.c_str(), java.iprefs.size() + java.sprefs.size());
        }
        {   // the effect table (tools/sound_map.py writes it from the game's own Java)
            std::ifstream t(G + "/data/sounds.tsv");
            if (!t) { t.clear(); t.open(G + "/sounds.tsv"); }    // the phone: a data/ folder made over adb is not readable by the app
            static const char* built_in =
#include "zc_sound_list.h"
                ;
            std::istringstream b(built_in);                      // no file (or a closed folder): the list built into the program
            std::istream& in = t ? static_cast<std::istream&>(t) : b;
            std::printf("sound list: %s\n", t ? "from the file" : *built_in ? "built in" : "missing, no sound effects");
            int i; std::string f;
            while (in >> i >> f) java.effect_files[i] = f;
        }
        rb::Audio audio;
        if (!a.record.empty()) { if (!audio.record(a.record)) throw Error("cannot write " + a.record); java.audio = &audio; }
        else if (a.sound >= 0 && audio.init(a.sound == 1)) java.audio = &audio;
        audio.mute(pc.mute);
        std::printf("sound: %s, %zu effects in the table\n", !java.audio ? "off" : a.sound == 1 ? "audible" : "silent (null device)",
                    java.effect_files.size());
        Window win;
        if (a.window && a.play) {
            // a player's window: on the main monitor, as large as 80% of it allows in the game's shape, with focus,
            // vsync and the game's icon (icon.ico beside the program, made by tools/package_windows.py)
            win.activate = !a.second_monitor; win.vsync = true; win.icon = G + "/icon.ico";
            int sw = 0, sh = 0;
            if (!a.win_w && Window::screen_area(sw, sh, a.second_monitor)) {
                double k = std::min(0.8 * sw / a.w, 0.8 * sh / a.h);
                a.win_w = int(a.w * k); a.win_h = int(a.h * k);
            }
        }
        if (a.window && !win.open(a.win_w ? a.win_w : a.w, a.win_h ? a.win_h : a.h, a.play ? "Zombie Cafe" : "Zombie Cafe (route B host)",
                                  !a.play || a.second_monitor)) throw Error("no GL window");
        if (a.window && pc.fullscreen) pc.fullscreen = win.fullscreen(true);
        GLES gl(m);
        gl.install();
        gl.hd_dir = !a.hd_dir.empty() ? a.hd_dir : a.play && !a.named ? G + "/data/hd" : "";     // the HD pictures, when
                                                      // this copy has them; test runs draw the originals unless told
        if (gl.hd_dir.empty() || !std::filesystem::is_directory(gl.hd_dir)) gl.hd_dir.clear();
        gl.hd_on = !gl.hd_dir.empty() && pc.hd;
        if (a.hd_room >= 0) gl.hd_room = [&] { u64 all = u64(a.hd_room) << 20, used = gl.hd_bytes(); return all > used ? all - used : 0; };
#ifdef RB_PHONE
#ifdef RB_IOS
        if (a.hd_room < 0) gl.hd_room = rb::ios_room;
#else
        if (a.hd_room < 0) gl.hd_room = rb::android_room;
#endif
        win.on_low_memory = [&] { std::printf("the phone wants memory back: original art from here (%llu MB of HD freed)\n", (unsigned long long)(gl.hd_bytes() >> 20)); gl.hd(false); };
#endif
        gl.dump_dir = a.dump_textures;
        m.load(slurp(G + "/original/unpacked/lib/armeabi/libZombieCafeAndroid.so"), 0, "libZombieCafeAndroid.so");
        m.link();
        m.init();
        // the live cafe screen, seen when the game ticks its customers (probe: the code runs unchanged)
        u32 cafe_state = 0;
        u32 cafe = 0, tutorial = 0;
        if (a.spawn_from >= 0 || a.open_at >= 0) {
            m.probe("_ZN13GameStateCafe13tickCustomersEl", [&cafe_state](Machine& m) { cafe_state = m.arg(0); });
            m.probe("_ZN4Cafe4tickEl", [&cafe](Machine& m) { cafe = m.arg(0); });
            m.probe("_ZN14TutorialSystem4tickEl", [&tutorial](Machine& m) { tutorial = m.arg(0); });
        }
        std::map<std::string, std::pair<int, int>> counted;     // symbol -> calls, first frame
        int cur_frame = -1;
        // the player's own cafe for the PC layer: which GameStateCafe ticks, and when it last ran its open part (after
        // the camera, before staff and customers), which it leaves out while one of its dialogs is up
        u32 my_cafe = 0; int cafe_ticked = -9, cafe_open = -9;
        m.probe("_ZN13GameStateCafe4tickEl", [&](Machine& m) { my_cafe = m.arg(0); cafe_ticked = cur_frame; });
        m.probe("_ZN13GameStateCafe16tickFiredZombiesEv", [&](Machine&) { cafe_open = cur_frame; });
        // the same for a raid, whose camera is the cafe's under other offsets, and what decides where the wheel scrolls
        u32 my_raid = 0; int raid_open = -9, upright_list = -9, book_open = -9, flat_list = -9; bool shop_open = false;
        m.probe("_ZN13GameStateRaid11tickDefaultEl", [&](Machine& m) { my_raid = m.arg(0); raid_open = cur_frame; });
        m.probe("_ZN16GameStateOptions4tickEl", [&](Machine&) { upright_list = cur_frame; });
        m.probe("_ZN10RecipeBook4tickEl", [&](Machine&) { book_open = cur_frame; });
        for (const char* n : {"_ZN12GameStateMap4tickEl", "_ZN19GameStateMeetLocker4tickEl"}) m.probe(n, [&](Machine&) { flat_list = cur_frame; });
        for (const char* n : {"_ZN5Store4openEh", "_ZN7Storage4openEh"}) m.probe(n, [&](Machine&) { shop_open = true; });
        for (const char* n : {"_ZN5Store5closeEv", "_ZN7Storage5closeEv"}) m.probe(n, [&](Machine&) { shop_open = false; });
        // the cafe's catch-up after time away (GameStateCafe::advanceTime(long long), ARM code): logged, so a close /
        // wait / reopen shows how far the game moved its timers
        int advances = 0; i64 advance_max = 0;
        m.probe("_ZN13GameStateCafe11advanceTimeEx", [&](Machine& m) {
            i64 t = i64(u64(m.arg(2)) | (u64(m.arg(3)) << 32));   // r0 = this, the 64-bit argument in r2:r3
            advances++; advance_max = std::max(advance_max, t);
            if (advances <= 5 || t > 100000) std::printf("frame %d: advanceTime %lld\n", cur_frame, (long long)t);
        });
        // --cover: animations by the game's own numbers (animationData: type, animation, facing 1 SW / 2 NW, file)
        std::map<std::pair<int, int>, std::string> anim_names;
        struct Seen { int made = -1, drawn = -1; };
        std::map<std::string, Seen> anims;
        std::map<u32, std::string> anim_of;              // a live ToonAnimation -> its file
        if (a.cover) {
            std::vector<u8> d; fs.read("assets/data/animationData.bin.mid", d, Files::Packaged);
            for (size_t i = 1; i + 5 <= d.size();) {
                size_t n = d[i + 3] << 8 | d[i + 4]; std::string s(d.begin() + i + 5, d.begin() + std::min(d.size(), i + 5 + n));
                s = s.substr(0, s.find('.')); anim_names[{d[i + 1], d[i + 2]}] = s; anims[s]; i += 5 + n;
            }
            static std::string making;
            m.span("_ZNK13CharacterData15createAnimationEhhh", [&](Machine& m) {
                int k = int(m.arg(2) & 255), face = int(m.arg(3) & 255);
                auto it = anim_names.find({k, face});    // facings without a file of their own show the other one mirrored (the table in createAnimation)
                if (it == anim_names.end()) { static const int other[4] = {1, 0, 3, 2}; it = anim_names.find({k, face < 4 ? other[face] : 255}); }
                making = it == anim_names.end() ? "" : it->second;
            }, [&](Machine& m) { u32 p = m.reg(0); if (p) anim_of[p] = making; if (auto& s = anims[making]; s.made < 0) s.made = cur_frame; });
            for (const char* n : {"_ZN13ToonAnimation4drawEP14CapcomGraphicsii", "_ZN13ToonAnimation4drawEP14CapcomGraphicsii8ccMat2x3"})
                m.probe(n, [&](Machine& m) { if (auto it = anim_of.find(m.arg(0)); it != anim_of.end()) if (auto& s = anims[it->second]; s.drawn < 0) s.drawn = cur_frame; });
            m.cover_functions();
        }
        u32 toxin_shop = 0;                              // the BuyToxinDialog that is up
        m.probe("_ZN14BuyToxinDialog4tickEl", [&toxin_shop](Machine& m) { toxin_shop = m.arg(0); });
        for (auto& sym : a.count)
            m.probe(sym, [&counted, &cur_frame, sym](Machine&) { auto& c = counted[sym]; if (!c.first++) c.second = cur_frame; });
        int spawned = 0;
        bool resumed = false;
        double pic_s = 0; u64 pic_words = 0;
        m.call("JNI_OnLoad", {vm.vm, 0});
        auto act = std::make_shared<JObj>(); act->s = "ZombieCafeAndroid activity";
        u32 activity = vm.ref(act);
        auto f2u = [](float f) { u32 v; std::memcpy(&v, &f, 4); return v; };
        // the picture fills the window as far as its shape allows (centred); changes when the window does
        int cur_w = 0, cur_h = 0;
        std::string resizes;
        auto refit = [&](int f) {
            int ww, wh;
            if (!a.window || a.no_fit || !win.size(ww, wh) || (ww == cur_w && wh == cur_h)) return;
            cur_w = ww; cur_h = wh;
            gl.fit(ww, wh, a.w, a.h);
            std::printf("frame %d: window %dx%d, picture %dx%d\n", f, ww, wh, gl.fit_w(), gl.fit_h());
            char b[96]; std::snprintf(b, sizeof b, "%s[%d, %d, %d, %d, %d]", resizes.empty() ? "" : ", ", f, ww, wh, gl.fit_w(), gl.fit_h());
            resizes += b;
        };
        refit(0);
        m.call(J + "CapcomRenderer_CreateGame", {vm.env, activity, 0, u32(a.w), u32(a.h), f2u(1.0f), f2u(1.0f)});
        gl.surface_created();               // CapcomRenderer.onSurfaceCreated: GL_BLEND on, SRC_ALPHA / ONE_MINUS_SRC_ALPHA
        gl.surface_changed(a.w, a.h);
        m.call(J + "SmurfsRenderer_resize", {vm.env, activity, u32(a.w), u32(a.h)});
        double boot_s = std::chrono::duration<double>(Clock::now() - t0).count();
        std::printf("boot: %.2f s (load, constructors, JNI_OnLoad, CreateGame)\n", boot_s);

        struct Row { int frame; double wall, host, swap; int draws, verts; u64 imports, words; double pic; u64 pic_words; };
        std::vector<Row> rows;
        std::map<int, std::vector<std::pair<float, float>>> ups;
        struct Stall { int frame; double render, host; u64 words; double picture, files, other; };
        std::vector<Stall> stalls;
        double us_per_word = a.compile_us;
        size_t answered = 0;
        std::string stop;
        QuitDialog quit;
        if (!quit.load(fs)) std::printf("quit dialog: the game's menu sheet or font is missing; Back only logs\n");
        bool quit_now = false;
        OptionsScreen options;
        Toast toast;
        PageView page; int page_loaded = 0;
        bool restart = false; int hud_wait = 0;
        auto page_up = [&] { return java.page_shown && quit.ready; };
#ifndef RB_PHONE
        quit.options_button = true;
#endif
        const int first_slot = pc.slot;
        auto show_options = [&](bool on) {
            options.show(on); quit.open = false;
            for (int i = 0; i < 3; i++) options.slot_used[i] = std::filesystem::exists(slot_dirs[size_t(i)] + "/playerCafe.caf");
        };
        auto pc_changed = [&](int f) {                   // put the PC options into effect and keep them
            if (a.window && pc.fullscreen != win.is_fullscreen) pc.fullscreen = win.fullscreen(pc.fullscreen);
            audio.mute(pc.mute);
            gl.hd(pc.hd && !gl.hd_dir.empty());
            pc.save(pc_file);
            std::printf("frame %d: PC options: full screen %s, mute %s, HD art %s, free toxin %s, speed %d, slot %d\n", f, pc.fullscreen ? "on" : "off",
                        pc.mute ? "on" : "off", pc.hd ? "on" : "off", pc.free_toxin ? "on" : "off", pc.speed, pc.slot);
        };
        // leaving: the game saves its cafe only now and then (about every 45 s); on a PC closing, quitting or changing
        // the slot keeps the last moments too, with the two calls the game's own pause() makes. save() itself does
        // nothing until the first tutorial step is done.
        auto save_cafe = [&](int f) {
            if (!my_cafe || cafe_ticked < f - 1) return;     // not in the cafe: it saved when it was left
            m.call("_ZN13GameStateCafe14prepareForSaveEv", {my_cafe});
            m.call("_ZN13GameStateCafe4saveEv", {my_cafe});
            std::printf("frame %d: the cafe is saved before leaving\n", f);
        };
        auto quit_answer = [&](int r, int f) {
            if (r < 0) return;
            quit.open = false;
            if (r == 2) { show_options(true); std::printf("frame %d: quit dialog -> Options\n", f); return; }
            std::printf("frame %d: quit dialog -> %s\n", f, r == 0 ? "Yes (the game ends, as ZombieCafeAndroid kills its process)" : "No");
            if (r == 0) { quit_now = true; stop = "quit (Yes in the quit dialog)"; }
        };
        auto free_cafe = [&](int f) { return my_cafe && cafe_open >= f - 1 && !quit.open && !options.open; };
        // the camera on screen: the cafe's or a raid's. at: the place of its gliding speed x; then speed y, the scroll
        // (x high half, y low half) and the zoom follow
        struct Camera { u32 at = 0; bool raid = false; };
        auto camera = [&](int f) -> Camera {
            if (free_cafe(f)) return {my_cafe + 0x1d4};
            if (my_raid && raid_open >= f - 1 && !quit.open && !options.open) return {my_raid + 0x70, true};
            return {};
        };
        // a short drag made for the player: the wheel and the arrows on the game's lists and its map, which only know a finger
        struct Swipe { float x, y, dx, dy; int at = 0; };
        std::deque<Swipe> swipes; bool finger = false;       // finger: the player's own press is down
        auto swipe = [&](float x, float y, float dx, float dy) { if (swipes.size() < 3 && !finger && !quit.open && !options.open) swipes.push_back({x, y, dx, dy}); };
        auto pointer = [&](float& x, float& y) {
            x = win.mouse_x; y = win.mouse_y;
            if (x < 0 || !gl.to_game(x, y)) { x = a.w / 2.0f; y = a.h / 2.0f; }
        };
        // zoom about the pointer, with the game's own limits and its own re-centring (GameStateCafe::tick, the iPhone's
        // pinch, which the Android version never sends)
        auto wheel = [&](bool in, int f) {
            float x, y; pointer(x, y);
            Camera c = camera(f);
            if (!c.at || (shop_open && free_cafe(f) && y > 245)) {
                float d = in ? 130.0f : -130.0f;         // the game ignores about the first 40 of a drag
                if (upright_list >= f - 1) swipe(x, y, 0, d * 0.7f);
                else if (c.at) swipe(x, y, d, 0);            // the shop strip (first: the cookbook ticks behind the cafe too)
                else if (book_open >= f - 1) swipe(a.w / 2.0f, y < 60 ? y : 130, d, 0);     // the shelf of books, or the row of dishes
                else if (flat_list >= f - 1) swipe(x, y, d, 0);   // elsewhere a drag could press something
                return;
            }
            float lo, hi;                                // a raid keeps its own lowest zoom; the cafe's are lists, one per kind of screen
            if (c.raid) { lo = m.rf(c.at + 16); hi = m.rf(m.sym_at("_ZN9Constants22GameStateRaid_MAX_ZOOME")); }
            else {
                u32 dev = m.call("_Z5SmDevv", {});
                lo = m.rf(m.r32(m.sym_at("_ZN9Constants22GameStateCafe_MIN_ZOOME")) + dev * 4);
                hi = m.rf(m.r32(m.sym_at("_ZN9Constants22GameStateCafe_MAX_ZOOME")) + dev * 4);
            }
            if (!(lo > 0 && hi >= lo)) return;
            float old = m.rf(c.at + 12), now = std::clamp(in ? old * 1.12f : old / 1.12f, lo, hi);
            if (now == old) return;
            u32 at = m.r32(c.at + 8); int ox = i32(at) >> 16, oy = int(short(at & 0xFFFF));
            ox = int(x - (x - ox) * now / old); oy = int(y - (y - oy) * now / old);
            m.wf(c.at + 12, now); m.w32(c.at + 8, u32(ox) << 16 | (u32(oy) & 0xFFFF));
            std::printf("frame %d: zoom %.2f (%.2f to %.2f)\n", f, now, lo, hi);
        };
        auto do_act = [&](int act, int f) -> bool {      // false: not for this moment
            int hud = ACTS[act].hud;
            if (hud >= 0) {                              // the cafe's own buttons, through the game's own handler and its checks
                if (!free_cafe(f) || f < hud_wait) return false;
                hud_wait = f + 30;                       // one at a time: a screen change takes some frames
                u32 r = m.call("_ZN13GameStateCafe16onHudButtonPressEPS_ib", {my_cafe, u32(hud), 0});
                std::printf("frame %d: key for %s -> %s\n", f, ACTS[act].label, r & 0xFF ? "done" : "refused by the game");
                return true;
            }
            switch (Act(act)) {
            case Act::ZoomIn: wheel(true, f); return true;
            case Act::ZoomOut: wheel(false, f); return true;
            case Act::Back: win.back++; return true;
            case Act::Speed: pc.next_speed(); pc_changed(f); toast.say("Game speed " + std::to_string(pc.speed) + "x"); return true;
            case Act::FullScreen: pc.fullscreen = !pc.fullscreen; pc_changed(f); return true;
            case Act::Mute: pc.mute = !pc.mute; pc_changed(f); toast.say(pc.mute ? "Sound off" : "Sound on"); return true;
            case Act::HdArt: pc.hd = !pc.hd; pc_changed(f); toast.say(gl.hd_dir.empty() ? "This copy has no HD art" : pc.hd ? "HD art" : "Original art"); return true;
            case Act::Options: if (quit.ready) show_options(!options.open); return true;
            case Act::Left: case Act::Right: case Act::Up: case Act::Down: {   // in the cafe and raids: the held keys, every frame
                if (camera(f).at) return false;
                float dx = float(Act(act) == Act::Left) - float(Act(act) == Act::Right), dy = float(Act(act) == Act::Up) - float(Act(act) == Act::Down);
                if (upright_list >= f - 1) swipe(200, 180, 0, dy * 90);
                else if (book_open >= f - 1 || flat_list >= f - 1) swipe(a.w / 2.0f, book_open >= f - 1 ? 130.0f : a.h / 2.0f, dx * 130, dy * 130);
                return true;
            }
            default: return false;
            }
        };
        Remote remote{m}; remote.on = a.remote;
        std::string shot_to;
        size_t sounds_told = 0;
        remote.other = [&](const std::string& c, std::istringstream& in) -> std::string {
            float x, y, x1, y1; int n, f = cur_frame + 1; std::string s;
            if (c == "tap") { in >> x >> y; a.taps[f].push_back({x, y}); return "ok"; }
            if (c == "drag") { in >> x >> y >> x1 >> y1 >> n; a.drags[f] = {x, y, x1, y1, n}; return "ok"; }
            if (c == "back") { a.back.insert(f); return "ok"; }
            if (c == "key") { in >> s; a.keys[f].push_back(s); return "ok"; }
            if (c == "shot") { in >> s; a.shots.insert(f); shot_to = s; return "ok"; }      // the next frame, to build/host/<s>.png
            if (c == "cafe") return Remote::hex(cafe_ticked == cur_frame ? my_cafe : 0) + (cafe_open == cur_frame ? " open" : " busy");
            if (c == "raid") return Remote::hex(raid_open == cur_frame ? my_raid : 0);
            if (c == "clock") { in >> x; m.clock_us += i64(double(x) * 1e6); skipped += i64(x); return "ok"; }     // seconds go by at once
            if (c == "sounds") { std::string o; for (; sounds_told < java.events.size(); sounds_told++) { auto& e = java.events[sounds_told]; if (e.what == "effect") o += (o.empty() ? "" : " ") + e.file; } return o; }
            if (c == "screen") {     // the elements the last frame drew and the player can see: class,x,y,w,h,address (ScreenElement::localToGlobalCoords)
                std::string o; std::map<u32, bool> had;
                for (u32 e : remote.seen["_ZN13ScreenElement5paintEP14CapcomGraphics"]) {
                    if (std::exchange(had[e], true)) continue;
                    i32 x = 0, y = 0; bool shown = true; int deep = 0;
                    for (u32 q = e; q && deep < 20; q = m.r32(q + 0x20), deep++) {
                        u32 bits = m.r32(q + 0x14), an = bits >> 8 & 255; i32 w = i32(m.r32(q + 0xc)), h = i32(m.r32(q + 0x10));
                        shown = shown && (bits & 255); x += i32(m.r32(q + 4)); y += i32(m.r32(q + 8));
                        x -= an & 0x10 ? w / 2 : an & 0x20 ? w : 0; y -= an & 2 ? h / 2 : an & 4 ? h : 0;
                    }
                    i32 w = i32(m.r32(e + 0xc)), h = i32(m.r32(e + 0x10));
                    if (!shown || w <= 0 || h <= 0 || x >= a.w || y >= a.h || x + w <= 0 || y + h <= 0) continue;
                    static std::map<u32, std::string> names;                // a class by its vtable
                    u32 vt = m.r32(e); auto& n = names[vt];
                    if (n.empty()) { n = m.where(vt); n = n.substr(0, n.find('+')); if (auto k = n.find("_ZTV"); k != n.npos) n = n.substr(n.find_first_not_of("0123456789", k + 4)); }
                    o += (o.empty() ? "" : " ") + n + "," + std::to_string(x) + "," + std::to_string(y) + "," + std::to_string(w) + "," + std::to_string(h) + "," + std::to_string(e);
                }
                return o;
            }
            if (c == "anims") { std::string o; for (auto& [k, v] : anims) if (v.drawn >= 0) o += (o.empty() ? "" : " ") + k; return o; }
            throw Error("unknown command " + c);
        };
        auto render_start = Clock::now();
        int now = 0; Clock::time_point left;             // the phone's owner goes elsewhere: save, silence, and take the time up again after
        if (gl.hd_on) std::printf("HD art: %s\n", gl.hd_dir.c_str());
        win.on_leave = [&] { left = Clock::now(); if (player || !a.save_dir.empty()) save_cafe(now); audio.pause_all(true); std::printf("frame %d: the app left the screen\n", now); };
        win.on_return = [&] { render_start += Clock::now() - left; audio.pause_all(false); std::printf("frame %d: the app is back\n", now); };
        for (int f = 0; a.play || a.remote || f < a.frames; f++) {
            now = f;
            java.frame = f;                              // a script's call belongs to the frame that comes
            if (!remote.ask(f)) break;
            auto t_begin = Clock::now();                 // this frame's work starts: input, render, swap
            if (a.window && !win.pump()) { if (player || !a.save_dir.empty()) save_cafe(f); break; }
            refit(f);
            // the Java passes (x, y, 0) to mouseDown/mouseUp, and moves as mouseMove(float[] {x, y, 0, 0}, 1)
            // (while the quit dialog is open it takes the finger, as the Java AlertDialog does)
            auto down = [&](float x, float y) {
                if (options.open) { options.touch(true, x, y, pc); return; }
                if (quit.open) { quit.touch(true, x, y); return; }
                if (page_up() && PageView::inside(x, y)) { page.down(x, y); return; }    // the web view takes its own touches
                m.call(J + "ZombieCafeAndroid_mouseDown", {vm.env, activity, f2u(x), f2u(y), 0});
            };
            auto up = [&](float x, float y) {
                if (options.open) { if (options.touch(false, x, y, pc)) pc_changed(f); return; }
                if (quit.open) { quit_answer(quit.touch(false, x, y), f); return; }
                if (page.dragging) { page.up(x, y); return; }
                m.call(J + "ZombieCafeAndroid_mouseUp", {vm.env, activity, f2u(x), f2u(y), 0});
            };
            auto move = [&](float x, float y) {
                if (quit.open || options.open) return;
                if (page.dragging) { page.move(x, y); return; }
                u32 arr = vm.ints({i32(f2u(x)), i32(f2u(y)), 0, 0});
                m.call(J + "ZombieCafeAndroid_mouseMove", {vm.env, activity, arr, 1});
            };
            for (auto& [x, y] : a.taps[f]) { down(x, y); ups[f + 4].push_back({x, y}); }
            for (auto& [f0, d] : a.drags) {     // scripted drags: press, n moves along the line, release
                if (f == f0) down(d.x0, d.y0);
                else if (f > f0 && f <= f0 + d.frames) { float t = float(f - f0) / d.frames; move(d.x0 + (d.x1 - d.x0) * t, d.y0 + (d.y1 - d.y0) * t); }
                else if (f == f0 + d.frames + 1) up(d.x1, d.y1);
            }
            for (auto& [x, y] : ups[f]) up(x, y);
            ups.erase(f);
            // touches from the window: down now, moves (the last one of the frame), up on a later frame (the game
            // keeps one pending touch per frame)
            bool have_move = false; float mx = 0, my = 0;
            for (auto t : win.touches) {
                bool inside = gl.to_game(t.x, t.y);
                t.x = std::clamp(t.x, 0.0f, float(a.w - 1)); t.y = std::clamp(t.y, 0.0f, float(a.h - 1));
                if (t.down) {                            // a press on the black bars does nothing
                    if (!swipes.empty()) { auto& s = swipes.front(); if (s.at) up(s.x + s.dx, s.y + s.dy); swipes.clear(); }
                    if (inside) { down(t.x, t.y); finger = true; }
                }
                else if (t.move) { have_move = true; mx = t.x; my = t.y; }
                else { ups[f + 1].push_back({t.x, t.y}); finger = false; }
            }
            if (!swipes.empty()) {                       // press, eight moves, a rest (so the list does not fly on), release
                auto& s = swipes.front(); float t = std::min(1.0f, s.at / 8.0f);
                if (s.at == 0) down(s.x, s.y); else if (s.at < 12) move(s.x + s.dx * t, s.y + s.dy * t); else up(s.x + s.dx, s.y + s.dy);
                if (++s.at > 13) swipes.pop_front();
            }
            if (have_move) move(mx, my);
            win.touches.clear();
            // Back: ZombieCafeAndroid.onBackPressed calls HandleBackButton(); when it says true (and no dialog is up)
            // the Java opens its quit dialog. That dialog cannot be cancelled on a phone, so Back does nothing while it
            // is open; on a PC Esc there answers No (default, not asked: what Esc means in a desktop dialog).
#ifndef RB_PHONE
            if (auto it = a.calls.find(f); it != a.calls.end())
                for (auto& c : it->second) {
                    std::stringstream l(c); std::string sym, x; std::getline(l, sym, ',');
                    std::vector<u32> v; while (std::getline(l, x, ',')) v.push_back(x == "cafe" ? my_cafe : u32(std::stoll(x, nullptr, 0)));
                    u32 r = m.call(sym, v); std::printf("frame %d: call %s -> %u\n", f, sym.c_str(), r);
                }
            // PC keys, by the player's list (zc_options.h). An open page takes the keys it uses first.
            if (auto it = a.keys.find(f); it != a.keys.end())
                for (auto& k : it->second) {             // "Left+" holds a key down, "Left-" lets it go, "@x,y" places the pointer (window pixels)
                    if (std::sscanf(k.c_str(), "@%f,%f", &win.mouse_x, &win.mouse_y) == 2) continue;
                    if (k.size() > 1 && k.back() == '+') win.held.insert(k.substr(0, k.size() - 1));
                    else if (k.size() > 1 && k.back() == '-') win.held.erase(k.substr(0, k.size() - 1));
                    else win.keys.push_back(k);
                }
            {
                auto keys = std::move(win.keys); win.keys.clear();
                for (auto& k : keys) {
                    int act = k == "Alt+Enter" ? int(Act::FullScreen) : pc.action(k);
                    if (options.open) {
                        bool other = options.waiting < 0 && (act == int(Act::FullScreen) || act == int(Act::Mute) || act == int(Act::HdArt) || act == int(Act::Options) || act == int(Act::Back));
                        if (other) do_act(act, f); else if (options.key(k, pc)) pc_changed(f);
                    }
                    else if (page_up() && !quit.open && page.key(k)) {}
                    else if (act >= 0) do_act(act, f);
                }
                // the arrows: the cafe's own gliding scroll (a flick's speed, +0x1d4 x and +0x1d8 y, which it slows and stops at the edges)
                if (u32 cam = camera(f).at) {
                    auto held = [&](Act k) { return win.held.count(pc.key[int(k)]) != 0; };
                    float dx = float(held(Act::Left)) - float(held(Act::Right)), dy = float(held(Act::Up)) - float(held(Act::Down));
                    if (dx) m.wf(cam, dx * 7);
                    if (dy) m.wf(cam + 4, dy * 7);
                }
                // the save slot changes when the page closes
                if (!options.open && pc.slot != first_slot) { save_cafe(f); restart = true; stop = "another save slot"; }
            }
            win.keys.clear();
#endif
            int presses = win.back + int(a.back.count(f)); win.back = 0;
            for (int k = 0; k < presses; k++) {
                if (options.open) { options.back(); continue; }
                if (quit.open) {
#ifndef RB_PHONE
                    quit_answer(1, f);
#endif
                    continue;
                }
                u32 r = m.call(J + "ZombieCafeAndroid_HandleBackButton", {vm.env, activity});
                bool ask = r & 0xFF;
                std::printf("frame %d: Back -> HandleBackButton %s\n", f, ask ? "true: quit dialog open" : "false (handled by the game)");
                if (ask && quit.ready) quit.open = true;
            }
            // the toxin shop: with the Free toxin option, a price button gives what it sells, as ZombieCafeAndroid.boughtToxin
            // does after a real payment (products 0 to 4); without it, it says how to turn that on
            for (int product : java.buys) {
                static const u32 amount[5] = {50, 125, 350, 800, 2000};
                bool give = pc.free_toxin && product >= 0 && product < 5;
                if (give) m.call(J + "ZombieCafeAndroid_PurchaseAndroidToxin", {vm.env, activity, amount[product]});
                // the game waits, dimmed, for the payment to end: its own "purchase failed" call only ends that wait
                if (toxin_shop) m.call("_ZN14BuyToxinDialog15DlcPurchaseFailEPvj16ccDlcFailureCode", {toxin_shop, 0, 0});
                std::printf("frame %d: toxin shop, product %d: %s\n", f, product, give ? "given" : "nothing sold");
                toast.say(give ? std::to_string(amount[product]) + " toxin added" :
#ifdef RB_PHONE
                          "Toxin is not sold here"
#else
                          "Nothing is sold here. PC Options has free toxin."
#endif
                          );
            }
            java.buys.clear();
            for (auto& t : java.toasts) { std::printf("frame %d: toast \"%s\"\n", f, t.c_str()); toast.say(t); }
            java.toasts.clear();
            if (java.dialogs.size() > answered) {
                auto& d = java.dialogs[answered++];
                std::printf("frame %d: dialog \"%s\" -> answered\n", f, d.size() > 1 ? d[1].c_str() : "");
                if (d[0] != "nocallback") m.call(J + "ZombieCafeAndroid_DialogCallBack", {vm.env, activity, 0});
            }
            if (f == a.open_at) {   // the game's own setters: TutorialSystem::setTutorialCompleted, Cafe::setDoorOpen
                std::printf("frame %d: tutorial %08x, cafe %08x: steps done, door open\n", f, tutorial, cafe);
                if (tutorial) for (int i = 0; i < a.tutorial_steps; i++) m.call("_ZN14TutorialSystem20setTutorialCompletedEh", {tutorial, u32(i)});
                if (cafe) m.call("_ZN4Cafe11setDoorOpenEbb", {cafe, 1, 0});
            }
            if (a.spawn_from >= 0 && f >= a.spawn_from && spawned < a.spawn_max && (f - a.spawn_from) % a.spawn_every == 0) {
                if (!cafe_state) std::printf("frame %d: no cafe screen yet, no customer spawned\n", f);
                else { m.call("_ZN13GameStateCafe13spawnCustomerEb", {cafe_state, u32(a.spawn_arg)}); spawned++; }
            }
            cur_frame = m.cover_now = java.frame = f;
            if (java.sound_ready && !resumed) {
                // ZombieCafeAndroid.onResume: the Java starts music 0 itself (fromNative_startMusic(0) loads
                // "Zombie Theme V1.ogg") and turns the native sound manager on. Done once the game's sound exists.
                resumed = true;
                std::vector<JArg> args(1); args[0].i = 0;
                vm.methods[PKG + "fromNative_startMusic"](vm, args);
                m.call(J + "SoundManager_setEnabled", {vm.env, activity, 1});
                std::printf("frame %d: resume (music 0 started, sound manager on)\n", f);
            }
            gl.new_frame();
            double h0 = m.host_seconds; u64 s0 = m.svc_count, cw0 = m.code_words, pw0 = pic_words; double p0 = pic_s;
            if (f == a.calibrate) m.clear_code_cache();
            std::vector<double> is0 = m.import_seconds;
            auto tf = Clock::now();
            if (f == a.trace) m.trace = std::fopen((out + "/" + a.name + "_trace.txt").c_str(), "w");
            for (int k = 1; k < pc.speed; k++) {         // the speed option: more of the game's own frames, only the last one shown
                m.call(J + "CapcomRenderer_render", {vm.env, activity, 16});
                if (!a.real_clock) m.clock_us += 16667;
                gl.new_frame();
            }
            m.call(J + "CapcomRenderer_render", {vm.env, activity, 16});
            if (page_up()) {
                if (page_loaded != java.page_loads) {
                    page_loaded = java.page_loads;
                    std::vector<u8> html; fs.read("assets/" + java.page_url, html, Files::Packaged);
                    page.load(html, quit.font);
                    std::printf("frame %d: page %s, %zu lines\n", f, java.page_url.c_str(), page.lines.size());
                }
                gl.overlay_begin(); page.draw(gl, quit.font); gl.overlay_end();
            }
            if (quit.open || options.open || toast.left > 0) { gl.overlay_begin(); quit.draw(gl); options.draw(gl, quit, pc); toast.draw(gl, quit); gl.overlay_end(); }
            auto tr = Clock::now();
            if (m.trace && a.trace >= 0) { std::fclose(m.trace); m.trace = nullptr; }
            if (a.shots.count(f)) {
                char p[512]; std::snprintf(p, sizeof p, "%s/%s_f%04d.png", out.c_str(), a.name.c_str(), f);
                if (!shot_to.empty()) { std::snprintf(p, sizeof p, "%s/%s.png", out.c_str(), shot_to.c_str()); shot_to.clear(); }
                gl.screenshot(p, a.w, a.h);
                std::printf("frame %d: screenshot, %d draws\n", f, gl.frame_draws);
            }
            if (!a.record.empty()) audio.advance(1 / 60.0);
            remote.frame_done();
            if (a.cover && f % 300 == 299) m.cover_trim();
            if (a.finish) gl.finish();
            win.swap();
            auto ts = Clock::now();
            if (a.real_clock) m.clock_us = std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::system_clock::now().time_since_epoch()).count();
            else m.clock_us += 16667;                    // tests: exactly one 60 Hz frame
            rows.push_back({f, std::chrono::duration<double, std::milli>(tr - tf).count(), (m.host_seconds - h0) * 1000,
                            std::chrono::duration<double, std::milli>(ts - tr).count(), gl.frame_draws, gl.frame_verts,
                            m.svc_count - s0, m.code_words - cw0, (pic_s - p0) * 1000, pic_words - pw0});
            if (a.pauses && rows.back().wall > 40) {   // a stall: keep where the host time went
                Stall st{f, rows.back().wall, rows.back().host, rows.back().words, 0, 0, 0};
                for (size_t i = 0; i < m.import_seconds.size(); i++) {
                    double d = (m.import_seconds[i] - (i < is0.size() ? is0[i] : 0)) * 1000;
                    const std::string& n = m.import_names[i];
                    if (n == "inflate" || n == "inflateInit_" || n == "inflateReset" || n == "inflateEnd" || n == "crc32" || n == "glTexImage2D") st.picture += d;
                    else if (n == "jni:CallStaticObjectMethodV" || n == "jni:CallStaticIntMethodV" || n == "jni:CallStaticBooleanMethodV") st.files += d;
                }
                stalls.push_back(st);
            }
            if (f == a.calibrate) {
                std::vector<double> warm;
                for (int k = 2; k <= 11 && int(rows.size()) > k; k++) warm.push_back(rows[rows.size() - k].wall);
                std::sort(warm.begin(), warm.end());
                double base = warm.empty() ? 0 : warm[warm.size() / 2];
                if (rows.back().words) us_per_word = (rows.back().wall - base) * 1000 / double(rows.back().words);
                std::printf("frame %d: all code dropped: %.1f ms against %.2f ms warm, %llu words -> %.2f us per word compiled\n", f,
                            rows.back().wall, base, (unsigned long long)rows.back().words, us_per_word);
            }
            if (f % 600 == 0)
                std::printf("frame %d: HD %llu MB, most %llu MB, %d kept original; render %.2f ms (host %.2f ms, %llu calls), swap %.2f ms, %d draws\n", f,
                            (unsigned long long)(gl.hd_bytes() >> 20), (unsigned long long)(gl.hd_peak >> 20), gl.hd_refused, rows.back().wall,
                            rows.back().host, (unsigned long long)rows.back().imports, rows.back().swap, gl.frame_draws);
            if ((a.play || a.pace) && a.hint)              // tell the phone the frame's work against its target
                a.hint = frame_work_hint(std::chrono::duration<double, std::milli>(Clock::now() - t_begin).count(), a.hint_ms);
            if (a.play || a.pace) {   // real time: hold 60 frames per second
                auto due = render_start + std::chrono::microseconds(i64(f + 1) * 16667);
                std::this_thread::sleep_until(due);
            }
            if (quit_now) { save_cafe(f); break; }       // Yes in the quit dialog
            if (restart) break;
        }
        double total_s = std::chrono::duration<double>(Clock::now() - render_start).count();

        // ---- loading stalls split: JIT compile (words x cost), picture work on the host (inflate, crc32, texture upload),
        //      file reading (the Java file stand-ins), the rest (the game's own code, libpng's filters included)
        std::ostringstream sj;
        for (size_t i = 0; i < stalls.size(); i++) {
            auto& st = stalls[i];
            double comp = st.words * us_per_word / 1000, other = st.render - comp - st.picture - st.files;
            std::printf("stall frame %d: %.1f ms = compile %.1f (%llu words) + pictures %.1f + files %.1f + game code and rest %.1f\n", st.frame,
                        st.render, comp, (unsigned long long)st.words, st.picture, st.files, other);
            char b[300];
            std::snprintf(b, sizeof b, "%s{\"frame\": %d, \"render_ms\": %.2f, \"compile_ms\": %.2f, \"code_words\": %llu, \"picture_ms\": %.2f, "
                          "\"files_ms\": %.2f, \"rest_ms\": %.2f}", i ? ", " : "", st.frame, st.render, comp, (unsigned long long)st.words,
                          st.picture, st.files, other);
            sj << b;
        }
        // ---- report: per 10 s chunk of game time (600 frames), the frame cost median, p99 and max
        std::ostringstream js;
        js << "{\n \"name\": " << jstr(a.name) << ", \"size\": [" << a.w << ", " << a.h << "], \"window_changes\": [" << resizes << "], \"boot_s\": " << boot_s
           << ", \"frames\": " << rows.size() << ", \"run_s\": " << total_s << ",\n \"compile_us_per_word\": " << us_per_word << ",\n \"stalls\": [" << sj.str() << "],\n \"chunks\": [";
        for (size_t c = 0; c * a.chunk < rows.size(); c++) {
            std::vector<double> tot, ren, host; int dmax = 0;
            for (size_t i = c * a.chunk; i < std::min(rows.size(), (c + 1) * a.chunk); i++) {
                tot.push_back(rows[i].wall + rows[i].swap); ren.push_back(rows[i].wall); host.push_back(rows[i].host);
                dmax = std::max(dmax, rows[i].draws);
            }
            int over = 0; for (double t : tot) over += t > 16.667;
            char b[400];
            std::snprintf(b, sizeof b, "%s\n  {\"from\": %zu, \"render_ms_median\": %.3f, \"render_ms_p99\": %.3f, \"render_ms_max\": %.3f, "
                          "\"frame_ms_median\": %.3f, \"frame_ms_p99\": %.3f, \"frame_ms_max\": %.3f, \"host_ms_median\": %.3f, "
                          "\"frames_over_16_7ms\": %d, \"draws_max\": %d}", c ? "," : "", c * a.chunk, pct(ren, .5), pct(ren, .99),
                          pct(ren, 1), pct(tot, .5), pct(tot, .99), pct(tot, 1), pct(host, .5), over, dmax);
            js << b;
            std::printf("chunk %zu: frame median %.2f ms, p99 %.2f, max %.2f; render median %.2f; over 16.7 ms: %d; draws max %d\n",
                        c, pct(tot, .5), pct(tot, .99), pct(tot, 1), pct(ren, .5), over, dmax);
        }
        js << "\n ],\n \"errors\": [";
        for (size_t i = 0; i < m.errors.size() && i < 50; i++) js << (i ? ", " : "") << jstr(m.errors[i]);
        js << "],\n \"unknown_imports\": {";
        { bool first = true; for (auto& [k, v] : m.unknown) { js << (first ? "" : ", ") << jstr(k) << ": " << v; first = false; } }
        js << "},\n \"jni_missing\": {";
        { bool first = true; for (auto& [k, v] : vm.missing) { js << (first ? "" : ", ") << jstr(k) << ": " << v; first = false; } }
        js << "},\n \"dialogs\": " << java.dialogs.size() << ", \"saves_written\": " << java.saves_written << ", \"advance_calls\": " << advances << ", \"advance_max\": " << advance_max << ", \"sounds\": " << java.sounds.size() << ", \"sound_plays_started\": " << audio.started << ", \"options_read\": {" << [&] {
            std::string o; for (auto& [k, v] : java.options_read) o += (o.empty() ? "" : ", ") + jstr(k) + ": " + jstr(v); return o; }() << "}"
           << ", \"sound_log\": [" << [&] {
            std::string o; for (size_t i = 0; i < java.sounds.size() && i < 5000; i++) o += (i ? ", " : "") + jstr(java.sounds[i]); return o; }() << "]" << ", \"textures_uploaded\": " << gl.tex_uploads
               << ", \"hd_loaded\": " << gl.hd_loaded << ", \"hd_missing\": " << gl.hd_missing << ", \"hd_ms\": " << gl.hd_load_ms
           << ", \"sound_events\": [" << [&] {
            std::string o; for (auto& e : java.events) o += (o.empty() ? "" : ", ") + ("[" + std::to_string(e.frame)) + ", " + jstr(e.what) + ", " + std::to_string(e.id) + ", " + jstr(e.file) + ", " + std::to_string(e.vol) + "]"; return o; }()
           << "], \"animations\": {" << [&] {
            std::string o; for (auto& [k, v] : anims) if (!k.empty()) o += (o.empty() ? "" : ", ") + jstr(k) + ": [" + std::to_string(v.made) + ", " + std::to_string(v.drawn) + "]"; return o; }()
           << "}, \"functions\": {" << [&] {
            std::string o; for (auto& [k, v] : m.covered) o += (o.empty() ? "" : ",\n  ") + jstr(v.name) + ": " + std::to_string(v.first); return o; }()
           << "}, \"heap_used\": " << m.heap_used() << ", \"live_java_objects\": " << vm.live() << ", \"stop\": " << jstr(stop) << ",\n \"rows\": [";
        for (size_t i = 0; i < rows.size(); i++) {
            char b[260];
            std::snprintf(b, sizeof b, "%s\n  [%d, %.3f, %.3f, %.3f, %d, %d, %llu, %llu, %.3f, %llu]", i ? "," : "", rows[i].frame, rows[i].wall,
                          rows[i].host, rows[i].swap, rows[i].draws, rows[i].verts, (unsigned long long)rows[i].imports,
                          (unsigned long long)rows[i].words, rows[i].pic, (unsigned long long)rows[i].pic_words);
            js << b;
        }
        js << "\n ],\n \"row_fields\": [\"frame\", \"render_ms\", \"host_ms\", \"swap_ms\", \"draws\", \"verts\", \"imports\", \"code_words\", \"picture_ms\", \"picture_code_words\"]\n}\n";
        if (!player) std::ofstream(out + "/" + a.name + ".json") << js.str();
        for (auto& sym : a.count) std::printf("count %s: %d calls, first at frame %d\n", sym.c_str(), counted[sym].first, counted[sym].first ? counted[sym].second : -1);
        std::printf("errors: %zu, unknown imports: %zu, jni missing: %zu -> %s\n", m.errors.size(), m.unknown.size(),
                    vm.missing.size(), player ? "(a player's run: no run file)" : (out + "/" + a.name + ".json").c_str());
        for (size_t i = 0; i < m.errors.size() && i < 10; i++) std::printf("  %s\n", m.errors[i].c_str());
        for (auto& sname : a.peek) {
            auto it = m.sym.find(sname);
            if (it == m.sym.end()) { std::printf("peek %s: no such symbol\n", sname.c_str()); continue; }
            u32 ad = it->second;
            std::printf("peek %s @%08x: u8 %u  i16 %d  i32 %d  f32 %g\n", sname.c_str(), ad, m.r8(ad), (int)(short)m.r16(ad), (int)m.r32(ad), m.rf(ad));
        }
        win.close();
        return restart ? RESTART : 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "STOPPED: %s\n", e.what());
        return 1;
    }
}

int zc_main(int argc, char** argv) {
    int r = zc_run(argc, argv, false);
    while (r == RESTART) r = zc_run(argc, argv, true);
    return r;
}

#if defined(_WIN32) && defined(ZC_APP)
// the windowed app (no console): what it prints goes to log.txt in the player's folder
int WINAPI WinMain(HINSTANCE, HINSTANCE, LPSTR, int) {
    std::string dir = user_folder();
    std::error_code ec; std::filesystem::create_directories(dir, ec);
    std::freopen((dir + "/log.txt").c_str(), "w", stdout);
    std::freopen((dir + "/log.txt").c_str(), "a", stderr);
    std::setvbuf(stdout, nullptr, _IONBF, 0);            // each line reaches the file at once (a crash keeps it)
    return zc_main(__argc, __argv);
}
#elif defined(RB_IOS)
int main(int argc, char** argv) { return rb::ios_main(argc, argv, zc_main); }
#elif !defined(__ANDROID__)
int main(int argc, char** argv) { return zc_main(argc, argv); }
#endif
