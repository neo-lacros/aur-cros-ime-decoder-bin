// Test tool to verify ABI symbols in libimedecoder.so
// Compile example:
//   g++ -O2 -Wall -Wextra -o test_ime_decoder_abi test_ime_decoder_abi.cc -ldl

#include <dlfcn.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

static void PrintUsage(const char* argv0) {
    std::fprintf(stderr, "Usage: %s [path-to-libimedecoder.so]\n", argv0);
    std::fprintf(stderr, "If no path is provided, tries:\n");
    std::fprintf(stderr, "  1) /run/media/shadichy/ROOT-A/usr/lib64/libimedecoder.so\n");
    std::fprintf(stderr, "  2) /usr/lib/cros-imed/decoders/libimedecoder.so\n");
}

int main(int argc, char** argv) {
    std::string lib_path;
    if (argc >= 2) {
        lib_path = argv[1];
    } else {
        const char* first = "/run/media/shadichy/ROOT-A/usr/lib64/libimedecoder.so";
        const char* second = "/usr/lib/cros-imed/decoders/libimedecoder.so";
        // Try first path existence by attempting to dlopen later; prefer first if it looks present.
        // We will try first, then second if dlopen fails.
        lib_path = first;
        void* test_handle = dlopen(first, RTLD_LAZY | RTLD_LOCAL);
        if (test_handle == nullptr) {
            std::fprintf(stderr, "Note: could not dlopen default first path '%s': %s\n", first, dlerror());
            lib_path = second;
        } else {
            dlclose(test_handle);
            lib_path = first;
        }
    }

    std::fprintf(stdout, "Attempting to dlopen: %s\n", lib_path.c_str());
    void* handle = dlopen(lib_path.c_str(), RTLD_LAZY | RTLD_LOCAL);
    if (handle == nullptr) {
        std::fprintf(stderr, "FAIL: dlopen failed: %s\n", dlerror());
        PrintUsage(argv[0]);
        return 1;
    }
    std::fprintf(stdout, "OK: dlopen succeeded: %s\n", lib_path.c_str());

    struct SymCheck {
        const char* name;
        bool required;
    };

    // Key ABI entry points from interfaces.h (proto/mojo/user data)
    const SymCheck symbols[] = {
        {"SetImeEngineLogger", true},
        {"InitProtoMode", true},
        {"CloseProtoMode", false},
        {"ImeDecoderSupports", true},
        {"ImeDecoderActivateIme", true},
        {"ImeDecoderProcess", true},
        {"InitMojoMode", false},
        {"CloseMojoMode", false},
        {"InitializeConnectionFactory", false},
        {"InitializeConnectionFactoryV2", false},
        {"IsInputMethodConnected", false},
        {"InitUserDataService", false},
        {"ProcessUserDataRequest", false},
        // Per task text mention:
        {"ImeSharedLibraryEntryPoints", false},
        {"ImeDecoderMain", false},
    };
    const int sym_count = static_cast<int>(sizeof(symbols) / sizeof(symbols[0]));

    int failures = 0;
    for (int i = 0; i < sym_count; ++i) {
        dlerror(); // clear
        void* sym = dlsym(handle, symbols[i].name);
        const char* err = dlerror();
        if (sym == nullptr) {
            if (symbols[i].required) {
                std::fprintf(stderr, "FAIL: required symbol not found: %s%s%s\n",
                            symbols[i].name, err ? " (" : "", err ? err : "");
                if (err == nullptr) {
                    std::fprintf(stderr, ")\n");
                } else {
                    std::fprintf(stderr, "\n");
                }
                failures++;
            } else {
                std::fprintf(stdout, "INFO: optional symbol not found: %s\n", symbols[i].name);
            }
        } else {
            std::fprintf(stdout, "OK: resolved symbol: %s = %p\n", symbols[i].name, sym);
        }
    }

    dlclose(handle);

    if (failures > 0) {
        std::fprintf(stderr, "Result: FAILED (%d required symbol(s) missing)\n", failures);
        return 1;
    }

    std::fprintf(stdout, "Result: SUCCESS (all required symbols resolved)\n");
    return 0;
}