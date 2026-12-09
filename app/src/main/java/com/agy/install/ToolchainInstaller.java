package com.agy.install;

import android.content.res.AssetManager;
import android.util.Log;

import com.agy.util.AtomicFileWriter;
import com.agy.util.IoUtil;
import com.agy.util.PathSafety;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;

/**
 * Applies the bundled "toolchains" layer (Android SDK tools, JDK 21, Kotlin,
 * Node.js) to the env prefix.
 *
 * <p>The base bootstrap is never replaced on an existing install (that would
 * clobber user packages), so the toolchains ship as their own layer: a tarball
 * of $PREFIX-relative files built by env/scripts/build_toolchains.py. It is
 * applied on a fresh install and again whenever its checksum changes (app
 * updates), so every chat and project has the tools without downloading them.
 * Files owned by the previous toolchain version are removed first; files
 * outside that list (user packages, edits) are left alone.
 *
 * <p>Reverse engineering is handled by the bundled Ghidra, so no RE tooling
 * ships in this layer.
 */
public final class ToolchainInstaller {

    private static final String TAG = "AgyToolchains";
    public static final String ASSET_TAR = "env/toolchains/toolchains.tar.gz";
    public static final String ASSET_SHA = "env/toolchains/toolchains.sha256";
    static final String STATE_SHA = "var/lib/agy/toolchains.sha256";
    static final String STATE_FILES = "var/lib/agy/toolchains.files";

    /** Source of the tarball, so the install logic is testable without an AssetManager. */
    public interface TarSource {
        InputStream open() throws IOException;
    }

    private ToolchainInstaller() {
    }

    /**
     * Applies the bundled toolchains layer, fail-soft: a toolchain problem is
     * logged and never blocks env install / app boot (the layer is additive).
     *
     * @return true if the layer was (re)installed, false if it was current, the
     *         APK was built without toolchains, or the install failed.
     */
    public static boolean install(final AssetManager assets, File prefix) {
        String bundled;
        try (InputStream in = assets.open(ASSET_SHA)) {
            bundled = IoUtil.readAll(in, "UTF-8").trim();
        } catch (IOException missing) {
            Log.i(TAG, "no bundled toolchains in this build");
            return false;
        }
        try {
            return install(new TarSource() {
                @Override
                public InputStream open() throws IOException {
                    return assets.open(ASSET_TAR);
                }
            }, bundled, prefix);
        } catch (IOException | RuntimeException e) {
            Log.w(TAG, "toolchains install skipped (best-effort): " + e.getMessage());
            return false;
        }
    }

    public static boolean install(TarSource tar, String bundledSha, File prefix) throws IOException {
        if (bundledSha == null || bundledSha.isEmpty()) {
            return false;
        }
        File state = new File(prefix, STATE_SHA);
        if (bundledSha.equals(readTrimmed(state))) {
            return false;
        }
        int removed = removePreviousFiles(prefix);
        try (InputStream raw = tar.open()) {
            TarExtractor.untarGz(raw, prefix);
        }
        AtomicFileWriter.writeText(state, bundledSha + "\n");
        Log.i(TAG, "toolchains installed (removed " + removed
                + " stale files) sha256=" + bundledSha);
        return true;
    }

    /** Deletes files listed by the previously installed toolchain layer. */
    private static int removePreviousFiles(File prefix) {
        File list = new File(prefix, STATE_FILES);
        String content = readTrimmed(list);
        if (content == null) {
            return 0;
        }
        int removed = 0;
        for (String rel : content.split("\n")) {
            rel = rel.trim();
            if (rel.isEmpty() || rel.startsWith("/") || rel.contains("..")) {
                continue;
            }
            File f = new File(prefix, rel);
            try {
                if (!PathSafety.isInside(prefix, f.getParentFile())) {
                    continue;
                }
            } catch (IOException e) {
                continue;
            }
            // delete() removes a symlink itself, never its target
            if (f.delete()) {
                removed++;
            }
        }
        return removed;
    }

    private static String readTrimmed(File f) {
        if (!f.isFile()) {
            return null;
        }
        try (InputStream in = new FileInputStream(f)) {
            return IoUtil.readAll(in, "UTF-8").trim();
        } catch (IOException e) {
            return null;
        }
    }
}
