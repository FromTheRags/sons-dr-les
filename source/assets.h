#ifndef ASSETS_H
#define ASSETS_H

#include "common.h"
#include <string>

namespace assets {

// Paths are UTF-8 (as SDL 1.2 expects); open_file() opens them on every platform
std::string get_asset_path(const char* name);
FILE* open_file(const std::string& path, const char* mode);
#if defined(_WIN32)
std::wstring to_utf16(const std::string& s);
std::string to_utf8(const wchar_t* w);
#endif
SDL_Surface* get_image(const std::string& filename);
TTF_Font* get_font(const std::string& filename, int point_size);
void cleanup();

} // namespace assets

#endif // ASSETS_H
