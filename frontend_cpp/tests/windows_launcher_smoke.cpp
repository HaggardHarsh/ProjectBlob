#include "app/chat_launcher.h"
#include <windows.h>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <thread>
#include <vector>

int wmain(int argc, wchar_t** argv) {
    namespace fs = std::filesystem;
    if (argc >= 3 && std::wstring(argv[1]) == L"-m") {
        DWORD mode = 0;
        const bool console = GetConsoleMode(GetStdHandle(STD_INPUT_HANDLE), &mode) != 0;
        const wchar_t* marker = _wgetenv(L"BLOB_CHAT_MARKER");
        if (!marker) return 2;
        std::ofstream file{fs::path(marker)};
        file << (console && std::wstring(argv[2]) == L"blob.desktop" ? "ok" : "failed");
        return file ? 0 : 3;
    }
    const auto temporary = fs::temp_directory_path();
    const auto root = temporary / (L"blob-launcher-" + std::to_wstring(GetCurrentProcessId()));
    try {
        if (fs::exists(root)) throw std::runtime_error("Launcher test directory already exists");
        const auto directory = root / L"spaces \u00fc \u672c\u5730";
        fs::create_directories(directory);
        std::vector<wchar_t> module(32768);
        const DWORD length = GetModuleFileNameW(nullptr, module.data(), DWORD(module.size()));
        if (!length || length == module.size()) throw std::runtime_error("Cannot find test executable");
        const auto executable = directory / L"pyth\u00f6n.exe";
        fs::copy_file(fs::path(std::wstring(module.data(), length)), executable);
        const auto marker = directory / L"launched.txt";
        _wputenv_s(L"BLOB_CHAT_PYTHON", executable.c_str());
        _wputenv_s(L"BLOB_CHAT_MARKER", marker.c_str());
        ChatLauncher launcher;
        if (!launcher.launch() || launcher.launch()) throw std::runtime_error("Launch was not coalesced");
        const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(8);
        std::string result;
        while (std::chrono::steady_clock::now() < deadline) {
            launcher.poll();
            std::ifstream file(marker);
            if ((file >> result) && result == "ok") break;
            std::this_thread::sleep_for(std::chrono::milliseconds(25));
        }
        if (result != "ok") throw std::runtime_error("Unicode path or console input launch failed");
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
        launcher.poll();
        if (!fs::equivalent(root.parent_path(), temporary)) throw std::runtime_error("Unexpected test directory");
        fs::remove_all(root);
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
