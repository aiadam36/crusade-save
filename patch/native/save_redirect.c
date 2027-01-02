/*
 * JNI bridge for the original arm64-v8a libS3DClient.so.
 *
 * The game calls OptionsManager::Load during S3DClient_Init, before
 * S3DClient_LoadPack. We retain the Java-selected path here, then replace the
 * library's LoadPack PLT slot with a one-shot wrapper. The wrapper calls
 * S3DClient_SetSaveDirectory after options load and before game pack startup.
 *
 * This intentionally refuses to hook a library whose known offsets or current
 * PLT target do not match the inspected APK.
 */

typedef unsigned char jboolean;
typedef int jint;
typedef void *jobject;
typedef void *jstring;
typedef void *JavaVM;
typedef const struct JNINativeInterface_ *JNIEnv;

struct JNINativeInterface_ {
    void *reserved[169];
    const char *(*GetStringUTFChars)(JNIEnv *, jstring, jboolean *);
    void (*ReleaseStringUTFChars)(JNIEnv *, jstring, const char *);
};

typedef struct {
    const char *dli_fname;
    void *dli_fbase;
    const char *dli_sname;
    void *dli_saddr;
} Dl_info;

extern int dladdr(const void *, Dl_info *);
extern int getpagesize(void);
extern int mprotect(void *, unsigned long, int);
extern void S3DClient_SetSaveDirectory(const char *path);

#define JNI_VERSION_1_6 0x00010006
#define PROT_READ 1
#define PROT_WRITE 2
#define PATH_CAPACITY 4096
#define LOAD_PACK_GOT_OFFSET 0x983160UL
#define EXPECTED_SETTER_OFFSET 0x20bf98UL
#define EXPECTED_LOAD_PACK_OFFSET 0x20b2ccUL

static int (*sOriginalLoadPack)(void *, void *, void *);
static char sPendingSaveDirectory[PATH_CAPACITY];
static int sHookInstalled;
static int sSaveDirectoryPending;
static int sSaveDirectoryApplied;

static int SaveRedirect_LoadPack(void *arg0, void *arg1, void *arg2) {
    if (sSaveDirectoryPending && !sSaveDirectoryApplied) {
        S3DClient_SetSaveDirectory(sPendingSaveDirectory);
        sSaveDirectoryApplied = 1;
    }
    return sOriginalLoadPack(arg0, arg1, arg2);
}

static int InstallLoadPackHook(void) {
    Dl_info info;
    if (!dladdr((const void *)S3DClient_SetSaveDirectory, &info) ||
            info.dli_fbase == (void *)0) {
        return 0;
    }

    unsigned long base = (unsigned long)info.dli_fbase;
    if ((unsigned long)S3DClient_SetSaveDirectory != base + EXPECTED_SETTER_OFFSET) {
        return 0;
    }

    void **slot = (void **)(base + LOAD_PACK_GOT_OFFSET);
    void *expected = (void *)(base + EXPECTED_LOAD_PACK_OFFSET);
    if (*slot != expected) {
        return 0;
    }

    int pageSize = getpagesize();
    if (pageSize <= 0) {
        return 0;
    }
    unsigned long pageMask = (unsigned long)pageSize - 1UL;
    void *page = (void *)((unsigned long)slot & ~pageMask);
    if (mprotect(page, (unsigned long)pageSize, PROT_READ | PROT_WRITE) != 0) {
        return 0;
    }

    sOriginalLoadPack = (int (*)(void *, void *, void *))*slot;
    *slot = (void *)SaveRedirect_LoadPack;

    if (mprotect(page, (unsigned long)pageSize, PROT_READ) != 0) {
        if (mprotect(page, (unsigned long)pageSize, PROT_READ | PROT_WRITE) == 0) {
            *slot = (void *)sOriginalLoadPack;
            mprotect(page, (unsigned long)pageSize, PROT_READ);
        }
        sOriginalLoadPack = (int (*)(void *, void *, void *))0;
        return 0;
    }

    sHookInstalled = 1;
    return 1;
}

__attribute__((visibility("default")))
jint JNI_OnLoad(JavaVM *vm, void *reserved) {
    (void)vm;
    (void)reserved;
    InstallLoadPackHook();
    return JNI_VERSION_1_6;
}

__attribute__((visibility("default")))
jboolean Java_com_dvidearts_crusadeofdestiny_S3DRenderer_engineConfigureSaveDirectory(
        JNIEnv *env, jobject renderer, jstring directory) {
    (void)renderer;
    if (!sHookInstalled || directory == (jstring)0) {
        return 0;
    }

    const char *path = (*env)->GetStringUTFChars(env, directory, (jboolean *)0);
    if (path == (const char *)0) {
        return 0;
    }

    unsigned long length = 0;
    while (length < PATH_CAPACITY && path[length] != '\0') {
        ++length;
    }
    if (length == 0 || length >= PATH_CAPACITY) {
        (*env)->ReleaseStringUTFChars(env, directory, path);
        return 0;
    }

    for (unsigned long i = 0; i <= length; ++i) {
        sPendingSaveDirectory[i] = path[i];
    }
    sSaveDirectoryApplied = 0;
    sSaveDirectoryPending = 1;
    (*env)->ReleaseStringUTFChars(env, directory, path);
    return 1;
}
