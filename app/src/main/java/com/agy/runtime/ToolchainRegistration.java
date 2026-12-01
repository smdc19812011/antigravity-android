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
 *   <li>registers the bundled MCP servers ({@code rea}, {@code craft-anything}) in
 *       ~/.gemini/config/mcp_config.json, leaving other servers untouched.</li>
 * </ul>
 */
public final class ToolchainRegistration {

    private static final String TAG = "ToolchainRegistration";
    static final String BLOCK_START = "<!-- agy:bundled-toolchains:start";
    static final String BLOCK_END = "<!-- agy:bundled-toolchains:end -->";
    /** Bundled MCP servers: name, launcher, and a file that must exist before registering. */
    static final String[][] MCP_SERVERS = {
            {"rea", "bin/agy-rea-mcp", "lib/node_modules/rea-agents/scripts/rea.mjs"},
            {"craft-anything", "bin/agy-craft-mcp", "bin/craft-anything-cli"},
    };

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
        for (String[] server : MCP_SERVERS) {
            try {
                registerMcp(new File(configDir, "mcp_config.json"), prefix, server[0], server[1], server[2]);
            } catch (Exception e) {
                Log.w(TAG, server[0] + " MCP server not registered: " + e.getMessage());
            }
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

    /** Adds/updates mcpServers.&lt;name&gt; when the bundled launcher and its program are installed. */
    static boolean registerMcp(File config, File prefix, String name, String launcherRel, String requiredRel)
            throws Exception {
        File launcher = new File(prefix, launcherRel);
        if (!launcher.isFile() || !new File(prefix, requiredRel).isFile()) {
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
        JSONObject existing = servers.optJSONObject(name);
        if (existing != null && existing.optString("command").equals(entry.optString("command"))
                && existing.optJSONArray("args") != null && existing.optJSONArray("args").length() == 0) {
            return false;
        }
        if (existing != null && existing.has("disabled")) {
            entry.put("disabled", existing.opt("disabled"));  // respect a user's choice to disable it
        }
        servers.put(name, entry);
        AtomicFileWriter.writeText(config, root.toString(2) + "\n");
        Log.i(TAG, "registered " + name + " MCP server in " + config);
        return true;
    }

    private static String read(File f) throws Exception {
        try (InputStream in = new FileInputStream(f)) {
            return IoUtil.readAll(in, "UTF-8");
        }
    }
}
