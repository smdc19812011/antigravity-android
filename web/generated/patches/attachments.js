(function(){
/**
 * patches/attachments/attachments.js - "+" (Add Context) > File / Application.
 *
 * File: Android's document picker for any file type (multiple selection).
 * Application: pick an installed app; its base APK (+ split APKs) is copied.
 *
 * Native code (AndroidBridge + AttachmentManager) copies everything into
 * files/attachments/<timestamp>/ and reports back through
 * window.__agOnAttachments(json). A reference with the on-device path is then
 * inserted into the message, so the agent and its tools (REA, JADX, Apktool,
 * terminal) can open the file directly. Nothing is uploaded to the model as
 * inline media.
 *
 * Patched into the stock "Add Context" menu by web/patch_main.py, which calls
 * window.__agAttach.pickFiles(insert) / .pickApp(insert) with the composer's
 * text-insert callback.
 */
'use strict';

if (window.__agAttach) {
  return;
}

var pendingInsert = null;
var picker = null;      // open app-picker state, or null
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
  if (item.kind === 'app') {
    var splits = item.files && item.files.length > 1
      ? ' + ' + (item.files.length - 1) + ' split APK(s) in ' + item.dir
      : '';
    return '[Attached app: ' + item.label + ' (' + item.pkg + (item.version ? ' v' + item.version : '')
      + '), APK at ' + item.path + splits + ', ' + fmtSize(item.size) + ']';
  }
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
    if (picker) setPickerBusy(false, 'Attach failed: ' + (res.error || 'unknown error'));
    return;
  }
  var items = res.items || [];
  var text = items.map(describe).join(' ');
  closeAppPicker();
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

// ---- Application picker -------------------------------------------------

function closeAppPicker() {
  if (!picker) return;
  document.removeEventListener('keydown', picker.onKey, true);
  if (picker.overlay.parentNode) picker.overlay.parentNode.removeChild(picker.overlay);
  picker = null;
}

function setPickerBusy(busy, status) {
  if (!picker) return;
  picker.busy = busy;
  picker.status.textContent = status || '';
  picker.list.style.opacity = busy ? '0.5' : '';
  picker.list.style.pointerEvents = busy ? 'none' : '';
}

function loadApps() {
  var A = bridge('listInstalledApps');
  if (!A || !picker) return;
  setPickerBusy(true, 'Loading apps…');
  setTimeout(function () {   // let the overlay paint before the synchronous call
    if (!picker) return;
    var res;
    try { res = JSON.parse(A.listInstalledApps(nativeToken(), picker.showSystem) || '{}'); } catch (e) { res = { ok: false, error: String(e) }; }
    if (!res.ok) {
      setPickerBusy(false, 'Cannot list apps: ' + (res.error || 'unknown error'));
      return;
    }
    picker.apps = res.apps || [];
    setPickerBusy(false, '');
    renderApps();
  }, 30);
}

function renderApps() {
  if (!picker) return;
  var q = picker.search.value.trim().toLowerCase();
  var list = picker.list;
  while (list.firstChild) list.removeChild(list.firstChild);
  var shown = 0;
  for (var i = 0; i < picker.apps.length && shown < 400; i++) {
    var app = picker.apps[i];
    if (q && app.label.toLowerCase().indexOf(q) < 0 && app.pkg.toLowerCase().indexOf(q) < 0) continue;
    shown++;
    var row = el('button', 'w-full text-left rounded-md hover:bg-secondary cursor-pointer');
    row.type = 'button';
    row.style.cssText = 'display:block;padding:8px 10px;border:0;background:transparent;color:inherit;';
    row.appendChild(el('div', 'text-sm font-medium truncate', app.label));
    var meta = app.pkg + (app.version ? ' · v' + app.version : '') + ' · ' + fmtSize(app.size)
      + (app.splits ? ' · ' + app.splits + ' splits' : '') + (app.system ? ' · system' : '');
    row.appendChild(el('div', 'text-xs text-muted-foreground truncate', meta));
    row.addEventListener('click', (function (a) {
      return function () { attachApp(a); };
    })(app));
    list.appendChild(row);
  }
  if (!shown) {
    list.appendChild(el('div', 'text-sm text-muted-foreground', picker.apps.length ? 'No matching apps' : 'No apps found'))
      .style.padding = '12px 10px';
  }
}

function attachApp(app) {
  var A = bridge('attachInstalledApp');
  if (!A || !picker || picker.busy) return;
  setPickerBusy(true, 'Copying ' + app.label + ' (' + fmtSize(app.size) + ')…');
  A.attachInstalledApp(nativeToken(), app.pkg);
}

function pickApp(insert) {
  if (!bridge('listInstalledApps')) {
    toast('App attachments need the Antigravity Android app', true);
    return;
  }
  closeAppPicker();
  pendingInsert = insert;

  var overlay = el('div');
  overlay.style.cssText = 'position:fixed;inset:0;z-index:2147483645;display:flex;align-items:center;'
    + 'justify-content:center;background:rgba(0,0,0,0.5);';
  var panel = el('div', 'bg-background text-foreground border border-border rounded-lg shadow-lg');
  panel.setAttribute('role', 'dialog');
  panel.setAttribute('aria-label', 'Attach an application');
  panel.style.cssText = 'width:min(92vw,520px);max-height:80vh;display:flex;flex-direction:column;'
    + 'gap:8px;padding:14px;';

  var header = el('div');
  header.style.cssText = 'display:flex;align-items:center;justify-content:space-between;gap:8px;';
  header.appendChild(el('div', 'text-sm font-semibold', 'Attach an application'));
  var close = el('button', 'text-xs text-muted-foreground hover:text-foreground cursor-pointer', 'Close');
  close.type = 'button';
  close.style.cssText = 'border:0;background:transparent;';
  header.appendChild(close);
  panel.appendChild(header);
  panel.appendChild(el('div', 'text-xs text-muted-foreground',
    'The app’s APK (and split APKs) is copied into the chat so REA, JADX or Apktool can analyse it.'));

  var search = el('input', 'w-full rounded-md border border-border bg-muted text-sm text-foreground');
  search.type = 'search';
  search.placeholder = 'Search apps or package names';
  search.style.cssText = 'padding:8px 10px;outline:none;';
  panel.appendChild(search);

  var sysLabel = el('label', 'text-xs text-muted-foreground');
  sysLabel.style.cssText = 'display:flex;align-items:center;gap:6px;cursor:pointer;';
  var sys = el('input');
  sys.type = 'checkbox';
  sysLabel.appendChild(sys);
  sysLabel.appendChild(document.createTextNode('Show system apps'));
  panel.appendChild(sysLabel);

  var status = el('div', 'text-xs text-muted-foreground');
  panel.appendChild(status);
  var list = el('div');
  list.style.cssText = 'overflow-y:auto;flex:1;min-height:120px;display:flex;flex-direction:column;gap:2px;';
  panel.appendChild(list);
  overlay.appendChild(panel);

  picker = {
    overlay: overlay, search: search, list: list, status: status, apps: [], showSystem: false, busy: false,
    onKey: function (e) { if (e.key === 'Escape') { e.stopPropagation(); pendingInsert = null; closeAppPicker(); } }
  };
  overlay.addEventListener('click', function (e) {
    if (e.target === overlay && picker && !picker.busy) { pendingInsert = null; closeAppPicker(); }
  });
  close.addEventListener('click', function () { pendingInsert = null; closeAppPicker(); });
  search.addEventListener('input', renderApps);
  sys.addEventListener('change', function () { picker.showSystem = sys.checked; loadApps(); });
  document.addEventListener('keydown', picker.onKey, true);
  document.body.appendChild(overlay);
  setTimeout(function () { try { search.focus(); } catch (_) {} }, 50);
  loadApps();
}

window.__agAttach = { pickFiles: pickFiles, pickApp: pickApp, __installed: true };


})();
