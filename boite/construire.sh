#!/bin/bash
# construire.sh VMLINUX.BTF SORTIE : fabrique « boite » pour le téléphone (libbpf et libelf statiques, prises dans les sources d'Android).
# Licence du binaire : GPL-2.0, à cause de libelf. SOURCES et CC peuvent être donnés.
set -euo pipefail; cd "$(dirname "$0")"; W=$(mktemp -d); trap 'rm -r "$W"' EXIT
X=${SOURCES:-/run/media/echeance/HDD/Developpement-HDD/RM10Air/NX779J_crDroid17/sources}/external; E=$X/elfutils
CC=${CC:-$HOME/Developpement-SSD/RM10Air/travail_llm/ndk/android-ndk-r29/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang}; AR=${CC%/*}/llvm-ar
C=${CACHE:-$HOME/.cache/ares-labo/boite}; mkdir -p "$C"; ln -s "$X/libbpf/src" "$W/bpf"
if [ ! -s "$C/libdeps.a" ]; then
    mkdir "$W/o"; export CC W X E
    ls "$X"/libbpf/src/*.c | xargs -P8 -I{} sh -c '"$CC" -O2 -w -c -D_GNU_SOURCE -DCOMPAT_NEED_REALLOCARRAY -include "$X/libbpf/android/android.h" -I"$X/libbpf/include" -I"$X/libbpf/include/uapi" -I"$E/libelf" "$1" -o "$W/o/bpf_$(basename "$1").o"' _ {}
    ls "$E"/libelf/*.c "$E"/lib/{crc32,crc32_file,next_prime,eu-search}.c 2>/dev/null | xargs -P8 -I{} sh -c '"$CC" -O2 -w -std=gnu99 -c -DHAVE_CONFIG_H -D_GNU_SOURCE -DNMNES=1000 -D_FILE_OFFSET_BITS=64 -include AndroidFixup.h -I"$E/bionic-fixup" -I"$E" -I"$E/lib" -I"$E/include" -I"$E/libelf" -I"$X/zstd/lib" "$1" -o "$W/o/elf_$(basename "$1").o"' _ {}
    "$AR" rcs "$W/libdeps.a" "$W"/o/*.o; mv "$W/libdeps.a" "$C/libdeps.a"
fi
bpftool btf dump file "$1" format c > "$W/vmlinux.h"
clang -g -O2 -target bpfel -mcpu=v3 -D__TARGET_ARCH_arm64 -Wall -Wno-missing-declarations -I"$W" -I. -c boite.bpf.c -o "$W/boite.bpf.o"
llvm-strip -g "$W/boite.bpf.o"; bpftool gen skeleton "$W/boite.bpf.o" name boite > "$W/boite.skel.h"
"$CC" -O2 -Wall -Wno-unused-function -I"$W" -I. boite.c sans_zstd.c "$C/libdeps.a" -lz -Wl,--gc-sections -s -o "$2"; command ls -l "$2"
