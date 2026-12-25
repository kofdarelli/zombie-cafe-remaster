// Android entry: a NativeActivity (no Java code of ours) that runs the same driver as the PC build.
// Tapped by a player: the game files come out of our own APK into the app's private folder, and it plays with sound.
// A test: <files>/args.txt in the external files folder holds the options (the same words as on the PC command line), and
// the game files are there too: <files>/original/unpacked/{lib/armeabi,assets,res/raw}. Everything the driver prints goes
// to logcat under the tag zc_host; results are written to <files>/build/host/.
#include <android/log.h>
#include <android/native_window.h>
#include <android/window.h>
#include <android_native_app_glue.h>
#include <pthread.h>
#include <unistd.h>

#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "android_files.h"
#include "gles.h"

int zc_main(int argc, char** argv);

static android_app* g_app = nullptr;
static bool g_window = false;
static int g_pipe[2];

static void* log_thread(void*) {
    char buf[1024]; std::string line;
    ssize_t n;
    while ((n = read(g_pipe[0], buf, sizeof buf)) > 0) {
        for (ssize_t i = 0; i < n; i++) {
            if (buf[i] == '\n') { __android_log_write(ANDROID_LOG_INFO, "zc_host", line.c_str()); line.clear(); }
            else line += buf[i];
        }
    }
    return nullptr;
}

static void on_cmd(android_app* app, int32_t cmd) {
    if (cmd == APP_CMD_INIT_WINDOW) g_window = app->window != nullptr;
    else if (cmd == APP_CMD_TERM_WINDOW) g_window = false;
    else if (cmd == APP_CMD_LOW_MEMORY) rb::android_low_memory();
}

static int32_t on_input(android_app*, AInputEvent* e) {
    if (AInputEvent_getType(e) == AINPUT_EVENT_TYPE_KEY && AKeyEvent_getKeyCode(e) == AKEYCODE_BACK) {
        if (AKeyEvent_getAction(e) == AKEY_EVENT_ACTION_UP) rb::android_back();
        return 1;                                        // ours: the system must not close the app
    }
    if (AInputEvent_getType(e) != AINPUT_EVENT_TYPE_MOTION) return 0;
    int32_t act = AMotionEvent_getAction(e) & AMOTION_EVENT_ACTION_MASK;
    float x = AMotionEvent_getX(e, 0), y = AMotionEvent_getY(e, 0);         // the game takes the first finger
    if (act == AMOTION_EVENT_ACTION_DOWN || act == AMOTION_EVENT_ACTION_UP) rb::android_touch(act == AMOTION_EVENT_ACTION_DOWN, x, y);
    else if (act == AMOTION_EVENT_ACTION_MOVE) rb::android_touch(false, x, y, true);
    return 1;
}

static bool poll(int timeout_ms) {
    int events; android_poll_source* src;
    while (ALooper_pollOnce(timeout_ms, nullptr, &events, reinterpret_cast<void**>(&src)) >= 0) {
        if (src) src->process(g_app, src);
        if (g_app->destroyRequested) return false;
        timeout_ms = 0;
    }
    return true;
}

void android_main(android_app* app) {
    g_app = app;
    app->onAppCmd = on_cmd;
    app->onInputEvent = on_input;
    setvbuf(stdout, nullptr, _IOLBF, 0); setvbuf(stderr, nullptr, _IONBF, 0);
    pipe(g_pipe); dup2(g_pipe[1], 1); dup2(g_pipe[1], 2);
    pthread_t t; pthread_create(&t, nullptr, log_thread, nullptr); pthread_detach(t);

    while (!g_window) if (!poll(-1)) return;          // the window comes once the activity is on screen
    ANativeActivity_setWindowFlags(app->activity, AWINDOW_FLAG_KEEP_SCREEN_ON, 0);   // no settings changed: only while running
    std::printf("zc_host: window %dx%d\n", ANativeWindow_getWidth(app->window), ANativeWindow_getHeight(app->window));
    std::string dir = app->activity->externalDataPath ? app->activity->externalDataPath : "";
    // saves of real play go to the app's private files folder, as the original's getFilesDir (tests keep their own)
    std::string user = app->activity->internalDataPath ? app->activity->internalDataPath : dir;
    std::ifstream f(dir + "/args.txt");
    bool test = bool(f);
    if (!test) {
        std::string error, own = rb::android_game_files(app->activity->assetManager, user, error);
        if (!error.empty()) std::printf("zc_host: game files: %s\n", error.c_str());
        if (!own.empty()) dir = own;
    }
    std::vector<std::string> words = {"zc_host", dir, "--user-dir", user};
    if (!test) { words.push_back("--play"); words.push_back("--sound"); }
    for (std::string w; f >> w;) words.push_back(w);
    std::vector<char*> argv;
    for (auto& w : words) argv.push_back(w.data());
    std::printf("zc_host: game folder %s, %zu options\n", dir.c_str(), words.size() - 4);
    // the pump: a lost window (folding moves the app to the other screen) waits for the new one, then draws on it
    rb::set_android_window(app->window, [] {
        if (!poll(0)) return false;
        if (g_window) return true;
        std::printf("zc_host: window lost, waiting for the next one\n");
        rb::android_window_lost();
        while (!g_window) if (!poll(-1)) return false;
        std::printf("zc_host: new window %dx%d\n", ANativeWindow_getWidth(g_app->window), ANativeWindow_getHeight(g_app->window));
        return rb::android_window_new(g_app->window);
    });
    int rc = zc_main(int(argv.size()), argv.data());
    std::printf("zc_host finished: %d\n", rc);
    std::fflush(stdout);
    usleep(200000);                                     // let the log thread drain
    ANativeActivity_finish(app->activity);
    while (poll(-1)) {}
}
