/*
 * Copyright (c) 2026 WebWalker3D. All Rights Reserved.
 *
 * The contents of this file are subject to the Common Public Attribution License
 * Version 1.0 (the "License"); you may not use this file except in compliance with
 * the License. You may obtain a copy of the License at
 * https://github.com/WebWalker3D/Kairoify/blob/main/LICENSE. The License is based on
 * the Mozilla Public License Version 1.1 but Sections 14 and 15 have been added to
 * cover use of software over a computer network and provide for limited attribution
 * for the Original Developer. In addition, Exhibit A has been modified to be
 * consistent with Exhibit B.
 *
 * Software distributed under the License is distributed on an "AS IS" basis, WITHOUT
 * WARRANTY OF ANY KIND, either express or implied. See the License for the specific
 * language governing rights and limitations under the License.
 *
 * The Original Code is Kairoify. The Initial Developer of the Original Code is
 * WebWalker3D. Attribution information: see NOTICE.md.
 */

#include <mach-o/dyld.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#if defined(__aarch64__)
#define BREW "/opt/homebrew"
#else
#define BREW "/usr/local"
#endif

/* Finder does not inherit shell startup files. Use the runtime from this slice's prefix. */
int main(int argc, char **argv) {
    char executable[PATH_MAX], path[PATH_MAX], script[PATH_MAX];
    uint32_t length = sizeof(executable);
    if (_NSGetExecutablePath(executable, &length) || !realpath(executable, path)) {
        perror("Kairoify executable path");
        return 1;
    }
    char *name = strrchr(path, '/');
    if (!name) return 1;
    int gui = strcmp(name + 1, "Kairoify") == 0;
    *name = 0;
    int size = snprintf(script, sizeof(script), "%s/../Resources/main.py", path);
    if (size < 0 || size >= sizeof(script)) return 1;
    setenv("PATH", BREW "/opt/openjdk@21/bin:" BREW "/bin:/usr/bin:/bin:/usr/sbin:/sbin", 1);
    setenv("XDG_DATA_DIRS", BREW "/share:/usr/share", 1);
    setenv("GI_TYPELIB_PATH", BREW "/lib/girepository-1.0", 1);
    char **args = calloc(argc + 6, sizeof(char *));
    if (!args) return 1;
    int n = 0;
    args[n++] = BREW "/bin/python3";
    args[n++] = "-I";
    args[n++] = "-B";
    args[n++] = script;
    if (gui) args[n++] = "desktop";
    for (int i=1; i<argc; ++i) {
        if (gui && !strncmp(argv[i], "-psn_", 5)) continue;
        args[n++] = argv[i];
    }
    execv(args[0], args);
    perror("Kairoify requires Homebrew Python. See README.md");
    return 1;
}
