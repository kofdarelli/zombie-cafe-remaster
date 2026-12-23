// The quit dialog, drawn in the game's own art. On a phone ZombieCafeAndroid.onBackPressed asks the native
// HandleBackButton(); when it says true the Java opens a system AlertDialog (read from classes.dex):
// ShowAlertBox(3, ...) -> title "Exit Game", message = the text of assets/EXIT, buttons "Yes" and "No", not
// cancelable. Yes kills the game's process; No closes the dialog. The game keeps running underneath, the dialog takes
// the touches. Here the same dialog uses a chalkboard panel and the blank green and red buttons from the game's
// menu sheet (assets/images/menuImages.png) and its "A Love of Thunder" bitmap font (assets/fonts, 36 pt).
#pragma once
#include <string>
#include <vector>

#include "machine.h"
#include "overlay.h"

struct QuitDialog {
    bool open = false;
    int pressed = -1;                          // the button under a finger now: 0 yes, 1 no, 2 options
    bool options_button = false;               // PC only: a third button, to the PC options (zc_options.h)
    rb::OverlayImage sheet;
    rb::BitmapFont font;
    std::string title = "Exit Game", message;
    bool ready = false;

    // places in the menu sheet (pixels), found from its transparency
    static constexpr float PANEL[4] = {1115, 1543, 485, 237};
    static constexpr float GREEN[4] = {774, 1964, 179, 35};
    static constexpr float RED[4] = {593, 1964, 180, 35};
    // places on the 480 x 320 game screen
    static constexpr float PX = 95, PY = 88, PW = 290, PH = 290 * 237.0f / 485;
    static constexpr float BW = 100, BH = 100 * 35.0f / 180, BY = PY + PH - 36;
    static constexpr float YES_X = 240 - 8 - BW, NO_X = 240 + 8, OPT_X = 240 - BW / 2, OPT_Y = BY - BH - 4;

    bool load(rb::Files& fs) {
        std::vector<rb::u8> png, fnt, fpng, text;
        if (!fs.read("assets/images/menuImages.png", png, rb::Files::Packaged) ||
            !fs.read("assets/fonts/thunder_36pt.fnt.mid", fnt, rb::Files::Packaged) ||
            !fs.read("assets/fonts/thunder_36pt_0.png", fpng, rb::Files::Packaged)) return false;
        if (fs.read("assets/EXIT", text, rb::Files::Packaged)) message.assign(text.begin(), text.end());
        while (!message.empty() && (message.back() == '\n' || message.back() == '\r')) message.pop_back();
        if (message.empty()) message = "Are you sure you want to exit?";
        ready = sheet.load(png) && font.load(fnt, fpng);
        return ready;
    }

    static bool inside(float x, float y, float bx, float by = BY) { return x >= bx && x < bx + BW && y >= by && y < by + BH; }
    // a finger in game pixels; returns 0 when Yes was released on Yes, 1 for No, 2 for Options, -1 otherwise
    int touch(bool down, float x, float y) {
        int at = inside(x, y, YES_X) ? 0 : inside(x, y, NO_X) ? 1 : options_button && inside(x, y, OPT_X, OPT_Y) ? 2 : -1;
        if (down) { pressed = at; return -1; }
        int r = (at >= 0 && at == pressed) ? at : -1;
        pressed = -1;
        return r;
    }

    void draw(rb::GLES& gl) {
        if (!open || !ready) return;
        const float dim[4] = {0, 0, 0, 0.5f}, white[4] = {1, 1, 1, 1}, shade[4] = {0.7f, 0.7f, 0.7f, 1};
        gl.overlay_quad(0, 1, 1, 0, 0, 1, 1, 0, 0, float(gl.game_w()), float(gl.game_h()), dim);   // the screen behind dims
        sheet.draw(gl, PANEL[0], PANEL[1], PANEL[2], PANEL[3], PX, PY, PW, PH);
        float ts = 17.0f / font.line_h, ms = 12.0f / font.line_h, bs = 11.0f / font.line_h;
        font.draw_centred(gl, title, 240, PY + 12, ts, white);
        auto lines = font.wrap(message, ms, PW - 40);
        float y = PY + 36;
        for (auto& l : lines) { font.draw_centred(gl, l, 240, y, ms, white); y += font.line_h * ms; }
        sheet.draw(gl, GREEN[0], GREEN[1], GREEN[2], GREEN[3], YES_X, BY, BW, BH, pressed == 0 ? shade : white);
        sheet.draw(gl, RED[0], RED[1], RED[2], RED[3], NO_X, BY, BW, BH, pressed == 1 ? shade : white);
        float ly = BY + (BH - font.line_h * bs) / 2;
        font.draw_centred(gl, "YES", YES_X + BW / 2, ly, bs, white);
        font.draw_centred(gl, "NO", NO_X + BW / 2, ly, bs, white);
        if (options_button) {
            sheet.draw(gl, GREEN[0], GREEN[1], GREEN[2], GREEN[3], OPT_X, OPT_Y, BW, BH, pressed == 2 ? shade : white);
            font.draw_centred(gl, "PC OPTIONS", OPT_X + BW / 2, ly + OPT_Y - BY, bs, white);
        }
    }
};
