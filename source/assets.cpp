#include "assets.h"
#include <map>
#include <cstdio>

#if defined(_WIN32)
    #ifndef WIN32_LEAN_AND_MEAN
        #define WIN32_LEAN_AND_MEAN
    #endif
    #include <windows.h>
#elif defined(__APPLE__)
    #include <mach-o/dyld.h>
#else
    #include <unistd.h>
#endif

namespace assets {

// All paths are UTF-8, like SDL 1.2 (SDL_RWFromFile converts UTF-8 to UTF-16
// on Windows). Our own file accesses go through open_file() for the same reason.
#if defined(_WIN32)
std::wstring to_utf16(const std::string& s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, NULL, 0);
    if (n <= 0) return L"";
    std::wstring w((size_t)n, L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, &w[0], n);
    w.resize((size_t)n - 1);
    return w;
}

std::string to_utf8(const wchar_t* w) {
    int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, NULL, 0, NULL, NULL);
    if (n <= 0) return "";
    std::string s((size_t)n, '\0');
    WideCharToMultiByte(CP_UTF8, 0, w, -1, &s[0], n, NULL, NULL);
    s.resize((size_t)n - 1);
    return s;
}
#endif

FILE* open_file(const std::string& path, const char* mode) {
#if defined(_WIN32)
    return _wfopen(to_utf16(path).c_str(), to_utf16(mode).c_str());
#else
    return fopen(path.c_str(), mode);
#endif
}

// Folder containing the executable, with a trailing separator ("" if unknown).
static std::string get_base_path() {
#if defined(_WIN32)
    wchar_t wbuf[4096];
    DWORD n = GetModuleFileNameW(NULL, wbuf, (DWORD)(sizeof(wbuf) / sizeof(wbuf[0])));
    if (n == 0 || n >= sizeof(wbuf) / sizeof(wbuf[0])) return "";
    std::string path = to_utf8(wbuf);
#elif defined(__APPLE__)
    char buf[4096];
    uint32_t size = sizeof(buf);
    if (_NSGetExecutablePath(buf, &size) != 0) return "";
    std::string path(buf);
#else
    char buf[4096];
    ssize_t n = readlink("/proc/self/exe", buf, sizeof(buf) - 1);
    if (n <= 0) return "";
    std::string path(buf, (size_t)n);
#endif
    size_t sep = path.find_last_of("/\\");
    return (sep == std::string::npos) ? "" : path.substr(0, sep + 1);
}

static std::map<std::string, SDL_Surface*> g_images;
static std::map<std::string, TTF_Font*> g_fonts;

std::string get_asset_path(const char* name) {
    if (!name || name[0] == '\0') return "";

    const char* prefixes[] = {
        "assets/",
        "assets/images/",
        "assets/sounds/",
        "assets/fonts/",
        "../assets/",
        "../assets/images/",
        "../assets/sounds/",
        "../assets/fonts/",
        ""
    };

    // Search next to the executable first, then relative to the working
    // directory, so the game works whatever folder it is launched from.
    static const std::string base = get_base_path();
    const std::string roots[2] = { base, "" };

    for (const std::string& root : roots) {
        for (const char* prefix : prefixes) {
            std::string cand = root + prefix + name;
            FILE* f = open_file(cand, "rb");
            if (f) {
                fclose(f);
                return cand;
            }
        }
        if (root.empty()) break;
    }

    return std::string(name);
}

SDL_Surface* get_image(const std::string& filename) {
    auto it = g_images.find(filename);
    if (it != g_images.end()) {
        return it->second;
    }

    std::string path = get_asset_path(filename.c_str());
    SDL_Surface* surf = SDL_LoadBMP(path.c_str());
    if (!surf) {
        fprintf(stderr, "Avertissement : impossible de charger l'image BMP : %s (chemin résolu: %s)\n",
                filename.c_str(), path.c_str());
        return NULL;
    }

    g_images[filename] = surf;
    return surf;
}

TTF_Font* get_font(const std::string& filename, int point_size) {
    std::string key = filename + "@" + std::to_string(point_size);
    auto it = g_fonts.find(key);
    if (it != g_fonts.end()) {
        return it->second;
    }

    std::string path = get_asset_path(filename.c_str());
    TTF_Font* font = TTF_OpenFont(path.c_str(), point_size);
    if (!font) {
        fprintf(stderr, "Avertissement : impossible de charger la police : %s (chemin résolu: %s) : %s\n",
                filename.c_str(), path.c_str(), TTF_GetError());
        return NULL;
    }

    g_fonts[key] = font;
    return font;
}

void cleanup() {
    for (auto& pair : g_images) {
        if (pair.second) {
            SDL_FreeSurface(pair.second);
        }
    }
    g_images.clear();

    for (auto& pair : g_fonts) {
        if (pair.second) {
            TTF_CloseFont(pair.second);
        }
    }
    g_fonts.clear();
}

} // namespace assets
