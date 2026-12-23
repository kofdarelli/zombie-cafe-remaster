// The Help and About pages. On a phone they are web pages from the APK (assets/data/help_google.html, about.html) in
// an Android WebView laid over the Help screen's blackboard: LaunchURL loads one, ShowWebView and HideWebView show and
// hide it (read from classes.dex). Here the same files are laid out as text in the game's own font, in the pages' own
// colours; a finger drag, the mouse wheel or the arrow keys scroll, and links inside the page jump. Links to web sites
// do nothing (they are gone, and the remaster uses no network).
#pragma once
#include <algorithm>
#include <cctype>
#include <map>
#include <string>
#include <vector>

#include "machine.h"
#include "overlay.h"

struct PageView {
    // the blackboard's inside, on the 480 x 320 game screen
    static constexpr float X = 62, Y = 66, W = 376, H = 162;
    struct Line { std::string text, link; float x = 0, y = 0, size = 10; int style = 0; };   // style 0 text, 1 heading, 2 bold, 3 rule
    std::vector<Line> lines;
    std::map<std::string, float> anchors;
    float height = 0, scroll = 0;
    bool dragging = false, moved = false; float start_y = 0, start_scroll = 0;

    static bool inside(float x, float y) { return x >= X - 12 && x < X + W + 12 && y >= Y - 6 && y < Y + H + 6; }
    void to(float s) { scroll = std::clamp(s, 0.0f, std::max(0.0f, height - H)); }

    void load(const std::vector<rb::u8>& html, const rb::BitmapFont& font) {
        lines.clear(); anchors.clear(); height = 0; scroll = 0; dragging = false;
        std::string s(html.begin(), html.end()), text, link;
        size_t rule = s.find("body {"), rule_end = s.find('}', rule);
        bool centre = rule != std::string::npos && s.substr(rule, rule_end - rule).find("text-align: center") != std::string::npos;
        std::vector<int> lists;                             // the item number reached in each open list
        std::vector<std::string> kinds;                     // "1", "a" or "-" for each open list
        int style = 0; float size = 10, y = 0; std::string mark;
        auto trim = [](std::string t) {
            size_t a = t.find_first_not_of(' '), b = t.find_last_not_of(' ');
            return a == std::string::npos ? std::string() : t.substr(a, b - a + 1);
        };
        auto flush = [&] {
            std::string t = trim(text); text.clear();
            if (t.empty()) return;
            float in = 14.0f * float(lists.size()), k = size / font.line_h;
            if (!mark.empty()) lines.push_back({mark, "", in - font.width(mark, k) - 3, y, size, style});
            mark.clear();
            for (auto& l : font.wrap(t, k, W - in)) {
                lines.push_back({l, link, centre ? (W - font.width(l, k)) / 2 : in, y, size, style});
                y += size * 1.2f;
            }
        };
        auto attr = [](const std::string& tag, const std::string& name) {
            auto p = tag.find(name + "=\""); if (p == std::string::npos) return std::string();
            p += name.size() + 2; return tag.substr(p, tag.find('"', p) - p);
        };
        size_t i = s.find("<body"); if (i == std::string::npos) i = 0;
        while (i < s.size()) {
            char c = s[i];
            if (c == '<') {
                size_t e = s.find('>', i); if (e == std::string::npos) break;
                std::string tag = s.substr(i + 1, e - i - 1), n; i = e + 1;
                for (char t : tag) { if (std::isspace((unsigned char)t) || (t == '/' && !n.empty())) break; n += char(std::tolower((unsigned char)t)); }
                if (n == "br" || n == "/br") { if (trim(text).empty()) y += size * 0.6f; flush(); }
                else if (n == "p" || n == "/p") { flush(); y += 4; }
                else if (n[0] == 'h' && n.size() == 2 && std::isdigit((unsigned char)n[1])) { flush(); y += 6; style = 1; size = n[1] <= '2' ? 15.0f : 13.0f; }
                else if (n[0] == '/' && n.size() == 3 && n[1] == 'h' && std::isdigit((unsigned char)n[2])) { flush(); y += 2; style = 0; size = 10; }
                else if (n == "hr") { flush(); y += 8; lines.push_back({"", "", 0, y, 1, 3}); y += 9; }
                else if (n == "b" || n == "strong") style = style == 1 ? 1 : 2;
                else if (n == "/b" || n == "/strong") style = style == 1 ? 1 : 0;
                else if (n == "dt") { flush(); style = 2; }
                else if (n == "/dt") { flush(); style = 0; }
                else if (n == "/dd") { flush(); y += 5; }
                else if (n == "ol" || n == "ul") {
                    flush(); lists.push_back(0);
                    kinds.push_back(n == "ul" ? "-" : tag.find("alpha") != std::string::npos ? "a" : "1");
                } else if (n == "/ol" || n == "/ul") { flush(); if (!lists.empty()) { lists.pop_back(); kinds.pop_back(); } y += 3; }
                else if (n == "li") {
                    flush(); y += 1.5f;
                    if (!lists.empty()) {
                        int k = ++lists.back();
                        mark = kinds.back() == "-" ? "-" : kinds.back() == "a" ? std::string(1, char('a' + (k - 1) % 26)) + "." : std::to_string(k) + ".";
                    }
                } else if (n == "/li" || n == "dd") flush();
                else if (n == "div") { flush(); if (tag.find("center") != std::string::npos) centre = true; }
                else if (n == "/div") flush();
                else if (n == "a") {
                    if (auto a = attr(tag, "name"); !a.empty()) { flush(); anchors[a] = y; }
                    if (auto h = attr(tag, "href"); !h.empty()) link = h;
                } else if (n == "/a") { if (!link.empty()) { flush(); link.clear(); } }
                continue;
            }
            if (c == '&') {
                size_t e = s.find(';', i);
                if (e != std::string::npos && e - i < 8) {
                    std::string n = s.substr(i + 1, e - i - 1);
                    int u = n[0] == '#' ? std::atoi(n.c_str() + 1) : n == "copy" ? 169 : n == "amp" ? '&' : n == "lt" ? '<' : n == "gt" ? '>' : n == "quot" ? '"' : ' ';
                    if (u == 169 && !font.glyphs.count(169)) text += "(c)"; else text += char(u);
                    i = e + 1; continue;
                }
            }
            if (std::isspace((unsigned char)c)) { if (!text.empty() && text.back() != ' ') text += ' '; } else text += c;
            i++;
        }
        flush();
        height = y + 6;
    }

    void down(float, float y) { dragging = true; moved = false; start_y = y; start_scroll = scroll; }
    void move(float, float y) {
        if (!dragging) return;
        if (std::abs(y - start_y) > 4) moved = true;
        if (moved) to(start_scroll + start_y - y);
    }
    void up(float x, float y) {                    // a tap, not a drag: follow a link inside the page
        if (dragging && !moved)
            for (auto& l : lines)
                if (l.link.size() > 1 && l.link[0] == '#' && y - Y + scroll >= l.y - 1 && y - Y + scroll < l.y + l.size * 1.2f && x >= X + l.x - 20)
                    if (auto a = anchors.find(l.link.substr(1)); a != anchors.end()) { to(a->second); break; }
        dragging = false;
    }
    bool key(const std::string& k) {
        if (k == "WheelUp" || k == "Up") to(scroll - 24);
        else if (k == "WheelDown" || k == "Down") to(scroll + 24);
        else if (k == "PageUp") to(scroll - H * 0.9f);
        else if (k == "PageDown" || k == "Space") to(scroll + H * 0.9f);
        else if (k == "Home") to(0);
        else if (k == "End") to(height);
        else return false;
        return true;
    }
    void draw(rb::GLES& gl, const rb::BitmapFont& font) {
        // the pages' own colours: #6A883B text, #944A40 links, lightened a little (they were made for Arial, not this font)
        const float text[4] = {0.56f, 0.72f, 0.32f, 1}, linked[4] = {0.83f, 0.43f, 0.37f, 1}, head[4] = {0.66f, 0.84f, 0.38f, 1}, bar[4] = {0.42f, 0.53f, 0.23f, 0.8f};
        gl.overlay_clip(X - 10, Y, W + 20, H);
        for (auto& l : lines) {
            float y = l.y - scroll;
            if (y > H || y + l.size * 1.3f < 0) continue;
            if (l.style == 3) { gl.overlay_quad(0, 1, 1, 0, 0, 1, 1, X + 10, Y + y, W - 20, 1, bar); continue; }
            font.draw(gl, l.text, X + l.x, Y + y, l.size / font.line_h, !l.link.empty() ? linked : l.style ? head : text);
        }
        if (height > H) {
            float h = std::max(12.0f, H * H / height);
            gl.overlay_quad(0, 1, 1, 0, 0, 1, 1, X + W + 6, Y + (H - h) * scroll / (height - H), 3, h, bar);
        }
    }
};
