package com.agy.attach;

import android.content.ContentResolver;
import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.provider.OpenableColumns;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/**
 * Copies chat attachments (any file type) into
 * {@code files/attachments/<timestamp>/}, where the agent and its tools (REA,
 * JADX, Apktool, the terminal) can read them by path. Results are JSON so the
 * web UI can insert a reference into the message.
 */
public final class AttachmentManager {

    private static final String TAG = "AgyAttachments";
    public static final String DIR = "attachments";

    private AttachmentManager() {
    }

    public static File root(Context context) {
        return new File(context.getFilesDir(), DIR);
    }

    /** Copies picked documents (content:// or file://). */
    public static String copyUris(Context context, List<Uri> uris) {
        try {
            File dir = newBatchDir(context);
            JSONArray items = new JSONArray();
            ContentResolver cr = context.getContentResolver();
            for (Uri uri : uris) {
                if (uri == null) continue;
                String name = displayName(cr, uri);
                File out = uniqueFile(dir, sanitize(name, "attachment"));
                long size;
                try (InputStream in = cr.openInputStream(uri)) {
                    if (in == null) throw new IOException("cannot open " + uri);
                    size = copy(in, out);
                }
                String mime = cr.getType(uri);
                items.put(new JSONObject()
                        .put("kind", "file")
                        .put("name", out.getName())
                        .put("path", out.getAbsolutePath())
                        .put("size", size)
                        .put("mime", mime == null ? "application/octet-stream" : mime));
            }
            return new JSONObject().put("ok", true).put("items", items).toString();
        } catch (Exception e) {
            Log.w(TAG, "attach files failed", e);
            return error(e);
        }
    }

    private static File newBatchDir(Context context) throws IOException {
        String ts = new SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(new Date());
        File dir = uniqueFile(root(context), ts);
        if (!dir.mkdirs() && !dir.isDirectory()) throw new IOException("cannot create " + dir);
        return dir;
    }

    static String sanitize(String name, String fallback) {
        String n = name == null ? "" : name.trim();
        int slash = Math.max(n.lastIndexOf('/'), n.lastIndexOf('\\'));
        if (slash >= 0) n = n.substring(slash + 1);
        n = n.replaceAll("[\\u0000-\\u001f\"*:<>?|]", "_");
        if (n.isEmpty() || n.equals(".") || n.equals("..")) n = fallback;
        if (n.length() > 180) n = n.substring(n.length() - 180);
        return n;
    }

    static File uniqueFile(File dir, String name) {
        File f = new File(dir, name);
        if (!f.exists()) return f;
        int dot = name.lastIndexOf('.');
        String stem = dot > 0 ? name.substring(0, dot) : name;
        String ext = dot > 0 ? name.substring(dot) : "";
        for (int i = 2; ; i++) {
            f = new File(dir, stem + " (" + i + ")" + ext);
            if (!f.exists()) return f;
        }
    }

    private static String displayName(ContentResolver cr, Uri uri) {
        if ("content".equals(uri.getScheme())) {
            try (Cursor c = cr.query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
                if (c != null && c.moveToFirst() && !c.isNull(0)) return c.getString(0);
            } catch (Exception ignored) {
            }
        }
        String last = uri.getLastPathSegment();
        return last == null ? "attachment" : last;
    }

    private static long copy(InputStream in, File out) throws IOException {
        File parent = out.getParentFile();
        if (parent != null && !parent.isDirectory() && !parent.mkdirs()) throw new IOException("cannot create " + parent);
        long total = 0;
        byte[] buf = new byte[1 << 16];
        try (OutputStream os = new FileOutputStream(out)) {
            int n;
            while ((n = in.read(buf)) > 0) {
                os.write(buf, 0, n);
                total += n;
            }
        }
        return total;
    }

    private static String error(Exception e) {
        try {
            return new JSONObject().put("ok", false)
                    .put("error", e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage()).toString();
        } catch (Exception ignored) {
            return "{\"ok\":false,\"error\":\"unknown error\"}";
        }
    }
}
