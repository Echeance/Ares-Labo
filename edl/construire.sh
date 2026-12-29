#!/bin/bash
# Fabrique edl/prive/qdl : qdl (Qualcomm, BSD-3) à une version fixe, plus l'ouverture attendue par les firehose ZTE.
# Besoins : git, meson, ninja, un compilateur C, libusb et libxml2 (fichiers de développement).
set -eu; ici=$(cd "$(dirname "$0")" && pwd); t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
git -C "$t" init -q; git -C "$t" fetch -q --depth 1 https://github.com/linux-msm/qdl 7407ab71694647452020830864d830c61cd1201e; git -C "$t" checkout -q FETCH_HEAD
git -C "$t" apply "$ici/qdl_zte.patch"; meson setup "$t/b" "$t" --buildtype=release >/dev/null; ninja -C "$t/b" qdl | tail -1
mkdir -p "$ici/prive"; cp "$t/b/qdl" "$ici/prive/qdl"; echo "prêt : $ici/prive/qdl"
