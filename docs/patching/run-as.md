# ADB run-as method

## Patching

Make sure the apk is sitting on your computer right now

Run:

```sh
java -jar apktool.jar d crusade.apk -o decoded
```

(This decompile the apk)

Then open `decoded/AndroidManifest.xml` and find the `<application ...>` opening tag

Then add `android:debuggable="true"` inside the tag so the file looks like:

```xml
<application android:debuggable="true" android:label="@string/app_name" ...>
```

(If `android:debuggable` is already there but it's set to `false` then switch it to `true`)

After that, rebuild the apk:

```sh
java -jar apktool.jar b decoded -o crusade_patched.apk
```

After then, zipalign and sign the rebuilt apk:

```sh
java -jar uber-apk-signer.jar --apks crusade_patched.apk
```

This outputs a file with `aligned-debugSigned` suffix in the name

## Installing

I recommend to delete the original game and then finally run:

```sh
adb install crusade_patched-aligned-debugSigned.apk
```

Then, you're good to go

## Backing up your saves

To extract your saves, simply run:

```sh
adb shell run-as com.dvidearts.crusadeofdestiny cp app_home/Saves/save_cod.sts /sdcard
```

To restore them, run:

```sh
adb shell run-as com.dvidearts.crusadeofdestiny cp /sdcard/save_cod.sts app_home/Saves
```

That's it
