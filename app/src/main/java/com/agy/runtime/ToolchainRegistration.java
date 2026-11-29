package com.agy.runtime;

import android.content.Context;
import android.util.Log;

import com.agy.util.AtomicFileWriter;
import com.agy.util.IoUtil;

import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;

/**
 * Makes the bundled toolchains visible to every chat and project, on fresh
 * installs and on existing ones (onboarding seeds only write missing files):
 *
 * <ul>
 *   <li>keeps the "Bundled Toolchains" block of ~/.gemini/config/AGENTS.md in sync
 *       with the seed copy, replacing only the text between the managed markers;</li>
 *   <li>registers the bundled REA MCP server as {@code rea} in
 *       ~/.gemini/config/mcp_config.json, leaving other servers untouched.</li>
 * </ul>
 */
public final class ToolchainRegistration {

    private static final String TAG = "ToolchainRegistration";
    static final String BLOCK_START = "<!-- agy:bundled-toolchains:start";
    static final String BLOCK_END = "<!-- agy:bundled-toolchains:end -->";
    static final String MCP_NAME = "rea";

    private ToolchainRegistration() {
    }

    public static void sync(Context context, File configDir, File prefix) {
        if (configDir == null) {
            return;
        }
        try {
            String seed;
            try (InputStream in = context.getAssets().open(RuntimePaths.SEED_ASSET + "/AGENTS.md")) {
                seed = IoUtil.readAll(in, "UTF-8");
            }
            syncAgentsBlock(seed, new File(configDir, "AGENTS.md"));
        } catch (Exception e) {
            Log.w(TAG, "AGENTS.md toolchain block not synced: " + e.getMessage());
        }
        try {
            registerReaMcp(new File(configDir, "mcp_config.json"), prefix);
        } catch (Exception e) {
            Log.w(TAG, "REA MCP server not registered: " + e.getMessage());
        }
    }

    /** Replaces (or appends) the managed block in {@code target} with the one from {@code seed}. */
    static boolean syncAgentsBlock(String seed, File target) throws Exception {
        String block = extractBlock(seed);
        if (block == null) {
            return false;
        }
        String current = target.isFile() ? read(target) : "";
        String updated;
        int s = current.indexOf(BLOCK_START);
        int e = s < 0 ? -1 : current.indexOf(BLOCK_END, s);
        if (s >= 0 && e >= 0) {
            updated = current.substring(0, s) + block + current.substring(e + BLOCK_END.length());
        } else if (current.isEmpty()) {
            updated = seed;
        } else {
            updated = current + (current.endsWith("\n") ? "\n" : "\n\n") + block + "\n";
        }
        if (updated.equals(current)) {
            return false;
        }
        AtomicFileWriter.writeText(target, updated);
        Log.i(TAG, "AGENTS.md bundled-toolchains block updated: " + target);
        return true;
    }

    static String extractBlock(String text) {
        int s = text.indexOf(BLOCK_START);
        int e = s < 0 ? -1 : text.indexOf(BLOCK_END, s);
        return (s < 0 || e < 0) ? null : text.substring(s, e + BLOCK_END.length());
    }

    /** Adds/updates mcpServers.rea when the bundled REA launcher is installed. */
    static boolean registerReaMcp(File config, File prefix) throws Exception {
        File launcher = new File(prefix, "bin/agy-rea-mcp");
        File rea = new File(prefix, "lib/node_modules/rea-agents/scripts/rea.mjs");
        if (!launcher.isFile() || !rea.isFile()) {
            return false;
        }
        JSONObject root = new JSONObject();
        if (config.isFile()) {
            String raw = read(config).trim();
            if (!raw.isEmpty()) {
                root = new JSONObject(raw);  // malformed user config: throw, never overwrite it
            }
        }
        JSONObject servers = root.optJSONObject("mcpServers");
        if (servers == null) {
            servers = new JSONObject();
            root.put("mcpServers", servers);
        }
        JSONObject entry = new JSONObject();
        entry.put("command", launcher.getAbsolutePath());
        entry.put("args", new org.json.JSONArray());
        JSONObject existing = servers.optJSONObject(MCP_NAME);
        if (existing != null && existing.optString("command").equals(entry.optString("command"))
                && existing.optJSONArray("args") != null && existing.optJSONArray("args").length() == 0) {
            return false;
        }
        if (existing != null && existing.has("disabled")) {
            entry.put("disabled", existing.opt("disabled"));  // respect a user's choice to disable it
        }
        servers.put(MCP_NAME, entry);
        AtomicFileWriter.writeText(config, root.toString(2) + "\n");
        Log.i(TAG, "registered REA MCP server in " + config);
        return true;
    }

    private static String read(File f) throws Exception {
        try (InputStream in = new FileInputStream(f)) {
            return IoUtil.readAll(in, "UTF-8");
        }
    }
}
