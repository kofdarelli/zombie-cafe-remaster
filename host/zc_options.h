// The PC options screen (Windows and Mac), in the game's own art: its chalkboard, tick boxes and X button
// (assets/images/menuImages.png) and its "A Love of Thunder" font, all loaded by the quit dialog. It opens with F1 or
// from the quit dialog's OPTIONS button; like that dialog, the game keeps running underneath and the finger goes here.
// Settings are kept in pc_options.txt beside the saves. Volumes are not here: the game's own Options screen has them.
#pragma once
#include <sstream>
#include <string>
#include <vector>

#include "zc_quit.h"

struct PcOptions {
    bool fullscreen = false, mute = false;

    void load(rb::Files& fs) {
        std::vector<rb::u8> b;
        if (!fs.read("pc_options.txt", b, rb::Files::Saved)) return;
        std::istringstream in(std::string(b.begin(), b.end())); std::string k; int v;
        while (in >> k >> v) { if (k == "fullscreen") fullscreen = v != 0; else if (k == "mute") mute = v != 0; }
    }
    void save(rb::Files& fs) const {
        std::string t = "fullscreen " + std::to_string(int(fullscreen)) + "\nmute " + std::to_string(int(mute)) + "\n";
        fs.write("pc_options.txt", std::vector<rb::u8>(t.begin(), t.end()));
    }
};

struct OptionsScreen {
    bool open = false;
    int row = 0, pressed = -1;                 // the row the keys act on; the part under the finger
    enum Part { FullScreen, Mute, Close, None = -1 };

    // places in the menu sheet
    static constexpr float TICKED[4] = {618, 1466, 45, 41}, UNTICKED[4] = {664, 1466, 45, 41}, CROSS[4] = {1576, 628, 45, 42};
    // places on the 480 x 320 game screen
    static constexpr float PX = 95, PY = 88, PW = 290, PH = 290 * 237.0f / 485, LABEL = PX + 40, TICK = PX + 228;

    static float mid(int r) { return PY + 54 + r * 28; }
    struct Box { float x, y, w, h; };
    static Box box(int part) { return part == Close ? Box{PX + PW - 36, PY + 10, 22, 20.5f} : Box{TICK, mid(part) - 10, 22, 20}; }
    static int at(float x, float y) {          // a tick's whole row counts, and a little around the X
        for (int p = 0; p < 2; p++) if (x >= LABEL - 6 && x < TICK + 28 && y >= mid(p) - 13 && y < mid(p) + 13) return p;
        Box b = box(Close); return x >= b.x - 6 && x < b.x + b.w + 6 && y >= b.y - 4 && y < b.y + b.h + 4 ? int(Close) : int(None);
    }
    // each returns true when a setting changed
    bool act(int part, PcOptions& o) {
        if (part == Close) { open = false; return false; }
        bool& v = part == FullScreen ? o.fullscreen : o.mute; v = !v; return true;
    }
    bool touch(bool down, float x, float y, PcOptions& o) {
        int p = at(x, y);
        if (down) { pressed = p; if (p == FullScreen || p == Mute) row = p; return false; }
        bool same = p != None && p == pressed;
        pressed = None;
        return same && act(p, o);
    }
    bool key(const std::string& k, PcOptions& o) {
        if (k == "Up" || k == "Down") { row = 1 - row; return false; }
        return (k == "Left" || k == "Right" || k == "Enter" || k == "Space") && act(row, o);
    }

    void draw(rb::GLES& gl, QuitDialog& art, const PcOptions& o) {
        if (!open || !art.ready) return;
        const float dim[4] = {0, 0, 0, 0.5f}, white[4] = {1, 1, 1, 1}, shade[4] = {0.7f, 0.7f, 0.7f, 1}, picked[4] = {1, 0.85f, 0.3f, 1};
        gl.overlay_quad(0, 1, 1, 0, 0, 1, 1, 0, 0, float(gl.game_w()), float(gl.game_h()), dim);
        art.sheet.draw(gl, QuitDialog::PANEL[0], QuitDialog::PANEL[1], QuitDialog::PANEL[2], QuitDialog::PANEL[3], PX, PY, PW, PH);
        float lh = float(art.font.line_h);
        art.font.draw_centred(gl, "PC Options", 240, PY + 12, 17 / lh, white);
        auto part = [&](int p, const float s[4]) { Box b = box(p); art.sheet.draw(gl, s[0], s[1], s[2], s[3], b.x, b.y, b.w, b.h, pressed == p ? shade : white); };
        const char* labels[2] = {"Full screen", "Mute all sound"};
        for (int r = 0; r < 2; r++) art.font.draw(gl, labels[r], LABEL, mid(r) - 6.5f, 13 / lh, r == row ? picked : white);
        part(FullScreen, o.fullscreen ? TICKED : UNTICKED); part(Mute, o.mute ? TICKED : UNTICKED); part(Close, CROSS);
        art.font.draw_centred(gl, "Keys:  F1 this page   F11 full screen   M mute", 240, PY + PH - 32, 10 / lh, shade);
    }
};
