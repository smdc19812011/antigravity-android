(function(){
/**
 * patches/attachments/attachments.js - "+" (Add Context) > File.
 *
 * Opens Android's document picker for any file type (multiple selection).
 *
 * Native code (AndroidBridge + AttachmentManager) copies everything into
 * files/attachments/<timestamp>/ and reports back through
 * window.__agOnAttachments(json). A reference with the on-device path is then
 * inserted into the message, so the agent and its tools (REA, JADX, Apktool,
 * terminal) can open the file directly. Nothing is uploaded to the model as
 * inline media.
 *
 * Patched into the stock "Add Context" menu by web/patch_main.py, which calls
 * window.__agAttach.pickFiles(insert) with the composer's text-insert callback.
 */
'use strict';

if (window.__agAttach) {
  return;
}

var pendingInsert = null;
var toastTimer = null;

function nativeToken() {
  return window.__AG_NATIVE_BRIDGE_TOKEN__ || '';
}

function bridge(method) {
  var A = window.Android;
  return A && typeof A[method] === 'function' ? A : null;
}

function fmtSize(n) {
  n = Number(n) || 0;
  if (n < 1024) return n + ' B';
  var units = ['KB', 'MB', 'GB'];
  var i = -1;
  do { n /= 1024; i++; } while (n >= 1024 && i < units.length - 1);
  return (n >= 10 ? n.toFixed(0) : n.toFixed(1)) + ' ' + units[i];
}

function el(tag, className, text) {
  var e = document.createElement(tag);
  if (className) e.className = className;
  if (text != null) e.textContent = text;   // never innerHTML: names come from other apps/files
  return e;
}

function toast(msg, isError) {
  var t = document.getElementById('ag-attach-toast');
  if (!t) {
    t = el('div', 'bg-background text-foreground border border-border rounded-lg shadow-lg text-sm');
    t.id = 'ag-attach-toast';
    t.setAttribute('role', 'status');
    t.style.cssText = 'position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:2147483646;'
      + 'padding:8px 14px;max-width:min(92vw,560px);pointer-events:none;';
    document.body.appendChild(t);
  }
  t.textContent = msg;
  t.style.color = isError ? '#ef4444' : '';
  t.style.display = 'block';
  clearTimeout(toastTimer);
  toastTimer = setTimeout(function () { t.style.display = 'none'; }, isError ? 6000 : 3000);
}

function describe(item) {
  return '[Attached file: ' + item.path + ', ' + fmtSize(item.size) + ', ' + (item.mime || 'application/octet-stream') + ']';
}

window.__agOnAttachments = function (res) {
  if (!res) return;
  if (res.pending) {
    toast('Attaching ' + res.pending + ' file' + (res.pending > 1 ? 's' : '') + '…');
    return;
  }
  if (res.cancelled) {
    pendingInsert = null;
    return;
  }
  if (!res.ok) {
    toast('Attach failed: ' + (res.error || 'unknown error'), true);
    return;
  }
  var items = res.items || [];
  var text = items.map(describe).join(' ');
  var insert = pendingInsert;
  pendingInsert = null;
  if (insert && text) {
    try { insert(text + ' '); } catch (e) { console.warn('[AGY attachments] insert failed', e); }
  }
  toast('Attached ' + items.length + ' item' + (items.length > 1 ? 's' : '') + ' (saved on device)');
};

function pickFiles(insert) {
  var A = bridge('pickAttachments');
  if (!A) {
    toast('File attachments need the Antigravity Android app', true);
    return;
  }
  pendingInsert = insert;
  A.pickAttachments(nativeToken());
}

window.__agAttach = { pickFiles: pickFiles, __installed: true };


})();
