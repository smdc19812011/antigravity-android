#!/usr/bin/env node
'use strict';

// device-hub MCP server: exposes the Android app's loopback-only USB OTG
// and Bluetooth bridges (com.agy.usb.UsbOtgBridgeServer / com.agy.bluetooth.
// BluetoothBridgeServer, both Shizuku-free, both started by CoreServerService)
// as MCP tools over stdio JSON-RPC, using only Node.js builtins.

const http = require('http');
const https = require('https');
const fs = require('fs');
const path = require('path');
const os = require('os');

const HOME = process.env.HOME || os.homedir();
const RUNTIME_DIR = path.join(HOME, '.gemini', 'runtime');
const CACHE_DIR = path.join(HOME, '.cache', 'agy-device-hub');
const USB_IDS_URL = 'https://raw.githubusercontent.com/gentoo/hwids/master/usb.ids';
const USB_IDS_CACHE = path.join(CACHE_DIR, 'usb.ids');
const USB_IDS_TTL_MS = 30 * 24 * 60 * 60 * 1000;

function readDescriptor(name) {
  try {
    const raw = fs.readFileSync(path.join(RUNTIME_DIR, name), 'utf8');
    return JSON.parse(raw);
  } catch (_e) {
    return null;
  }
}

function waitForDescriptor(name, maxWaitMs) {
  return new Promise((resolve) => {
    const deadline = Date.now() + maxWaitMs;
    const tick = () => {
      const d = readDescriptor(name);
      if (d && d.url && d.token) {
        resolve(d);
        return;
      }
      if (Date.now() >= deadline) {
        resolve(null);
        return;
      }
      setTimeout(tick, 300);
    };
    tick();
  });
}

function httpCall(descriptor, method, reqPath, bodyObj) {
  return new Promise((resolve, reject) => {
    if (!descriptor) {
      reject(new Error('bridge not running (no runtime descriptor found yet)'));
      return;
    }
    const url = new URL(descriptor.url);
    const payload = bodyObj !== undefined ? JSON.stringify(bodyObj) : null;
    const headers = { Authorization: 'Bearer ' + descriptor.token };
    if (payload !== null) {
      headers['Content-Type'] = 'application/json';
      headers['Content-Length'] = Buffer.byteLength(payload);
    }
    const req = http.request(
      {
        host: url.hostname,
        port: url.port,
        path: reqPath,
        method,
        headers,
        timeout: 35000,
      },
      (res) => {
        const chunks = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => {
          const text = Buffer.concat(chunks).toString('utf8');
          let json;
          try {
            json = JSON.parse(text);
          } catch (_e) {
            json = { ok: false, error: 'bad_json', message: text };
          }
          resolve({ status: res.statusCode, json });
        });
      }
    );
    req.on('timeout', () => req.destroy(new Error('request timed out')));
    req.on('error', reject);
    if (payload !== null) {
      req.write(payload);
    }
    req.end();
  });
}

async function usbCall(method, reqPath, body) {
  const d = await waitForDescriptor('usb-otg-bridge.json', 4000);
  return httpCall(d, method, reqPath, body);
}

async function btCall(method, reqPath, body) {
  const d = await waitForDescriptor('bluetooth-bridge.json', 4000);
  return httpCall(d, method, reqPath, body);
}

function ensureCacheDir() {
  fs.mkdirSync(CACHE_DIR, { recursive: true });
}

function fetchText(urlStr) {
  return new Promise((resolve, reject) => {
    const url = new URL(urlStr);
    const req = https.request(
      { host: url.hostname, path: url.pathname + (url.search || ''), method: 'GET', timeout: 20000 },
      (res) => {
        if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
          fetchText(res.headers.location).then(resolve, reject);
          return;
        }
        if (res.statusCode !== 200) {
          reject(new Error('HTTP ' + res.statusCode + ' fetching ' + urlStr));
          return;
        }
        const chunks = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => resolve(Buffer.concat(chunks).toString('utf8')));
      }
    );
    req.on('timeout', () => req.destroy(new Error('fetch timed out')));
    req.on('error', reject);
    req.end();
  });
}

async function ensureUsbIdsCache(forceRefresh) {
  ensureCacheDir();
  if (!forceRefresh) {
    try {
      const st = fs.statSync(USB_IDS_CACHE);
      if (Date.now() - st.mtimeMs < USB_IDS_TTL_MS) {
        return USB_IDS_CACHE;
      }
    } catch (_e) {
      // not cached yet
    }
  }
  const text = await fetchText(USB_IDS_URL);
  fs.writeFileSync(USB_IDS_CACHE, text, 'utf8');
  return USB_IDS_CACHE;
}

function lookupInUsbIds(text, vendorHex, productHex) {
  const vid = vendorHex.toLowerCase().padStart(4, '0');
  const pid = productHex ? productHex.toLowerCase().padStart(4, '0') : null;
  const lines = text.split('\n');
  let vendorName = null;
  let productName = null;
  let inVendor = false;
  for (const line of lines) {
    if (line.startsWith('#') || line.trim() === '') continue;
    if (line.startsWith('\t\t')) continue; // interface descriptors, not needed
    if (line.startsWith('\t')) {
      if (inVendor && pid) {
        const m = line.match(/^\t([0-9a-fA-F]{4})\s+(.+)$/);
        if (m && m[1].toLowerCase() === pid) {
          productName = m[2].trim();
          break;
        }
      }
      continue;
    }
    // top-level vendor line (also marks the end of the previous vendor's block)
    if (inVendor) {
      break;
    }
    const m = line.match(/^([0-9a-fA-F]{4})\s+(.+)$/);
    if (m && m[1].toLowerCase() === vid) {
      vendorName = m[2].trim();
      inVendor = true;
      if (!pid) break;
    }
  }
  return { vendor_name: vendorName, product_name: productName };
}

const TOOLS = [
  {
    name: 'usb_list_devices',
    description: 'List attached USB devices (vendor/product IDs, names, detected protocol, permission and bridge status). Works without Shizuku/root.',
    inputSchema: { type: 'object', properties: {} },
  },
  {
    name: 'usb_request_permission',
    description: 'Trigger the Android USB permission dialog for a device_id from usb_list_devices and wait for the result.',
    inputSchema: { type: 'object', properties: { device_id: { type: 'integer' } }, required: ['device_id'] },
  },
  {
    name: 'usb_open_bridge',
    description: 'Open a USB bridge session for a device_id (claims the interface; configures serial params if applicable). Required before usb_write/usb_read.',
    inputSchema: {
      type: 'object',
      properties: {
        device_id: { type: 'integer' },
        protocol: { type: 'string', description: 'adb | fastboot | serial (optional, auto-detected if omitted)' },
        baud_rate: { type: 'integer', description: 'Serial baud rate, default 115200' },
      },
      required: ['device_id'],
    },
  },
  {
    name: 'usb_close_bridge',
    description: 'Close an open USB bridge session by device_id or local tunnel port.',
    inputSchema: { type: 'object', properties: { device_id: { type: 'integer' }, port: { type: 'integer' } } },
  },
  {
    name: 'usb_write',
    description: 'Write raw bytes (base64) to an already-opened USB bridge (bulk OUT transfer). TX half of USB TX/RX.',
    inputSchema: {
      type: 'object',
      properties: { device_id: { type: 'integer' }, data_base64: { type: 'string' }, timeout_ms: { type: 'integer' } },
      required: ['device_id', 'data_base64'],
    },
  },
  {
    name: 'usb_read',
    description: 'Read raw bytes (returned as base64) from an already-opened USB bridge (bulk IN transfer). RX half of USB TX/RX.',
    inputSchema: {
      type: 'object',
      properties: { device_id: { type: 'integer' }, length: { type: 'integer' }, timeout_ms: { type: 'integer' } },
      required: ['device_id'],
    },
  },
  {
    name: 'usb_lookup_vendor_product',
    description: 'Look up a USB vendor_id/product_id (4-hex-digit, e.g. "1a86"/"7523") against the public linux-usb.org USB ID database (cached locally, refreshed every 30 days) to identify unrecognized hardware when no built-in driver matches it.',
    inputSchema: {
      type: 'object',
      properties: {
        vendor_id: { type: 'string', description: '4 hex digits, e.g. "1a86"' },
        product_id: { type: 'string', description: '4 hex digits, e.g. "7523" (optional)' },
        refresh: { type: 'boolean', description: 'Force re-downloading the USB ID database' },
      },
      required: ['vendor_id'],
    },
  },
  {
    name: 'bt_adapter_info',
    description: 'Get Bluetooth adapter status (supported, enabled, name, address, BLE support, permission state).',
    inputSchema: { type: 'object', properties: {} },
  },
  {
    name: 'bt_list_devices',
    description: 'List bonded (paired) and currently-scanned Bluetooth devices (Classic + BLE).',
    inputSchema: { type: 'object', properties: {} },
  },
  {
    name: 'bt_scan_start',
    description: 'Start scanning for nearby Bluetooth devices.',
    inputSchema: { type: 'object', properties: { mode: { type: 'string', description: 'classic | ble | both (default both)' } } },
  },
  {
    name: 'bt_scan_stop',
    description: 'Stop any active Bluetooth scan.',
    inputSchema: { type: 'object', properties: {} },
  },
  {
    name: 'bt_pair',
    description: 'Request pairing (bonding) with a Bluetooth device by MAC address.',
    inputSchema: { type: 'object', properties: { address: { type: 'string' } }, required: ['address'] },
  },
  {
    name: 'bt_connect',
    description: 'Connect to a Bluetooth device: Classic RFCOMM/SPP (mode="classic", default) or BLE GATT (mode="ble"). Returns a connection_id.',
    inputSchema: {
      type: 'object',
      properties: {
        address: { type: 'string' },
        mode: { type: 'string', description: 'classic | ble (default classic)' },
        uuid: { type: 'string', description: 'Classic-only: RFCOMM service UUID, defaults to the standard SPP UUID' },
      },
      required: ['address'],
    },
  },
  {
    name: 'bt_close',
    description: 'Close a Bluetooth connection by connection_id.',
    inputSchema: { type: 'object', properties: { connection_id: { type: 'integer' } }, required: ['connection_id'] },
  },
  {
    name: 'bt_write',
    description: 'Write raw bytes (base64) to a Classic RFCOMM connection. TX half of Bluetooth Classic TX/RX.',
    inputSchema: { type: 'object', properties: { connection_id: { type: 'integer' }, data_base64: { type: 'string' } }, required: ['connection_id', 'data_base64'] },
  },
  {
    name: 'bt_read',
    description: 'Read raw bytes (base64) from a Classic RFCOMM connection. RX half of Bluetooth Classic TX/RX.',
    inputSchema: { type: 'object', properties: { connection_id: { type: 'integer' }, length: { type: 'integer' }, timeout_ms: { type: 'integer' } }, required: ['connection_id'] },
  },
  {
    name: 'bt_gatt_discover',
    description: 'Discover GATT services/characteristics on a BLE connection.',
    inputSchema: { type: 'object', properties: { connection_id: { type: 'integer' } }, required: ['connection_id'] },
  },
  {
    name: 'bt_gatt_read',
    description: 'Read a BLE GATT characteristic value (base64). Call bt_gatt_discover first.',
    inputSchema: {
      type: 'object',
      properties: { connection_id: { type: 'integer' }, service_uuid: { type: 'string' }, characteristic_uuid: { type: 'string' } },
      required: ['connection_id', 'service_uuid', 'characteristic_uuid'],
    },
  },
  {
    name: 'bt_gatt_write',
    description: 'Write a BLE GATT characteristic value (base64). Call bt_gatt_discover first.',
    inputSchema: {
      type: 'object',
      properties: {
        connection_id: { type: 'integer' },
        service_uuid: { type: 'string' },
        characteristic_uuid: { type: 'string' },
        data_base64: { type: 'string' },
        no_response: { type: 'boolean' },
      },
      required: ['connection_id', 'service_uuid', 'characteristic_uuid', 'data_base64'],
    },
  },
  {
    name: 'bt_gatt_notify',
    description: 'Enable or disable notifications/indications on a BLE GATT characteristic; incoming values are then retrieved with bt_gatt_poll.',
    inputSchema: {
      type: 'object',
      properties: {
        connection_id: { type: 'integer' },
        service_uuid: { type: 'string' },
        characteristic_uuid: { type: 'string' },
        enable: { type: 'boolean' },
      },
      required: ['connection_id', 'service_uuid', 'characteristic_uuid'],
    },
  },
  {
    name: 'bt_gatt_poll',
    description: 'Poll for the next buffered BLE notification/indication value (base64) after bt_gatt_notify was enabled.',
    inputSchema: { type: 'object', properties: { connection_id: { type: 'integer' }, timeout_ms: { type: 'integer' } }, required: ['connection_id'] },
  },
];

async function callTool(name, args) {
  args = args || {};
  switch (name) {
    case 'usb_list_devices':
      return (await usbCall('GET', '/v1/usb/devices')).json;
    case 'usb_request_permission':
      return (await usbCall('POST', '/v1/usb/request-permission', { device_id: args.device_id })).json;
    case 'usb_open_bridge':
      return (await usbCall('POST', '/v1/usb/bridge', args)).json;
    case 'usb_close_bridge':
      return (await usbCall('POST', '/v1/usb/close', args)).json;
    case 'usb_write':
      return (await usbCall('POST', '/v1/usb/write', args)).json;
    case 'usb_read':
      return (await usbCall('POST', '/v1/usb/read', args)).json;
    case 'usb_lookup_vendor_product': {
      const file = await ensureUsbIdsCache(!!args.refresh);
      const text = fs.readFileSync(file, 'utf8');
      const result = lookupInUsbIds(text, String(args.vendor_id || ''), args.product_id ? String(args.product_id) : null);
      return { ok: true, vendor_id: args.vendor_id, product_id: args.product_id || null, ...result };
    }
    case 'bt_adapter_info':
      return (await btCall('GET', '/v1/bt/adapter')).json;
    case 'bt_list_devices':
      return (await btCall('GET', '/v1/bt/devices')).json;
    case 'bt_scan_start':
      return (await btCall('POST', '/v1/bt/scan/start', args)).json;
    case 'bt_scan_stop':
      return (await btCall('POST', '/v1/bt/scan/stop', {})).json;
    case 'bt_pair':
      return (await btCall('POST', '/v1/bt/pair', args)).json;
    case 'bt_connect':
      return (await btCall('POST', '/v1/bt/connect', args)).json;
    case 'bt_close':
      return (await btCall('POST', '/v1/bt/close', args)).json;
    case 'bt_write':
      return (await btCall('POST', '/v1/bt/write', args)).json;
    case 'bt_read':
      return (await btCall('POST', '/v1/bt/read', args)).json;
    case 'bt_gatt_discover':
      return (await btCall('POST', '/v1/bt/gatt/discover', args)).json;
    case 'bt_gatt_read':
      return (await btCall('POST', '/v1/bt/gatt/read', args)).json;
    case 'bt_gatt_write':
      return (await btCall('POST', '/v1/bt/gatt/write', args)).json;
    case 'bt_gatt_notify':
      return (await btCall('POST', '/v1/bt/gatt/notify', args)).json;
    case 'bt_gatt_poll':
      return (await btCall('POST', '/v1/bt/gatt/poll', args)).json;
    default:
      throw new Error('Unknown tool: ' + name);
  }
}

// --- MCP stdio JSON-RPC transport (newline-delimited JSON) ---

function send(msg) {
  process.stdout.write(JSON.stringify(msg) + '\n');
}

function sendResult(id, result) {
  send({ jsonrpc: '2.0', id, result });
}

function sendError(id, code, message) {
  send({ jsonrpc: '2.0', id, error: { code, message } });
}

async function handleMessage(msg) {
  if (!msg || typeof msg !== 'object' || msg.jsonrpc !== '2.0') return;
  const { id, method, params } = msg;
  const isNotification = id === undefined;
  try {
    if (method === 'initialize') {
      sendResult(id, {
        protocolVersion: (params && params.protocolVersion) || '2024-11-05',
        capabilities: { tools: {} },
        serverInfo: { name: 'device-hub', version: '1.0.0' },
      });
      return;
    }
    if (method === 'notifications/initialized' || method === 'initialized') {
      return; // no response expected
    }
    if (method === 'ping') {
      if (!isNotification) sendResult(id, {});
      return;
    }
    if (method === 'tools/list') {
      sendResult(id, { tools: TOOLS });
      return;
    }
    if (method === 'tools/call') {
      const toolName = params && params.name;
      const toolArgs = (params && params.arguments) || {};
      try {
        const result = await callTool(toolName, toolArgs);
        sendResult(id, { content: [{ type: 'text', text: JSON.stringify(result) }], isError: result && result.ok === false });
      } catch (e) {
        sendResult(id, { content: [{ type: 'text', text: 'Error: ' + (e && e.message ? e.message : String(e)) }], isError: true });
      }
      return;
    }
    if (isNotification) return;
    sendError(id, -32601, 'Method not found: ' + method);
  } catch (e) {
    if (!isNotification) {
      sendError(id, -32603, 'Internal error: ' + (e && e.message ? e.message : String(e)));
    }
  }
}

let buffer = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (chunk) => {
  buffer += chunk;
  let idx;
  while ((idx = buffer.indexOf('\n')) >= 0) {
    const line = buffer.slice(0, idx).trim();
    buffer = buffer.slice(idx + 1);
    if (!line) continue;
    let msg;
    try {
      msg = JSON.parse(line);
    } catch (_e) {
      continue;
    }
    handleMessage(msg);
  }
});
process.stdin.on('end', () => process.exit(0));
