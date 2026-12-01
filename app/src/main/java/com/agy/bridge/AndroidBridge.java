package com.agy.bridge;

import android.content.Context;
import android.webkit.JavascriptInterface;

import com.agy.runtime.RuntimeManager;
import com.agy.shell.ShizukuBridge;
import com.agy.theme.ThemeManager;
import com.agy.ui.MainActivity;

import java.lang.ref.WeakReference;
import java.nio.charset.Charset;
import java.security.MessageDigest;
import java.security.SecureRandom;

/**
 * Minimal, low-privilege JavaScript bridge for the app UI. It is visible to
 * embedded frames, so shell, notification, and arbitrary URL capabilities must
 * not be exposed here. Native-only getters below are intentionally unannotated.
 */
public final class AndroidBridge {

    private final Context appContext;
    private final UiBridge ui = new UiBridge();
    private final ThemeBridge themeBridge;
    private final EngineBridge engine;
    private final EngineConfigJson config;
    private final String blobBridgeToken = createBlobBridgeToken();
    private volatile WeakReference<MainActivity> activityRef;

    public AndroidBridge(Context context, RuntimeManager runtime,
                         ShizukuBridge shizuku, ThemeManager theme) {
        this.appContext = context.getApplicationContext();
        this.themeBridge = new ThemeBridge(theme);
        this.engine = new EngineBridge(runtime);
        this.config = new EngineConfigJson(appContext, runtime, engine, shizuku, themeBridge);
        removeCustomModelConfigs();
    }

    // Custom models (OpenAI-compatible, Claude, custom Gemini) were removed:
    // the app only offers its built-in models. Drop anything an older build
    // saved, including the OpenAI gateway it wrote into the language server's
    // antigravity-cli/settings.json, so no custom endpoint is used.
    private void removeCustomModelConfigs() {
        try {
            appContext.getSharedPreferences(PREF_NAME, Context.MODE_PRIVATE).edit()
                    .remove("openai_gateway_url")
                    .remove("openai_gateway_api_key")
                    .remove("openai_gateway_models")
                    .remove("openai_gateway_configs")
                    .apply();
        } catch (Exception ignored) {}
        java.io.File gemini = new java.io.File(appContext.getFilesDir(), ".gemini");
        new java.io.File(gemini, "config/openai_config.json").delete();
        new java.io.File(gemini, "config/openai_configs.json").delete();
        java.io.File cliSettings = new java.io.File(gemini, "antigravity-cli/settings.json");
        if (!cliSettings.isFile()) return;
        try {
            String raw = com.agy.util.IoUtil.readAll(new java.io.FileInputStream(cliSettings), "UTF-8");
            org.json.JSONObject settings = new org.json.JSONObject(raw == null || raw.trim().isEmpty() ? "{}" : raw);
            boolean changed = settings.remove("gateway") != null;
            changed |= settings.remove("gateways") != null;
            changed |= settings.remove("models") != null;
            if (settings.length() == 0) {
                cliSettings.delete();
            } else if (changed) {
                com.agy.util.AtomicFileWriter.writeText(cliSettings, settings.toString(2) + "\n");
            }
        } catch (Exception ignored) {}
    }

    /** Host activity, used to dismiss the native splash once the UI has painted. */
    public void setActivity(MainActivity activity) {
        this.activityRef = activity != null ? new WeakReference<MainActivity>(activity) : null;
        ui.setActivity(activity);
    }

    @JavascriptInterface
    public void onUiReady(String token) {
        if (matchesNativeBridgeToken(token)) {
            ui.onUiReady();
        }
    }

    @JavascriptInterface
    public void openDirectoryPicker() {
        final MainActivity act = activityRef != null ? activityRef.get() : MainActivity.activeActivity;
        if (act != null) {
            act.runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    act.launchDirectoryPicker();
                }
            });
        }
    }

    // --- Chat attachments ("+" > File / Application), top-level document only ---
    // Picked files and app APKs are copied into files/attachments/ so the agent
    // and its tools (REA, JADX, Apktool, terminal) can open them by path.
    // Results arrive asynchronously via window.__agOnAttachments(json).

    @JavascriptInterface
    public void pickAttachments(String token) {
        if (!matchesNativeBridgeToken(token)) return;
        final MainActivity act = activityRef != null ? activityRef.get() : MainActivity.activeActivity;
        if (act == null) return;
        act.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                act.launchAttachmentPicker();
            }
        });
    }

    @JavascriptInterface
    public String listInstalledApps(String token, boolean includeSystem) {
        if (!matchesNativeBridgeToken(token)) return "{\"ok\":false,\"error\":\"forbidden\"}";
        return com.agy.attach.AttachmentManager.listApps(appContext, includeSystem);
    }

    @JavascriptInterface
    public void attachInstalledApp(String token, final String packageName) {
        if (!matchesNativeBridgeToken(token)) return;
        final MainActivity act = activityRef != null ? activityRef.get() : MainActivity.activeActivity;
        if (act == null) return;
        new Thread(new Runnable() {
            @Override
            public void run() {
                act.deliverAttachments(com.agy.attach.AttachmentManager.copyApp(appContext, packageName));
            }
        }, "AttachAppWorker").start();
    }

    @JavascriptInterface
    public void onUiError(String token, final String errorMessage) {
        if (matchesNativeBridgeToken(token)) {
            ui.onUiError(errorMessage);
        }
    }

    @JavascriptInterface
    public boolean setTheme(String mode) {
        return themeBridge.setTheme(mode);
    }

    @JavascriptInterface
    public boolean setThemeByUser(final String mode) {
        return themeBridge.setThemeByUser(mode);
    }

    @JavascriptInterface
    public void onVisualThemeChanged(String visual) {
        themeBridge.onVisualThemeChanged(visual);
    }

    @JavascriptInterface
    public String getTheme() {
        return themeBridge.getTheme();
    }

    @JavascriptInterface
    public boolean isDesktopMode() {
        return ui.isDesktopMode();
    }

    @JavascriptInterface
    public void setDesktopMode(boolean enabled) {
        ui.setDesktopMode(enabled);
    }

    private static final String PREF_NAME = "agy_custom_prefs";
    private static final String KEY_PROJECTS_DIR = "projects_directory";
    public static final String DEFAULT_PROJECTS_DIR = "/storage/emulated/0/Documents/Antigravity";

    @JavascriptInterface
    public String getDefaultProjectsDirectory() {
        try {
            android.content.SharedPreferences sp = appContext.getSharedPreferences(PREF_NAME, Context.MODE_PRIVATE);
            String dir = sp.getString(KEY_PROJECTS_DIR, DEFAULT_PROJECTS_DIR);
            java.io.File f = new java.io.File(dir);
            if (!f.exists()) f.mkdirs();
            return dir;
        } catch (Exception e) {
            return DEFAULT_PROJECTS_DIR;
        }
    }

    @JavascriptInterface
    public boolean setDefaultProjectsDirectory(String path) {
        if (path == null || path.trim().isEmpty()) return false;
        try {
            java.io.File f = new java.io.File(path);
            if (!f.exists()) f.mkdirs();
            android.content.SharedPreferences sp = appContext.getSharedPreferences(PREF_NAME, Context.MODE_PRIVATE);
            sp.edit().putString(KEY_PROJECTS_DIR, path).apply();
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    @JavascriptInterface
    public boolean createProjectDirectory(String name) {
        if (name == null || name.trim().isEmpty()) return false;
        try {
            String base = getDefaultProjectsDirectory();
            java.io.File proj = new java.io.File(base, name.trim());
            return proj.exists() || proj.mkdirs();
        } catch (Exception e) {
            return false;
        }
    }

    @JavascriptInterface
    public void exportChatBackup() {
        final MainActivity act = activityRef != null ? activityRef.get() : MainActivity.activeActivity;
        if (act != null) {
            act.runOnUiThread(act::launchChatBackupCreate);
        }
    }

    @JavascriptInterface
    public void importChatBackup() {
        final MainActivity act = activityRef != null ? activityRef.get() : MainActivity.activeActivity;
        if (act != null) {
            act.runOnUiThread(act::launchChatBackupRestore);
        }
    }

    public String exportChatsToUri(android.net.Uri destUri) {
        if (destUri == null) return "{\"ok\":false,\"error\":\"Cancelled\"}";
        java.io.File geminiDir = new java.io.File(appContext.getFilesDir(), ".gemini");
        if (!geminiDir.isDirectory()) {
            return "{\"ok\":false,\"error\":\"No Antigravity data directory found\"}";
        }
        String[] targets = {
                "antigravity",
                "antigravity-app"
        };
        int count = 0;
        try (java.io.OutputStream os = appContext.getContentResolver().openOutputStream(destUri);
             java.util.zip.ZipOutputStream zos = new java.util.zip.ZipOutputStream(new java.io.BufferedOutputStream(os))) {
            byte[] buf = new byte[8192];
            for (String rel : targets) {
                java.io.File f = new java.io.File(geminiDir, rel);
                if (!f.exists()) continue;
                count += zipRecursive(f, rel, zos, buf);
            }
            zos.finish();
            return "{\"ok\":true,\"action\":\"export\",\"files\":" + count + "}";
        } catch (Exception e) {
            android.util.Log.w("AndroidBridge", "Chat backup export failed", e);
            return "{\"ok\":false,\"action\":\"export\",\"error\":" + org.json.JSONObject.quote(String.valueOf(e.getMessage())) + "}";
        }
    }

    private static int zipRecursive(java.io.File file, String entryName, java.util.zip.ZipOutputStream zos, byte[] buf) throws java.io.IOException {
        if (file.isDirectory()) {
            java.io.File[] children = file.listFiles();
            if (children == null) return 0;
            int total = 0;
            for (java.io.File child : children) {
                total += zipRecursive(child, entryName + "/" + child.getName(), zos, buf);
            }
            return total;
        }
        java.util.zip.ZipEntry ze = new java.util.zip.ZipEntry(entryName);
        ze.setTime(file.lastModified());
        zos.putNextEntry(ze);
        try (java.io.InputStream in = new java.io.BufferedInputStream(new java.io.FileInputStream(file))) {
            int n;
            while ((n = in.read(buf)) > 0) {
                zos.write(buf, 0, n);
            }
        }
        zos.closeEntry();
        return 1;
    }

    public String importChatsFromUri(android.net.Uri srcUri) {
        if (srcUri == null) return "{\"ok\":false,\"error\":\"Cancelled\"}";
        java.io.File geminiDir = new java.io.File(appContext.getFilesDir(), ".gemini");
        if (!geminiDir.exists()) geminiDir.mkdirs();
        int count = 0;
        try {
            String canonicalRoot = geminiDir.getCanonicalPath() + java.io.File.separator;
            try (java.io.InputStream is = appContext.getContentResolver().openInputStream(srcUri);
                 java.util.zip.ZipInputStream zis = new java.util.zip.ZipInputStream(new java.io.BufferedInputStream(is))) {
                byte[] buf = new byte[8192];
                java.util.zip.ZipEntry ze;
                while ((ze = zis.getNextEntry()) != null) {
                    if (ze.isDirectory()) continue;
                    String name = ze.getName().replace('\\', '/');
                    while (name.startsWith("/")) name = name.substring(1);
                    if (name.isEmpty()) continue;
                    java.io.File outFile = new java.io.File(geminiDir, name);
                    if (!outFile.getCanonicalPath().startsWith(canonicalRoot)) {
                        throw new SecurityException("Blocked invalid zip entry: " + name);
                    }
                    java.io.File parent = outFile.getParentFile();
                    if (parent != null && !parent.exists()) parent.mkdirs();
                    try (java.io.OutputStream fos = new java.io.BufferedOutputStream(new java.io.FileOutputStream(outFile))) {
                        int n;
                        while ((n = zis.read(buf)) > 0) {
                            fos.write(buf, 0, n);
                        }
                    }
                    zis.closeEntry();
                    count++;
                }
            }
            // Backups from older builds may carry custom-model configs; drop them.
            removeCustomModelConfigs();
            return "{\"ok\":true,\"action\":\"import\",\"files\":" + count + "}";
        } catch (Exception e) {
            android.util.Log.w("AndroidBridge", "Chat backup restore failed", e);
            return "{\"ok\":false,\"action\":\"import\",\"error\":" + org.json.JSONObject.quote(String.valueOf(e.getMessage())) + "}";
        }
    }

    // Native-only helpers used while preparing the trusted app document.
    public boolean isEngineReady() {
        return engine.isReady();
    }

    public int getEnginePort() {
        return engine.getPort();
    }

    public String getEngineBaseUrl() {
        return engine.getBaseUrl();
    }

    public String getCsrfToken() {
        return engine.getCsrfToken();
    }

    public String getConfig() {
        return config.get();
    }

    /** Native-only token inserted into the trusted top-level document. */
    public String getBlobBridgeToken() {
        return blobBridgeToken;
    }

    /** Saves a downloaded blob only for scripts holding the top-level document token. */
    @JavascriptInterface
    public void saveBlob(String token, String base64Data, String filename, String mimeType) {
        if (!matchesNativeBridgeToken(token)) {
            return;
        }
        final MainActivity act = activityRef != null ? activityRef.get() : MainActivity.activeActivity;
        if (act != null) {
            com.agy.ui.download.FileDownloader.handleBlobData(
                    act, base64Data, filename, mimeType);
        }
    }

    private boolean matchesNativeBridgeToken(String candidate) {
        if (candidate == null) {
            return false;
        }
        try {
            byte[] expected = blobBridgeToken.getBytes(Charset.forName("UTF-8"));
            byte[] actual = candidate.getBytes(Charset.forName("UTF-8"));
            return MessageDigest.isEqual(expected, actual);
        } catch (Exception ignored) {
            return false;
        }
    }

    private static String createBlobBridgeToken() {
        byte[] random = new byte[32];
        new SecureRandom().nextBytes(random);
        char[] hex = "0123456789abcdef".toCharArray();
        char[] encoded = new char[random.length * 2];
        for (int i = 0; i < random.length; i++) {
            int value = random[i] & 0xff;
            encoded[i * 2] = hex[value >>> 4];
            encoded[i * 2 + 1] = hex[value & 0x0f];
        }
        return new String(encoded);
    }
}
