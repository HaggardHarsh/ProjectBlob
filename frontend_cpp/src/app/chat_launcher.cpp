#include "app/chat_launcher.h"

#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <utility>
#include <filesystem>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif
#ifdef __linux__
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>
extern char** environ;
#endif

ChatLauncher::ChatLauncher(std::string python) : python_(std::move(python)) {
#ifdef __linux__
    if (python_.empty()) {
        const char* configured = std::getenv("BLOB_CHAT_PYTHON");
        python_ = configured ? configured : access("venv/bin/python", X_OK) == 0 ? "venv/bin/python" : "python3";
    }
#endif
}

ChatLauncher::~ChatLauncher() {
    poll();
#ifdef _WIN32
    if (process_) CloseHandle(process_);
#endif
}

void ChatLauncher::poll() {
#ifdef _WIN32
    if (process_ && WaitForSingleObject(process_, 0) == WAIT_OBJECT_0) {
        CloseHandle(process_);
        process_ = nullptr;
        nextLaunch_ = std::chrono::steady_clock::now() + std::chrono::milliseconds(750);
    }
#endif
#ifdef __linux__
    if (process_ <= 0) return;
    int status = 0;
    const pid_t result = waitpid(process_, &status, WNOHANG);
    if (result == process_ || (result < 0 && errno == ECHILD)) {
        process_ = -1;
        // Cover the window manager presenting a newly launched terminal.
        nextLaunch_ = std::chrono::steady_clock::now() + std::chrono::milliseconds(750);
        if (result > 0 && (!WIFEXITED(status) || WEXITSTATUS(status) != 0))
            std::cerr << "Could not open Blob Chat. Check the terminal launcher.\n";
    }
#endif
}

bool ChatLauncher::launch(bool conversation) {
#ifdef _WIN32
    poll();
    if (process_ || std::chrono::steady_clock::now() < nextLaunch_) return false;
    const wchar_t* configured = _wgetenv(L"BLOB_CHAT_PYTHON");
    const std::wstring executable = python_.empty()
        ? (configured ? configured : L"python.exe")
        : std::filesystem::u8path(python_).wstring();
    if (executable.find(L'"') != std::wstring::npos) return false;
    std::wstring command = L"\"" + executable + L"\" -m blob.desktop";
    if (conversation) command += L" --conversation";
    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION process{};
    if (!CreateProcessW(nullptr, command.data(), nullptr, nullptr, FALSE, CREATE_NEW_CONSOLE,
                        nullptr, nullptr, &startup, &process)) {
        std::cerr << "Could not open Blob Chat. Windows error " << GetLastError() << '\n';
        return false;
    }
    CloseHandle(process.hThread);
    process_ = process.hProcess;
    return true;
#elif defined(__linux__)
    poll();
    if (process_ > 0 || std::chrono::steady_clock::now() < nextLaunch_) return false;
    char* args[] = {python_.data(), const_cast<char*>("-m"), const_cast<char*>("blob.desktop"),
                    conversation ? const_cast<char*>("--conversation") : nullptr, nullptr};
    pid_t process;
    // fork()/waitpid() can block the SDL thread on gRPC's fork handlers.
    const int error = posix_spawnp(&process, python_.c_str(), nullptr, nullptr, args, environ);
    if (error) {
        std::cerr << "Could not start Blob Chat: " << std::strerror(error) << '\n';
        return false;
    }
    process_ = process;
    return true;
#else
    return false;
#endif
}
