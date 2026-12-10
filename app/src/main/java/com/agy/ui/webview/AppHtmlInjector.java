package com.agy.ui.webview;

import android.util.Log;

import com.agy.bridge.AndroidBridge;
import com.agy.theme.ThemeManager;

import org.json.JSONObject;

/**
 * Injects the boot config, capability-wrapped {@code window.Android} facade,
 * and the {@code startup_ready} script ahead of the top-level app UI.
 */
public final class AppHtmlInjector {

    private static final String TAG = "WebViewHost";

    /** Web layer generates the ready signal under generated/patches. */
    private static final String READY_SCRIPT = "./generated/patches/startup_ready.js";

    private AppHtmlInjector() {
    }

    public static String inject(String html, AndroidBridge bridge, ThemeManager theme) {
        String boot;
        try {
            JSONObject config = new JSONObject(bridge.getConfigInternal());
            JSONObject endpoints = new JSONObject();
            String base = bridge.getEngineBaseUrl();
            endpoints.put("core", base);
            endpoints.put("core_http", base);
            endpoints.put("enginePort", bridge.getEnginePort());
            String nbKey = JSONObject.quote(bridge.getNativeBindingName());
            String bTok = JSONObject.quote(bridge.getBridgeAuthToken());
            boot = "<script>(function(){"
                    + "var _nb=window[" + nbKey + "];"
                    + "var _bt=" + bTok + ";"
                    + "try{delete window[" + nbKey + "];}catch(_e){}"
                    + "if(_nb){"
                    + "var _api=Object.freeze({"
                    + "onUiReady:function(){return _nb.onUiReady(_bt);},"
                    + "onUiError:function(m){return _nb.onUiError(_bt,String(m||''));},"
                    + "setTheme:function(m){return _nb.setTheme(_bt,String(m||''));},"
                    + "setThemeByUser:function(m){return _nb.setThemeByUser(_bt,String(m||''));},"
                    + "onVisualThemeChanged:function(v){return _nb.onVisualThemeChanged(_bt,String(v||''));},"
                    + "getTheme:function(){return _nb.getTheme();},"
                    + "isDesktopMode:function(){return _nb.isDesktopMode();},"
                    + "setDesktopMode:function(e){return _nb.setDesktopMode(_bt,!!e);},"
                    + "isEngineReady:function(){return _nb.isEngineReady();},"
                    + "getEnginePort:function(){return _nb.getEnginePort();},"
                    + "getEngineBaseUrl:function(){return _nb.getEngineBaseUrl();},"
                    + "getCsrfToken:function(){return _nb.getCsrfTokenAuth(_bt);},"
                    + "getConfig:function(){return _nb.getConfigAuth(_bt);},"
                    + "openUrl:function(u){return _nb.openUrlAuth(_bt,String(u||''));},"
                    + "exec:function(c){return _nb.execAuth(_bt,String(c||''));},"
                    + "shizuku:function(c){return _nb.execAuth(_bt,String(c||''));},"
                    + "shizukuAvailable:function(){return _nb.shizukuAvailableAuth(_bt);},"
                    + "postNotification:function(t,m,g){return _nb.postNotificationAuth(_bt,String(t||''),String(m||''),String(g||''));},"
                    + "listNotifications:function(){return _nb.listNotificationsAuth(_bt);},"
                    + "saveBlob:function(d,f,m){return _nb.saveBlobAuth(_bt,String(d||''),String(f||''),String(m||''));},"
                    + "installMarketplacePlugin:function(n,u,c,m,v){return _nb.installMarketplacePluginAuth(_bt,n||'',u||'',c||'',m||'',v||'');},"
                    + "postProcessInstalledPlugin:function(n){return _nb.postProcessInstalledPluginAuth(_bt,n||'');},"
                    + "uninstallMarketplacePlugin:function(n){return _nb.uninstallMarketplacePluginAuth(_bt,n||'');},"
                    + "getMicAccessStatus:function(){return _nb.getMicAccessStatus();},"
                    + "requestMicAccess:function(id){return _nb.requestMicAccessAuth(_bt,String(id||''));},"
                    + "openOsFolderPicker:function(id){return _nb.openOsFolderPickerAuth(_bt,String(id||''));},"
                    + "openAppSettings:function(){return _nb.openAppSettingsAuth(_bt);},"
                    + "getAppVersion:function(){return _nb.getAppVersion();},"
                    + "getUpdateStateJson:function(){return _nb.getUpdateStateJson();},"
                    + "checkForAppUpdates:function(m){return _nb.checkForAppUpdatesAuth(_bt,!!m);},"
                    + "applyAppUpdate:function(){return _nb.applyAppUpdateAuth(_bt);},"
                    + "getBackupStateJson:function(){return _nb.getBackupStateJson();},"
                    + "setBackupOptions:function(c,s,p){return _nb.setBackupOptionsAuth(_bt,!!c,!!s,!!p);},"
                    + "exportBackup:function(c,s,p){return _nb.exportBackupAuth(_bt,!!c,!!s,!!p);},"
                    + "restoreBackup:function(){return _nb.restoreBackupAuth(_bt);},"
                    + "refreshBackupStats:function(f){return _nb.refreshBackupStatsAuth(_bt,!!f);},"
                    + "getAppLanguage:function(){return _nb.getAppLanguage();},"
                    + "getResolvedAppLanguage:function(){return _nb.getResolvedAppLanguage();},"
                    + "setAppLanguage:function(m){return _nb.setAppLanguageAuth(_bt,String(m||'auto'));},"
                    + "getPowerSettingsJson:function(){return _nb.getPowerSettingsJson();},"
                    + "setPowerSettings:function(k,s,m){return _nb.setPowerSettingsAuth(_bt,!!k,!!s,Number(m)||0);},"
                    + "stopCoreAndExit:function(){return _nb.stopCoreAndExitAuth(_bt);},"
                    + "relaunchApp:function(){return _nb.relaunchAppAuth(_bt);},"
                    + "reportAgentActivity:function(){return _nb.reportAgentActivityAuth(_bt);},"
                    + "getCustomInstructions:function(){return _nb.getCustomInstructions(_bt);},"
                    + "setCustomInstructions:function(t){return _nb.setCustomInstructions(_bt,String(t||''));}"
                    + "});"
                    + "try{Object.defineProperty(window,'Android',{value:_api,writable:false,configurable:false});}catch(_e2){window.Android=_api;}"
                    + "window.AndroidBridge=window.Android;"
                    + "}"
                    + "window.__APP_CONFIG__=" + config.toString() + ";"
                    + "window.__AG_ENDPOINTS__=" + endpoints.toString() + ";"
                    + "window.__AG_CSRF__=" + JSONObject.quote(bridge.getCsrfTokenInternal()) + ";"
                    + "window.__AG_LANG__=" + JSONObject.quote(bridge.getAppLanguage()) + ";"
                    + "window.__AG_RESOLVED_LANG__=" + JSONObject.quote(bridge.getResolvedAppLanguage()) + ";"
                    + "window.__AG_HOST_THEME__="
                    + JSONObject.quote(theme != null && theme.mode() == com.agy.theme.ThemeColors.MODE_DARK ? "dark"
                            : (theme != null && theme.mode() == com.agy.theme.ThemeColors.MODE_LIGHT ? "light" : "system")) + ";"
                    + "window.__AG_RESOLVED_THEME__="
                    + JSONObject.quote(theme != null ? theme.getTheme() : "light") + ";"
                    + "window.__agMicCallbacks={};"
                    + "window.__agResolveMicAccess=function(id,st){var fn=window.__agMicCallbacks[id];if(fn){delete window.__agMicCallbacks[id];fn(st);}};"
                    + "window.__agFolderCallbacks={};"
                    + "window.__agResolveFolderPick=function(id,path){var fn=window.__agFolderCallbacks[id];if(fn){delete window.__agFolderCallbacks[id];fn(path);}};"
                    // Registers as the app's own "add-folder" workspace feature (the
                    // same slot the Electron build fills with its native dialog),
                    // backed by the real Android system folder picker instead of the
                    // engine's internal, HOME-rooted directory browser.
                    + "window.__AG_ANDROID_ADD_FOLDER__={id:'add-folder',addWorkspace:function(){"
                    + "return new Promise(function(resolve){try{"
                    + "if(!window.Android||typeof window.Android.openOsFolderPicker!=='function'){resolve(void 0);return;}"
                    + "var id='folder_'+Date.now()+'_'+Math.random().toString(36).slice(2);"
                    + "window.__agFolderCallbacks[id]=function(path){resolve(path?{workspaceUri:path}:void 0);};"
                    + "window.Android.openOsFolderPicker(id);"
                    + "}catch(e){resolve(void 0);}});"
                    + "}};"
                    + "window.desktopMic={"
                    + "getAccessStatus:function(){try{if(window.Android&&typeof window.Android.getMicAccessStatus==='function')return Promise.resolve(window.Android.getMicAccessStatus());}catch(e){}return Promise.resolve('granted');},"
                    + "requestAccess:function(){return new Promise(function(resolve){try{if(window.Android&&typeof window.Android.getMicAccessStatus==='function'){if(window.Android.getMicAccessStatus()==='granted'){resolve('granted');return;}var id='mic_'+Date.now()+'_'+Math.random().toString(36).slice(2);window.__agMicCallbacks[id]=resolve;window.Android.requestMicAccess(id);return;}}catch(e){}resolve('granted');});},"
                    + "openSystemPreferences:function(){try{if(window.Android&&typeof window.Android.openAppSettings==='function')window.Android.openAppSettings();}catch(e){}return Promise.resolve();}"
                    + "};"
                    + "if(navigator.permissions&&typeof navigator.permissions.query==='function'){"
                    + "var _agOrigPermQuery=navigator.permissions.query.bind(navigator.permissions);"
                    + "navigator.permissions.query=function(d){try{if(d&&d.name==='microphone'&&window.Android&&typeof window.Android.getMicAccessStatus==='function'&&window.Android.getMicAccessStatus()==='granted'){return Promise.resolve({state:'granted',onchange:null,addEventListener:function(){},removeEventListener:function(){}});}}catch(e){}return _agOrigPermQuery(d);};"
                    + "}"
                    + "})();</script>"
                    // Standalone Projects panel: a plain-DOM button + modal (not part
                    // of main.js's React tree) that lists/opens/deletes projects via
                    // window.__AG_PROJECTS_API__ (patched into main.js, see
                    // apply_projects_api_patch in web/patch_main.py). Kept outside
                    // React entirely so it can't destabilize the live sidebar render.
                    + "<script>(function(){"
                    + "function ready(fn){if(document.body)fn();else document.addEventListener('DOMContentLoaded',fn);}"
                    + "ready(function(){"
                    + "if(window.__agProjectsPanelInit)return;window.__agProjectsPanelInit=!0;"
                    + "function isDark(){try{if(window.__AG_RESOLVED_THEME__)return window.__AG_RESOLVED_THEME__==='dark';}catch(e){}"
                    + "return !!(window.matchMedia&&window.matchMedia('(prefers-color-scheme: dark)').matches);}"
                    + "function bg(){return isDark()?'#1e1f22':'#ffffff';}"
                    + "function fg(){return isDark()?'#e8e8e8':'#1a1a1a';}"
                    + "function muted(){return isDark()?'#9a9a9a':'#666666';}"
                    + "function border(){return isDark()?'#3a3b3e':'#dddddd';}"
                    + "var danger='#d93025';"
                    + "var btn=document.createElement('button');"
                    + "btn.setAttribute('aria-label','Projects');btn.title='Projects';"
                    + "btn.innerHTML='<svg width=\"20\" height=\"20\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z\"></path></svg>';"
                    + "btn.style.cssText='position:fixed;right:12px;bottom:calc(12px + env(safe-area-inset-bottom,0px));width:44px;height:44px;border-radius:50%;border:1px solid '+border()+';background:'+bg()+';color:'+fg()+';display:flex;align-items:center;justify-content:center;z-index:999998;box-shadow:0 2px 8px rgba(0,0,0,0.25);cursor:pointer;padding:0;';"
                    + "document.body.appendChild(btn);"
                    + "var overlay=null,listEl=null,unsub=null;"
                    + "function onKeydown(e){if(e.key==='Escape')closePanel();}"
                    + "function closePanel(){if(unsub){try{unsub();}catch(e){}unsub=null;}"
                    + "if(overlay&&overlay.parentNode)overlay.parentNode.removeChild(overlay);overlay=null;"
                    + "document.removeEventListener('keydown',onKeydown,!0);btn.focus();}"
                    + "function openProject(id){try{var url=new URL(window.location.href);"
                    + "if(id)url.searchParams.set('project',id);else url.searchParams.delete('project');"
                    + "window.history.pushState(null,'',url.toString());window.dispatchEvent(new PopStateEvent('popstate'));}catch(e){}"
                    + "closePanel();}"
                    + "function deleteProject(id,name){"
                    + "if(!window.confirm('Delete project \"'+(name||'')+'\"? This cannot be undone.'))return;"
                    + "var api=window.__AG_PROJECTS_API__;if(!api){window.alert('Projects service is not ready yet.');return;}"
                    + "Promise.resolve(api.deleteProject(id)).then(function(){renderList();},function(err){"
                    + "window.alert('Failed to delete project: '+(err&&err.message?err.message:err));});}"
                    + "function folderPath(p){try{var r=p.projectResources&&p.projectResources.resources&&p.projectResources.resources[0];"
                    + "var uri=r&&r.folderUri;if(!uri)return '';return decodeURIComponent(uri.replace('file://',''));}catch(e){return '';}}"
                    + "function createNewProject(){"
                    + "if(!window.Android||typeof window.Android.openOsFolderPicker!=='function'){window.alert('Folder picker is not available.');return;}"
                    + "var api=window.__AG_PROJECTS_API__;if(!api){window.alert('Projects service is not ready yet.');return;}"
                    + "var id='projnew_'+Date.now()+'_'+Math.random().toString(36).slice(2);"
                    + "window.__agFolderCallbacks=window.__agFolderCallbacks||{};"
                    + "window.__agFolderCallbacks[id]=function(path){if(!path)return;"
                    + "var base=(path.split('/').filter(function(s){return s;}).pop())||'New Project';"
                    + "var name=window.prompt('Project name:',base);if(!name)return;"
                    + "var uri='file://'+path.split('/').map(encodeURIComponent).join('/');"
                    + "Promise.resolve(api.createProject(name,uri)).then(function(){renderList();},function(err){"
                    + "window.alert('Failed to create project: '+(err&&err.message?err.message:err));});};"
                    + "window.Android.openOsFolderPicker(id);}"
                    + "function renderList(){if(!listEl)return;listEl.innerHTML='';"
                    + "var api=window.__AG_PROJECTS_API__;var projects=api?api.getProjects():[];"
                    + "if(!projects.length){var empty=document.createElement('div');empty.textContent='No projects yet.';"
                    + "empty.style.cssText='padding:16px;color:'+muted()+';text-align:center;';listEl.appendChild(empty);return;}"
                    + "projects.forEach(function(p){"
                    + "var row=document.createElement('div');"
                    + "row.style.cssText='display:flex;align-items:center;gap:8px;padding:10px 12px;border-bottom:1px solid '+border()+';';"
                    + "var info=document.createElement('div');info.style.cssText='flex:1;min-width:0;';"
                    + "var nameEl=document.createElement('div');nameEl.textContent=p.name||'(untitled)';"
                    + "nameEl.style.cssText='font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;';"
                    + "var pathEl=document.createElement('div');pathEl.textContent=folderPath(p);"
                    + "pathEl.style.cssText='font-size:12px;color:'+muted()+';overflow:hidden;text-overflow:ellipsis;white-space:nowrap;';"
                    + "info.appendChild(nameEl);info.appendChild(pathEl);"
                    + "var openBtn=document.createElement('button');openBtn.textContent='Open';"
                    + "openBtn.setAttribute('aria-label','Open '+(p.name||'project'));"
                    + "openBtn.style.cssText='min-width:44px;min-height:36px;padding:0 12px;border-radius:6px;border:1px solid '+border()+';background:transparent;color:'+fg()+';cursor:pointer;';"
                    + "openBtn.onclick=function(){openProject(p.id);};"
                    + "var delBtn=document.createElement('button');delBtn.textContent='Delete';"
                    + "delBtn.setAttribute('aria-label','Delete '+(p.name||'project'));"
                    + "delBtn.style.cssText='min-width:44px;min-height:36px;padding:0 12px;border-radius:6px;border:1px solid '+danger+';background:transparent;color:'+danger+';cursor:pointer;';"
                    + "delBtn.onclick=function(){deleteProject(p.id,p.name);};"
                    + "row.appendChild(info);row.appendChild(openBtn);row.appendChild(delBtn);listEl.appendChild(row);});}"
                    + "function openPanel(){if(overlay)return;"
                    + "overlay=document.createElement('div');overlay.setAttribute('role','presentation');"
                    + "overlay.style.cssText='position:fixed;inset:0;background:rgba(0,0,0,0.5);z-index:999999;display:flex;align-items:center;justify-content:center;padding:16px;';"
                    + "overlay.onclick=function(e){if(e.target===overlay)closePanel();};"
                    + "var panel=document.createElement('div');panel.setAttribute('role','dialog');panel.setAttribute('aria-modal','true');panel.setAttribute('aria-label','Projects');"
                    + "panel.style.cssText='background:'+bg()+';color:'+fg()+';border-radius:12px;max-width:480px;width:100%;max-height:80vh;display:flex;flex-direction:column;overflow:hidden;box-shadow:0 8px 32px rgba(0,0,0,0.4);';"
                    + "var header=document.createElement('div');"
                    + "header.style.cssText='display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid '+border()+';';"
                    + "var title=document.createElement('div');title.textContent='Projects';title.style.cssText='font-weight:700;font-size:16px;';"
                    + "var headerActions=document.createElement('div');headerActions.style.cssText='display:flex;align-items:center;gap:8px;';"
                    + "var newBtn=document.createElement('button');newBtn.textContent='+ New';newBtn.setAttribute('aria-label','Create new project');"
                    + "newBtn.style.cssText='min-width:44px;min-height:36px;padding:0 12px;border-radius:6px;border:1px solid '+border()+';background:transparent;color:'+fg()+';cursor:pointer;';"
                    + "newBtn.onclick=createNewProject;"
                    + "var closeBtn=document.createElement('button');closeBtn.textContent='Close';closeBtn.setAttribute('aria-label','Close projects panel');"
                    + "closeBtn.style.cssText='min-width:44px;min-height:36px;padding:0 12px;border-radius:6px;border:1px solid '+border()+';background:transparent;color:'+fg()+';cursor:pointer;';"
                    + "closeBtn.onclick=closePanel;headerActions.appendChild(newBtn);headerActions.appendChild(closeBtn);"
                    + "header.appendChild(title);header.appendChild(headerActions);"
                    + "listEl=document.createElement('div');listEl.style.cssText='overflow-y:auto;flex:1;';"
                    + "panel.appendChild(header);panel.appendChild(listEl);overlay.appendChild(panel);document.body.appendChild(overlay);"
                    + "renderList();"
                    + "var api=window.__AG_PROJECTS_API__;if(api&&api.onChange){try{unsub=api.onChange(renderList);}catch(e){}}"
                    + "document.addEventListener('keydown',onKeydown,!0);closeBtn.focus();}"
                    + "btn.onclick=openPanel;"
                    + "});"
                    + "})();</script>"
                    // Signals first paint back to native (AndroidBridge.onUiReady)
                    // so the splash is dismissed on real content, not a timer.
                    + "<script src=\"" + READY_SCRIPT + "\"></script>";
        } catch (Exception e) {
            Log.w(TAG, "config injection failed", e);
            return html;
        }
        int head = html.indexOf("<head>");
        if (head >= 0) {
            int at = head + "<head>".length();
            return html.substring(0, at) + "\n" + boot + html.substring(at);
        }
        return boot + html;
    }
}
