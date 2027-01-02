#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
INPUT_APK="${1:-$ROOT/original.apk}"
APKTOOL_JAR="${APKTOOL_JAR:-/opt/apktool/apktool_3.1.0.jar}"
SIGNER_JAR="${SIGNER_JAR:-/opt/uber-apk-signer/uber-apk-signer-1.3.0.jar}"
ANDROID_NDK_HOME="${ANDROID_NDK_HOME:-}"
BUILD_DIR="${BUILD_DIR:-$ROOT/build/save-redirection-$(date +%Y%m%d-%H%M%S)}"

if [[ -z "$ANDROID_NDK_HOME" || ! -x "$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android29-clang" ]]; then
    echo "Set ANDROID_NDK_HOME to an installed Android NDK (Linux host)." >&2
    exit 2
fi
if [[ ! -f "$INPUT_APK" || ! -f "$APKTOOL_JAR" || ! -f "$SIGNER_JAR" ]]; then
    echo "Input APK, apktool jar, or uber-apk-signer jar was not found." >&2
    exit 2
fi

EXPECTED_APK_SHA="31c6e94e866403b08e560b6ccb8368a4ab01aa983b59abee85cb923f486cdd61"
ACTUAL_APK_SHA="$(sha256sum "$INPUT_APK" | awk '{print $1}')"
if [[ "$ACTUAL_APK_SHA" != "$EXPECTED_APK_SHA" ]]; then
    echo "Unexpected input APK hash; refusing offsets for a different binary." >&2
    exit 2
fi

mkdir -p "$BUILD_DIR"
DECODED="$BUILD_DIR/decoded"
UNSIGNED="$BUILD_DIR/CrusadeOfDestiny-save-redirect-unsigned.apk"
SIGNED_DIR="$BUILD_DIR/signed"
if [[ -e "$DECODED" || -e "$UNSIGNED" || -e "$SIGNED_DIR" ]]; then
    echo "Build directory already contains output; choose a new BUILD_DIR." >&2
    exit 2
fi
java -jar "$APKTOOL_JAR" d -f "$INPUT_APK" -o "$DECODED"
python3 "$ROOT/patch/apply.py" "$DECODED"

LIB="$DECODED/lib/arm64-v8a/libS3DClient.so"
EXPECTED_LIB_SHA="aae6e173731b6d28056511390beb370c596d2335cce74fdbc9303ee153238b86"
if [[ "$(sha256sum "$LIB" | awk '{print $1}')" != "$EXPECTED_LIB_SHA" ]]; then
    echo "Unexpected native library hash; refusing the hard-coded PLT hook." >&2
    exit 2
fi

CLANG="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android29-clang"
"$CLANG" -shared -fPIC -O2 -fvisibility=hidden \
    -Wl,-soname,libSaveRedirect.so -Wl,--no-undefined \
    -Wl,--no-as-needed -L"$DECODED/lib/arm64-v8a" \
    "$ROOT/patch/native/save_redirect.c" -lS3DClient -ldl \
    -o "$DECODED/lib/arm64-v8a/libSaveRedirect.so"

java -jar "$APKTOOL_JAR" b "$DECODED" -o "$UNSIGNED"
mkdir -p "$SIGNED_DIR"
java -jar "$SIGNER_JAR" --apks "$UNSIGNED" --out "$SIGNED_DIR"

SIGNED_BASE="$(basename "${UNSIGNED%.apk}")"
SIGNED_BASE="${SIGNED_BASE%-unsigned}"
SIGNED_APK="$SIGNED_DIR/$SIGNED_BASE-aligned-debugSigned.apk"
if [[ ! -f "$SIGNED_APK" ]]; then
    echo "Signer did not produce the expected aligned APK: $SIGNED_APK" >&2
    exit 1
fi
mkdir -p "$ROOT/dist"
if [[ -e "$ROOT/dist/CrusadeOfDestiny-save-redirect.apk" ]]; then
    echo "Refusing to overwrite an existing patched APK." >&2
    exit 2
fi
cp "$SIGNED_APK" "$ROOT/dist/CrusadeOfDestiny-save-redirect.apk"
sha256sum "$ROOT/dist/CrusadeOfDestiny-save-redirect.apk"
echo "Built $ROOT/dist/CrusadeOfDestiny-save-redirect.apk"
