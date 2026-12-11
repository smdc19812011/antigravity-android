package com.agy.bridge;

import android.content.Context;
import android.util.Log;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * Thin JS-facing proxy to the loopback USB/Bluetooth device-hub bridges
 * ({@link com.agy.usb.UsbOtgBridgeServer}, {@link com.agy.bluetooth.BluetoothBridgeServer}),
 * so the same native HTTP APIs the device-hub-mcp agent tool uses are also
 * reachable from the standalone UI panel injected by AppHtmlInjector.
 */
final class DeviceHubBridge {

    private static final String TAG = "DeviceHubBridge";

    private final Context appContext;

    DeviceHubBridge(Context appContext) {
        this.appContext = appContext;
    }

    /** bridge is "usb" or "bt"; method is GET/POST; path is e.g. "/v1/usb/devices". */
    String request(String bridge, String method, String path, String bodyJson) {
        String descriptorName;
        if ("usb".equals(bridge)) {
            descriptorName = "usb-otg-bridge.json";
        } else if ("bt".equals(bridge)) {
            descriptorName = "bluetooth-bridge.json";
        } else {
            return errorJson("bad_bridge", "bridge must be \"usb\" or \"bt\"");
        }

        File descriptorFile = new File(appContext.getFilesDir(), ".gemini/runtime/" + descriptorName);
        if (!descriptorFile.isFile()) {
            return errorJson("bridge_not_running", "The " + bridge + " bridge has not started yet");
        }

        try {
            JSONObject descriptor;
            try (FileInputStream fis = new FileInputStream(descriptorFile)) {
                descriptor = new JSONObject(readAll(fis));
            }
            String baseUrl = descriptor.getString("url");
            String token = descriptor.getString("token");

            URL url = new URL(baseUrl + path);
            HttpURLConnection conn = (HttpURLConnection) url.openConnection();
            conn.setRequestMethod(method);
            conn.setConnectTimeout(5000);
            conn.setReadTimeout(35000);
            conn.setRequestProperty("Authorization", "Bearer " + token);
            if (bodyJson != null && !"GET".equalsIgnoreCase(method)) {
                conn.setDoOutput(true);
                conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                byte[] payload = bodyJson.getBytes(StandardCharsets.UTF_8);
                conn.setFixedLengthStreamingMode(payload.length);
                try (OutputStream os = conn.getOutputStream()) {
                    os.write(payload);
                }
            }

            int status = conn.getResponseCode();
            InputStream stream = (status >= 200 && status < 300) ? conn.getInputStream() : conn.getErrorStream();
            String text = stream != null ? readAll(stream) : "{}";
            return text;
        } catch (Exception e) {
            Log.w(TAG, "device hub request failed: " + e.getMessage());
            return errorJson("request_failed", e.getMessage() != null ? e.getMessage() : "Request failed");
        }
    }

    private static String readAll(InputStream in) throws IOException {
        ByteArrayOutputStream bos = new ByteArrayOutputStream(4096);
        byte[] buf = new byte[4096];
        int n;
        while ((n = in.read(buf)) > 0) {
            bos.write(buf, 0, n);
        }
        return bos.toString("UTF-8");
    }

    private static String errorJson(String code, String message) {
        JSONObject o = new JSONObject();
        try {
            o.put("ok", false);
            o.put("error", code);
            o.put("message", message);
        } catch (Exception ignored) {
        }
        return o.toString();
    }
}
