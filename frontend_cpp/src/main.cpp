#include "app/application.h"
#include <exception>
#include <filesystem>
#include <iostream>
#include <string>
#include <vector>

static int run(int argc, char** argv) {
    try { return runDesktop(argc, argv); }
    catch (const std::exception& error) { std::cerr << "Blob: " << error.what() << '\n'; return 1; }
}

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
    std::vector<std::string> arguments;
    for (int index = 0; index < argc; ++index)
        arguments.push_back(std::filesystem::path(argv[index]).u8string());
    std::vector<char*> pointers;
    for (auto& argument : arguments) pointers.push_back(argument.data());
    return run(argc, pointers.data());
}
#else
int main(int argc, char** argv) { return run(argc, argv); }
#endif
