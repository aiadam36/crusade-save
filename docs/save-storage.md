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

## Additional native static analysis

Addresses below are ELF virtual addresses in `libS3DClient.so` as reported by `readelf -Ws` (the `.text` section is at file offset/VA `0x202fb0`; `.rodata` is at `0x7b9f10`). They make the evidence reproducible against the exact APK library.

### Save-directory API

**Confirmed:** The native library has a save-directory override state and accessors:

- `S3DClient_SetSaveDirectory`: `0x20bf98`, size 136 bytes.
- `Pandora::ClientCore::SystemInfo::SetSaveDirectory(String const&, bool)`: `0x524a00`, size 296 bytes.
- `Pandora::ClientCore::SystemInfo::GetSaveDirectory(int)`: `0x524d8c`, size 112 bytes.
- `Pandora::ClientCore::SystemInfo::sOverriddenSaveDirectory`: present as a native symbol/string.
- The `.rodata` text `Using custom Save directory: %s` is at `0x7ba6a0`.
- The `.rodata` token `SavePath` is at file offset/VA `0x84ba10`.

This establishes that the engine supports an overridden save directory and reports when a custom save directory is used. The API takes an integer in `GetSaveDirectory`, so more than one save-directory category may be represented; the enum values and their defaults are not identified here. The symbols and message do not establish the default path, whether Crusade of Destiny sets the override, or whether the override is tied to Java's cache, home, or pack path. Java has no visible call to `S3DClient_SetSaveDirectory`; `S3DRenderer.engineSetDirectories` passes only the three known engine paths.

The library also contains `S3DClient_SetCacheDirectory` (`0x20bf10`), `SystemInfo::SetCacheDirectory` (`0x5248c4`), and `SystemInfo::SetEngineDirectory` (`0x524b28`). This confirms separate native cache/engine directory APIs exist. The JNI `engineSetDirectories` implementation is at `0x208e38` (336 bytes) and makes indirect calls; static symbol evidence alone does not let us safely assign each call to a directory setter or establish a save-path mapping.

### Local player-environment pipeline

The native library contains a second, more specific group of save helpers beyond the generic `GamePlayer` API:

| Native symbol | ELF VA | Size | What the artifact establishes |
|---|---:|---:|---|
| `GamePlayer::SaveEnvironment(bool)` | `0x438840` | 192 | Native operation exists; exported engine API. |
| `GamePlayer::LoadEnvironment(String)` | `0x438900` | 264 | Native operation exists; exported engine API. |
| `GamePlayer::DeleteEnvironment(String)` | `0x438a08` | 264 | Native operation exists; exported engine API. |
| `GamePlayer::SaveEnvironmentVariable(String)` | `0x438b10` | 72 | Native operation exists. |
| `GamePlayer::LoadEnvironmentVariable(String)` | `0x438b58` | 72 | Native operation exists. |
| `GameManager::SavePreBuildPlayerEnvironmentToFile(String const&, Buffer const&)` | `0x54eae8` | 556 | Native local file-save helper exists. |
| `GameManager::LoadPlayerEnvironmentFromFile(String const&)` | `0x54f0d8` | 2692 | Native local file-load helper exists. |
| `GameManager::DeleteGamePlayerEnvironment(GamePlayer*, String const&)` | `0x54ed14` | 528 | Native environment-deletion helper exists. |
| `GamePlayerEnvironmentSave(...)` | `0x54e890` | 36 | Callback-shaped native adapter exists. |
| `GamePlayerEnvironmentLoad(...)` | `0x54e86c` | 36 | Callback-shaped native adapter exists. |
| `GamePlayerEnvironmentDelete(...)` | `0x54e90c` | 36 | Callback-shaped native adapter exists. |
| `GamePlayerEnvironmentSaveVariable(...)` | `0x54e8e0` | 44 | Callback-shaped native adapter exists. |
| `GamePlayerEnvironmentLoadVariable(...)` | `0x54e8b4` | 44 | Callback-shaped native adapter exists. |
| `GamePlayerEnvironmentFind(...)` | `0x54e930` | 36 | Callback-shaped native adapter exists. |

These addresses are in `original.apk!/lib/arm64-v8a/libS3DClient.so`. Related callback setter symbols are at `Game::SetPlayerEnvironmentLoadCallback` `0x43b830`, `SetPlayerEnvironmentSaveCallback` `0x43b824`, `SetPlayerEnvironmentVariableSaveCallback` `0x43b83c`, `SetPlayerEnvironmentVariableLoadCallback` `0x43b848`, `SetPlayerEnvironmentExistsCallback` `0x43b854`, `SetPlayerEnvironmentDeleteCallback` `0x43b860`, and `SetPlayerEnvironmentFindCallback` `0x43b86c`. `Game::SetPlayerFileSaveCallback` is at `0x42b6dc`.

The string table provides local-operation diagnostics at `.rodata` VAs `0x7db868` through `0x7db9c8`: “Failed to compress local player environment %s.”, “Wrote local player environment %s.”, “Failed to write local player environment %s.”, “Deleted local player environment %s.”, “Load local player environment from old location : %s.”, “Failed to load local player environment %s.”, “Corrupted local player environment %s.”, and “Loaded local player environment %s.”. Together with the `SavePreBuildPlayerEnvironmentToFile` and `LoadPlayerEnvironmentFromFile` symbols, this confirms the engine has a local environment save/load path that includes compression and file I/O outcomes. The exact compression algorithm and serialized bytes remain unknown.

`GamePlayer::SaveEnvironment` has native call references in the library at `0x329918` and `0x39a574`; `LoadEnvironment` at `0x41fb4c` and `0x4209d4`; and `DeleteEnvironment` at `0x6c5684`. Those references establish native callers, but the APK's stripped/non-complete local symbol information does not identify a trustworthy source-level caller at each address. The callback setters and adapters are present, but no proven registration/call chain from Crusade of Destiny's startup or game content to the local helpers was recovered. Do not treat the helpers as proof that this particular shipped game invokes them.

`GamePlayerFileSave` is exported at `0x54e954` (44 bytes), and `Game::SetPlayerFileSaveCallback` is at `0x42b6dc`. Their existence confirms a buffer-oriented callback hook, but this pass did not establish that the hook is installed by the game or that it is the local environment-file writer.

### File layout and serialization

**Confirmed:** The engine has local environment helpers with file in their names, diagnostics for compress/write/load/delete, and native generic file/resource APIs. The local path has an “old location” load diagnostic, indicating a migration/fallback branch exists in the engine. The native client also exports XML message-building routines for player-environment saves; this establishes XML construction capability in the client, not that local files are XML.

**Unknown:** No concrete local filename, suffix, directory concatenation rule, number of slots, one-file versus multiple-file grouping, header structure, compression codec, encryption, or checksum format has been established. In particular, `.stk` is evidenced as a main-pack suffix (`S3DMain.smf` can be extracted under that name by the Java wrapper); it is not evidence of a save suffix.

### Game content inspection

The APK contains one game asset, `assets/S3DMain.smf` (57,643,370 bytes), plus no separate script/config entries. The Java wrapper opens the asset as a pack descriptor when possible and otherwise extracts it. A raw text scan of the pack did not expose readable save API calls, slot labels, or a save filename pattern. The asset is binary and its format is not identified by the APK metadata or the strings scan. This is a negative result of basic static inspection, not proof that the pack contains no scripts or save calls. The native library contains script API names such as `saveEnvironment`, `loadEnvironment`, `deleteEnvironment`, and `saveCurrentUserEnvironment`, but those names are engine capabilities and do not prove calls from the opaque pack.

## What is still needed to establish the exact mechanism

Static evidence is enough to establish a native local player-environment persistence implementation, but not that the shipped game reaches it or which actual Android directory it uses. To establish the complete mechanism without guessing, the next evidence should be:

1. A runtime trace on the original APK that records calls to `S3DClient_SetSaveDirectory`, `SystemInfo::SetSaveDirectory`/`GetSaveDirectory`, callback setter functions, and the `GamePlayer` save/load/delete functions, with arguments and resolved paths.
2. A before/after filesystem capture while creating, loading, and deleting a save, including file names, directory, sizes, and raw bytes. Include at least two independently named saves if the UI supports them.
3. A native disassembly/decompiler view of the local helper functions and startup/config path resolver, or equivalent instrumentation, to identify the local callback wiring, filename construction, compression/header, and fallback/migration logic.
4. If save triggers must be attributed to game content, a parser for the `.smf` pack that can list/extract scripts/configuration, followed by references/call sites for the save APIs.

Until that evidence is available, redirecting storage or changing save files would risk choosing the wrong directory or breaking the engine's private serialization contract.
