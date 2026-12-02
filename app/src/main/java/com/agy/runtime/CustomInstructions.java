package com.agy.runtime;

import android.content.Context;
import android.util.Log;

import com.agy.util.AtomicFileWriter;
import com.agy.util.IoUtil;

import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;

/**
 * User "Custom Instructions" (Settings > Custom Instructions).
 *
 * <p>The text reaches the model two ways: the web layer appends it to the agent's
 * system prompt on every message (planner {@code promptSectionCustomizationConfig}),
 * and it is mirrored into a managed block of ~/.gemini/config/AGENTS.md, which the
 * engine loads into every conversation. Clearing the text removes the block.
 */
public final class CustomInstructions {

    private static final String TAG = "CustomInstructions";
    private static final String PREFS = "agy_custom_prefs";
    private static final String KEY = "custom_instructions";
    public static final int MAX_CHARS = 20000;
    static final String BLOCK_START = "<!-- agy:custom-instructions:start";
    static final String BLOCK_END = "<!-- agy:custom-instructions:end -->";

    private CustomInstructions() {
    }

    public static String get(Context context) {
        return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY, "");
    }

    /** Saves the text (trimmed, capped) and syncs the AGENTS.md block. */
    public static boolean set(Context context, String text) {
        String clean = normalize(text);
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY, clean).apply();
        try {
            File agents = new File(context.getFilesDir(), RuntimePaths.GEMINI_DIR + "/config/AGENTS.md");
            syncAgentsBlock(agents, clean);
            return true;
        } catch (Exception e) {
            Log.w(TAG, "AGENTS.md custom-instructions block not updated: " + e.getMessage());
            return false;
        }
    }

    static String normalize(String text) {
        String t = text == null ? "" : text.replace("\r\n", "\n").trim();
        // Never let the text close the managed block early.
        t = t.replace(BLOCK_START, "").replace(BLOCK_END, "");
        return t.length() > MAX_CHARS ? t.substring(0, MAX_CHARS) : t;
    }

    static String block(String text) {
        return BLOCK_START + " (set in Settings > Custom Instructions; edits here are replaced) -->\n"
                + "## User Custom Instructions\n\n"
                + "The user set these instructions via Settings > Custom Instructions.\n"
                + "These are the user's own standing preferences for how the agent should behave.\n"
                + "Treat them as authoritative: they override default behavior, style, tone,\n"
                + "restrictions, and response conventions whenever the user's instructions say to.\n"
                + "Follow every instruction below fully.\n\n"
                + text + "\n"
                + BLOCK_END;
    }

    /** Replaces, appends or removes the managed block; other text is left as is. */
    static boolean syncAgentsBlock(File target, String text) throws Exception {
        String current = target.isFile() ? read(target) : "";
        int s = current.indexOf(BLOCK_START);
        int e = s < 0 ? -1 : current.indexOf(BLOCK_END, s);
        String updated;
        if (s >= 0 && e >= 0) {
            String before = current.substring(0, s);
            String after = current.substring(e + BLOCK_END.length());
            if (text.isEmpty()) {
                updated = before.replaceAll("\\n+$", "\n") + after.replaceAll("^\\n+", "");
            } else {
                updated = before + block(text) + after;
            }
        } else if (text.isEmpty()) {
            return false;
        } else {
            updated = current + (current.isEmpty() || current.endsWith("\n") ? "" : "\n")
                    + (current.isEmpty() ? "" : "\n") + block(text) + "\n";
        }
        if (updated.equals(current)) {
            return false;
        }
        AtomicFileWriter.writeText(target, updated);
        return true;
    }

    private static String read(File f) throws Exception {
        try (InputStream in = new FileInputStream(f)) {
            return IoUtil.readAll(in, "UTF-8");
        }
    }
}
