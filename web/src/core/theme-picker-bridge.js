/**
 * core/theme-picker-bridge.js - mounts a "Color Theme" section inside
 * Settings -> Appearance (#agy-appearance-settings-anchor), next to the native
 * Theme (light/dark) control.
 *
 * The theme engine itself lives in boot/theme-bootstrap.js, which injects the
 * palette CSS, runs the Matrix edge-rain canvas, persists the choice to
 * localStorage ('ag_color_theme'), and exposes:
 *   window.__AG_COLOR_THEMES__  - [{ id, name, accent, bg }, ...]
 *   window.__AG_SET_COLOR_THEME__(id) - applies + persists, returns applied id
 * This bridge only renders the swatch picker that drives those globals, so no
 * native bridge or main.js surgery is needed.
 */

function agThemeList() {
  try {
    if (Array.isArray(window.__AG_COLOR_THEMES__) && window.__AG_COLOR_THEMES__.length) {
      return window.__AG_COLOR_THEMES__;
    }
  } catch (e) {}
  return [{ id: 'default', name: 'Default', accent: '#007acc', bg: '#101010' }];
}

function agCurrentTheme() {
  try {
    return localStorage.getItem('ag_color_theme') || 'default';
  } catch (e) {
    return 'default';
  }
}

function agApplyTheme(id) {
  try {
    if (typeof window.__AG_SET_COLOR_THEME__ === 'function') {
      return window.__AG_SET_COLOR_THEME__(id);
    }
  } catch (e) {}
  return id;
}

function agMarkActiveSwatch(grid, activeId) {
  var btns = grid.querySelectorAll('[data-ag-theme-id]');
  for (var i = 0; i < btns.length; i++) {
    var on = btns[i].getAttribute('data-ag-theme-id') === activeId;
    btns[i].style.outline = on ? '2px solid var(--primary, #007acc)' : '2px solid transparent';
    btns[i].style.outlineOffset = '2px';
    btns[i].setAttribute('aria-pressed', on ? 'true' : 'false');
  }
}

function renderSettingsThemePickerSection() {
  if (typeof document === 'undefined') return;
  var container = document.getElementById('agy-appearance-settings-anchor');
  if (!container) return;

  var sec = document.getElementById('agy-settings-theme-picker-section');
  if (!sec) {
    sec = document.createElement('div');
    sec.id = 'agy-settings-theme-picker-section';
    sec.className = 'space-y-2';

    var hdrWrap = document.createElement('div');
    hdrWrap.className = 'flex flex-col gap-1';
    var hdrRow = document.createElement('div');
    hdrRow.className = 'flex items-center justify-between';
    var h3 = document.createElement('h3');
    h3.className = 'm-0 font-medium';
    h3.textContent = 'Color Theme';
    hdrRow.appendChild(h3);
    hdrWrap.appendChild(hdrRow);

    var card = document.createElement('div');
    card.className = 'agy-card bg-transparent rounded-xl border border-border overflow-hidden';

    var body = document.createElement('div');
    body.className = 'py-2.5 px-3 w-full bg-transparent flex flex-col gap-3';

    var desc = document.createElement('span');
    desc.className = 'text-sm text-muted-foreground';
    desc.textContent = 'Choose a color palette for the interface. Applied instantly and remembered on this device.';

    var grid = document.createElement('div');
    grid.id = 'agy-theme-swatch-grid';
    grid.style.cssText =
      'display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:8px;';

    var themes = agThemeList();
    for (var i = 0; i < themes.length; i++) {
      (function (t) {
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.setAttribute('data-ag-theme-id', t.id);
        btn.setAttribute('title', t.name);
        btn.className = 'rounded-lg border border-border cursor-pointer';
        btn.style.cssText =
          'display:flex;align-items:center;gap:8px;padding:8px 10px;background:' +
          (t.bg || 'transparent') + ';outline:2px solid transparent;outline-offset:2px;';

        var dot = document.createElement('span');
        dot.style.cssText =
          'flex:0 0 auto;width:14px;height:14px;border-radius:9999px;box-shadow:0 0 6px ' +
          (t.accent || '#007acc') + ';background:' + (t.accent || '#007acc') + ';';

        var label = document.createElement('span');
        label.textContent = t.name;
        // Light palettes use a dark label; dark palettes a light one.
        var light = typeof t.id === 'string' && t.id.endsWith('-light');
        label.style.cssText =
          'font-size:12px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:' +
          (light ? '#1f1629' : '#f5f5f5') + ';';

        btn.appendChild(dot);
        btn.appendChild(label);
        btn.addEventListener('click', function () {
          var applied = agApplyTheme(t.id);
          agMarkActiveSwatch(grid, applied);
        });
        grid.appendChild(btn);
      })(themes[i]);
    }

    body.appendChild(desc);
    body.appendChild(grid);
    card.appendChild(body);
    sec.appendChild(hdrWrap);
    sec.appendChild(card);
  }

  // Keep it anchored at the end of the Application settings column.
  if (sec.parentElement !== container) {
    container.appendChild(sec);
  }

  var gridEl = document.getElementById('agy-theme-swatch-grid');
  if (gridEl) {
    agMarkActiveSwatch(gridEl, agCurrentTheme());
  }
}
