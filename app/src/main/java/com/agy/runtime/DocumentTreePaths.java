package com.agy.runtime;

import android.content.Context;
import android.net.Uri;
import android.os.Environment;
import android.provider.DocumentsContract;

import java.io.File;

/**
 * Resolves a user-picked {@code ACTION_OPEN_DOCUMENT_TREE} tree URI to a real
 * filesystem path, so the engine (a plain POSIX process with no SAF/content-
 * resolver access) can use it directly as a project root.
 *
 * <p>Works because the app holds MANAGE_EXTERNAL_STORAGE / legacy storage
 * access (see AndroidManifest + {@link StorageLinker}): once that access is
 * granted, the tree's document id can be mapped straight back to its real
 * path instead of needing SAF reads through the content resolver.
 */
public final class DocumentTreePaths {

    private DocumentTreePaths() {
    }

    /** Returns the absolute path for the picked tree, or null if it can't be resolved. */
    public static String resolve(Context ctx, Uri treeUri) {
        if (ctx == null || treeUri == null) {
            return null;
        }
        try {
            String docId = DocumentsContract.getTreeDocumentId(treeUri);
            if (docId == null) {
                return null;
            }
            int colon = docId.indexOf(':');
            String volumeId = colon >= 0 ? docId.substring(0, colon) : docId;
            String relPath = colon >= 0 ? docId.substring(colon + 1) : "";

            File root = "primary".equalsIgnoreCase(volumeId)
                    ? Environment.getExternalStorageDirectory()
                    : findVolumeRoot(ctx, volumeId);
            if (root == null) {
                return null;
            }
            File target = relPath.isEmpty() ? root : new File(root, relPath);
            return target.getAbsolutePath();
        } catch (Throwable t) {
            return null;
        }
    }

    /** Matches a non-primary SAF volume id (e.g. an SD card's "1234-5678") to its real root. */
    private static File findVolumeRoot(Context ctx, String volumeId) {
        try {
            File[] dirs = ctx.getExternalFilesDirs(null);
            if (dirs == null) {
                return null;
            }
            for (File d : dirs) {
                File root = StorageLinker.volumeRoot(d);
                if (root != null && volumeId.equalsIgnoreCase(root.getName())) {
                    return root;
                }
            }
        } catch (Throwable ignored) {
        }
        return null;
    }
}
