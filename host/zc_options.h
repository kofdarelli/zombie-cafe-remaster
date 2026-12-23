// The PC options screen (Windows and Mac), in the game's own art: its chalkboard, tick boxes, coloured buttons and X
// button (assets/images/menuImages.png) and its "A Love of Thunder" font, all loaded by the quit dialog. It opens with
// F1 or from the quit dialog's PC OPTIONS button; like that dialog, the game keeps running underneath and the finger
// goes here. Two pages: the settings, and the controls (one key or mouse button per action, changed by pressing it).
// Everything is kept in pc_options.txt in the first save folder, so it is shared by the save slots. Volumes are not
// here: the game's own Options screen has them.
#pragma once
#include <algorithm>
#include <cmath>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "zc_quit.h"

enum class Act { Shop, Orders, Map, Cookbook, Zombies, Fridge, Storage, Left, Right, Up, Down, ZoomIn, ZoomOut, Back, Speed, FullScreen, Mute, Options, HdArt, Count };

struct ActInfo { const char *id, *label, *key; int hud; };   // hud: the game's own number of that button (GameStateCafe::onHudButtonPress), or -1
static const ActInfo ACTS[int(Act::Count)] = {
    {"shop", "Shop", "1", 1}, {"orders", "Orders", "2", 3}, {"map", "Map", "3", 4}, {"cookbook", "Cookbook", "4", 6},
    {"zombies", "Zombies", "5", 7}, {"fridge", "Fridge", "6", 2}, {"storage", "Storage", "7", 9},
    {"left", "Move left", "Left", -1}, {"right", "Move right", "Right", -1}, {"up", "Move up", "Up", -1}, {"down", "Move down", "Down", -1},
    {"zoom_in", "Zoom in", "WheelUp", -1}, {"zoom_out", "Zoom out", "WheelDown", -1}, {"back", "Back", "MouseRight", -1},
    {"speed", "Game speed", "Tab", -1}, {"full_screen", "Full screen", "F11", -1}, {"mute", "Mute", "M", -1}, {"options", "PC Options", "F1", -1},
    {"hd_art", "HD art", "F2", -1}};

struct PcOptions {
    bool fullscreen = false, mute = false, hd = true, free_toxin = false;
    int speed = 1, slot = 1;
    std::string key[int(Act::Count)];
    PcOptions() { reset_keys(); }
    void reset_keys() { for (int i = 0; i < int(Act::Count); i++) key[i] = ACTS[i].key; }
    int action(const std::string& k) const {
        for (int i = 0; i < int(Act::Count); i++) if (key[i] == k) return i;
        return -1;
    }
    void bind(int a, const std::string& k) {             // one action per key: whoever had it loses it
        for (auto& o : key) if (o == k) o = "-";
        key[a] = k;
    }
    void next_speed() { speed = speed == 1 ? 2 : speed == 2 ? 4 : 1; }

    void load(const std::string& file) {
        std::ifstream in(file); std::string line;
        while (std::getline(in, line)) {
            std::istringstream l(line); std::string k, v;
            if (!(l >> k >> v)) continue;
            int n = std::atoi(v.c_str());
            if (k == "fullscreen") fullscreen = n != 0; else if (k == "mute") mute = n != 0; else if (k == "hd") hd = n != 0;
            else if (k == "free_toxin") free_toxin = n != 0; else if (k == "speed") speed = n == 2 || n == 4 ? n : 1;
            else if (k == "slot") slot = std::clamp(n, 1, 3);
            else for (int i = 0; i < int(Act::Count); i++) if (k == std::string("key_") + ACTS[i].id) key[i] = v;
        }
    }
    void save(const std::string& file) const {
        std::ofstream o(file);
        o << "fullscreen " << fullscreen << "\nmute " << mute << "\nhd " << hd << "\nfree_toxin " << free_toxin << "\nspeed " << speed << "\nslot " << slot << "\n";
        for (int i = 0; i < int(Act::Count); i++) o << "key_" << ACTS[i].id << " " << key[i] << "\n";
    }
};

struct OptionsScreen {
    bool open = false;
    int page = 0;                              // 0 the settings, 1 the controls
    int row = 0, pressed = -1;                 // the row the keys act on; the part under the finger
    int waiting = -1;                          // controls: the action that takes the next key
    bool slot_used[3] = {};                    // which save slots hold a cafe
    enum Part { FullScreen, Mute, Hd, FreeToxin, Speed, Slot, Controls, Close = 50, Reset, Done, None = -1 };
    static constexpr int ROWS = 7, NACT = int(Act::Count), HALF = (NACT + 1) / 2;

    // places in the menu sheet
    static constexpr float TICKED[4] = {618, 1466, 45, 41}, UNTICKED[4] = {664, 1466, 45, 41}, CROSS[4] = {1576, 628, 45, 42};
    // places on the 480 x 320 game screen
    static constexpr float PX = 40, PY = 30, PW = 400, PH = 260;

    struct Box { float x, y, w, h; bool has(float px, float py) const { return px >= x && px < x + w && py >= y && py < y + h; } };
    static Box row_box(int r) { return {PX + 45, PY + 42 + r * 25, PW - 90, 24}; }
    static Box act_box(int a) { return {a < HALF ? PX + 22 : PX + PW / 2 + 4, PY + 42 + (a % HALF) * 17.5f, PW / 2 - 26, 17}; }
    static Box close_box() { return {PX + PW - 42, PY + 14, 24, 22.5f}; }
    static Box foot_box(int p) { return {p == Reset ? 240.f - 108 : 240.f + 8, PY + PH - 38, 100, 100 * 35.f / 180}; }

    int at(float x, float y) const {
        Box c = close_box(); c = {c.x - 6, c.y - 6, c.w + 12, c.h + 12};
        if (c.has(x, y)) return Close;
        if (page == 0) { for (int r = 0; r < ROWS; r++) if (row_box(r).has(x, y)) return r; return None; }
        for (int a = 0; a < NACT; a++) if (act_box(a).has(x, y)) return a;
        return foot_box(Reset).has(x, y) ? int(Reset) : foot_box(Done).has(x, y) ? int(Done) : int(None);
    }
    void show(bool on) { open = on; page = 0; row = 0; waiting = pressed = -1; }
    void back() { if (waiting >= 0) waiting = -1; else if (page) { page = 0; row = Controls; } else open = false; }
    // each returns true when a setting changed
    bool act(int part, PcOptions& o) {
        if (part == Close) { show(false); return false; }
        if (page == 1) {
            if (part == Done) { back(); return false; }
            if (part == Reset) { o.reset_keys(); waiting = -1; return true; }
            waiting = row = part; return false;
        }
        switch (part) {
        case FullScreen: o.fullscreen = !o.fullscreen; return true;
        case Mute: o.mute = !o.mute; return true;
        case Hd: o.hd = !o.hd; return true;
        case FreeToxin: o.free_toxin = !o.free_toxin; return true;
        case Speed: o.next_speed(); return true;
        case Slot: o.slot = o.slot % 3 + 1; return true;
        case Controls: page = 1; row = 0; return false;
        }
        return false;
    }
    bool touch(bool down, float x, float y, PcOptions& o) {
        int p = at(x, y);
        if (down) { pressed = p; if (p >= 0 && p < Close) row = p; return false; }
        bool same = p != None && p == pressed;
        pressed = None;
        return same && act(p, o);
    }
    bool key(const std::string& k, PcOptions& o) {
        if (waiting >= 0) { if (k == "Alt+Enter") return false; o.bind(waiting, k); waiting = -1; return true; }
        int n = page ? NACT : ROWS;
        if (k == "Up" || k == "WheelUp") { row = (row + n - 1) % n; return false; }
        if (k == "Down" || k == "WheelDown") { row = (row + 1) % n; return false; }
        if (page && (k == "Left" || k == "Right")) { row = row < HALF ? std::min(row + HALF, NACT - 1) : row - HALF; return false; }
        return (k == "Left" || k == "Right" || k == "Enter" || k == "Space") && act(row, o);
    }

    static std::string shown(const std::string& k) {     // a key as the page writes it (the font has plain letters only)
        if (k == "WheelUp") return "Wheel up"; if (k == "WheelDown") return "Wheel down";
        if (k == "MouseRight") return "Right click"; if (k == "MouseMiddle") return "Middle click"; if (k == "MouseForward") return "Mouse forward";
        if (k == "PageUp") return "Page up"; if (k == "PageDown") return "Page down";
        return k;
    }
    void draw(rb::GLES& gl, QuitDialog& art, const PcOptions& o) {
        if (!open || !art.ready) return;
        const float dim[4] = {0, 0, 0, 0.5f}, white[4] = {1, 1, 1, 1}, shade[4] = {0.7f, 0.7f, 0.7f, 1}, picked[4] = {1, 0.85f, 0.3f, 1}, lit[4] = {1, 1, 1, 0.12f};
        gl.overlay_quad(0, 1, 1, 0, 0, 1, 1, 0, 0, float(gl.game_w()), float(gl.game_h()), dim);
        art.sheet.draw(gl, QuitDialog::PANEL[0], QuitDialog::PANEL[1], QuitDialog::PANEL[2], QuitDialog::PANEL[3], PX, PY, PW, PH);
        float lh = float(art.font.line_h);
        art.font.draw_centred(gl, page ? "Controls" : "PC Options", 240, PY + 16, 19 / lh, white);
        auto img = [&](Box b, const float s[4], bool down) { art.sheet.draw(gl, s[0], s[1], s[2], s[3], b.x, b.y, b.w, b.h, down ? shade : white); };
        auto right = [&](const std::string& t, float x, float y, float h, const float* c) { art.font.draw(gl, t, x - art.font.width(t, h / lh), y, h / lh, c); };
        img(close_box(), CROSS, pressed == Close);
        if (page == 0) {
            const char* labels[ROWS] = {"Full screen", "Mute all sound", "HD art", "Free toxin", "Game speed", "Save slot", "Controls"};
            for (int r = 0; r < ROWS; r++) {
                Box b = row_box(r); const float* c = r == row ? picked : white;
                art.font.draw(gl, labels[r], b.x + 4, b.y + 5, 14 / lh, c);
                bool tick = r == FullScreen ? o.fullscreen : r == Mute ? o.mute : r == Hd ? o.hd : o.free_toxin;
                if (r <= FreeToxin) img({b.x + b.w - 30, b.y + 1, 24, 22}, tick ? TICKED : UNTICKED, pressed == r);
                else right(r == Speed ? std::to_string(o.speed) + "x" : r == Slot ? std::to_string(o.slot) + (slot_used[o.slot - 1] ? "" : " (new game)") : "Change", b.x + b.w - 8, b.y + 5, 14, c);
            }
            const char* say = row == Hd ? "Sharper pictures, or the original ones" : row == FreeToxin ? "The toxin shop gives toxin without paying" : row == Slot ? "The other cafe opens when you close this page"
                            : row == Speed ? "Real time timers keep the clock's speed" : "Arrows and Enter, or the mouse";
            art.font.draw_centred(gl, say, 240, PY + PH - 32, 10.5f / lh, shade);
            return;
        }
        for (int a = 0; a < NACT; a++) {
            Box b = act_box(a); const float* c = a == waiting || (a == row && waiting < 0) ? picked : white;
            if (a == row) gl.overlay_quad(0, 1, 1, 0, 0, 1, 1, b.x, b.y, b.w, b.h, lit);
            art.font.draw(gl, ACTS[a].label, b.x + 4, b.y + 3, 11 / lh, c);
            right(a == waiting ? "Press a key" : shown(o.key[a]), b.x + b.w - 4, b.y + 3, 11, c);
        }
        img(foot_box(Reset), QuitDialog::RED, pressed == Reset); img(foot_box(Done), QuitDialog::GREEN, pressed == Done);
        for (int p : {int(Reset), int(Done)}) {
            Box b = foot_box(p); art.font.draw_centred(gl, p == Reset ? "RESET" : "DONE", b.x + b.w / 2, b.y + 4, 11 / lh, white);
        }
    }
};

// A short line of text near the bottom of the screen, gone by itself (Android's toast, and the PC layer's answers)
struct Toast {
    std::string text; int left = 0;
    void say(const std::string& t, int frames = 150) { text = t; left = frames; }
    void draw(rb::GLES& gl, QuitDialog& art) {
        if (left <= 0 || !art.ready) return;
        left--;
        float a = std::min(1.0f, left / 20.0f), s = 12.0f / art.font.line_h, w = std::min(440.0f, art.font.width(text, s) + 24);
        const float back[4] = {0, 0, 0, 0.75f * a}, ink[4] = {1, 1, 1, a};
        gl.overlay_quad(0, 1, 1, 0, 0, 1, 1, 240 - w / 2, 282, w, 22, back);
        art.font.draw_centred(gl, text, 240, 286, s, ink);
    }
};
