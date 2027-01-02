# Android save redirection report

## Scope and evidence

This report builds on [`save-storage.md`](save-storage.md). The original APK is `original.apk` (SHA-256 `31c6e94e866403b08e560b6ccb8368a4ab01aa983b59abee85cb923f486cdd61`). It was only read. The binary manifest was parsed from `original.apk!/AndroidManifest.xml`; permission/API strings were checked in `original.apk!/classes.dex`; native addresses refer to `original.apk!/lib/arm64-v8a/libS3DClient.so` and the matching hash recorded in `save-storage.md`. No install, launch, save operation, or filesystem mutation was performed.

## Manifest and Android 10 access

### CONFIRMED

- Manifest `uses-sdk`: `minSdkVersion=10`, `targetSdkVersion=29`; the manifest also records compile SDK 29 / codename 10.
- Declared permissions are exactly `android.permission.VIBRATE`, `android.permission.WAKE_LOCK`, and `android.permission.WRITE_EXTERNAL_STORAGE`. There is no `READ_EXTERNAL_STORAGE` declaration and no `android:requestLegacyExternalStorage` application attribute.
- The DEX contains no references to `requestPermissions`, `onRequestPermissionsResult`, or `shouldShowRequestPermissionRationale`. It does contain `checkCallingOrSelfPermission`, but there is no static evidence tying that call to `WRITE_EXTERNAL_STORAGE` (it appears among other platform/location-related DEX symbols). Therefore storage runtime permission handling is **not established**; the APK does not show the normal runtime request flow.
- The native engine save root can be overridden via `S3DClient_SetSaveDirectory(const char*)`; all identified environment save/load/delete and player-file paths use `SystemInfo::GetSaveDirectory(0)`. The `.sts` format can stay untouched when only changing this root.

### Android 10 assessment — INFERRED from manifest plus platform rules

`/storage/emulated/0/CrusadeOfDestiny/Saves/` is a top-level shared-storage path, outside the app-specific `Android/data/<package>/` tree. On Android 10, an app targeting API 29 uses scoped storage by default unless it opts out with `requestLegacyExternalStorage="true"`. This APK has no such opt-out. `WRITE_EXTERNAL_STORAGE` by itself therefore does not establish that native path-based file operations may create/read/delete arbitrary files at the requested top-level path. Even under legacy mode, the dangerous permission must be granted at runtime on Android 10; this APK has no statically visible request flow. The exact result can vary with device state and install/upgrade history, so the shared path is **not confirmed writable** under the existing configuration.

Platform references: [Android storage overview](https://developer.android.com/training/data-storage) describes scoped storage for target 29+; [Android 10 shared-media access guidance](https://developer.android.com/training/data-storage/shared/media) recommends opting out with `requestLegacyExternalStorage` for legacy direct-file access on Android 10; [Android 11 storage updates](https://developer.android.com/about/versions/11/privacy/storage) says target-29 apps can still opt out on Android 11, while target-30 apps cannot; [Manifest.permission](https://developer.android.com/reference/android/Manifest.permission#WRITE_EXTERNAL_STORAGE) documents the permission and the app-specific-directory exception. These platform rules are not runtime evidence from a device running this APK.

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

### JNI bridge shape — PROPOSED, not implemented

The plain exported symbol is not automatically callable as an ordinary Java `native` declaration: JNI needs a matching JNI export or an explicit `RegisterNatives` binding. A minimal bridge would add a Java native method on the existing renderer/engine JNI owner, and a JNI implementation in the native library that:

1. accepts a Java `String` path;
2. obtains its UTF-8/C-string representation with JNI, calls `S3DClient_SetSaveDirectory`, then releases the JNI string;
3. returns success/failure or the resolved `GetSaveDirectory(0)` value so Java can log/validate it.

The exact class/method binding should follow the APK's existing JNI naming/registration convention. Do not call the C symbol through a mismatched JNI signature. A native-only hook can call the export directly and avoids Java/JNI string lifetime concerns, but still needs an Android-provided path if app-specific external storage is chosen.

### Initialization point

The required ordering is **after the last `OptionsManager::Load` that applies `SavePath`, before the first save/load/delete operation**. The current evidence does not prove where `OptionsManager::Load` sits relative to Java's `engineInitialize`, native pack loading, or any game-triggered environment operation. The narrowest technically supported native insertion point is immediately after the relevant options load completes (after its `SetSaveDirectory` call), before `ClientEngine::LoadPackFile` reaches `GameManager::InitGame` and registers save callbacks. That callback-registration boundary is at `GameManager::InitGame` `0x549770`, called from `ClientEngine::LoadPackFile` call sites `0x552904` and `0x5529d8`; registration is not itself proof that no earlier save/load can happen.

If the options load is proven to complete synchronously during `engineInitialize`, a Java bridge call immediately after `engineInitialize` returns and before pack/game startup is a possible minimal hook. It is **not yet safe to select this Java point**: asynchronous initialization, an additional later options load, or an earlier save/load would invalidate it. A call only before `engineInitialize` is unsafe because `OptionsManager::Load` can overwrite it.

## Shared-root vs app-specific choices

| Choice | Required conditions | Assessment |
|---|---|---|
| Requested `/storage/emulated/0/CrusadeOfDestiny/Saves/` | Android 10 legacy-storage opt-out in the patched manifest, granted `WRITE_EXTERNAL_STORAGE` runtime permission, successful directory creation, and verified native path normalization | Possible on Android 10 when legacy access is actually active and permission is granted. **Not available as a reliable conclusion from this APK's current manifest/configuration.** A target-29 build can still opt out on Android 11; if the app later targets API 30+, Android 11 ignores the opt-out and a user-mediated or different storage design is needed. |
| `getExternalFilesDir(null)/CrusadeOfDestiny/Saves/` | Java obtains the runtime path; directory creation succeeds; setter preserves it | Most reliable direct-path fallback on Android 10 and later. No broad storage permission needed. Files remain app-specific and may be harder for users to browse, especially on newer Android. |
| Storage Access Framework | User grants a selected tree; native engine needs a compatible file/URI bridge or app-managed copy flow | Suitable for user-visible shared documents without broad filesystem access, but the engine currently takes ordinary paths and uses native file APIs; a URI is not a drop-in save-directory path. |

## Minimal proposed patch plan (no changes made)

1. **Confirm lifecycle first.** Trace a clean emulator run to establish the final `OptionsManager::Load` completion, first `GetSaveDirectory(0)`, first environment operation, and whether another options load follows. No existing installation or save data is needed.
2. **Choose the path policy.** For a reliable default, use Java's `getExternalFilesDir(null)` and create the app-specific `CrusadeOfDestiny/Saves` child. If the top-level shared path remains a product requirement on Android 10, add the legacy-storage manifest opt-out and a runtime permission request/check before attempting it; verify actual write/read/delete in a fresh test profile. Do not treat the manifest permission declaration alone as a grant.
3. **Bridge the path at the confirmed ordering point.** Add a narrow JNI bridge to `S3DClient_SetSaveDirectory` (or a native call immediately after final OptionsManager load). Prefer the post-options, pre-game-operation point; do not rely on a pre-`engineInitialize` override.
4. **Verify resolver and data behavior.** Check the setter log/readback equals the intended canonical directory, create a uniquely named test environment, load it, and delete only that test slot. Record actual filesystem paths and hashes. Verify the `.sts` bytes still follow the existing compressed-XML pipeline and that unrelated files/config are unchanged.
5. **Retain a fallback.** If external app-specific storage is unavailable or its path is rejected/rewritten by `ConvertToValidDirectoryName`, retain the native default/internal save root and surface a clear failure rather than claiming a redirected save succeeded.

## Remaining unknowns

- Whether the shipped APK's storage permission is already granted in a particular install, and the actual scoped-storage state on any target Android 10 device.
- Whether the C setter's valid-directory conversion preserves a full absolute path and trailing slash.
- The exact runtime call order of OptionsManager configuration, engine initialization, pack loading, and first save/load; whether configuration can be reloaded later.
- The exact JNI registration/export pattern needed for a new bridge in the eventual patched build.
- Whether game code or the engine creates the target directory before setter invocation, and exact native file-open flags/permission bits.
- Device-specific `getExternalFilesDir()` path, volume availability, and desired user discoverability on Android 11+.

No APK, native library, installation, or save was modified by this investigation. No patch has been implemented.
