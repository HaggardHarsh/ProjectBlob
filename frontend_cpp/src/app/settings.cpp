#include "app/settings.h"
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <sstream>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

std::string DesktopSettings::defaultPath() {
#ifdef _WIN32
    const wchar_t* data = _wgetenv(L"BLOB_DATA_DIR");
    const wchar_t* local = _wgetenv(L"LOCALAPPDATA");
    if (data) return (std::filesystem::path(data) / L"frontend.conf").u8string();
    return local ? (std::filesystem::path(local) / L"ProjectBlob/frontend.conf").u8string() : "";
#endif
    const char* xdg = std::getenv("XDG_CONFIG_HOME");
    const char* home = std::getenv("HOME");
    if (xdg && std::filesystem::path(xdg).is_absolute()) return std::string(xdg) + "/projectblob/frontend.conf";
    return home ? std::string(home) + "/.config/projectblob/frontend.conf" : "";
}

DesktopSettings DesktopSettings::load(const std::string& path) {
    DesktopSettings settings;
    std::error_code error;
    if (std::filesystem::file_size(std::filesystem::u8path(path), error) > 4096 || error) return settings;
    std::ifstream file(std::filesystem::u8path(path));
    std::string line, key;
    bool hasX = false, hasY = false;
    for (int count = 0; count < 16 && std::getline(file, line); ++count) {
        if (line.size() > 256) break;
        std::istringstream row(line);
        if (!(row >> key)) continue;
        if (key == "scale") { float value; if (row >> value && std::isfinite(value)) settings.scale = std::clamp(value, 0.75f, 2.0f); }
        else if (key == "reduced_motion") { int value; if (row >> value) settings.reducedMotion = value == 1; }
        else if (key == "x") hasX = bool(row >> settings.x);
        else if (key == "y") hasY = bool(row >> settings.y);
    }
    settings.positioned = hasX && hasY;
    return settings;
}

bool DesktopSettings::save(const std::string& path) const {
    if (path.empty()) return false;
    try {
        const auto target = std::filesystem::u8path(path);
        std::filesystem::create_directories(target.parent_path());
        const auto temporary = path + ".tmp";
        std::ofstream file(std::filesystem::u8path(temporary), std::ios::trunc);
        file << "scale " << scale << "\nreduced_motion " << reducedMotion << '\n';
        if (positioned) file << "x " << x << "\ny " << y << '\n';
        file.close();
        if (!file) return false;
#ifdef _WIN32
        if (!MoveFileExW(std::filesystem::u8path(temporary).c_str(), target.c_str(),
                         MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) return false;
#else
        std::filesystem::rename(std::filesystem::u8path(temporary), target);
#endif
        return true;
    } catch (const std::filesystem::filesystem_error&) { return false; }
}
