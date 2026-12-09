/**
 * core/custom-instructions-bridge.js - mounts a "Custom Instructions" section
 * inside Settings -> Application (#agy-application-settings-anchor).
 *
 * The text is persisted natively (com.agy.runtime.CustomInstructions) and
 * mirrored into a managed block of ~/.gemini/config/AGENTS.md, which the engine
 * loads into every conversation. This is a neutral "follow my standing
 * instructions" box; it does not alter or bypass the model's guardrails.
 */

var customInstructionsLoaded = false;

function readNativeCustomInstructions() {
  try {
    if (window.Android && typeof window.Android.getCustomInstructions === 'function') {
      var v = window.Android.getCustomInstructions();
      return typeof v === 'string' ? v : '';
    }
  } catch (e) {
    warn('customInstructions.get', e);
  }
  return '';
}

function saveNativeCustomInstructions(text) {
  try {
    if (window.Android && typeof window.Android.setCustomInstructions === 'function') {
      return !!window.Android.setCustomInstructions(String(text || ''));
    }
  } catch (e) {
    warn('customInstructions.set', e);
  }
  return false;
}

function renderSettingsCustomInstructionsSection() {
  if (typeof document === 'undefined') return;
  var container = document.getElementById('agy-application-settings-anchor');
  if (!container) {
    customInstructionsLoaded = false;
    return;
  }

  var sec = document.getElementById('agy-settings-custom-instructions-section');
  if (!sec) {
    sec = document.createElement('div');
    sec.id = 'agy-settings-custom-instructions-section';
    sec.className = 'space-y-2';

    var hdrWrap = document.createElement('div');
    hdrWrap.className = 'flex flex-col gap-1';
    var hdrRow = document.createElement('div');
    hdrRow.className = 'flex items-center justify-between';
    var h3 = document.createElement('h3');
    h3.className = 'm-0 font-medium';
    h3.textContent = 'Custom Instructions';
    hdrRow.appendChild(h3);
    hdrWrap.appendChild(hdrRow);

    var card = document.createElement('div');
    card.className = 'agy-card bg-transparent rounded-xl border border-border overflow-hidden';

    var body = document.createElement('div');
    body.className = 'py-2.5 px-3 w-full bg-transparent flex flex-col gap-2';

    var desc = document.createElement('span');
    desc.className = 'text-sm text-muted-foreground';
    desc.textContent = 'Standing instructions added to every conversation and project (stored on device).';

    var ta = document.createElement('textarea');
    ta.id = 'agy-ci-textarea';
    ta.setAttribute('rows', '6');
    ta.setAttribute('placeholder', 'e.g. Always respond concisely. Prefer TypeScript. My name is…');
    ta.className = 'w-full rounded-lg border border-border bg-transparent text-sm p-2 font-mono';
    ta.style.cssText = 'resize:vertical;min-height:120px;outline:none;';
    ta.maxLength = 20000;

    var footer = document.createElement('div');
    footer.className = 'flex items-center justify-between gap-2 flex-wrap';

    var status = document.createElement('span');
    status.id = 'agy-ci-status';
    status.className = 'text-xs text-muted-foreground';
    status.textContent = '';

    var saveBtn = document.createElement('button');
    saveBtn.id = 'agy-ci-save-btn';
    saveBtn.type = 'button';
    saveBtn.textContent = 'Save';
    saveBtn.className = 'px-3 py-1.5 rounded-full text-xs font-medium bg-secondary text-secondary-foreground hover:opacity-90 border border-border cursor-pointer';
    saveBtn.addEventListener('click', function () {
      var text = ta.value || '';
      var ok = saveNativeCustomInstructions(text);
      var st = document.getElementById('agy-ci-status');
      if (st) {
        st.textContent = ok
          ? (text.trim() ? 'Saved · applied to every conversation.' : 'Cleared.')
          : 'Save failed (open in the Antigravity Android app).';
        st.className = ok ? 'text-xs text-muted-foreground' : 'text-xs text-destructive';
      }
    });

    footer.appendChild(status);
    footer.appendChild(saveBtn);

    body.appendChild(desc);
    body.appendChild(ta);
    body.appendChild(footer);
    card.appendChild(body);
    sec.appendChild(hdrWrap);
    sec.appendChild(card);
  }

  // Keep it anchored at the end of the Application settings column.
  if (sec.parentElement !== container) {
    container.appendChild(sec);
  }

  // Populate the textarea once, so re-renders never clobber in-progress edits.
  if (!customInstructionsLoaded) {
    var taEl = document.getElementById('agy-ci-textarea');
    if (taEl) {
      taEl.value = readNativeCustomInstructions();
      customInstructionsLoaded = true;
    }
  }
}
