package com.agy.bluetooth;

import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothGatt;
import android.bluetooth.BluetoothGattCallback;
import android.bluetooth.BluetoothGattCharacteristic;
import android.bluetooth.BluetoothGattDescriptor;
import android.bluetooth.BluetoothGattService;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothProfile;
import android.bluetooth.BluetoothSocket;
import android.bluetooth.le.BluetoothLeScanner;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanResult;
import android.bluetooth.le.ScanSettings;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Process;
import android.util.Base64;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.ByteArrayOutputStream;
import java.io.EOFException;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Loopback-only Bluetooth Bridge Server backing agy-device-hub, mirroring
 * {@link com.agy.usb.UsbOtgBridgeServer}'s architecture (127.0.0.1-only HTTP,
 * constant-time Bearer-token auth, JSON runtime descriptor) but for Bluetooth
 * Classic (RFCOMM/SPP) and Bluetooth Low Energy (GATT), using only the
 * standard Android BluetoothAdapter/BluetoothSocket/BluetoothGatt Host APIs --
 * no Shizuku, no root.
 */
public final class BluetoothBridgeServer {

    private static final String TAG = "AgyBtBridge";
    private static final String SERVICE_NAME = "agy-bluetooth-bridge";
    private static final String SERVICE_VERSION = "1.0.0";

    private static final int DEFAULT_CONTROL_PORT = 45210;
    private static final int FALLBACK_CONTROL_PORT = 45211;

    private static final int MAX_HTTP_HEADER_BYTES = 16 * 1024;
    private static final int MAX_HTTP_BODY_BYTES = 64 * 1024;
    private static final UUID SPP_UUID = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB");
    private static final UUID CCCD_UUID = UUID.fromString("00002902-0000-1000-8000-00805F9B34FB");
    private static final long GATT_OP_TIMEOUT_MS = 12_000L;

    private final Context appContext;
    private final BluetoothManager bluetoothManager;
    private final BluetoothAdapter adapter;
    private final String authToken;
    private final long startedAtUnix;

    private final AtomicBoolean running = new AtomicBoolean(false);
    private final AtomicInteger connIdSeq = new AtomicInteger(1);
    private final ConcurrentHashMap<Integer, BtConnection> connections = new ConcurrentHashMap<>();
    private final ConcurrentHashMap<String, ScannedDevice> scanResults = new ConcurrentHashMap<>();

    private volatile ServerSocket controlServer;
    private volatile int boundControlPort = 0;
    private volatile File descriptorFile;
    private volatile boolean classicReceiverRegistered = false;
    private volatile boolean classicDiscoveryActive = false;
    private volatile BluetoothLeScanner leScanner;
    private volatile boolean leScanActive = false;
    private volatile ScanCallback activeLeScanCallback;

    private final BroadcastReceiver classicReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (intent == null || intent.getAction() == null) {
                return;
            }
            String action = intent.getAction();
            if (BluetoothDevice.ACTION_FOUND.equals(action)) {
                BluetoothDevice dev = intent.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE);
                short rssi = intent.getShortExtra(BluetoothDevice.EXTRA_RSSI, Short.MIN_VALUE);
                if (dev != null) {
                    scanResults.put(dev.getAddress(), new ScannedDevice(dev, rssi == Short.MIN_VALUE ? null : (int) rssi, "classic"));
                }
            } else if (BluetoothAdapter.ACTION_DISCOVERY_FINISHED.equals(action)) {
                classicDiscoveryActive = false;
            }
        }
    };

    public BluetoothBridgeServer(Context context) {
        this.appContext = context.getApplicationContext();
        Object svc = this.appContext.getSystemService(Context.BLUETOOTH_SERVICE);
        this.bluetoothManager = (svc instanceof BluetoothManager) ? (BluetoothManager) svc : null;
        this.adapter = bluetoothManager != null ? bluetoothManager.getAdapter() : null;
        this.authToken = generateRandomHexToken(32);
        this.startedAtUnix = System.currentTimeMillis() / 1000L;
    }

    public synchronized void start() {
        if (!running.compareAndSet(false, true)) {
            return;
        }
        try {
            registerClassicReceiver();
            InetAddress loopback = InetAddress.getByName("127.0.0.1");
            ServerSocket ss = tryBindControlSocket(loopback);
            this.controlServer = ss;
            this.boundControlPort = ss.getLocalPort();
            writeRuntimeDescriptor();
            Log.i(TAG, "Bluetooth Bridge listening on 127.0.0.1:" + boundControlPort);

            Thread acceptThread = new Thread(this::runControlAcceptLoop, "AgyBtControl");
            acceptThread.setDaemon(true);
            acceptThread.start();
        } catch (Throwable t) {
            Log.e(TAG, "Failed to start Bluetooth Bridge server", t);
            running.set(false);
            unregisterClassicReceiver();
        }
    }

    public synchronized void stop() {
        if (!running.compareAndSet(true, false)) {
            return;
        }
        stopClassicDiscoverySafe();
        stopLeScanSafe();
        unregisterClassicReceiver();
        for (BtConnection c : connections.values()) {
            c.close();
        }
        connections.clear();
        scanResults.clear();

        ServerSocket ss = this.controlServer;
        this.controlServer = null;
        if (ss != null) {
            try {
                ss.close();
            } catch (IOException ignored) {
            }
        }
        deleteRuntimeDescriptor();
    }

    private ServerSocket tryBindControlSocket(InetAddress loopback) throws IOException {
        int[] candidates = new int[]{DEFAULT_CONTROL_PORT, FALLBACK_CONTROL_PORT, 0};
        IOException lastErr = null;
        for (int port : candidates) {
            try {
                ServerSocket ss = new ServerSocket(port, 16, loopback);
                ss.setReuseAddress(true);
                return ss;
            } catch (IOException e) {
                lastErr = e;
            }
        }
        throw lastErr != null ? lastErr : new IOException("Cannot bind loopback control socket");
    }

    private void registerClassicReceiver() {
        if (classicReceiverRegistered) {
            return;
        }
        try {
            IntentFilter filter = new IntentFilter();
            filter.addAction(BluetoothDevice.ACTION_FOUND);
            filter.addAction(BluetoothAdapter.ACTION_DISCOVERY_FINISHED);
            if (Build.VERSION.SDK_INT >= 33) {
                appContext.registerReceiver(classicReceiver, filter, 0x2);
            } else {
                appContext.registerReceiver(classicReceiver, filter);
            }
            classicReceiverRegistered = true;
        } catch (Throwable t) {
            Log.w(TAG, "registerClassicReceiver failed: " + t.getMessage());
        }
    }

    private void unregisterClassicReceiver() {
        if (!classicReceiverRegistered) {
            return;
        }
        classicReceiverRegistered = false;
        try {
            appContext.unregisterReceiver(classicReceiver);
        } catch (Throwable ignored) {
        }
    }

    private void writeRuntimeDescriptor() {
        try {
            File rtDir = new File(appContext.getFilesDir(), ".gemini/runtime");
            if (!rtDir.exists()) {
                rtDir.mkdirs();
            }
            File target = new File(rtDir, "bluetooth-bridge.json");
            File tmp = new File(rtDir, ".bluetooth-bridge.json.tmp");

            JSONObject obj = new JSONObject();
            obj.put("version", 1);
            obj.put("url", "http://127.0.0.1:" + boundControlPort);
            obj.put("token", authToken);
            obj.put("pid", Process.myPid());
            obj.put("started_at", startedAtUnix);

            byte[] bytes = (obj.toString(2) + "\n").getBytes(StandardCharsets.UTF_8);
            try (FileOutputStream fos = new FileOutputStream(tmp)) {
                fos.write(bytes);
                fos.flush();
            }
            tmp.setReadable(false, false);
            tmp.setReadable(true, true);
            tmp.setWritable(false, false);
            tmp.setWritable(true, true);
            if (!tmp.renameTo(target)) {
                if (target.exists()) {
                    target.delete();
                }
                tmp.renameTo(target);
            }
            target.setReadable(false, false);
            target.setReadable(true, true);
            target.setWritable(false, false);
            target.setWritable(true, true);
            this.descriptorFile = target;
        } catch (Throwable t) {
            Log.w(TAG, "Failed to write bluetooth-bridge.json: " + t.getMessage());
        }
    }

    private void deleteRuntimeDescriptor() {
        File f = this.descriptorFile;
        this.descriptorFile = null;
        if (f != null && f.isFile()) {
            try {
                f.delete();
            } catch (Throwable ignored) {
            }
        }
    }

    private void runControlAcceptLoop() {
        while (running.get()) {
            ServerSocket ss = this.controlServer;
            if (ss == null || ss.isClosed()) {
                break;
            }
            try {
                final Socket client = ss.accept();
                Thread worker = new Thread(() -> handleControlClient(client), "AgyBtHttp");
                worker.setDaemon(true);
                worker.start();
            } catch (IOException e) {
                if (running.get()) {
                    Log.w(TAG, "Control accept error: " + e.getMessage());
                }
            }
        }
    }

    private void handleControlClient(Socket socket) {
        try {
            if (!socket.getInetAddress().isLoopbackAddress()) {
                socket.close();
                return;
            }
            socket.setSoTimeout(30_000);
            InputStream in = new BufferedInputStream(socket.getInputStream(), 4096);
            OutputStream out = new BufferedOutputStream(socket.getOutputStream(), 4096);

            HttpRequest req = readHttpRequest(in);
            if (req == null) {
                sendJson(out, 400, errorJson("bad_request", "Malformed HTTP request"));
                return;
            }

            boolean isHealth = "GET".equals(req.method) && "/v1/health".equals(req.path);
            if (!isHealth && !isAuthorized(req.headers)) {
                sendJson(out, 401, errorJson("unauthorized", "Missing or invalid Bearer token"));
                return;
            }
            if (isHealth) {
                if (!req.headers.isEmpty() && req.headers.containsKey("authorization") && !isAuthorized(req.headers)) {
                    sendJson(out, 401, errorJson("unauthorized", "Invalid Bearer token"));
                    return;
                }
                sendJson(out, 200, handleHealth());
                return;
            }

            if ("GET".equals(req.method) && "/v1/bt/adapter".equals(req.path)) {
                sendJson(out, 200, handleAdapterInfo());
                return;
            }
            if ("GET".equals(req.method) && "/v1/bt/devices".equals(req.path)) {
                sendJson(out, 200, handleListDevices());
                return;
            }

            JSONObject body = parseJsonBody(req.body);
            switch (req.method + " " + req.path) {
                case "POST /v1/bt/scan/start":
                    handleScanStart(out, body);
                    return;
                case "POST /v1/bt/scan/stop":
                    handleScanStop(out);
                    return;
                case "POST /v1/bt/pair":
                    handlePair(out, body);
                    return;
                case "POST /v1/bt/connect":
                    handleConnect(out, body);
                    return;
                case "POST /v1/bt/close":
                    handleClose(out, body);
                    return;
                case "POST /v1/bt/write":
                    handleClassicWrite(out, body);
                    return;
                case "POST /v1/bt/read":
                    handleClassicRead(out, body);
                    return;
                case "POST /v1/bt/gatt/discover":
                    handleGattDiscover(out, body);
                    return;
                case "POST /v1/bt/gatt/read":
                    handleGattRead(out, body);
                    return;
                case "POST /v1/bt/gatt/write":
                    handleGattWrite(out, body);
                    return;
                case "POST /v1/bt/gatt/notify":
                    handleGattNotify(out, body);
                    return;
                case "POST /v1/bt/gatt/poll":
                    handleGattPoll(out, body);
                    return;
                default:
                    sendJson(out, 404, errorJson("not_found", "Unknown endpoint: " + req.method + " " + req.path));
            }
        } catch (Throwable t) {
            Log.w(TAG, "Control request failed: " + t.getMessage());
        } finally {
            try {
                socket.close();
            } catch (IOException ignored) {
            }
        }
    }

    private boolean isAuthorized(Map<String, String> headers) {
        String auth = headers.get("authorization");
        if (auth == null) {
            return false;
        }
        String trimmed = auth.trim();
        if (!trimmed.regionMatches(true, 0, "Bearer ", 0, 7)) {
            return false;
        }
        String provided = trimmed.substring(7).trim();
        return MessageDigest.isEqual(
                provided.getBytes(StandardCharsets.UTF_8),
                authToken.getBytes(StandardCharsets.UTF_8));
    }

    private JSONObject handleHealth() throws Exception {
        JSONObject res = new JSONObject();
        res.put("ok", true);
        res.put("service", SERVICE_NAME);
        res.put("version", SERVICE_VERSION);
        res.put("bluetooth_supported", adapter != null);
        res.put("active_connections", connections.size());
        return res;
    }

    private JSONObject handleAdapterInfo() throws Exception {
        JSONObject res = new JSONObject();
        res.put("ok", true);
        if (adapter == null) {
            res.put("supported", false);
            return res;
        }
        res.put("supported", true);
        boolean enabled = safeIsEnabled();
        res.put("enabled", enabled);
        res.put("name", enabled ? safeOrNull(() -> adapter.getName()) : JSONObject.NULL);
        res.put("address", enabled ? safeOrNull(() -> adapter.getAddress()) : JSONObject.NULL);
        res.put("le_supported", appContext.getPackageManager().hasSystemFeature(PackageManager.FEATURE_BLUETOOTH_LE));
        res.put("has_scan_permission", hasBtPermission());
        return res;
    }

    private JSONObject handleListDevices() throws Exception {
        JSONArray arr = new JSONArray();
        if (adapter != null && hasBtPermission()) {
            try {
                for (BluetoothDevice dev : adapter.getBondedDevices()) {
                    arr.put(serializeDevice(dev, null, "bonded"));
                }
            } catch (SecurityException ignored) {
            }
        }
        for (ScannedDevice sd : scanResults.values()) {
            boolean alreadyBonded = false;
            for (int i = 0; i < arr.length(); i++) {
                if (arr.getJSONObject(i).optString("address").equalsIgnoreCase(sd.device.getAddress())) {
                    alreadyBonded = true;
                    break;
                }
            }
            if (!alreadyBonded) {
                arr.put(serializeDevice(sd.device, sd.rssi, "scanned/" + sd.via));
            }
        }
        JSONObject res = new JSONObject();
        res.put("ok", true);
        res.put("devices", arr);
        res.put("scanning", classicDiscoveryActive || leScanActive);
        return res;
    }

    private JSONObject serializeDevice(BluetoothDevice dev, Integer rssi, String source) throws Exception {
        JSONObject o = new JSONObject();
        o.put("address", dev.getAddress());
        String name = null;
        try {
            name = dev.getName();
        } catch (SecurityException ignored) {
        }
        o.put("name", name != null ? name : JSONObject.NULL);
        o.put("bond_state", bondStateName(safeBondState(dev)));
        o.put("rssi", rssi != null ? rssi : JSONObject.NULL);
        o.put("source", source);
        return o;
    }

    private int safeBondState(BluetoothDevice dev) {
        try {
            return dev.getBondState();
        } catch (SecurityException e) {
            return BluetoothDevice.BOND_NONE;
        }
    }

    private static String bondStateName(int state) {
        if (state == BluetoothDevice.BOND_BONDED) return "bonded";
        if (state == BluetoothDevice.BOND_BONDING) return "bonding";
        return "none";
    }

    private boolean hasBtPermission() {
        if (Build.VERSION.SDK_INT >= 31) {
            if (appContext.checkSelfPermission(android.Manifest.permission.BLUETOOTH_CONNECT)
                    != PackageManager.PERMISSION_GRANTED) {
                return false;
            }
        }
        return appContext.checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
    }

    private boolean safeIsEnabled() {
        try {
            return adapter != null && adapter.isEnabled();
        } catch (SecurityException e) {
            return false;
        }
    }

    private interface SafeSupplier<T> {
        T get() throws SecurityException;
    }

    private static Object safeOrNull(SafeSupplier<String> supplier) {
        try {
            String v = supplier.get();
            return v != null ? v : JSONObject.NULL;
        } catch (SecurityException e) {
            return JSONObject.NULL;
        }
    }

    private void handleScanStart(OutputStream out, JSONObject body) throws Exception {
        if (adapter == null) {
            sendJson(out, 503, errorJson("bluetooth_unavailable", "No Bluetooth adapter on this device"));
            return;
        }
        if (!hasBtPermission()) {
            sendJson(out, 403, errorJson("permission_required", "ACCESS_FINE_LOCATION (and BLUETOOTH_CONNECT on API 31+) is required to scan"));
            return;
        }
        if (!safeIsEnabled()) {
            sendJson(out, 409, errorJson("bluetooth_disabled", "Bluetooth adapter is disabled"));
            return;
        }
        String mode = body.optString("mode", "both").trim().toLowerCase(Locale.US);
        scanResults.clear();
        boolean startedClassic = false;
        boolean startedLe = false;
        try {
            if (("classic".equals(mode) || "both".equals(mode)) && !classicDiscoveryActive) {
                if (adapter.isDiscovering()) {
                    adapter.cancelDiscovery();
                }
                startedClassic = adapter.startDiscovery();
                classicDiscoveryActive = startedClassic;
            }
            if ("ble".equals(mode) || "both".equals(mode)) {
                startedLe = startLeScanInternal();
            }
        } catch (SecurityException e) {
            sendJson(out, 403, errorJson("permission_required", "Missing runtime Bluetooth permission: " + e.getMessage()));
            return;
        }
        JSONObject res = new JSONObject();
        res.put("ok", true);
        res.put("classic_started", startedClassic);
        res.put("le_started", startedLe);
        sendJson(out, 200, res);
    }

    private boolean startLeScanInternal() {
        if (leScanActive) {
            return true;
        }
        BluetoothLeScanner scanner = adapter.getBluetoothLeScanner();
        if (scanner == null) {
            return false;
        }
        ScanCallback cb = new ScanCallback() {
            @Override
            public void onScanResult(int callbackType, ScanResult result) {
                BluetoothDevice dev = result.getDevice();
                if (dev != null) {
                    scanResults.put(dev.getAddress(), new ScannedDevice(dev, result.getRssi(), "ble"));
                }
            }

            @Override
            public void onScanFailed(int errorCode) {
                Log.w(TAG, "BLE scan failed: " + errorCode);
                leScanActive = false;
            }
        };
        ScanSettings settings = new ScanSettings.Builder()
                .setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY)
                .build();
        scanner.startScan(null, settings, cb);
        this.leScanner = scanner;
        this.activeLeScanCallback = cb;
        this.leScanActive = true;
        return true;
    }

    private void handleScanStop(OutputStream out) throws Exception {
        stopClassicDiscoverySafe();
        stopLeScanSafe();
        JSONObject res = new JSONObject();
        res.put("ok", true);
        sendJson(out, 200, res);
    }

    private void stopClassicDiscoverySafe() {
        try {
            if (adapter != null && adapter.isDiscovering()) {
                adapter.cancelDiscovery();
            }
        } catch (SecurityException ignored) {
        }
        classicDiscoveryActive = false;
    }

    private void stopLeScanSafe() {
        try {
            if (leScanner != null && activeLeScanCallback != null) {
                leScanner.stopScan(activeLeScanCallback);
            }
        } catch (SecurityException | IllegalStateException ignored) {
        }
        leScanActive = false;
        activeLeScanCallback = null;
    }

    private void handlePair(OutputStream out, JSONObject body) throws Exception {
        BluetoothDevice dev = requireDevice(out, body);
        if (dev == null) {
            return;
        }
        try {
            if (safeBondState(dev) == BluetoothDevice.BOND_BONDED) {
                JSONObject res = new JSONObject();
                res.put("ok", true);
                res.put("bonded", true);
                sendJson(out, 200, res);
                return;
            }
            boolean started = dev.createBond();
            JSONObject res = new JSONObject();
            res.put("ok", true);
            res.put("bond_requested", started);
            res.put("note", "Pairing confirmation (if any) is handled by the system Bluetooth pairing dialog.");
            sendJson(out, 200, res);
        } catch (SecurityException e) {
            sendJson(out, 403, errorJson("permission_required", "Missing BLUETOOTH_CONNECT permission"));
        }
    }

    private BluetoothDevice requireDevice(OutputStream out, JSONObject body) throws Exception {
        if (adapter == null) {
            sendJson(out, 503, errorJson("bluetooth_unavailable", "No Bluetooth adapter on this device"));
            return null;
        }
        if (!hasBtPermission()) {
            sendJson(out, 403, errorJson("permission_required", "ACCESS_FINE_LOCATION (and BLUETOOTH_CONNECT on API 31+) is required"));
            return null;
        }
        String address = body.optString("address", "").trim().toUpperCase(Locale.US);
        if (address.isEmpty() || !BluetoothAdapter.checkBluetoothAddress(address)) {
            sendJson(out, 400, errorJson("invalid_address", "A valid 'address' (MAC) is required"));
            return null;
        }
        try {
            return adapter.getRemoteDevice(address);
        } catch (IllegalArgumentException e) {
            sendJson(out, 400, errorJson("invalid_address", e.getMessage()));
            return null;
        }
    }

    private synchronized void handleConnect(OutputStream out, JSONObject body) throws Exception {
        BluetoothDevice dev = requireDevice(out, body);
        if (dev == null) {
            return;
        }
        String mode = body.optString("mode", "classic").trim().toLowerCase(Locale.US);
        try {
            if ("ble".equals(mode)) {
                connectBle(out, dev);
            } else {
                String uuidStr = body.optString("uuid", "").trim();
                UUID uuid = uuidStr.isEmpty() ? SPP_UUID : UUID.fromString(uuidStr);
                connectClassic(out, dev, uuid);
            }
        } catch (SecurityException e) {
            sendJson(out, 403, errorJson("permission_required", "Missing BLUETOOTH_CONNECT permission"));
        } catch (IllegalArgumentException e) {
            sendJson(out, 400, errorJson("invalid_uuid", e.getMessage()));
        }
    }

    private void connectClassic(OutputStream out, BluetoothDevice dev, UUID uuid) throws Exception {
        BluetoothSocket socket;
        try {
            socket = dev.createRfcommSocketToServiceRecord(uuid);
            socket.connect();
        } catch (IOException e) {
            sendJson(out, 502, errorJson("connect_failed", "RFCOMM connect failed: " + e.getMessage()));
            return;
        }
        int id = connIdSeq.getAndIncrement();
        BtConnection conn = BtConnection.classic(id, dev.getAddress(), socket);
        connections.put(id, conn);
        JSONObject res = new JSONObject();
        res.put("ok", true);
        res.put("connection_id", id);
        res.put("mode", "classic");
        res.put("address", dev.getAddress());
        sendJson(out, 200, res);
    }

    private void connectBle(OutputStream out, BluetoothDevice dev) throws Exception {
        int id = connIdSeq.getAndIncrement();
        BtConnection conn = BtConnection.ble(id, dev.getAddress());
        CountDownLatch connectedLatch = new CountDownLatch(1);
        BluetoothGattCallback callback = new BridgeGattCallback(conn);
        conn.gattConnectLatch = connectedLatch;
        BluetoothGatt gatt = dev.connectGatt(appContext, false, callback, BluetoothDevice.TRANSPORT_LE);
        if (gatt == null) {
            sendJson(out, 502, errorJson("connect_failed", "connectGatt returned null"));
            return;
        }
        conn.gatt = gatt;
        connections.put(id, conn);
        boolean connected = connectedLatch.await(GATT_OP_TIMEOUT_MS, TimeUnit.MILLISECONDS) && conn.gattConnected;
        if (!connected) {
            connections.remove(id);
            conn.close();
            sendJson(out, 504, errorJson("connect_timeout", "GATT connect timed out or failed"));
            return;
        }
        JSONObject res = new JSONObject();
        res.put("ok", true);
        res.put("connection_id", id);
        res.put("mode", "ble");
        res.put("address", dev.getAddress());
        sendJson(out, 200, res);
    }

    private void handleClose(OutputStream out, JSONObject body) throws Exception {
        int id = body.optInt("connection_id", -1);
        BtConnection c = id >= 0 ? connections.remove(id) : null;
        if (c != null) {
            c.close();
        }
        JSONObject res = new JSONObject();
        res.put("ok", true);
        res.put("closed", c != null);
        sendJson(out, 200, res);
    }

    private BtConnection requireConn(OutputStream out, JSONObject body, String expectedMode) throws Exception {
        int id = body.optInt("connection_id", -1);
        BtConnection c = connections.get(id);
        if (c == null) {
            sendJson(out, 404, errorJson("not_connected", "No open connection_id=" + id));
            return null;
        }
        if (expectedMode != null && !expectedMode.equals(c.mode)) {
            sendJson(out, 409, errorJson("wrong_mode", "connection_id=" + id + " is mode=" + c.mode + ", expected " + expectedMode));
            return null;
        }
        return c;
    }

    private void handleClassicWrite(OutputStream out, JSONObject body) throws Exception {
        BtConnection c = requireConn(out, body, "classic");
        if (c == null) {
            return;
        }
        byte[] data;
        try {
            data = Base64.decode(body.optString("data_base64", ""), Base64.DEFAULT);
        } catch (IllegalArgumentException e) {
            sendJson(out, 400, errorJson("bad_data", "data_base64 is not valid base64"));
            return;
        }
        try {
            c.outputStream.write(data);
            c.outputStream.flush();
        } catch (IOException e) {
            connections.remove(c.id);
            c.close();
            sendJson(out, 502, errorJson("write_failed", "Socket write failed: " + e.getMessage()));
            return;
        }
        JSONObject res = new JSONObject();
        res.put("ok", true);
        res.put("bytes_written", data.length);
        sendJson(out, 200, res);
    }

    private void handleClassicRead(OutputStream out, JSONObject body) throws Exception {
        BtConnection c = requireConn(out, body, "classic");
        if (c == null) {
            return;
        }
        int length = Math.max(1, Math.min(body.optInt("length", 4096), 65536));
        int timeoutMs = Math.max(50, Math.min(body.optInt("timeout_ms", 2000), 30000));
        byte[] buf = new byte[length];
        int n = 0;
        try {
            c.socket.getInputStream();
            long deadline = System.currentTimeMillis() + timeoutMs;
            while (System.currentTimeMillis() < deadline) {
                int avail = c.inputStream.available();
                if (avail > 0) {
                    n = c.inputStream.read(buf, 0, Math.min(length, avail));
                    break;
                }
                Thread.sleep(25);
            }
        } catch (IOException e) {
            connections.remove(c.id);
            c.close();
            sendJson(out, 502, errorJson("read_failed", "Socket read failed: " + e.getMessage()));
            return;
        } catch (InterruptedException ignored) {
            Thread.currentThread().interrupt();
        }
        JSONObject res = new JSONObject();
        res.put("ok", true);
        int got = Math.max(n, 0);
        res.put("bytes_read", got);
        res.put("data_base64", got > 0 ? Base64.encodeToString(buf, 0, got, Base64.NO_WRAP) : "");
        sendJson(out, 200, res);
    }

    private void handleGattDiscover(OutputStream out, JSONObject body) throws Exception {
        BtConnection c = requireConn(out, body, "ble");
        if (c == null) {
            return;
        }
        CountDownLatch latch = new CountDownLatch(1);
        c.discoverLatch = latch;
        c.lastDiscoverSuccess = false;
        boolean started;
        try {
            started = c.gatt.discoverServices();
        } catch (SecurityException e) {
            sendJson(out, 403, errorJson("permission_required", "Missing BLUETOOTH_CONNECT permission"));
            return;
        }
        if (!started) {
            sendJson(out, 502, errorJson("discover_failed", "discoverServices() returned false"));
            return;
        }
        boolean completed = latch.await(GATT_OP_TIMEOUT_MS, TimeUnit.MILLISECONDS);
        if (!completed || !c.lastDiscoverSuccess) {
            sendJson(out, 504, errorJson("discover_timeout", "Service discovery timed out or failed"));
            return;
        }
        JSONArray services = new JSONArray();
        try {
            for (BluetoothGattService svc : c.gatt.getServices()) {
                JSONObject so = new JSONObject();
                so.put("service_uuid", svc.getUuid().toString());
                JSONArray chars = new JSONArray();
                for (BluetoothGattCharacteristic ch : svc.getCharacteristics()) {
                    JSONObject co = new JSONObject();
                    co.put("characteristic_uuid", ch.getUuid().toString());
                    co.put("properties", ch.getProperties());
                    co.put("readable", (ch.getProperties() & BluetoothGattCharacteristic.PROPERTY_READ) != 0);
                    co.put("writable", (ch.getProperties() & (BluetoothGattCharacteristic.PROPERTY_WRITE | BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE)) != 0);
                    co.put("notifiable", (ch.getProperties() & (BluetoothGattCharacteristic.PROPERTY_NOTIFY | BluetoothGattCharacteristic.PROPERTY_INDICATE)) != 0);
                    chars.put(co);
                }
                so.put("characteristics", chars);
                services.put(so);
            }
        } catch (SecurityException e) {
            sendJson(out, 403, errorJson("permission_required", "Missing BLUETOOTH_CONNECT permission"));
            return;
        }
        JSONObject res = new JSONObject();
        res.put("ok", true);
        res.put("services", services);
        sendJson(out, 200, res);
    }

    private BluetoothGattCharacteristic findCharacteristic(BtConnection c, String serviceUuid, String charUuid) {
        try {
            BluetoothGattService svc = c.gatt.getService(UUID.fromString(serviceUuid));
            if (svc == null) {
                return null;
            }
            return svc.getCharacteristic(UUID.fromString(charUuid));
        } catch (IllegalArgumentException e) {
            return null;
        }
    }

    private void handleGattRead(OutputStream out, JSONObject body) throws Exception {
        BtConnection c = requireConn(out, body, "ble");
        if (c == null) {
            return;
        }
        BluetoothGattCharacteristic ch = findCharacteristic(c, body.optString("service_uuid", ""), body.optString("characteristic_uuid", ""));
        if (ch == null) {
            sendJson(out, 404, errorJson("characteristic_not_found", "Unknown service/characteristic UUID (call /v1/bt/gatt/discover first)"));
            return;
        }
        CountDownLatch latch = new CountDownLatch(1);
        c.readLatch = latch;
        c.lastReadValue = null;
        boolean started;
        try {
            started = c.gatt.readCharacteristic(ch);
        } catch (SecurityException e) {
            sendJson(out, 403, errorJson("permission_required", "Missing BLUETOOTH_CONNECT permission"));
            return;
        }
        if (!started) {
            sendJson(out, 502, errorJson("read_failed", "readCharacteristic() returned false"));
            return;
        }
        boolean completed = latch.await(GATT_OP_TIMEOUT_MS, TimeUnit.MILLISECONDS);
        byte[] value = c.lastReadValue;
        JSONObject res = new JSONObject();
        res.put("ok", completed);
        res.put("data_base64", value != null ? Base64.encodeToString(value, Base64.NO_WRAP) : "");
        sendJson(out, completed ? 200 : 504, res);
    }

    private void handleGattWrite(OutputStream out, JSONObject body) throws Exception {
        BtConnection c = requireConn(out, body, "ble");
        if (c == null) {
            return;
        }
        BluetoothGattCharacteristic ch = findCharacteristic(c, body.optString("service_uuid", ""), body.optString("characteristic_uuid", ""));
        if (ch == null) {
            sendJson(out, 404, errorJson("characteristic_not_found", "Unknown service/characteristic UUID (call /v1/bt/gatt/discover first)"));
            return;
        }
        byte[] data;
        try {
            data = Base64.decode(body.optString("data_base64", ""), Base64.DEFAULT);
        } catch (IllegalArgumentException e) {
            sendJson(out, 400, errorJson("bad_data", "data_base64 is not valid base64"));
            return;
        }
        boolean noResponse = body.optBoolean("no_response", false);
        CountDownLatch latch = new CountDownLatch(1);
        c.writeLatch = latch;
        c.lastWriteSuccess = false;
        boolean started;
        try {
            ch.setWriteType(noResponse
                    ? BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE
                    : BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT);
            ch.setValue(data);
            started = c.gatt.writeCharacteristic(ch);
        } catch (SecurityException e) {
            sendJson(out, 403, errorJson("permission_required", "Missing BLUETOOTH_CONNECT permission"));
            return;
        }
        if (!started) {
            sendJson(out, 502, errorJson("write_failed", "writeCharacteristic() returned false"));
            return;
        }
        boolean completed = noResponse || latch.await(GATT_OP_TIMEOUT_MS, TimeUnit.MILLISECONDS);
        JSONObject res = new JSONObject();
        res.put("ok", completed && (noResponse || c.lastWriteSuccess));
        res.put("bytes_written", data.length);
        sendJson(out, (completed && (noResponse || c.lastWriteSuccess)) ? 200 : 504, res);
    }

    private void handleGattNotify(OutputStream out, JSONObject body) throws Exception {
        BtConnection c = requireConn(out, body, "ble");
        if (c == null) {
            return;
        }
        BluetoothGattCharacteristic ch = findCharacteristic(c, body.optString("service_uuid", ""), body.optString("characteristic_uuid", ""));
        if (ch == null) {
            sendJson(out, 404, errorJson("characteristic_not_found", "Unknown service/characteristic UUID (call /v1/bt/gatt/discover first)"));
            return;
        }
        boolean enable = body.optBoolean("enable", true);
        try {
            c.gatt.setCharacteristicNotification(ch, enable);
            BluetoothGattDescriptor cccd = ch.getDescriptor(CCCD_UUID);
            if (cccd != null) {
                boolean indicate = (ch.getProperties() & BluetoothGattCharacteristic.PROPERTY_INDICATE) != 0;
                cccd.setValue(enable
                        ? (indicate ? BluetoothGattDescriptor.ENABLE_INDICATION_VALUE : BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE)
                        : BluetoothGattDescriptor.DISABLE_NOTIFICATION_VALUE);
                c.gatt.writeDescriptor(cccd);
            }
        } catch (SecurityException e) {
            sendJson(out, 403, errorJson("permission_required", "Missing BLUETOOTH_CONNECT permission"));
            return;
        }
        JSONObject res = new JSONObject();
        res.put("ok", true);
        res.put("enabled", enable);
        sendJson(out, 200, res);
    }

    private void handleGattPoll(OutputStream out, JSONObject body) throws Exception {
        BtConnection c = requireConn(out, body, "ble");
        if (c == null) {
            return;
        }
        int timeoutMs = Math.max(0, Math.min(body.optInt("timeout_ms", 0), 10000));
        NotifiedValue nv = c.notifications.poll();
        if (nv == null && timeoutMs > 0) {
            long deadline = System.currentTimeMillis() + timeoutMs;
            while (nv == null && System.currentTimeMillis() < deadline) {
                Thread.sleep(25);
                nv = c.notifications.poll();
            }
        }
        JSONObject res = new JSONObject();
        res.put("ok", true);
        if (nv != null) {
            res.put("characteristic_uuid", nv.uuid);
            res.put("data_base64", Base64.encodeToString(nv.data, Base64.NO_WRAP));
        } else {
            res.put("characteristic_uuid", JSONObject.NULL);
            res.put("data_base64", JSONObject.NULL);
        }
        res.put("queued_remaining", c.notifications.size());
        sendJson(out, 200, res);
    }

    private final class BridgeGattCallback extends BluetoothGattCallback {
        private final BtConnection conn;

        BridgeGattCallback(BtConnection conn) {
            this.conn = conn;
        }

        @Override
        public void onConnectionStateChange(BluetoothGatt gatt, int status, int newState) {
            if (newState == BluetoothProfile.STATE_CONNECTED) {
                conn.gattConnected = true;
            } else if (newState == BluetoothProfile.STATE_DISCONNECTED) {
                conn.gattConnected = false;
                connections.remove(conn.id);
            }
            CountDownLatch latch = conn.gattConnectLatch;
            if (latch != null) {
                latch.countDown();
            }
        }

        @Override
        public void onServicesDiscovered(BluetoothGatt gatt, int status) {
            conn.lastDiscoverSuccess = (status == BluetoothGatt.GATT_SUCCESS);
            CountDownLatch latch = conn.discoverLatch;
            if (latch != null) {
                latch.countDown();
            }
        }

        @Override
        public void onCharacteristicRead(BluetoothGatt gatt, BluetoothGattCharacteristic characteristic, byte[] value, int status) {
            conn.lastReadValue = (status == BluetoothGatt.GATT_SUCCESS) ? value : null;
            CountDownLatch latch = conn.readLatch;
            if (latch != null) {
                latch.countDown();
            }
        }

        @Override
        public void onCharacteristicWrite(BluetoothGatt gatt, BluetoothGattCharacteristic characteristic, int status) {
            conn.lastWriteSuccess = (status == BluetoothGatt.GATT_SUCCESS);
            CountDownLatch latch = conn.writeLatch;
            if (latch != null) {
                latch.countDown();
            }
        }

        @Override
        public void onCharacteristicChanged(BluetoothGatt gatt, BluetoothGattCharacteristic characteristic, byte[] value) {
            conn.notifications.add(new NotifiedValue(characteristic.getUuid().toString(), value));
            while (conn.notifications.size() > 200) {
                conn.notifications.poll();
            }
        }
    }

    private static final class ScannedDevice {
        final BluetoothDevice device;
        final Integer rssi;
        final String via;

        ScannedDevice(BluetoothDevice device, Integer rssi, String via) {
            this.device = device;
            this.rssi = rssi;
            this.via = via;
        }
    }

    private static final class NotifiedValue {
        final String uuid;
        final byte[] data;

        NotifiedValue(String uuid, byte[] data) {
            this.uuid = uuid;
            this.data = data;
        }
    }

    private static final class BtConnection {
        final int id;
        final String address;
        final String mode; // "classic" | "ble"

        BluetoothSocket socket;
        InputStream inputStream;
        OutputStream outputStream;

        BluetoothGatt gatt;
        volatile boolean gattConnected = false;
        volatile CountDownLatch gattConnectLatch;
        volatile CountDownLatch discoverLatch;
        volatile boolean lastDiscoverSuccess;
        volatile CountDownLatch readLatch;
        volatile byte[] lastReadValue;
        volatile CountDownLatch writeLatch;
        volatile boolean lastWriteSuccess;
        final ConcurrentLinkedQueue<NotifiedValue> notifications = new ConcurrentLinkedQueue<>();

        private BtConnection(int id, String address, String mode) {
            this.id = id;
            this.address = address;
            this.mode = mode;
        }

        static BtConnection classic(int id, String address, BluetoothSocket socket) throws IOException {
            BtConnection c = new BtConnection(id, address, "classic");
            c.socket = socket;
            c.inputStream = socket.getInputStream();
            c.outputStream = socket.getOutputStream();
            return c;
        }

        static BtConnection ble(int id, String address) {
            return new BtConnection(id, address, "ble");
        }

        void close() {
            if (socket != null) {
                try {
                    socket.close();
                } catch (IOException ignored) {
                }
            }
            if (gatt != null) {
                try {
                    gatt.disconnect();
                } catch (SecurityException ignored) {
                }
                try {
                    gatt.close();
                } catch (SecurityException ignored) {
                }
            }
        }
    }

    private static final class HttpRequest {
        final String method;
        final String path;
        final Map<String, String> headers;
        final byte[] body;

        HttpRequest(String method, String path, Map<String, String> headers, byte[] body) {
            this.method = method;
            this.path = path;
            this.headers = headers;
            this.body = body;
        }
    }

    private static HttpRequest readHttpRequest(InputStream in) throws IOException {
        String requestLine = readAsciiLine(in, 2048);
        if (requestLine == null || requestLine.isEmpty()) {
            return null;
        }
        String[] parts = requestLine.split("\\s+");
        if (parts.length < 2) {
            return null;
        }
        String method = parts[0].toUpperCase(Locale.US);
        String rawTarget = parts[1];
        int q = rawTarget.indexOf('?');
        String path = q >= 0 ? rawTarget.substring(0, q) : rawTarget;

        Map<String, String> headers = new HashMap<>();
        int headerBytes = requestLine.length();
        while (true) {
            String line = readAsciiLine(in, 4096);
            if (line == null || line.isEmpty()) {
                break;
            }
            headerBytes += line.length();
            if (headerBytes > MAX_HTTP_HEADER_BYTES) {
                throw new IOException("HTTP headers too large");
            }
            int colon = line.indexOf(':');
            if (colon > 0) {
                String k = line.substring(0, colon).trim().toLowerCase(Locale.US);
                String v = line.substring(colon + 1).trim();
                headers.put(k, v);
            }
        }

        int contentLen = 0;
        String clStr = headers.get("content-length");
        if (clStr != null && !clStr.isEmpty()) {
            try {
                contentLen = Integer.parseInt(clStr);
            } catch (NumberFormatException e) {
                return null;
            }
        }
        if (contentLen < 0 || contentLen > MAX_HTTP_BODY_BYTES) {
            throw new IOException("Invalid HTTP Content-Length: " + contentLen);
        }
        byte[] body = new byte[contentLen];
        if (contentLen > 0) {
            readFully(in, body, contentLen);
        }
        return new HttpRequest(method, path, headers, body);
    }

    private static String readAsciiLine(InputStream in, int maxLen) throws IOException {
        ByteArrayOutputStream bos = new ByteArrayOutputStream(128);
        while (true) {
            int b;
            try {
                b = in.read();
            } catch (SocketTimeoutException e) {
                return bos.size() == 0 ? null : new String(bos.toByteArray(), StandardCharsets.US_ASCII);
            }
            if (b < 0) {
                return bos.size() == 0 ? null : new String(bos.toByteArray(), StandardCharsets.US_ASCII);
            }
            if (b == '\n') {
                break;
            }
            if (b != '\r') {
                if (bos.size() >= maxLen) {
                    throw new IOException("HTTP line exceeded max length");
                }
                bos.write(b);
            }
        }
        return new String(bos.toByteArray(), StandardCharsets.US_ASCII);
    }

    private static JSONObject parseJsonBody(byte[] body) {
        if (body == null || body.length == 0) {
            return new JSONObject();
        }
        String raw = new String(body, StandardCharsets.UTF_8).trim();
        if (raw.isEmpty()) {
            return new JSONObject();
        }
        try {
            return new JSONObject(raw);
        } catch (Exception ignored) {
            return new JSONObject();
        }
    }

    private static JSONObject errorJson(String code, String message) {
        JSONObject o = new JSONObject();
        try {
            o.put("ok", false);
            o.put("error", code);
            o.put("message", message);
        } catch (Exception ignored) {
        }
        return o;
    }

    private static void sendJson(OutputStream out, int status, JSONObject payload) throws IOException {
        String reason;
        switch (status) {
            case 200: reason = "OK"; break;
            case 400: reason = "Bad Request"; break;
            case 401: reason = "Unauthorized"; break;
            case 403: reason = "Forbidden"; break;
            case 404: reason = "Not Found"; break;
            case 409: reason = "Conflict"; break;
            case 422: reason = "Unprocessable Entity"; break;
            case 502: reason = "Bad Gateway"; break;
            case 503: reason = "Service Unavailable"; break;
            case 504: reason = "Gateway Timeout"; break;
            default: reason = "Internal Server Error"; break;
        }
        byte[] body = (payload.toString() + "\n").getBytes(StandardCharsets.UTF_8);
        String hdr = "HTTP/1.1 " + status + " " + reason + "\r\n"
                + "Content-Type: application/json; charset=utf-8\r\n"
                + "Content-Length: " + body.length + "\r\n"
                + "Cache-Control: no-store\r\n"
                + "Connection: close\r\n\r\n";
        out.write(hdr.getBytes(StandardCharsets.US_ASCII));
        out.write(body);
        out.flush();
    }

    private static void readFully(InputStream in, byte[] buf, int len) throws IOException {
        int off = 0;
        while (off < len) {
            int n = in.read(buf, off, len - off);
            if (n < 0) {
                throw new EOFException("Unexpected EOF after " + off + "/" + len + " bytes");
            }
            off += n;
        }
    }

    private static String generateRandomHexToken(int numBytes) {
        byte[] rnd = new byte[numBytes];
        new SecureRandom().nextBytes(rnd);
        StringBuilder sb = new StringBuilder(numBytes * 2);
        for (byte b : rnd) {
            sb.append(String.format(Locale.US, "%02x", b & 0xFF));
        }
        return sb.toString();
    }
}
