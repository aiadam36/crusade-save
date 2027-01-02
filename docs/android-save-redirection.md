# Android save redirection report

## Scope and evidence

This report builds on [`save-storage.md`](save-storage.md). The original APK is `original.apk` (SHA-256 `31c6e94e866403b08e560b6ccb8368a4ab01aa983b59abee85cb923f486cdd61`). It was only read. The binary manifest was parsed from `original.apk!/AndroidManifest.xml`; permission/API strings were checked in `original.apk!/classes.dex`; native addresses refer to `original.apk!/lib/arm64-v8a/libS3DClient.so` and the matching hash recorded in `save-storage.md`. No runtime install, launch, or save operation was performed.

## Manifest and Android 10 access

### CONFIRMED

- Manifest `uses-sdk`: `minSdkVersion=10`, `targetSdkVersion=29`; the manifest also records compile SDK 29 / codename 10.
- Declared permissions are exactly `android.permission.VIBRATE`, `android.permission.WAKE_LOCK`, and `android.permission.WRITE_EXTERNAL_STORAGE`. There is no `READ_EXTERNAL_STORAGE` declaration and no `android:requestLegacyExternalStorage` application attribute.
- The DEX contains no references to `requestPermissions`, `onRequestPermissionsResult`, or `shouldShowRequestPermissionRationale`. It does contain `checkCallingOrSelfPermission`, but there is no static evidence tying that call to `WRITE_EXTERNAL_STORAGE` (it appears among other platform/location-related DEX symbols). Therefore storage runtime permission handling is **not established**; the APK does not show the normal runtime request flow.
- The native engine save root can be overridden via `S3DClient_SetSaveDirectory(const char*)`; all identified environment save/load/delete and player-file paths use `SystemInfo::GetSaveDirectory(0)`. The `.sts` format can stay untouched when only changing this root.

### Android 10 assessment — INFERRED from manifest plus platform rules

`/storage/emulated/0/CrusadeOfDestiny/Saves/` is a top-level shared-storage path, outside the app-specific `Android/data/<package>/` tree. On Android 10, an app targeting API 29 uses scoped storage by default unless it opts out with `requestLegacyExternalStorage="true"`. This APK has no such opt-out. Its `WRITE_EXTERNAL_STORAGE` declaration alone does not establish the native read/write access needed for save files. The patched APK declares and requests both `READ_EXTERNAL_STORAGE` and `WRITE_EXTERNAL_STORAGE`, and adds the legacy opt-out. The exact result still depends on runtime permission grants and device storage state.

Platform references: [Android storage overview](https://developer.android.com/training/data-storage) describes scoped storage for target 29+; [Android 10 shared-media access guidance](https://developer.android.com/training/data-storage/shared/media) recommends opting out with `requestLegacyExternalStorage` for legacy direct-file access on Android 10 and requires `READ_EXTERNAL_STORAGE` for native-path media reads in legacy mode; [Android 11 storage updates](https://developer.android.com/about/versions/11/privacy/storage) says target-29 apps can still opt out on Android 11, while target-30 apps cannot; [Manifest.permission](https://developer.android.com/reference/android/Manifest.permission#WRITE_EXTERNAL_STORAGE) documents the app-specific-directory exception. These platform rules are not runtime evidence from a device running this APK.

## Safer app-specific external fallback

### CONFIRMED platform behavior

`Context.getExternalFilesDir(null)` returns an app-specific external-files directory. The app may use it without broad external-storage permissions on Android 10; Android documents that no storage permission is required for app-specific external directories. It is typically under:

```text
/storage/emulated/0/Android/data/com.dvidearts.crusadeofdestiny/files/
```

The precise mount/path is device-provided and must be obtained from the API, not hard-coded. A child such as `CrusadeOfDestiny/Saves` can keep the engine's existing `environmentName + ".sts"` files and serialization intact. This is safer for reliable app access, but it is not the requested top-level shared path and other apps/file managers may have limited access to `Android/data` on newer Android releases.

### Proposed path construction — INFERRED

In Java, obtain `File base = getExternalFilesDir(null)`, fail cleanly if it is null, create `new File(base, "CrusadeOfDestiny/Saves")`, and ensure the directory exists before handing its absolute path to native code. Do not hard-code `/storage/emulated/0`; external storage can be unavailable or mounted differently. A fallback to internal `getDir("home", 0)` is preferable if external app-specific storage is unavailable.

The native setter receives a C string and constructs an engine `String` (`S3DClient_SetSaveDirectory` at `0x20bf98`); it then calls `SystemInfo::SetSaveDirectory(path, false)` at `0x20bfbc`. The false branch goes through `FileUtils::ConvertToValidDirectoryName`. Whether that conversion preserves a full absolute Android path, and how it handles trailing slashes, is **UNKNOWN** until the implementation is disassembled more fully or its result is verified in a controlled runtime. The setter's own log/GetSaveDirectory readback offers a useful verification point.

## Native/JNI invocation and ordering

### CONFIRMED native facts

- `S3DClient_SetSaveDirectory(const char*)` is an exported C entry point at ELF VA `0x20bf98`. It sets the SystemInfo override with the `bool` argument `false`, then reads `GetSaveDirectory(0)` and logs `Using custom Save directory: %s`.
- `OptionsManager::Load` at `0x6b5c74` reads `UserHomeRelative` and `SavePath`, and calls `SystemInfo::SetSaveDirectory` at `0x6b6464`. It can replace the override. The C wrapper has no statically identified call site in the APK and the prior DEX review found no Java declaration for it.
- Save/load/delete helpers use `GetSaveDirectory(0)`. Environment filename construction is `GetSaveDirectory(0) + environmentName + ".sts"`; existing XML/ZLIB serialization remains below this path selection.
- Java loads `S3DClient`; `S3DRenderer` has native setup/lifecycle calls including `engineSetDirectories` and `engineInitialize`. The source-level Java is an analysis view of the APK DEX, not a source file in this repository.

### Initial JNI bridge assessment (superseded by the implementation below)

The plain exported symbol is not automatically callable as an ordinary Java `native` declaration: JNI needs a matching JNI export or an explicit `RegisterNatives` binding. A minimal bridge would add a Java native method on the existing renderer/engine JNI owner, and a JNI implementation in the native library that:

1. accepts a Java `String` path;
2. obtains its UTF-8/C-string representation with JNI, calls `S3DClient_SetSaveDirectory`, then releases the JNI string;
3. returns success/failure or the resolved `GetSaveDirectory(0)` value so Java can log/validate it.

The exact class/method binding should follow the APK's existing JNI naming/registration convention. Do not call the C symbol through a mismatched JNI signature. A native-only hook can call the export directly and avoids Java/JNI string lifetime concerns, but still needs an Android-provided path if app-specific external storage is chosen.

### Initial initialization assessment (superseded by the rechecked call path below)

The required ordering is **after the last `OptionsManager::Load` that applies `SavePath`, before the first save/load/delete operation**. The current evidence does not prove where `OptionsManager::Load` sits relative to Java's `engineInitialize`, native pack loading, or any game-triggered environment operation. The narrowest technically supported native insertion point is immediately after the relevant options load completes (after its `SetSaveDirectory` call), before `ClientEngine::LoadPackFile` reaches `GameManager::InitGame` and registers save callbacks. That callback-registration boundary is at `GameManager::InitGame` `0x549770`, called from `ClientEngine::LoadPackFile` call sites `0x552904` and `0x5529d8`; registration is not itself proof that no earlier save/load can happen.

If the options load is proven to complete synchronously during `engineInitialize`, a Java bridge call immediately after `engineInitialize` returns and before pack/game startup is a possible minimal hook. It is **not yet safe to select this Java point**: asynchronous initialization, an additional later options load, or an earlier save/load would invalidate it. A call only before `engineInitialize` is unsafe because `OptionsManager::Load` can overwrite it.

## Shared-root vs app-specific choices

| Choice | Required conditions | Assessment |
|---|---|---|
| Requested `/storage/emulated/0/CrusadeOfDestiny/Saves/` | Android 10 legacy-storage opt-out in the patched manifest, granted `READ_EXTERNAL_STORAGE` and `WRITE_EXTERNAL_STORAGE` runtime permissions, successful directory creation, and verified native path normalization | Possible on Android 10 when legacy access is active and both permissions are granted. **The original APK did not establish this access.** A target-29 build can still opt out on Android 11; if the app later targets API 30+, Android 11 ignores the opt-out and a user-mediated or different storage design is needed. |
| `getExternalFilesDir(null)/CrusadeOfDestiny/Saves/` | Java obtains the runtime path; directory creation succeeds; setter preserves it | Most reliable direct-path fallback on Android 10 and later. No broad storage permission needed. Files remain app-specific and may be harder for users to browse, especially on newer Android. |
| Storage Access Framework | User grants a selected tree; native engine needs a compatible file/URI bridge or app-managed copy flow | Suitable for user-visible shared documents without broad filesystem access, but the engine currently takes ordinary paths and uses native file APIs; a URI is not a drop-in save-directory path. |

## Initial proposed patch plan (implemented as described in the later status section)

1. **Confirm lifecycle first.** Trace a clean emulator run to establish the final `OptionsManager::Load` completion, first `GetSaveDirectory(0)`, first environment operation, and whether another options load follows. No existing installation or save data is needed.
2. **Choose the path policy.** For a reliable default, use Java's `getExternalFilesDir(null)` and create the app-specific `CrusadeOfDestiny/Saves` child. If the top-level shared path remains a product requirement on Android 10, add the legacy-storage manifest opt-out and a runtime permission request/check before attempting it; verify actual write/read/delete in a fresh test profile. Do not treat the manifest permission declaration alone as a grant.
3. **Bridge the path at the confirmed ordering point.** Add a narrow JNI bridge to `S3DClient_SetSaveDirectory` (or a native call immediately after final OptionsManager load). Prefer the post-options, pre-game-operation point; do not rely on a pre-`engineInitialize` override.
4. **Verify resolver and data behavior.** Check the setter log/readback equals the intended canonical directory, create a uniquely named test environment, load it, and delete only that test slot. Record actual filesystem paths and hashes. Verify the `.sts` bytes still follow the existing compressed-XML pipeline and that unrelated files/config are unchanged.
5. **Retain a fallback.** If external app-specific storage is unavailable or its path is rejected/rewritten by `ConvertToValidDirectoryName`, retain the native default/internal save root and surface a clear failure rather than claiming a redirected save succeeded.

## Remaining unknowns

- Whether the permission prompt is granted on a particular install and whether Java's `mkdirs()` / `canWrite()` checks match the engine's later native file operations.
- Whether a device's runtime linker permits the shim's in-process GOT update under its RELRO/memory policy.
- Whether a future engine code path reloads `OptionsManager` after the observed `ClientEngine::Init` load.
- Whether game scripts invoke any save/load operation during pack loading before or outside the intercepted call; this needs runtime tracing.
- Whether game code or the engine creates the target directory before setter invocation, and exact native file-open flags/permission bits.
- Device-specific `getExternalFilesDir()` path, volume availability, and whether the app-specific fallback is user-discoverable on the target Android version.

## Implementation status — 2027-01-03

### IMPLEMENTED in the candidate APK

Candidate: [`../dist/CrusadeOfDestiny-save-redirect.apk`](../dist/CrusadeOfDestiny-save-redirect.apk)
SHA-256: `ee1e0220910033684b8f7fe2c1bde5b46cb18cf357d62859cdfd0c2161b54a97`

The original `original.apk` remains byte-for-byte unchanged (SHA-256 `31c6e94e866403b08e560b6ccb8368a4ab01aa983b59abee85cb923f486cdd61`). The candidate keeps the original `libS3DClient.so` unchanged (SHA-256 `aae6e173731b6d28056511390beb370c596d2335cce74fdbc9303ee153238b86`) and adds a small arm64 JNI bridge library, `libSaveRedirect.so`.

The patch adds:

- `android:requestLegacyExternalStorage="true"` to the application manifest. The target remains API 29.
- A startup request for both `READ_EXTERNAL_STORAGE` and `WRITE_EXTERNAL_STORAGE` on API 23 and later. If either is denied, launch continues with app-specific external storage.
- Directory choice in `CrusadeOfDestiny.getNativeSaveDirectory()`: use `/storage/emulated/0/CrusadeOfDestiny/Saves` only if both permissions are granted and Java can create/access that directory; otherwise use `getExternalFilesDir(null)/CrusadeOfDestiny/Saves`; if that is unavailable/unwritable, use `getDir("home", 0)/Saves`.
- A native `S3DRenderer.engineConfigureSaveDirectory(String)` bridge. The shim copies the path while the JNI string is valid and refuses paths longer than its 4095-byte buffer.
- A one-shot in-process PLT/GOT hook in the new shim. It does not patch the packaged original native library on disk.

### CONFIRMED initialization hook

The native ordering was rechecked against the exact APK library:

```text
Java_com_..._S3DRenderer_engineInitialize       0x209370
  -> S3DClient_Init                              0x209454
     -> ClientEngine::Init                      0x551a20
        -> OptionsManager::Init                 call at 0x551b38
           -> OptionsManager::Load              tail branch at 0x6b6a18
  -> S3DClient_LoadPack                         call at 0x209568
  -> S3DClient_RunOneFrame                      call at 0x20957c
```

`OptionsManager::Load` runs during engine initialization before `S3DClient_LoadPack`. The shim hooks `S3DClient_LoadPack` through its `R_AARCH64_JUMP_SLOT` at ELF VA `0x983160`; the original target is `S3DClient_LoadPack` at `0x20b2cc`. On its first call, the hook calls `S3DClient_SetSaveDirectory` at `0x20bf98`, then forwards the original three arguments and return value. This places the override after the observed options load and before pack/game initialization and its callback registration. The shim checks the exact setter address and expected GOT target before changing memory; it logs an error from Java and leaves the original engine path in place if the hook cannot be installed.

The setter routes through `SystemInfo::SetSaveDirectory(path, false)` at `0x524a00`. The false branch calls `FileUtils::ConvertToValidDirectoryName`, then appends `/` (the one-character literal at `.rodata` VA `0x7bef58`). Java passes `File.getAbsolutePath()` without a trailing slash. Environment save/load/delete continue to use `GetSaveDirectory(0)` and the original `environmentName + ".sts"` path construction and compressed-XML serialization.

**INFERRED:** The only observed `OptionsManager::Load` setup call is the one reached by `ClientEngine::Init`; static references did not show a later reload. The pack-load hook therefore should remain the last save-root setter during normal startup. Runtime tracing is still needed to prove that no game-specific save/load runs before or outside the hooked `S3DClient_LoadPack` call and to verify the final path returned by the engine.

### Source changes and build

Tracked patch sources:

- `patch/apply.py` — applies the manifest and smali edits to a fresh apktool decode.
- `patch/native/save_redirect.c` — arm64 JNI bridge and exact-build-guarded load-pack hook.
- `patch/build.sh` — hash-checks the source APK and native library, decodes with apktool, applies the patch, builds the shim for API 29 with the Android NDK, rebuilds with apktool, and aligns/signs with uber-apk-signer. It refuses to overwrite the original APK or an existing final artifact.

Example build from the repository root (Linux host, Android NDK installed):

```sh
ANDROID_NDK_HOME=/path/to/android-ndk \
  APKTOOL_JAR=/path/to/apktool.jar \
  SIGNER_JAR=/path/to/uber-apk-signer.jar \
  patch/build.sh
```

Default tool paths are `/opt/apktool/apktool_3.1.0.jar` and `/opt/uber-apk-signer/uber-apk-signer-1.3.0.jar`. The script writes to a timestamped `build/save-redirection-*` directory and creates `dist/CrusadeOfDestiny-save-redirect.apk` only if that destination does not already exist. The candidate built in this workspace was smali-built and AArch64-linked with the locally available cross tools; the script's Android NDK route is the documented reproducible build route.

The APK is signed with the signer's embedded debug key, not the original game's signing key. It cannot update an installation signed with the original certificate. Install only on a separate clean emulator/device that does not already contain this package. Do not uninstall the working installation to test this candidate.

On that separate clean test device, install with:

```sh
adb install dist/CrusadeOfDestiny-save-redirect.apk
```

The app requests `READ_EXTERNAL_STORAGE` and `WRITE_EXTERNAL_STORAGE` on first launch. Granting both allows the code to try the top-level shared directory; denying either selects app-specific external storage (or internal home storage if external app-specific storage is unavailable).

### Verification performed

| Check | Result |
|---|---|
| APK decode, smali patch, and apktool rebuild | **PASSED** — classes.dex assembled and APK rebuilt. |
| Native shim architecture and exports | **PASSED statically** — ELF64 AArch64; exports `JNI_OnLoad` and the `engineConfigureSaveDirectory` JNI name; has dependencies on `libS3DClient.so`, `libdl.so`, and `libc.so`. |
| Original native library in candidate | **PASSED** — its extracted SHA-256 equals the original library hash. |
| APK zip alignment and signature | **PASSED** — uber-apk-signer reported alignment and v1/v2/v3 signature verification success. |
| Original APK preservation | **PASSED** — original APK hash remains unchanged. |
| Install, launch, permission prompt, save/load/delete, persistence, actual file path | **NOT RUN** — no isolated emulator is available; ADB server startup in this sandbox fails with `could not install *smartsocket* listener: Operation not permitted`. The connected physical device was not used because its installation/save state is not known to be clean. |

Therefore the candidate APK is built and statically verified, but it is **not yet runtime-verified as a working save redirection**. The actual file location has not been observed. Expected selection is the requested shared path when Android grants legacy access and the directory passes Java checks; otherwise the app-specific external path, with the internal home path as last fallback.

### Existing saves and remaining limits

No existing save was copied, overwritten, migrated, loaded, or deleted. The patch contains no automatic migration. Existing saves stay where the original engine stored them; after switching roots, the engine will not see them unless the user explicitly copies the appropriate `.sts` files into the selected destination. The exact old runtime directory remains unverified, so this candidate does not provide an in-app migration control.

Required runtime test on a clean emulator or separate test device:

1. Install the candidate without removing or replacing the original installation.
2. Grant the storage request, confirm the Java log and native `Using custom Save directory` log, then create a uniquely named save.
3. Inspect the exact output path and `.sts` bytes; close/reopen and load that same test save; delete only that test save through the game UI.
4. Repeat with permission denied and confirm the app-specific fallback path.

If `libSaveRedirect` logs `Native save hook unavailable`, the engine continues with its original save path and the candidate must not be described as redirected. If the setter log shows a path other than the selected Java path plus the engine separator, stop and investigate the native path conversion before using saves.
