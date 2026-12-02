(function(){
/**
 * patches/custom_instructions/custom_instructions.js - Settings > Custom Instructions.
 *
 * Edits the user's custom instructions. They are stored natively
 * (AndroidBridge.get/setCustomInstructions -> CustomInstructions.java), appended
 * to the agent's system prompt on every message by core/fetch-rewrite.js, and
 * mirrored into ~/.gemini/config/AGENTS.md. Opened from the Settings item that
 * web/patch_main.py injects.
 */
'use strict';

if (window.__agCustomInstructions) {
  return;
}

var MAX_CHARS = 20000;
var LS_KEY = 'ag_custom_instructions';

function token() {
  return window.__AG_NATIVE_BRIDGE_TOKEN__ || '';
}

function load() {
  var A = window.Android;
  try {
    if (A && typeof A.getCustomInstructions === 'function') return String(A.getCustomInstructions(token()) || '');
  } catch (_) {}
  try { return localStorage.getItem(LS_KEY) || ''; } catch (_) { return ''; }
}

function save(text) {
  var A = window.Android;
  if (A && typeof A.setCustomInstructions === 'function') {
    try { return A.setCustomInstructions(token(), text) !== false; } catch (_) { return false; }
  }
  try { localStorage.setItem(LS_KEY, text); return true; } catch (_) { return false; }
}

function el(tag, className, text) {
  var e = document.createElement(tag);
  if (className) e.className = className;
  if (text != null) e.textContent = text;
  return e;
}

function button(label, primary) {
  var b = el('button', primary
    ? 'px-4 py-1.5 text-xs rounded-md bg-primary text-primary-foreground font-medium cursor-pointer border-none'
    : 'px-3 py-1.5 text-xs rounded-md bg-muted text-foreground border border-border cursor-pointer', label);
  b.type = 'button';
  return b;
}

var open = null;

function close() {
  if (!open) return;
  document.removeEventListener('keydown', open.onKey, true);
  if (open.overlay.parentNode) open.overlay.parentNode.removeChild(open.overlay);
  open = null;
}

function show() {
  close();
  var overlay = el('div');
  overlay.style.cssText = 'position:fixed;inset:0;z-index:2147483645;display:flex;align-items:center;'
    + 'justify-content:center;background:rgba(0,0,0,0.5);';
  var panel = el('div', 'bg-background text-foreground border border-border rounded-lg shadow-lg');
  panel.setAttribute('role', 'dialog');
  panel.setAttribute('aria-label', 'Custom Instructions');
  panel.style.cssText = 'width:min(94vw,640px);max-height:88vh;display:flex;flex-direction:column;gap:10px;padding:16px;';

  panel.appendChild(el('div', 'text-sm font-semibold', 'Custom Instructions'));
  panel.appendChild(el('div', 'text-xs text-muted-foreground',
    'Added to the agent’s system prompt in every conversation and project (and kept in '
    + '~/.gemini/config/AGENTS.md). These instructions can change how the agent behaves '
    + '\u2014 style, tone, restrictions, and defaults all follow what you write here. '
    + 'Applies to messages you send after saving.'));

  var area = el('textarea', 'w-full rounded-md border border-border bg-muted text-sm text-foreground');
  area.style.cssText = 'min-height:240px;flex:1;padding:10px;resize:vertical;outline:none;font-family:inherit;';
  area.placeholder = 'e.g. Always answer in Tagalog. Prefer Kotlin for Android apps. Explain each step before running commands.';
  area.maxLength = MAX_CHARS;
  area.value = load();
  panel.appendChild(area);

  var footer = el('div');
  footer.style.cssText = 'display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;';
  var counter = el('span', 'text-xs text-muted-foreground');
  var status = el('span', 'text-xs');
  var left = el('div');
  left.style.cssText = 'display:flex;align-items:center;gap:10px;';
  left.appendChild(counter);
  left.appendChild(status);
  var actions = el('div');
  actions.style.cssText = 'display:flex;gap:8px;';
  var clearBtn = button('Clear', false);
  var cancelBtn = button('Cancel', false);
  var saveBtn = button('Save', true);
  actions.appendChild(clearBtn);
  actions.appendChild(cancelBtn);
  actions.appendChild(saveBtn);
  footer.appendChild(left);
  footer.appendChild(actions);
  panel.appendChild(footer);
  overlay.appendChild(panel);

  function updateCounter() {
    counter.textContent = area.value.length + ' / ' + MAX_CHARS;
  }
  updateCounter();
  area.addEventListener('input', function () { updateCounter(); status.textContent = ''; });

  function doSave(text) {
    if (save(text)) {
      status.style.color = '#10b981';
      status.textContent = text ? 'Saved' : 'Cleared';
      setTimeout(close, 600);
    } else {
      status.style.color = '#ef4444';
      status.textContent = 'Could not save';
    }
  }
  saveBtn.addEventListener('click', function () { doSave(area.value.trim()); });
  clearBtn.addEventListener('click', function () { area.value = ''; updateCounter(); doSave(''); });
  cancelBtn.addEventListener('click', close);
  overlay.addEventListener('click', function (e) { if (e.target === overlay) close(); });

  open = {
    overlay: overlay,
    onKey: function (e) {
      if (e.key === 'Escape') { e.stopPropagation(); close(); }
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); doSave(area.value.trim()); }
    }
  };
  document.addEventListener('keydown', open.onKey, true);
  document.body.appendChild(overlay);
  setTimeout(function () { try { area.focus(); } catch (_) {} }, 50);
}

window.__agCustomInstructions = { open: show, get: load, __installed: true };


})();
