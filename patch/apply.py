#!/usr/bin/env python3
"""Apply the Java/manifest portion of the save redirection patch to apktool output."""

from pathlib import Path
import sys


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"expected one {label} anchor, found {count}")
    return text.replace(old, new, 1)


def main(root: Path) -> None:
    manifest = root / "AndroidManifest.xml"
    activity = root / "smali/com/dvidearts/crusadeofdestiny/CrusadeOfDestiny.smali"
    renderer = root / "smali/com/dvidearts/crusadeofdestiny/S3DRenderer.smali"

    m = manifest.read_text()
    if 'android:requestLegacyExternalStorage="true"' not in m:
        m = replace_once(
            m,
            'android:name="com.dvidearts.crusadeofdestiny.S3DEngine">',
            'android:name="com.dvidearts.crusadeofdestiny.S3DEngine" '
            'android:requestLegacyExternalStorage="true">',
            "application manifest",
        )
    if 'android.permission.READ_EXTERNAL_STORAGE' not in m:
        m = replace_once(
            m,
            '    <uses-permission android:name="android.permission.WRITE_EXTERNAL_STORAGE" />',
            '    <uses-permission android:name="android.permission.READ_EXTERNAL_STORAGE" />\n'
            '    <uses-permission android:name="android.permission.WRITE_EXTERNAL_STORAGE" />',
            "read storage permission",
        )
    manifest.write_text(m)

    a = activity.read_text()
    a = replace_once(
        a,
        '    const-string v0, "S3DClient"\n\n'
        '    .line 1643\n'
        '    invoke-static {v0}, Ljava/lang/System;->loadLibrary(Ljava/lang/String;)V\n',
        '    const-string v0, "S3DClient"\n\n'
        '    .line 1643\n'
        '    invoke-static {v0}, Ljava/lang/System;->loadLibrary(Ljava/lang/String;)V\n'
        '    const-string v0, "SaveRedirect"\n'
        '    invoke-static {v0}, Ljava/lang/System;->loadLibrary(Ljava/lang/String;)V\n',
        "native shim load",
    )
    on_create_start = a.index(".method protected onCreate(Landroid/os/Bundle;)V")
    on_create_end = a.index(".end method", on_create_start)
    on_create = a[on_create_start:on_create_end]
    on_create = replace_once(
        on_create,
        '->createAsync()V',
        '->startAfterStoragePermission()V',
        "activity startup permission gate",
    )
    a = a[:on_create_start] + on_create + a[on_create_end:]

    methods = r'''
.method protected startAfterStoragePermission()V
    .locals 3

    sget v0, Landroid/os/Build$VERSION;->SDK_INT:I
    const/16 v1, 0x17
    if-lt v0, v1, :start_now

    const-string v0, "android.permission.WRITE_EXTERNAL_STORAGE"
    invoke-virtual {p0, v0}, Lcom/dvidearts/crusadeofdestiny/CrusadeOfDestiny;->checkCallingOrSelfPermission(Ljava/lang/String;)I
    move-result v0
    if-nez v0, :ask_permission
    const-string v0, "android.permission.READ_EXTERNAL_STORAGE"
    invoke-virtual {p0, v0}, Lcom/dvidearts/crusadeofdestiny/CrusadeOfDestiny;->checkCallingOrSelfPermission(Ljava/lang/String;)I
    move-result v0
    if-nez v0, :ask_permission

:start_now
    invoke-virtual {p0}, Lcom/dvidearts/crusadeofdestiny/CrusadeOfDestiny;->createAsync()V
    return-void

:ask_permission
    const/4 v0, 0x2
    new-array v1, v0, [Ljava/lang/String;
    const-string v2, "android.permission.READ_EXTERNAL_STORAGE"
    const/4 v0, 0x0
    aput-object v2, v1, v0
    const-string v2, "android.permission.WRITE_EXTERNAL_STORAGE"
    const/4 v0, 0x1
    aput-object v2, v1, v0
    const/16 v0, 0x53
    invoke-virtual {p0, v1, v0}, Lcom/dvidearts/crusadeofdestiny/CrusadeOfDestiny;->requestPermissions([Ljava/lang/String;I)V
    return-void
.end method

.method public onRequestPermissionsResult(I[Ljava/lang/String;[I)V
    .locals 1

    invoke-super {p0, p1, p2, p3}, Landroid/app/Activity;->onRequestPermissionsResult(I[Ljava/lang/String;[I)V
    const/16 v0, 0x53
    if-ne p1, v0, :permission_result_done
    invoke-virtual {p0}, Lcom/dvidearts/crusadeofdestiny/CrusadeOfDestiny;->createAsync()V

:permission_result_done
    return-void
.end method

.method public getNativeSaveDirectory()Ljava/lang/String;
    .locals 5

    const-string v0, "android.permission.WRITE_EXTERNAL_STORAGE"
    invoke-virtual {p0, v0}, Lcom/dvidearts/crusadeofdestiny/CrusadeOfDestiny;->checkCallingOrSelfPermission(Ljava/lang/String;)I
    move-result v0
    if-nez v0, :app_specific
    const-string v0, "android.permission.READ_EXTERNAL_STORAGE"
    invoke-virtual {p0, v0}, Lcom/dvidearts/crusadeofdestiny/CrusadeOfDestiny;->checkCallingOrSelfPermission(Ljava/lang/String;)I
    move-result v0
    if-nez v0, :app_specific

    new-instance v0, Ljava/io/File;
    const-string v1, "/storage/emulated/0/CrusadeOfDestiny/Saves"
    invoke-direct {v0, v1}, Ljava/io/File;-><init>(Ljava/lang/String;)V
    invoke-virtual {v0}, Ljava/io/File;->mkdirs()Z
    move-result v1
    if-nez v1, :shared_created
    invoke-virtual {v0}, Ljava/io/File;->isDirectory()Z
    move-result v1
    if-eqz v1, :app_specific
:shared_created
    invoke-virtual {v0}, Ljava/io/File;->canWrite()Z
    move-result v1
    if-eqz v1, :app_specific
    invoke-virtual {v0}, Ljava/io/File;->getAbsolutePath()Ljava/lang/String;
    move-result-object v0
    goto :save_path_ready

:app_specific
    const/4 v0, 0x0
    invoke-virtual {p0, v0}, Lcom/dvidearts/crusadeofdestiny/CrusadeOfDestiny;->getExternalFilesDir(Ljava/lang/String;)Ljava/io/File;
    move-result-object v0
    if-eqz v0, :internal_fallback
    new-instance v1, Ljava/io/File;
    const-string v2, "CrusadeOfDestiny/Saves"
    invoke-direct {v1, v0, v2}, Ljava/io/File;-><init>(Ljava/io/File;Ljava/lang/String;)V
    invoke-virtual {v1}, Ljava/io/File;->mkdirs()Z
    move-result v2
    if-nez v2, :external_created
    invoke-virtual {v1}, Ljava/io/File;->isDirectory()Z
    move-result v2
    if-eqz v2, :internal_fallback
:external_created
    invoke-virtual {v1}, Ljava/io/File;->canWrite()Z
    move-result v2
    if-nez v2, :external_ready

:internal_fallback
    const-string v0, "home"
    const/4 v1, 0x0
    invoke-virtual {p0, v0, v1}, Lcom/dvidearts/crusadeofdestiny/CrusadeOfDestiny;->getDir(Ljava/lang/String;I)Ljava/io/File;
    move-result-object v0
    new-instance v1, Ljava/io/File;
    const-string v2, "Saves"
    invoke-direct {v1, v0, v2}, Ljava/io/File;-><init>(Ljava/io/File;Ljava/lang/String;)V
    invoke-virtual {v1}, Ljava/io/File;->mkdirs()Z
    invoke-virtual {v1}, Ljava/io/File;->getAbsolutePath()Ljava/lang/String;
    move-result-object v0
    goto :save_path_ready

:external_ready
    invoke-virtual {v1}, Ljava/io/File;->getAbsolutePath()Ljava/lang/String;
    move-result-object v0

:save_path_ready
    const-string v1, "CrusadeSaveRedirect"
    invoke-static {v1, v0}, Landroid/util/Log;->i(Ljava/lang/String;Ljava/lang/String;)I
    return-object v0
.end method
'''
    a = replace_once(
        a,
        '.method public onCreateOptionsMenu(Landroid/view/Menu;)Z',
        methods + '\n.method public onCreateOptionsMenu(Landroid/view/Menu;)Z',
        "permission/path helper insertion",
    )
    activity.write_text(a)

    r = renderer.read_text()
    r = replace_once(
        r,
        '.method public native engineInitialize()Z\n.end method',
        '.method public native engineInitialize()Z\n.end method\n\n'
        '.method public native engineConfigureSaveDirectory(Ljava/lang/String;)Z\n.end method',
        "renderer bridge declaration",
    )
    r = replace_once(
        r,
        '    invoke-virtual {p0}, Lcom/dvidearts/crusadeofdestiny/S3DRenderer;->engineInitialize()Z',
        '    iget-object v0, p0, Lcom/dvidearts/crusadeofdestiny/S3DRenderer;->oContext:Landroid/content/Context;\n'
        '    check-cast v0, Lcom/dvidearts/crusadeofdestiny/CrusadeOfDestiny;\n'
        '    invoke-virtual {v0}, Lcom/dvidearts/crusadeofdestiny/CrusadeOfDestiny;->getNativeSaveDirectory()Ljava/lang/String;\n'
        '    move-result-object v0\n'
        '    invoke-virtual {p0, v0}, Lcom/dvidearts/crusadeofdestiny/S3DRenderer;->engineConfigureSaveDirectory(Ljava/lang/String;)Z\n'
        '    move-result v0\n'
        '    if-nez v0, :save_redirect_ready\n'
        '    const-string v0, "CrusadeSaveRedirect"\n'
        '    const-string v1, "Native save hook unavailable; leaving engine save path unchanged"\n'
        '    invoke-static {v0, v1}, Landroid/util/Log;->e(Ljava/lang/String;Ljava/lang/String;)I\n'
        ':save_redirect_ready\n'
        '    invoke-virtual {p0}, Lcom/dvidearts/crusadeofdestiny/S3DRenderer;->engineInitialize()Z',
        "pre-initialize path configuration",
    )
    r = r.replace('''\n.method public onDrawFrame(Ljavax/microedition/khronos/opengles/GL10;)V
    .locals 1''', '''\n.method public onDrawFrame(Ljavax/microedition/khronos/opengles/GL10;)V
    .locals 2''', 1)
    renderer.write_text(r)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: apply.py APKTOOL_DECODED_DIR")
    main(Path(sys.argv[1]))
