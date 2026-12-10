package com.agy.runtime;

import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Environment;
import android.system.Os;
import android.util.Log;

import java.io.File;

/**
 * Surfaces the device's shared-storage folders inside HOME so the engine's
 * project / folder picker (which is rooted at HOME = getFilesDir()) can reach
 * them. Mirrors Termux's {@code termux-setup-storage}: creates {@code
 * HOME/storage/} with symlinks to the primary external-storage root and the
 * standard media folders (Documents, Download, DCIM, ...), plus any removable
 * volumes (SD cards / USB).
 *
 * <p>Best-effort and idempotent: a no-op when external storage is unreadable or
 * the storage permission has not been granted; safe to call repeatedly. Never
 * deletes a real file/directory — only replaces its own stale symlinks.
 */
public final class StorageLinker {

    private static final String TAG = "AgyStorageLinker";
    public static final String STORAGE_DIR = "storage";

    private StorageLinker() {
    }

    /** True when the app may read shared storage (All-files access, or the legacy read permission). */
    public static boolean hasStorageAccess(Context ctx) {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R
                    && Environment.isExternalStorageManager()) {
                return true;
            }
        } catch (Throwable ignored) {
        }
        try {
            return ctx.checkSelfPermission(android.Manifest.permission.READ_EXTERNAL_STORAGE)
                    == PackageManager.PERMISSION_GRANTED;
        } catch (Throwable ignored) {
        }
        return false;
    }

    /**
     * (Re)build {@code HOME/storage/}. Returns true if the link directory is
     * present with at least the primary "shared" link afterwards.
     */
    public static boolean link(Context ctx) {
        try {
            // Use the primary external path regardless of current readability: the
            // symlink is created so the shortcut shows now and resolves once the
            // storage grant lands. Fall back to the conventional path if the API
            // returns null.
            File ext = Environment.getExternalStorageDirectory(); // /storage/emulated/0
            if (ext == null) {
                ext = new File("/storage/emulated/0");
            }

            File home = ctx.getFilesDir();
            File storage = new File(home, STORAGE_DIR);
            if (!storage.isDirectory() && !storage.mkdirs() && !storage.isDirectory()) {
                return false;
            }

            boolean shared = symlink(ext, new File(storage, "shared"));
            symlink(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOCUMENTS), new File(storage, "documents"));
            symlink(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), new File(storage, "downloads"));
            symlink(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DCIM), new File(storage, "dcim"));
            symlink(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_PICTURES), new File(storage, "pictures"));
            symlink(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MUSIC), new File(storage, "music"));
            symlink(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MOVIES), new File(storage, "movies"));

            // Removable volumes (SD cards / USB). getExternalFilesDirs returns app-scoped
            // paths (.../<VOLUME>/Android/data/<pkg>/files); derive the volume root.
            try {
                File[] dirs = ctx.getExternalFilesDirs(null);
                int n = 0;
                if (dirs != null) {
                    for (File d : dirs) {
                        File root = volumeRoot(d);
                        if (root == null || root.equals(ext) || !root.isDirectory()) {
                            continue;
                        }
                        n++;
                        symlink(root, new File(storage, "external-" + n));
                    }
                }
            } catch (Throwable ignored) {
            }

            Log.i(TAG, "storage links ready under " + storage);
            return shared;
        } catch (Throwable t) {
            Log.w(TAG, "storage link skipped: " + t);
            return false;
        }
    }

    /**
     * .../<VOLUME>/Android/data/<pkg>/files -> <VOLUME>. Package-visible so
     * {@link DocumentTreePaths} can resolve a picked SAF tree back to the same
     * removable-volume roots this class symlinks under HOME/storage/.
     */
    static File volumeRoot(File appExternalFilesDir) {
        File f = appExternalFilesDir;
        for (int i = 0; i < 4 && f != null; i++) {
            f = f.getParentFile();
        }
        return f;
    }

    private static boolean symlink(File target, File link) {
        if (target == null) {
            return false;
        }
        try {
            // Best-effort create the standard public dir; harmless if access is not
            // yet granted. The symlink itself is created regardless of whether the
            // target is currently readable, so the shortcut appears immediately and
            // resolves once storage access is granted.
            try {
                if (!target.exists()) {
                    target.mkdirs();
                }
            } catch (Throwable ignored) {
            }
            if (isSymlink(link)) {
                link.delete(); // refresh our own stale link; delete() removes the link, not its target
            } else if (link.exists()) {
                return true; // a real file/dir already holds the name — leave it be
            }
            Os.symlink(target.getAbsolutePath(), link.getAbsolutePath());
            return true;
        } catch (Throwable t) {
            Log.w(TAG, "link " + link.getName() + " -> " + target + " failed: " + t);
            return false;
        }
    }

    private static boolean isSymlink(File f) {
        try {
            File parent = f.getParentFile();
            File canonDir = (parent != null) ? parent.getCanonicalFile() : f.getCanonicalFile();
            File canon = new File(canonDir, f.getName());
            return !canon.getCanonicalFile().equals(canon.getAbsoluteFile());
        } catch (Throwable t) {
            return false;
        }
    }
}
