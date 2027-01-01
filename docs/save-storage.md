# Save storage findings

## Scope and evidence

The inspected artifact is `original.apk` (SHA-256 `31c6e94e866403b08e560b6ccb8368a4ab01aa983b59abee85cb923f486cdd61`). The APK was inspected without changing it. Java references below are from the APK's `classes.dex` (read through JADX); native references are exported symbols and strings from `lib/arm64-v8a/libS3DClient.so`. The generated JADX source is an analysis view, not source shipped in this repository. Paths in parentheses point to the original APK entries.

## Package and storage directories

**Confirmed:** The package is `com.dvidearts.crusadeofdestiny` (`AndroidManifest.xml` package attribute; also `Globals.sPackageName`, in `original.apk!/classes.dex`). The manifest requests `WRITE_EXTERNAL_STORAGE` and sets `installLocation="preferExternal"` (`original.apk!/AndroidManifest.xml`).

The Java launcher class is `com.dvidearts.crusadeofdestiny.CrusadeOfDestiny`:

| Purpose | Path selection in APK | Evidence |
|---|---|---|
| Cache | First `/sdcard/Android/data/com.dvidearts.crusadeofdestiny/cache`; falls back to `getCacheDir().getAbsolutePath()` | `CrusadeOfDestiny.createCacheDirectory()` |
| Home | `getDir("home", 0).getAbsolutePath()` (app-private internal directory) | `CrusadeOfDestiny.createHomeDirectory()` |
| Pack | `/sdcard/Android/data/com.dvidearts.crusadeofdestiny`; if directory creation fails, falls back to `getCacheDir()` | `CrusadeOfDestiny.extractMainPack()` |

`createAsync()` creates cache and home directories, handles the main pack, then extracts additional assets before calling `onStartEngine()`. `onStartEngine()` passes cache, home, and pack paths to `S3DSurfaceView`; `S3DRenderer` calls native `engineSetDirectories(cache, home, pack)`. These are engine directories; the APK does not itself identify which directory the game ultimately chooses for each save category. Native `S3DClient_SetSaveDirectory` and SystemInfo save-directory accessors are present in the library, but no call site mapping them to one of the Java paths is established here.

## Save-related implementation

There are no game-specific save methods in the visible Java wrapper. Its relevant responsibilities are directory setup and starting the native renderer (`CrusadeOfDestiny.createAsync`, `createCacheDirectory`, `createHomeDirectory`, `extractMainPack`, `onStartEngine`; `S3DRenderer.engineSetDirectories` and `engineInitialize`). The rest of the save API is in `libS3DClient.so`.

Confirmed native symbols include:

- `Pandora::EngineCore::GamePlayer::SaveEnvironment`, `LoadEnvironment`, and `DeleteEnvironment`.
- `GamePlayer::SaveEnvironmentVariable`, `LoadEnvironmentVariable`, `SetEnvironmentVariable`, and `RemoveEnvironmentVariable`.
- `Game::SetPlayerEnvironmentSaveCallback`, `SetPlayerEnvironmentLoadCallback`, `SetPlayerEnvironmentVariableSaveCallback`, `SetPlayerEnvironmentVariableLoadCallback`, `SetPlayerEnvironmentExistsCallback`, `SetPlayerEnvironmentDeleteCallback`, and `SetPlayerEnvironmentFindCallback`.
- `Game::SetPlayerFileSaveCallback` and `GamePlayerFileSave`.
- Script API exports for user/current-user environment save, load, delete, clear, existence/status/result queries, and variable save/load/unset.

These names are exported from `original.apk!/lib/arm64-v8a/libS3DClient.so`. They confirm native save, read/load, deletion, and callback mechanisms exist. They do not establish that every API is used by Crusade of Destiny's shipped game scripts or reveal the implementation of each function.

## Creation, reading, writing, and deletion

**Confirmed at engine API level:** The native engine has named “environment” save/load/delete operations, plus separate environment-variable save/load operations. Callback setter symbols exist for save, load, existence, find, and delete. `GamePlayerFileSave` accepts a `GamePlayer`, a string, a buffer, and callback context, indicating a native file-save callback path that handles buffer data.

**Unknown from this APK inspection:** The shipped game’s exact save triggers (autosave/checkpoint/menu), actual callback wiring at runtime, concrete file names/extensions, atomicity, and whether clear/delete remove one file or a group. The exported symbols show capability, not execution. No save file is bundled as a standalone APK entry, and the game’s runtime-created files are unavailable for examination.

## Native library involvement

**Confirmed:** `CrusadeOfDestiny` loads `S3DClient` (`System.loadLibrary("S3DClient")`). `S3DRenderer` declares native lifecycle and setup methods including `engineInitialize`, `engineSetDirectories`, and `engineSetPackFileDescriptor`. The library exports the save-directory, game-player environment, file-save callback, and save/load/delete symbols listed above. Save handling therefore has native engine code; the Java wrapper does not expose the save workflow as Java methods.

## Format and slots

**Confirmed only at a high level:** The native API models saves as named player “environments”; the API includes environment name/title/description, variable counts/names, status/result, and find/existence operations. The native binary also exports generic resource serialization methods such as `Resource::OpenForSaveAndSaveHeader`, `Resource::OpenForLoadAndCheckHeader`, and `File::OpenForSave`.

**Not established:** No concrete save extension, header bytes/version, encoding, compression/encryption, serialization schema, slot count, slot numbering, filename template, or directory layout can be proven from the available evidence. Names like `environment` and the generic serialization exports are insufficient to assert a specific on-disk format or slot structure. Confirming those details requires runtime-created save files and/or deeper native disassembly plus the game script/content that invokes the API.

## Source map

- Manifest/package/permissions: `original.apk!/AndroidManifest.xml`.
- Java wrapper and directory setup: `original.apk!/classes.dex`, classes `com.dvidearts.crusadeofdestiny.CrusadeOfDestiny`, `S3DRenderer`, and `S3DSurfaceView`; relevant methods are named above.
- Native engine symbols and strings: `original.apk!/lib/arm64-v8a/libS3DClient.so`.
- Main asset pack (not a save): `original.apk!/assets/S3DMain.smf`.
