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

`createAsync()` creates cache and home directories, handles the main pack, then extracts additional assets before calling `onStartEngine()`. `onStartEngine()` passes cache, home, and pack paths to `S3DSurfaceView`; `S3DRenderer` calls native `engineSetDirectories(cache, home, pack)`. Native save resolution is now confirmed to go through `SystemInfo::GetSaveDirectory(0)`. The APK does not prove what runtime value is returned for that root; see the native analysis below.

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

**Still unknown from static APK inspection:** The shipped game's user-facing save triggers (autosave/checkpoint/menu), the actual SavePath option value on a running installation, concrete named environment values/slot count, atomicity, and the complete semantics of the two delete attempts. The runtime-created user files are unavailable for examination.

## Native library involvement

**Confirmed:** `CrusadeOfDestiny` loads `S3DClient` (`System.loadLibrary("S3DClient")`). `S3DRenderer` declares native lifecycle and setup methods including `engineInitialize`, `engineSetDirectories`, and `engineSetPackFileDescriptor`. The library exports the save-directory, game-player environment, file-save callback, and save/load/delete symbols listed above. Save handling therefore has native engine code; the Java wrapper does not expose the save workflow as Java methods.

## Format and slots

**Confirmed:** Environment saves are named and use a `.sts` file path derived from the environment name. The native serializer creates an XML representation and writes its ZLIB-compressed bytes. The API exposes environment name/title/description, variables, statuses/results, and find/existence methods.

**Still not established:** Exact concrete filenames (the environment name is runtime input), slot count/ordering, XML schema details, ZLIB wrapper/options, extra header/checksum, encryption, and whether all shipped game saves use this environment path. Runtime-created bytes are needed to validate the complete format.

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

`GamePlayer::SaveEnvironment` has native call references in the library at `0x329918` and `0x39a574`; `LoadEnvironment` at `0x41fb4c` and `0x4209d4`; and `DeleteEnvironment` at `0x6c5684`. Additional call-site decoding below identifies the script API callers and the native `GameManager::InitGame` callback registration path. This confirms the engine's loaded-game path, but does not prove which script API the opaque game pack invokes.

`GamePlayerFileSave` is exported at `0x54e954` (44 bytes), and `Game::SetPlayerFileSaveCallback` is at `0x42b6dc`. The latest native call-site pass confirms `GameManager::InitGame` registers this callback; `GameManager::SaveGamePlayerFile` is a separate buffer writer from the compressed `.sts` environment path.

### File layout and serialization

**Confirmed:** The engine has local environment helpers with file in their names, diagnostics for compress/write/load/delete, and native generic file/resource APIs. The local path has an “old location” load diagnostic, indicating a migration/fallback branch exists in the engine. The native client also exports XML message-building routines for player-environment saves; this establishes XML construction capability in the client, not that local files are XML.

**Unknown:** No concrete local filename, suffix, directory concatenation rule, number of slots, one-file versus multiple-file grouping, header structure, compression codec, encryption, or checksum format has been established. In particular, `.stk` is evidenced as a main-pack suffix (`S3DMain.smf` can be extracted under that name by the Java wrapper); it is not evidence of a save suffix.

### Game content inspection

The APK contains one game asset, `assets/S3DMain.smf` (57,643,370 bytes), plus no separate script/config entries. The Java wrapper opens the asset as a pack descriptor when possible and otherwise extracts it. A raw text scan of the pack did not expose readable save API calls, slot labels, or a save filename pattern. The asset is binary and its format is not identified by the APK metadata or the strings scan. This is a negative result of basic static inspection, not proof that the pack contains no scripts or save calls. The native library contains script API names such as `saveEnvironment`, `loadEnvironment`, `deleteEnvironment`, and `saveCurrentUserEnvironment`, but those names are engine capabilities and do not prove calls from the opaque pack.

## What is still needed to establish the exact mechanism

Static evidence now establishes the native callback registration, `.sts` path formula, XML/ZLIB serialization, and local read/write/delete helpers. It still does not establish the resolved directory on a running installation, actual game-script triggers, concrete user-facing slot names/count, or legacy file naming. To establish those remaining details without guessing, the next evidence should be:

1. A runtime trace on a clean test installation that records `OptionsManager::Load`'s `SavePath`/`UserHomeRelative` values, calls to `SystemInfo::SetSaveDirectory`/`GetSaveDirectory(0)`, and actual resolved file paths. The callback registration path is statically established; runtime tracing should verify it executes for this APK build.
2. A before/after filesystem capture while creating, loading, and deleting a save, including file names, directory, sizes, and raw bytes. Include at least two independently named saves if the UI supports them.
3. Runtime evidence or further native analysis of the legacy load/delete names and the precise Android Kernel path field mapping. The primary filename construction and ZLIB/XML pipeline are already statically established.
4. If save triggers must be attributed to game content, a parser for the `.smf` pack that can list/extract scripts/configuration, followed by references/call sites for the save APIs.

Until that evidence is available, redirecting storage or changing save files would risk choosing the wrong directory or breaking the engine's private serialization contract.

## Native call and path trace (latest static pass)

The native library was extracted read-only from the APK to `/tmp/libS3DClient.so` for analysis. Its SHA-256 is `aae6e173731b6d28056511390beb370c596d2335cce74fdbc9303ee153238b86`. `readelf -h` identifies ELF64, little-endian, AArch64, shared object. Evidence below is based on `readelf -Ws`, `readelf -rW`, `strings -t x`, and AArch64 branch/address decoding of the original ELF bytes. ELF addresses are virtual addresses; direct-call sites are reported separately.

### Directory resolution

**CONFIRMED — engine resolver:** `SystemInfo::GetSaveDirectory(int)` is at `0x524d8c` (112 bytes). The environment save/load/delete helpers call it with selector `0`:

- Save path construction: `SavePreBuildPlayerEnvironmentToFile` call at `0x54eb10`.
- Load path construction: `LoadPlayerEnvironmentFromFile` calls at `0x54f110`, `0x54f244`, and `0x54f8f4`.
- Delete path construction: `DeleteGamePlayerEnvironment` calls at `0x54eda4` and `0x54ee30`.
- Generic player-file save: `SaveGamePlayerFile` call at `0x54f040`.

`GetSaveDirectory(0)` first checks the `sOverriddenSaveDirectory` global (GOT slot `0x98ef30`, resolving to object `0xc6dba0`). If that string is non-empty, it returns the override. If it is empty, the function obtains a string member at `Kernel::GetInstance() + 0x58` and appends the literal `Saves/` (`.rodata` VA `0x7daaf0`). Thus the **CONFIRMED native fallback formula** is `Kernel[+0x58] + "Saves/"`; the user data file is then appended by the caller. The symbol `SystemInfo::GetUserHomeDirectory()` (`0x524ef8`) separately builds a home path using a Kernel string and the literal `HOME/` (`0x7dab08`).

**INFERRED mapping:** The Kernel string used by `GetSaveDirectory(0)` is likely based on the Java-provided home/engine path. Java supplies the `getDir("home", 0)` absolute path through `engineSetDirectories`, and native startup has a `SystemInfo::SetEngineDirectory` path. The static pass did not fully resolve which Java argument populates `Kernel[+0x58]`; do not treat `getDir("home",0) + "/Saves/"` as a confirmed complete runtime path until a trace or filesystem capture verifies it.

**CONFIRMED — override sources:**

- `S3DClient_SetSaveDirectory` at `0x20bf98` takes a C string, constructs an engine `String`, calls `SystemInfo::SetSaveDirectory(path, false)` at `0x20bfbc`, then calls `GetSaveDirectory(0)` and logs `Using custom Save directory: %s`. This export does more than merely store a string: its internal call path applies the SystemInfo setter and reads back selector 0. There is no Java declaration and no internal call site to this exported C wrapper in the scanned APK code.
- `OptionsManager::Load` at `0x6b5c74` references the config keys `UserHomeRelative` (string VA `0x84b9e8`) and `SavePath` (VA `0x84ba10`), then calls `SystemInfo::SetSaveDirectory` at callsite `0x6b6464`. It also reads `SavesPath` at `0x6b679c`; the exact effect of that separate key on player-environment files is not established.
- `SystemInfo::SetSaveDirectory(String const&, bool)` is at `0x524a00`. Its `bool` controls path handling: the true branch calls `GetUserHomeDirectory()` and joins the supplied path to that base; the false branch runs `FileUtils::ConvertToValidDirectoryName` on the supplied path. The C export passes false. `OptionsManager::Load` passes the value it reads from `UserHomeRelative`.
- Direct PLT cross-references to `SystemInfo::SetSaveDirectory` are the C wrapper call at `0x20bfbc` and the options loader call at `0x6b6464`. This confirms config processing can set the save root. It does not prove which config values are present or loaded on a particular device.

### Callback registration and call relationships

**CONFIRMED static path:** Native `ClientEngine::LoadPackFile` has calls to `GameManager::InitGame` at `0x552904` and `0x5529d8`; `GameManager::InitGame` is at `0x549770` (588 bytes). Inside it, the following callback setters receive function pointers from GLOB_DAT slots and the manager context:

| Registration site | Setter | Function pointer supplied (GLOB_DAT → target) |
|---:|---|---|
| `0x54979c` | `Game::SetPlayerEnvironmentSaveCallback` | `0x98d3e0` → `GamePlayerEnvironmentSave` at `0x54e890` |
| `0x5497b0` | `Game::SetPlayerEnvironmentLoadCallback` | `0x98a858` → `GamePlayerEnvironmentLoad` at `0x54e86c` |
| `0x5497c4` | `Game::SetPlayerEnvironmentDeleteCallback` | `0x98d148` → `GamePlayerEnvironmentDelete` at `0x54e90c` |
| `0x5497d8` | `Game::SetPlayerEnvironmentVariableSaveCallback` | `0x98e798` → `GamePlayerEnvironmentSaveVariable` at `0x54e8e0` |
| `0x5497ec` | `Game::SetPlayerEnvironmentVariableLoadCallback` | `0x98d948` → `GamePlayerEnvironmentLoadVariable` at `0x54e8b4` |
| `0x549800` | `Game::SetPlayerFileSaveCallback` | `0x98bf08` → `GamePlayerFileSave` at `0x54e954` |

The adapters tail-branch to these manager methods:

```text
GamePlayer::SaveEnvironment(bool)
  -> registered GamePlayerEnvironmentSave
  -> GameManager::SendGamePlayerEnvironment (0x550930)
       -> MessageBuilder::BuildGamePlayerEnvironmentSave_XML (callsite 0x5509c0)
       -> SavePreBuildPlayerEnvironmentToFile (callsite 0x550a20)
       -> HTTP POST work later in the same method

GamePlayer::LoadEnvironment(name)
  -> registered GamePlayerEnvironmentLoad
  -> GameManager::GetGamePlayerEnvironment (0x54fb5c)
       -> LoadPlayerEnvironmentFromFile (callsite 0x54fd3c)

GamePlayer::DeleteEnvironment(name)
  -> registered GamePlayerEnvironmentDelete
  -> GameManager::DeleteGamePlayerEnvironment (0x54ed14)

Environment-variable save/load
  -> registered variable adapters
  -> SendGamePlayerEnvironmentVariable (0x550f50) /
     GetGamePlayerEnvironmentVariable (0x550024)
  -> local save/load helper calls at 0x551894 / 0x5505ac

GamePlayerFileSave
  -> registered adapter at 0x54e954
  -> GameManager::SaveGamePlayerFile (0x54ef2c)
```

The save/load/delete and variable operations are native script API targets too. Native xrefs include `user_saveEnvironment` (`0x2bf924`) and `application_saveCurrentUserEnvironment` (`0x2d0828`) to `GamePlayer::SaveEnvironment`; `user_loadEnvironment` (`0x2de3e4`) and `application_loadCurrentUserEnvironment` (`0x2d86ec`) to `LoadEnvironment`; `user_deleteEnvironment` (`0x372104`) to `DeleteEnvironment`; and user/current-user variable save/load wrappers in the `0x2de588`–`0x2df0f4` area. This confirms the script API-to-engine call path. It still does not prove that the opaque `S3DMain.smf` content invokes any particular script API.

No direct call to `SetPlayerEnvironmentExistsCallback` or `SetPlayerEnvironmentFindCallback` was found in the native initialization call sequence. Their exported setters/adapters remain engine capabilities; their runtime registration in this game is **UNKNOWN**.

### Persistent file format and filesystem calls

**CONFIRMED — environment file creation:** `GameManager::SavePreBuildPlayerEnvironmentToFile` at `0x54eae8` constructs the path from `GetSaveDirectory(0)`, the supplied environment-name string, and literal `.sts` (`.rodata` VA `0x7db860`). The resulting formula is:

```text
GetSaveDirectory(0) + environmentName + ".sts"
```

This is the literal string-concatenation sequence in native code; whether the directory getter or the name supplies the path separator is not established by the symbol alone. The method calls `Compressor::CompressZLIB` at `0x54eba8`, `FileUtils::CreateDirectory` at `0x54ec5c`, and `FileUtils::SaveFileBuffer` at `0x54ecac`. It also calls `FileUtils::DeleteFile` at `0x54ec30` in the write path. Diagnostic strings at `0x7db868`, `0x7db898`, and `0x7db8c0` are the compression/write success/failure messages.

`GameManager::SendGamePlayerEnvironment` builds an XML buffer first (`MessageBuilder::BuildGamePlayerEnvironmentSave_XML`, callsite `0x5509c0`), passes that buffer to the local save helper (`0x550a20`), and then has HTTP POST calls. Therefore the local `.sts` payload is **CONFIRMED to be the ZLIB-compressed output of the environment XML buffer**. Exact XML element schema and compression parameters are still unverified.

**CONFIRMED — environment reading:** `LoadPlayerEnvironmentFromFile` at `0x54f0d8` references the same `.sts` literal at `0x54f140`, calls `FileUtils::LoadFileBuffer` at `0x54f1a0` and `0x54f21c`, then calls `Compressor::DecompressZLIB` at `0x54f2f4`. It parses XML (`XMLObject::CreateFromString`, callsite `0x54f828`) and converts XML values to engine variables. The string `Load local player environment from old location : %s.` at `0x7db938` confirms an old-location fallback/migration branch exists; the legacy path formula is **UNKNOWN**.

**CONFIRMED — deletion:** `DeleteGamePlayerEnvironment` at `0x54ed14` gets save-directory selector 0 twice and calls `FileUtils::DeleteFile` at `0x54edf0` and `0x54ee9c`; it logs `Deleted local player environment %s.` (`0x7db8f0`). The fact that it attempts two deletes is confirmed. The exact two constructed names and whether both correspond to current/legacy storage are **UNKNOWN**.

**CONFIRMED — generic player file callback:** `GamePlayerFileSave` at `0x54e954` tail-branches to `GameManager::SaveGamePlayerFile` at `0x54ef2c`. That helper gets save directory selector 0 (`0x54f040`), joins the supplied string, then calls `FileUtils::SaveFileBuffer` (`0x54f064`) and `CreateDirectory` (`0x54f0bc`). It does not append `.sts` in the traced function. Whether the shipped game invokes this callback or what filenames it passes are **UNKNOWN**.

The functions call engine `FileUtils` abstractions with pool arguments; their exact pool enum values and the lower-level open flags/permissions were not resolved. The ELF imports include generic libc `fopen`, `fread`, `fwrite`, `mkdir`, `remove`, `open`, `read`, and `close`, but those imports alone do not prove which syscall flags are used by these save routines. No save-file mode bits or Android permission checks were established. Java's manifest includes legacy `WRITE_EXTERNAL_STORAGE`; the proposed app-specific external directory may have different permission behavior by Android version.

### Storage organization and runtime status

- **CONFIRMED:** Named environments map to individual `environmentName + ".sts"` files under save directory selector 0. No fixed numeric slot table or maximum slot count appears in the traced API; a title/UI may still impose one.
- **INFERRED:** If the override is empty and the Kernel prefix is the Java home path, the default environment directory is `<Java home>/Saves/`. The field-to-Java-argument mapping and actual `SavePath`/`UserHomeRelative` values require runtime verification.
- **UNKNOWN:** Actual installed-device directory, concrete environment names, exact second delete/legacy filenames, whether the game uses only environments or also generic `GamePlayerFileSave`, and filesystem permission flags.
- **Runtime evidence:** A read-only `adb devices -l` check found a connected physical Android device, but it is not confirmed to be a clean test environment. No package inspection, installation, launch, or save-directory access was performed, so runtime state remains unknown and no existing save data was touched. The first sandboxed ADB attempt could not start its server; an approved read-only device-list check succeeded.

A safe runtime check should use a fresh emulator or separate Android user with a clean install and no copied-in user saves. Snapshot app-private home and app-specific external directories before first launch; create a unique test save, repeat the snapshot, load it, then delete it and snapshot again. Capture native `GetSaveDirectory(0)`/setter arguments and `open`/`mkdir`/`remove` paths with debugger/instrumentation or an emulator filesystem trace. Keep the original APK immutable and preserve copies/hashes of each generated `.sts` file before testing load/delete.

## Relocation patch-point assessment (no patch implemented)

| Option | Assessment from current evidence |
|---|---|
| **A. Set the native save directory override** | **Best-supported point.** Every environment `.sts` save/load/delete and generic player-file helper uses `GetSaveDirectory(0)`. The exported `S3DClient_SetSaveDirectory(const char*)` routes to `SystemInfo::SetSaveDirectory(path, false)`. A future Java/native bridge can provide a path obtained from Android's app-specific external files API. Call timing should be after `OptionsManager::Load` applies `SavePath` and before any save operation; otherwise config may overwrite the override. Verify absolute-path normalization, trailing-separator behavior, and external path access at runtime first. |
| **B. Change `engineSetDirectories(cache, home, pack)`** | **Less reliable as a standalone change.** The save resolver uses its own override and native Kernel fallback. Changing the home argument may affect config, resources, logs, and other engine paths, and `OptionsManager::Load` can set `SavePath` afterward. Only use this route if runtime tracing proves the Kernel fallback is the desired point and no override replaces it. |
| **C. Separate import/export** | **Lowest risk to engine path behavior**, but it does not relocate live saves; it copies `.sts` data to/from another location and needs conflict handling. It preserves the compressed XML payload if files are copied byte-for-byte, but will not make the engine use the external copy automatically. |

**INFERRED recommendation:** Use option A, wired after the configuration load, while leaving the `.sts` writer/reader untouched. This is the narrowest identified hook that preserves the engine's XML serialization and ZLIB compression. The exact insertion point and lifecycle safety are **not yet confirmed** because runtime initialization order and an Android device trace are unavailable. Do not implement until a fresh-save runtime trace confirms the resolver value, separator behavior, and first save timing.
