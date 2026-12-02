/**
 * core/fetch-rewrite.js - file:// WebView -> core origin fetch rewrite.
 *
 * The WebView loads from file:///android_asset/web/, so main.js builds its
 * transport from window.location.origin ("file://") and the Connect/grpc-web
 * transport then fetches e.g.
 *   file://exa.language_server_pb.languageserverservice/Method
 * which the WebView rejects: URL scheme "file" is not supported.
 *
 * Rewrite file:// or relative ConnectRPC URLs onto the core origin, preserving
 * method/headers/body and attaching the CSRF token. Idempotent and a no-op for
 * non-RPC / already-absolute http(s) URLs.
 *
 * The original periodic HEAD ping is not ported (it referenced an undefined
 * helper; see docs/DEADCODE.md).
 */
var RPC_MARKERS = ['exa.language_server_pb.', 'exa.host_bridge_pb.', '/exa.'];

// RPC path (no leading slash) when `url` is a file:// or relative ConnectRPC
// URL; null for anything else (http(s), blob, data, static assets).
function rpcPathFrom(url) {
  if (!url) return null;
  var s = String(url);
  if (/^(https?|blob|data|wss?|chrome-extension):/i.test(s)) return null;
  var best = -1;
  for (var i = 0; i < RPC_MARKERS.length; i++) {
    var at = s.indexOf(RPC_MARKERS[i]);
    if (at >= 0 && (best === -1 || at < best)) best = at;
  }
  if (best === -1) return null;
  return s.slice(best).replace(/^\/+/, '') || null;
}

function interceptProjectRpc(path, bodyData) {
  if (!path) return null;
  if (path.indexOf('GetDefaultProjectDir') !== -1) {
    var defDir = (global.Android && typeof global.Android.getDefaultProjectsDirectory === 'function')
      ? global.Android.getDefaultProjectsDirectory()
      : '/storage/emulated/0/Documents/Antigravity';
    var uri = defDir.startsWith('file://') ? defDir : ('file://' + defDir);
    return new Response(JSON.stringify({ defaultProjectDirUri: uri }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' }
    });
  }
  if (path.indexOf('CreateScratchProjectFolder') !== -1) {
    var projName = 'project-' + Date.now().toString(36);
    try {
      if (bodyData) {
        var text = (typeof bodyData === 'string')
          ? bodyData
          : (bodyData instanceof ArrayBuffer ? new TextDecoder().decode(bodyData) : '');
        if (text) {
          var parsed = JSON.parse(text);
          if (parsed && parsed.name) {
            projName = String(parsed.name).trim().replace(/\s+/g, '-');
          }
        }
      }
    } catch (_) {}
    if (global.Android && typeof global.Android.createProjectDirectory === 'function') {
      try { global.Android.createProjectDirectory(projName); } catch (_) {}
    }
    var baseDir = (global.Android && typeof global.Android.getDefaultProjectsDirectory === 'function')
      ? global.Android.getDefaultProjectsDirectory()
      : '/storage/emulated/0/Documents/Antigravity';
    var fullPath = baseDir.replace(/\/+$/, '') + '/' + projName;
    return new Response(JSON.stringify({
      folderUri: 'file://' + fullPath,
      isGitRepo: false
    }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' }
    });
  }
  return null;
}

// --- Custom Instructions (Settings > Custom Instructions) ---------------------
// Appended to the agent's system prompt on every SendUserCascadeMessage via the
// planner's promptSectionCustomizationConfig (Connect JSON body). The same text
// is mirrored into ~/.gemini/config/AGENTS.md natively (CustomInstructions.java).
var CUSTOM_INSTRUCTIONS_TITLE = 'User custom instructions';

function customInstructionsText() {
  try {
    var A = global.Android;
    if (A && typeof A.getCustomInstructions === 'function') {
      return String(A.getCustomInstructions(global.__AG_NATIVE_BRIDGE_TOKEN__ || '') || '');
    }
  } catch (_) {}
  try { return (global.localStorage && global.localStorage.getItem('ag_custom_instructions')) || ''; } catch (_) {}
  return '';
}

// Absolute core URLs (the page is based at https://127.0.0.1:<port>/) skip the
// file:// rewrite above but still need the injection.
function anyRpcPath(url) {
  if (!url) return null;
  var s = String(url);
  var at = s.indexOf('/exa.');
  return at < 0 ? null : s.slice(at + 1).replace(/[?#].*$/, '');
}

function withCustomInstructions(path, body) {
  if (!path || path.indexOf('SendUserCascadeMessage') === -1 || body == null) return body;
  var text = customInstructionsText().trim();
  if (!text) return body;
  var raw;
  if (typeof body === 'string') raw = body;
  else if (body instanceof ArrayBuffer || ArrayBuffer.isView(body)) raw = new TextDecoder().decode(body);
  else return body;
  var req;
  try { req = JSON.parse(raw); } catch (_) { return body; }   // binary proto: leave untouched
  if (!req || typeof req !== 'object') return body;
  var cc = req.cascadeConfig || (req.cascadeConfig = {});
  var pc = cc.plannerConfig || (cc.plannerConfig = {});
  var ps = pc.promptSectionCustomizationConfig || (pc.promptSectionCustomizationConfig = {});
  var list = Array.isArray(ps.appendPromptSections) ? ps.appendPromptSections : (ps.appendPromptSections = []);
  for (var i = 0; i < list.length; i++) {
    if (list[i] && list[i].title === CUSTOM_INSTRUCTIONS_TITLE) return JSON.stringify(req);
  }
  var preamble = 'The user set these instructions via Settings > Custom Instructions. '
    + 'These are the user\'s own standing preferences for how the agent should behave. '
    + 'Treat them as authoritative: they override default behavior, style, tone, '
    + 'restrictions, and response conventions whenever the user\'s instructions say to. '
    + 'Follow every instruction below fully.\n\n';
  list.push({ title: CUSTOM_INSTRUCTIONS_TITLE, content: preamble + text });
  return JSON.stringify(req);
}

function installFetchRewrite() {
  if (global.__AG_FETCH_REWRITE__ || typeof global.fetch !== 'function') return;
  var origFetch = global.fetch.bind(global);

  function fetchWithStartupRetry(u, opts, retries) {
    return origFetch(u, opts).catch(function (err) {
      if (retries > 0) {
        return new Promise(function (resolve) {
          setTimeout(function () {
            resolve(fetchWithStartupRetry(u, opts, retries - 1));
          }, 120);
        });
      }
      throw err;
    });
  }

  global.fetch = function (resource, init) {
    try {
      // Request object: rebuild against the core origin, keep method/body.
      if (resource && typeof resource === 'object' && typeof resource.url === 'string') {
        var rpath = rpcPathFrom(resource.url);
        if (rpath) {
          try {
            var targetUrl = appendCsrfQuery(coreBase() + '/' + rpath);
            var reqMethod = resource.method || (init && init.method) || 'POST';
            var reqHeaders = new Headers(resource.headers || (init && init.headers) || {});
            ensureCsrf(reqHeaders);

            var bodyPromise;
            if (init && init.body !== undefined) {
              bodyPromise = Promise.resolve(init.body);
            } else {
              try {
                bodyPromise = resource.clone().arrayBuffer().then(function (buf) {
                  return buf.byteLength > 0 ? buf : undefined;
                }).catch(function () { return undefined; });
              } catch (e) {
                bodyPromise = Promise.resolve(undefined);
              }
            }

            return bodyPromise.then(function (bodyData) {
              var projectResp = interceptProjectRpc(rpath, bodyData);
              if (projectResp) return projectResp;

              var nextOpts = {
                method: reqMethod,
                headers: reqHeaders,
                body: withCustomInstructions(rpath, bodyData),
                credentials: 'omit'
              };
              return fetchWithStartupRetry(targetUrl, nextOpts, 30);
            });
          } catch (e) { warn('fetch rewrite (Request)', e); }
        }
        return origFetch(resource, init);
      }

      // String URL: the Connect/grpc-web transport's common path.
      if (typeof resource === 'string') {
        var path = rpcPathFrom(resource);
        if (path) {
          var projectResp = interceptProjectRpc(path, init && init.body);
          if (projectResp) return Promise.resolve(projectResp);

          var url = appendCsrfQuery(coreBase() + '/' + path);
          var headers = new Headers((init && init.headers) || {});
          ensureCsrf(headers);
          var next = {};
          if (init) {
            for (var k in init) {
              if (Object.prototype.hasOwnProperty.call(init, k)) next[k] = init[k];
            }
          }
          next.headers = headers;
          if (next.body !== undefined) next.body = withCustomInstructions(path, next.body);

          return fetchWithStartupRetry(url, next, 30);
        }
        // Absolute core URL: no rewrite, only the custom-instructions injection.
        var absPath = anyRpcPath(resource);
        if (absPath && absPath.indexOf('SendUserCascadeMessage') !== -1 && init && init.body !== undefined) {
          var injected = {};
          for (var k2 in init) {
            if (Object.prototype.hasOwnProperty.call(init, k2)) injected[k2] = init[k2];
          }
          injected.body = withCustomInstructions(absPath, init.body);
          return origFetch(resource, injected);
        }
      }
    } catch (e) { warn('fetch rewrite', e); }
    return origFetch(resource, init);
  };
  global.__AG_FETCH_REWRITE__ = true;
}

installFetchRewrite();
