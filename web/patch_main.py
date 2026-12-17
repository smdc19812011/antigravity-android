#!/usr/bin/env python3
"""
web/patch_main.py - Dynamic patcher for web/main.js (Antigravity v2.41.1 Android UI).

Applies:
1. Android Bridge theme sync hooks (window.Android.getTheme / setTheme / setThemeByUser).
2. Original PC AuxPane v2 redesign (Search tabs/files/plugins/subagents/artifacts/tasks)
   and the header Overview floating popover button ([📄] $ae -> OverviewToggleIconButton) on Mobile & Desktop.
3. Original PC Customizations (Smart Marketplace V3 | Installed + v2.41.1 +Add menu), Automations, and Application Tab inside Settings (⚙️).
4. Voice Mode, Microphone, Permissions Selector badge, Orchestrator Model Selection, /sdcard default path, and touch/menu fixes.
5. Global Root ErrorBoundary (__AgRootEB) above SettingsModal & Router.
6. Android host sandbox capability check (qMa()) so Android WebView never masquerades as desktop Linux with user namespaces.
7. Lexical composer Arabic/RTL BiDi isolation (agy-lexical-composer).
8. Gemini API Key (BYOK) in Settings -> Models + native Android relaunchApp().
9. Official plugin OAuth flow (listPluginAuthProviders, local loopback redirect, window.Android.openUrl) and PDF.js error unmask.
"""

import os
import sys


def must_replace(content, old, new, label):
    cnt = content.count(old)
    if cnt != 1:
        raise RuntimeError(f"[web-patch-2.41.1] expected count=1 for {label}, got {cnt}")
    print(f"  [OK] {label}")
    return content.replace(old, new, 1)


LOADER_INIT_V3 = (
    'typeof window!=="undefined"&&!window.__agMpSmartV3&&(window.__agMpSmartV3=!0,window.__agLoadMarketplaceCatalog=()=>{'
    'if(window.__agMpCatalog)return Promise.resolve(window.__agMpCatalog);'
    'if(window.__agMpCatalogPromise)return window.__agMpCatalogPromise;'
    'window.__agMpCatalogPromise=(async()=>{'
    'var base={featured:[],search:{customizations:[],groups:[]},details:{}};'
    'try{var r=await fetch("/marketplace_catalog.json");if(r.ok)base=await r.json()}catch(_e){}'
    'try{var ac=typeof AbortController!=="undefined"?new AbortController:null,tid=ac?setTimeout(()=>ac.abort(),3500):null,'
    'r2=await fetch("https://raw.githubusercontent.com/Yhoanes/antigravity-android-plugins/main/catalog.json",ac?{signal:ac.signal}:void 0);'
    'tid&&clearTimeout(tid);'
    'if(r2.ok){var rem=await r2.json();if(rem&&typeof rem==="object"){'
    'var rc=(rem.search&&rem.search.customizations)||[],bc=(base.search&&base.search.customizations)||[],rIds=new Set(rc.map(x=>x.id)),'
    'mc=rc.map(x=>Object.assign({_androidNative:!0},x)).concat(bc.filter(x=>!rIds.has(x.id))),'
    'rg2=(rem.search&&rem.search.groups)||[],bg=(base.search&&base.search.groups)||[],rgIds=new Set(rg2.map(x=>x.id)),'
    'mg=rg2.concat(bg.filter(x=>!rgIds.has(x.id))),'
    'bf=(base.featured||[]).filter(x=>x.id!=="android-featured-hero");'
    'base={schema:1,featured:bf,search:{customizations:mc,groups:mg},details:Object.assign({},base.details||{},rem.details||{})}'
    '}}}catch(_e2){}'
    'window.__agMpCatalog=base;return base})();'
    'return window.__agMpCatalogPromise})'
)

NEW_MP_BLOCK_V3 = (
    'searchMarketplace:async v=>{' + LOADER_INIT_V3 + ';'
    'var _SMR=kia.file.messages.find(m=>m.name==="SearchMarketplaceResponse"),'
    '_q=(v.query??"").trim().toLowerCase(),_gid=v.groupId??"",_pt=v.pageToken??"";'
    'var [_cat,_sr]=await Promise.all([window.__agLoadMarketplaceCatalog().catch(()=>null),_gid==="built-for-android"?Promise.resolve(null):g(x=>x.searchMarketplace(Ac(kia,{query:v.query??"",groupId:_gid,pageToken:_pt}))).catch(()=>null)]);'
    'try{var _allCat=(_cat&&_cat.search&&_cat.search.customizations)||[],_allGrps=(_cat&&_cat.search&&_cat.search.groups)||[],_hasLive=!!(_sr&&_sr.customizations&&_sr.customizations.length>0);'
    'if(_pt&&_hasLive){var _natRaw=_allCat.filter(x=>x._androidNative);if(_natRaw.length>0){var _natMsg=Uf(_SMR,{customizations:_natRaw,groups:[]},{ignoreUnknownFields:!0}),_nm=new Map((_natMsg.customizations||[]).map(x=>[x.id,x]));_sr.customizations=_sr.customizations.map(x=>_nm.get(x.id)||x)}return _sr}'
    'var _srcItems=_hasLive?_allCat.filter(x=>x._androidNative):_allCat,_srcGrps=_hasLive?_allGrps.filter(x=>x.id==="built-for-android"||x._androidNative):_allGrps;'
    'if(_gid){var _g=_allGrps.find(x=>x.id===_gid);_srcItems=_g?_srcItems.filter(x=>_g.memberIds&&_g.memberIds.includes(x.id)):[]}'
    'if(_q){_srcItems=_srcItems.filter(x=>(x.displayName||"").toLowerCase().includes(_q)||(x.id||"").toLowerCase().includes(_q)||(x.description||"").toLowerCase().includes(_q))}'
    'var _localMsg=Uf(_SMR,{customizations:_srcItems,groups:_q||_gid?[]:_srcGrps},{ignoreUnknownFields:!0});'
    'if(_hasLive){var _fullNatMsg=Uf(_SMR,{customizations:_allCat.filter(x=>x._androidNative),groups:[]},{ignoreUnknownFields:!0}),_natById=new Map((_fullNatMsg.customizations||[]).map(x=>[x.id,x])),_seen=new Set((_localMsg.customizations||[]).map(x=>x.id)),_merged=(_localMsg.customizations||[]).slice();'
    'for(var _it of _sr.customizations){var _rep=_natById.get(_it.id)||_it;if(!_seen.has(_rep.id)){_seen.add(_rep.id);_merged.push(_rep)}}'
    'var _gSeen=new Set((_localMsg.groups||[]).map(x=>x.id)),_mGrps=_q||_gid?[]:(_localMsg.groups||[]).slice();'
    'if(!_q&&!_gid&&_sr.groups){for(var _gp of _sr.groups){if(!_gSeen.has(_gp.id)){_gSeen.add(_gp.id);_mGrps.push(_gp)}}}'
    '_localMsg.customizations=_merged;_localMsg.groups=_mGrps;_localMsg.nextPageToken=_sr.nextPageToken||""}'
    'return _localMsg}catch(_e2){return _sr||Uf(_SMR,{customizations:[],groups:[]},{ignoreUnknownFields:!0})}},'
    'getMarketplaceCustomization:async v=>{' + LOADER_INIT_V3 + ';'
    'var _GCR=pia.file.messages.find(m=>m.name==="GetMarketplaceCustomizationResponse"),'
    '_cat=await window.__agLoadMarketplaceCatalog().catch(()=>null),_localItem=((_cat&&_cat.search&&_cat.search.customizations)||[]).find(x=>x.id===v.id),_localDet=(_cat&&_cat.details&&_cat.details[v.id])||(_localItem?{customization:_localItem}:null);'
    'if((_localItem&&_localItem._androidNative)||(_localDet&&_localDet.customization&&_localDet.customization._androidNative)){return Uf(_GCR,_localDet,{ignoreUnknownFields:!0})}'
    'try{var _gr=await g(x=>x.getMarketplaceCustomization(Ac(pia,{id:v.id,includePreview:v.includePreview??!1})));if(_gr&&_gr.customization)return _gr}catch(_e){}'
    'return Uf(_GCR,_localDet||{},{ignoreUnknownFields:!0})},'
    'getMarketplaceBundles:async v=>{var _GBR=jia.file.messages.find(m=>m.name==="GetMarketplaceBundlesResponse");try{return await g(x=>x.getMarketplaceBundles(Ac(jia,{ids:v.ids??[]})))}catch(_e){return Uf(_GBR,{bundles:[],customizations:[]},{ignoreUnknownFields:!0})}},'
    'getMarketplaceFeatured:async()=>{' + LOADER_INIT_V3 + ';'
    'var _GFR=lia.file.messages.find(m=>m.name==="GetMarketplaceFeaturedResponse");'
    'try{var _fr=await g(v=>v.getMarketplaceFeatured(Ac(lia,{})));if(_fr&&_fr.featured&&_fr.featured.length>0)return _fr}catch(_e){}'
    'try{var _cat=await window.__agLoadMarketplaceCatalog();return Uf(_GFR,{featured:((_cat&&_cat.featured)||[]).filter(x=>x.id!=="android-featured-hero"),customizations:(_cat&&_cat.search&&_cat.search.customizations)||[]},{ignoreUnknownFields:!0})}catch(_e2){return Uf(_GFR,{featured:[],customizations:[]},{ignoreUnknownFields:!0})}},'
    'getOnboardingPersonas:async()=>g(v=>v.getOnboardingPersonas(Ac(mia,{}))),'
    'detectExternalAgentMigrations:async()=>g(v=>v.detectExternalAgentMigrations(Ac(nia,{}))),'
    'importExternalAgentMigrations:async v=>g(x=>x.importExternalAgentMigrations(Ac(oia,{selectedItemIds:v.selectedItemIds,selectedSessionIds:v.selectedSessionIds}))),'
    'installCustomization:async v=>{' + LOADER_INIT_V3 + ';'
    'var _ICR=qia.file.messages.find(m=>m.name==="InstallCustomizationResponse"),'
    '_cat=await window.__agLoadMarketplaceCatalog().catch(()=>null),_c=((_cat&&_cat.search&&_cat.search.customizations)||[]).find(x=>x.id===v.id),_pname=(v.id||"").split("/").pop(),_url=(_c&&_c.source&&_c.source.archive&&_c.source.archive.url)||"",_mp=(_c&&_c.marketplace)||"antigravity-plugins-official",_ver=(_c&&_c.version)||"1.0.0",_isNat=!!(_c&&_c._androidNative)||["agy-video-studio","agy-office-studio","agy-device-hub","craft-anything","chrome-devtools-plugin","android-cli-plugin","science"].includes(_pname);'
    'if(_isNat&&window.Android&&window.Android.installMarketplacePlugin){try{var _njr=JSON.parse(window.Android.installMarketplacePlugin(_pname,_url,v.id,_mp,_ver));await new Promise(r=>setTimeout(r,350));return Uf(_ICR,_njr,{ignoreUnknownFields:!0})}catch(_ne){}}'
    'try{var _ir=await g(x=>x.installCustomization(Ac(qia,{id:v.id,bundleId:v.bundleId})));if(_ir&&_ir.success){try{window.Android&&window.Android.postProcessInstalledPlugin&&window.Android.postProcessInstalledPlugin(_pname)}catch(_pe){}return _ir}}catch(_e){}'
    'try{if(window.Android&&window.Android.installMarketplacePlugin){var _jr=JSON.parse(window.Android.installMarketplacePlugin(_pname,_url,v.id,_mp,_ver));await new Promise(r=>setTimeout(r,350));return Uf(_ICR,_jr,{ignoreUnknownFields:!0})}}catch(_e2){return Uf(_ICR,{success:!1,message:String(_e2)},{ignoreUnknownFields:!0})}'
    'return Uf(_ICR,{success:!1,message:"Marketplace install unavailable"},{ignoreUnknownFields:!0})},'
)


def apply_application_tab_patch(content):
    content = must_replace(
        content,
        'Shortcuts:d$,App:{feature:{visible:!1},applyFirst:[{runtimeGating:{host:[fj.Electron,fj.Web.Desktop.RemoteControl,fj.Web.Mobile.RemoteControl]},feature:{visible:!0}}],important:[c$]}}',
        'Shortcuts:d$,App:{feature:{visible:!0}}}',
        "App_visible_feature",
    )
    content = must_replace(
        content,
        'k2e={App:{feature:{visible:!1}}}',
        'k2e={App:{feature:{visible:!0}}}',
        "k2e_App_visible",
    )
    content = must_replace(
        content,
        'return H.createElement(aU,{title:k,description:c},H.createElement(BU,{screen:"App"})',
        'return H.createElement(aU,{title:k,description:c},H.createElement("div",{id:"agy-application-settings-anchor",className:"flex flex-col gap-8 w-full"}),H.createElement(BU,{screen:"App"})',
        "application_settings_anchor",
    )
    content = must_replace(
        content,
        'var $Bc=({title:a})=>{var b=Jd().core.notificationService,c=(0,H.useCallback)(async()=>{var k=e,l=e;try{l(await k(b.openPreferences()))}finally{k()}},[b])',
        'var $Bc=({title:a})=>{var b=Jd().core.notificationService,c=(0,H.useCallback)(async()=>{try{if(window.Android&&typeof window.Android.openAppSettings==="function"){window.Android.openAppSettings();return}}catch(_e){}var k=e,l=e;try{l(await k(b.openPreferences()))}finally{k()}},[b])',
        "app_notifications_android_settings",
    )
    return content


def apply_android_sandbox_capability_patch(content):
    return must_replace(
        content,
        "qMa=()=>oqa()?!1:os()||nMa()||pMa()",
        'qMa=()=>oqa()||typeof window!=="undefined"&&window.Android||typeof navigator!=="undefined"&&navigator.userAgent.toLowerCase().includes("android")?!1:os()||nMa()||pMa()',
        "qMa_android_sandbox_unsupported",
    )


def apply_lexical_composer_bidi_patch(content):
    return must_replace(
        content,
        "[&_p]:[unicode-bidi:plaintext] [&_li]:[unicode-bidi:plaintext]",
        "agy-lexical-composer",
        "lexical_composer_bidi_isolate",
    )


def apply_custom_models_unlock_patch(content):
    """Unlock the native custom-model ("Add Model") UI.

    Upstream gates custom models to Linux desktop ("Custom models are only
    supported on Linux machines."), driven by the model-selector context value
    `supportsCustomModels`. Forcing it true exposes the native Add/Edit Model
    flow on Android, so users can add OpenAI-compatible / custom providers
    (base URL + key) in both the standard and region-bypass editions. This only
    surfaces the upstream feature; it does not add a model shim of our own.

    Idempotent: safe to call on a fresh or already-patched bundle.
    """
    old = "E=a.supportsCustomModels??!1"
    new = "E=!0"
    if new in content and old not in content:
        return content  # already unlocked
    if content.count(old) == 1:
        print("  [OK] custom_models_unlock")
        return content.replace(old, new, 1)
    return content


def apply_appearance_anchor_patch(content):
    """Inject a mount anchor into Settings -> Appearance.

    Mirrors the Application-tab anchor: an empty <div id="agy-appearance-
    settings-anchor"> placed before the native Appearance screen, so the web
    bridge can mount the Color Theme picker under Appearance (next to the
    native Theme/light-dark control) rather than under Application.

    Idempotent: safe to call on a fresh or already-patched bundle.
    """
    old = 'return H.createElement(aU,{title:g,description:h},H.createElement(BU,{screen:"Appearance"})'
    new = ('return H.createElement(aU,{title:g,description:h},'
           'H.createElement("div",{id:"agy-appearance-settings-anchor",className:"flex flex-col gap-8 w-full"}),'
           'H.createElement(BU,{screen:"Appearance"})')
    if "agy-appearance-settings-anchor" in content:
        return content  # already injected
    if content.count(old) == 1:
        print("  [OK] appearance_settings_anchor")
        return content.replace(old, new, 1)
    return content


def apply_android_folder_picker_patch(content):
    """Make "New Project" use the real Android system folder picker.

    Upstream only wires a native "Browse..." folder dialog into the
    `addWorkspaceFeatures` list (the `"add-folder"` entry) on Electron
    (`runtimeGating:{host:[Gj.Electron]}`); every other host falls back to
    the engine's own internal directory browser, which is rooted at the
    app's private HOME and can't reach user-visible storage (Documents,
    Download, ...) even once legacy storage access is granted, because that
    browser also drops symlinks from its listing.

    AppHtmlInjector.java defines `window.__AG_ANDROID_ADD_FOLDER__` (backed
    by the real Storage Access Framework picker) before this bundle runs.
    This patch prepends it to the app's own base `addWorkspaceFeatures` list,
    so `.find(x=>x.id==="add-folder")` picks it up exactly the way the
    Electron build's native dialog is picked up -- no internal browser logic
    is touched.

    Idempotent: safe to call on a fresh or already-patched bundle.
    """
    old = "addWorkspaceFeatures:{feature:b??[]"
    new = (
        "addWorkspaceFeatures:{feature:"
        "(typeof window!==\"undefined\"&&window.__AG_ANDROID_ADD_FOLDER__?"
        "[window.__AG_ANDROID_ADD_FOLDER__].concat(Array.isArray(b)?"
        "b.filter(function(x){return x&&x.id!==\"add-folder\"}):[]):b)??[]"
    )
    if new in content:
        return content  # already patched
    if content.count(old) == 1:
        print("  [OK] android_folder_picker")
        return content.replace(old, new, 1)
    return content


def apply_projects_api_patch(content):
    """Expose a minimal window.__AG_PROJECTS_API__ bridge for the Projects panel.

    The real list/create/delete machinery already lives on the app's own
    project-management service instance (list via the reactive
    `projectsStateProvider`, create/delete via the real `createProject` /
    `deleteProject` RPCs) -- this just stashes a handle to it on `window`
    right where the instance is constructed, so a plain, separately-authored
    bridge script (see AppHtmlInjector.java) can read/drive it without
    reimplementing any RPC/protobuf serialization of its own.

    Idempotent: safe to call on a fresh or already-patched bundle.
    """
    old = (
        "let na=new Jve(v.lsClient,x,W.features.projectManagementOptions);"
        "z.projectManagementService=na;"
    )
    new = (
        old
        + "window.__AG_PROJECTS_API__={"
        + "getProjects:function(){try{return (na.projectsStateProvider.getState()||[])"
        + ".filter(function(x){return x&&x.project&&!x.isPlaceholder&&x.project.id!=='outside-of-project'})"
        + ".map(function(x){return x.project})}catch(_e){return []}},"
        + "deleteProject:function(id){return na.deleteProject(id)},"
        # v2.40's Workbench UI restructured the project-creation message schema
        # (no more Dc(sf,{...folderUri...}) shape this used to build by hand);
        # fall back to the native "+ New Project" flow until re-derived.
        + "createProject:function(name,folderUri){"
        + "return Promise.reject(new Error('createProject via custom bridge not yet supported on this build; use the native New Project button'))},"
        + "onChange:function(fn){try{return na.onDidAnyProjectChange(fn)}catch(_e){return function(){}}}"
        + "};"
    )
    if "__AG_PROJECTS_API__" in content:
        return content  # already patched
    if content.count(old) == 1:
        print("  [OK] projects_api_bridge")
        return content.replace(old, new, 1)
    return content


def apply_gemini_api_key_patch(content):
    content = must_replace(
        content,
        'geminiApiKeys:{feature:{enabled:!1},\napplyAll:[{runtimeGating:{host:[fj.Electron]},feature:{enabled:!0}}],important:[{runtimeGating:{customFlag:"cli-hosted-session"},feature:null}]}',
        'geminiApiKeys:{feature:{enabled:!0},important:[{runtimeGating:{customFlag:"cli-hosted-session"},feature:null}]}',
        "geminiApiKeys_enabled",
    )
    content = must_replace(
        content,
        'function NFc({isActive:a,flushDraftRef:b}){var c=vn(),d=OB(),{logEvent:f}=xJ(),g=uJ().product.nameShort,h=pk().get("electronNativeFeature")?.relaunchApp,',
        'function NFc({isActive:a,flushDraftRef:b}){var c=vn(),d=OB(),{logEvent:f}=xJ(),g=uJ().product.nameShort,h=pk().get("electronNativeFeature")?.relaunchApp??(typeof window!=="undefined"&&window.Android&&typeof window.Android.relaunchApp==="function"?()=>Promise.resolve(window.Android.relaunchApp()):void 0),',
        "NFc_android_relaunchApp",
    )
    return content


def apply_plugin_oauth_and_pdf_patch(content):
    content = must_replace(
        content,
        'function B2e(a){nm(window,a,"_blank","noopener,noreferrer")}',
        'function B2e(a){try{if(typeof a==="string"&&/^https?:\\/\\//i.test(a)&&typeof window!=="undefined"&&window.Android&&typeof window.Android.openUrl==="function"){window.Android.openUrl(a);return}}catch(_e){}nm(window,a,"_blank","noopener,noreferrer")}',
        "B2e_android_openUrl",
    )
    content = must_replace(
        content,
        'function ro(a){typeof window!=="undefined"&&nm(window,a,"_blank","noopener,noreferrer")}',
        'function ro(a){if(typeof window!=="undefined"){try{if(typeof a==="string"&&/^https?:\\/\\//i.test(a)&&window.Android&&typeof window.Android.openUrl==="function"){window.Android.openUrl(a);return}}catch(_e){}nm(window,a,"_blank","noopener,noreferrer")}}',
        "ro_android_openUrl",
    )
    content = must_replace(
        content,
        'function xNc(a){a=a?.host;return a!==void 0&&(gj(fj.Web,a)||gj(fj.Extension.Cider,a))?2:1}',
        'function xNc(a){if(typeof window!=="undefined"&&window.Android)return 1;a=a?.host;return a!==void 0&&(gj(fj.Web,a)||gj(fj.Extension.Cider,a))?2:1}',
        "xNc_android_local_oauth_redirect",
    )
    content = must_replace(
        content,
        "function wXe({viewerRef:a,state:b,defaultFitMode:c,documentKey:d,setActiveFitMode:f,setIsInitialFitPending:g}){var h=(0,H.useRef)(null);(0,H.useEffect)(()=>{var k=",
        "function wXe({viewerRef:a,state:b,defaultFitMode:c,documentKey:d,setActiveFitMode:f,setIsInitialFitPending:g}){var h=(0,H.useRef)(null);(0,H.useEffect)(()=>{if(b?.error){g(!1);return}var k=",
        "wXe_pdf_error_unmask",
    )
    return content


def patch_main(file_path):
    if not os.path.isfile(file_path):
        print(f"[web-patch-2.41.1] file not found: {file_path}", file=sys.stderr)
        return False

    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Android WebView can keep DOM focus after its activity has gone to the background.
    notification_gate = 'else if(typeof document==="undefined"||!document.hasFocus()){try{var g=new Notification(a.title'
    visibility_gate = notification_gate.replace(
        "||!document.hasFocus()", '||document.visibilityState==="hidden"||!document.hasFocus()'
    )
    if visibility_gate not in content:
        content = must_replace(content, notification_gate, visibility_gate, "notification_visibility")
        with open(file_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)

    if (
        "Android.getTheme" in content
        and "__agMpSmartV3" in content
        and "__AgRootEB" in content
        and "agy-application-settings-anchor" in content
        and "H.createElement($ae,null),r!==void 0" in content
        and 'userAgent.toLowerCase().includes("android")?!1:os()' in content
        and 'case "Automations":return H.createElement(que,null);' in content
        and 'H.createElement("div",{style:{display:c==="Automations"?"block":"none",paddingRight:"2.5rem"}},H.createElement(que,null))' in content
        and "agy-lexical-composer" in content
        and 'geminiApiKeys:{feature:{enabled:!0}' in content
        and "window.Android.relaunchApp" in content
        and "window.Android.openUrl" in content
        and "if(b?.error){g(!1);return}" in content
    ):
        patched = apply_custom_models_unlock_patch(content)
        patched = apply_appearance_anchor_patch(patched)
        patched = apply_android_folder_picker_patch(patched)
        patched = apply_projects_api_patch(patched)
        if patched != content:
            with open(file_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(patched)
            print("[web-patch-2.41.2] main.js already patched; applied custom-models unlock + appearance anchor + folder picker + projects API bridge")
        else:
            print("[web-patch-2.41.2] main.js already patched (v2.41.1 Android UI + Application Tab + Smart Marketplace V3 + RootEB + OAuth/PDF)")
        return True

    # 1a. Y_() system theme resolver via window.Android.getTheme()
    content = must_replace(
        content,
        'function Y_(){return typeof window!=="undefined"&&window.matchMedia?window.matchMedia("(prefers-color-scheme: dark)").matches:!1}',
        'function Y_(){try{if(typeof window!=="undefined"&&window.Android&&typeof window.Android.getTheme==="function"){var _t=window.Android.getTheme();if(_t==="dark")return!0;if(_t==="light")return!1}if(typeof window!=="undefined"&&window.__AG_RESOLVED_THEME__){if(window.__AG_RESOLVED_THEME__==="dark")return!0;if(window.__AG_RESOLVED_THEME__==="light")return!1}}catch(_e){}return typeof window!=="undefined"&&window.matchMedia?window.matchMedia("(prefers-color-scheme: dark)").matches:!1}',
        "Y__system_theme",
    )

    # 1b. tQe(a) hostTheme=system resolver + unconditional startup call
    content = must_replace(
        content,
        'function tQe(a){if(typeof window!=="undefined"){var b=(new URLSearchParams(window.location.search)).get("hostTheme");b!=="dark"&&b!=="light"||Oi.setState(b);',
        'function tQe(a){if(typeof window!=="undefined"){var b=(new URLSearchParams(window.location.search)).get("hostTheme");b==="system"&&(b=typeof window!=="undefined"&&window.Android&&window.Android.getTheme?window.Android.getTheme():(typeof window!=="undefined"?window.__AG_RESOLVED_THEME__:void 0));b!=="dark"&&b!=="light"||Oi.setState(b);',
        "tQe_hostTheme",
    )
    content = must_replace(
        content,
        "f&&tQe(g?.router);",
        "tQe(g?.router);",
        "tQe_startup_call",
    )

    # 1c. Theme sync (window.Android.setTheme, __agOnSystemThemeChanged, setThemeByUser)
    content = must_replace(
        content,
        'C=F=>{m.setState(F);F=Z_({hostTheme:b?Oi.getState():void 0,themeMode:F});var J=v.getState();J=F===2?J.light:J.dark;var L=$_(F);D=!0;try{S_(L,J,F,b)}finally{D=!1}l.setState(L);A(L)}',
        'C=F=>{m.setState(F);var _origF=F;F=Z_({hostTheme:b?Oi.getState():void 0,themeMode:F});var J=v.getState();J=F===2?J.light:J.dark;var L=$_(F);D=!0;try{S_(L,J,F,b)}finally{D=!1}l.setState(L);try{var _m=L.uiTheme==="vs-dark"?"dark":"light",_thm=b||_origF!==1?_m:"system";window.__agSelectedTheme=_thm;window.Android&&window.Android.setTheme&&window.Android.setTheme(_thm)}catch(_e){}A(L)}',
        "theme_setTheme",
    )
    content = must_replace(
        content,
        ':window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change",\n()=>{m.getState()===1&&C(1)});',
        ':(c=()=>{if(c._updating)return;c._updating=!0;try{var _cur=window.Android&&window.Android.getTheme?window.Android.getTheme():window.__AG_RESOLVED_THEME__;if((_cur==="dark"||_cur==="light")&&Oi.getState()!==_cur)Oi.setState(_cur)}catch(_e){}try{m.getState()===1&&C(1)}catch(_e){}try{typeof window!=="undefined"&&window.dispatchEvent(typeof CustomEvent==="function"?new CustomEvent("__ag_theme_change"):new Event("__ag_theme_change"))}catch(_e){}c._updating=!1},c._updating=!1,window.__agOnSystemThemeChanged=c,Oi.onDidChange(()=>{c._updating||c()}),window.matchMedia&&window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change",c));',
        "theme_system_listener",
    )
    content = must_replace(
        content,
        "pushUpdate:F=>{switch(F){case 2:F=2;break;case 3:F=1;break;case 1:F=3;break;default:F=1}iQe(a,F)}",
        'pushUpdate:F=>{var _orig=F;switch(F){case 2:F=2;break;case 3:F=1;break;case 1:F=3;break;default:F=1}iQe(a,F);C(_orig);try{var _um=_orig===2?"light":(_orig===3?"dark":"system");window.Android&&window.Android.setThemeByUser&&window.Android.setThemeByUser(_um)}catch(_e){}}',
        "theme_pushUpdate",
    )

    # 2. AuxPane v2 redesign + Overview [📄] popover button ($ae) on Mobile & Desktop
    content = must_replace(
        content,
        'auxPaneComponent:{feature:{overviewPanelMode:"outputs"}}',
        'auxPaneComponent:{feature:{overviewPanelMode:"full",redesignEnabled:!0}}',
        "auxPane_outputs_to_full",
    )
    content = must_replace(
        content,
        'H.createElement(M5,{cascadeId:a}),r!==void 0&&(r.kind!=="customView"||t.length>\n0)&&H.createElement(eX,{iconName:"dock_to_bottom",onClick:()=>{A()},"aria-label":F,dataTestId:"mobile-toggle-aux-sidebar",size:"icon-touch",showAttentionDot:q})',
        'H.createElement(M5,{cascadeId:a}),H.createElement($ae,null),r!==void 0&&(r.kind!=="customView"||t.length>\n0)&&H.createElement(eX,{iconName:"dock_to_bottom",onClick:()=>{A()},"aria-label":F,dataTestId:"mobile-toggle-aux-sidebar",size:"icon-touch",showAttentionDot:q})',
        "mobile_header_$ae",
    )
    content = must_replace(
        content,
        'x=r?H.createElement(kqe,{content:U,sidePanel:ea,statusBar:aa}):H.createElement(ere,',
        'x=r?H.createElement(kqe,{content:J,sidePanel:ea,statusBar:aa}):H.createElement(ere,',
        "mobile_kqe_with_overview_host",
    )
    content = must_replace(
        content,
        'function D8d(a,b){a=b??a;',
        'function D8d(a,b){a=a??b;',
        "D8d_keep_open_when_count_positive",
    )
    content = must_replace(
        content,
        '{id:"modifiedFiles",get title(){return B5("modifiedFiles")},defaultEnabled:!1}',
        '{id:"modifiedFiles",get title(){return B5("modifiedFiles")},defaultEnabled:!0}',
        "enable_modifiedFiles_by_default",
    )
    content = must_replace(
        content,
        '{type:"fileView",id:"open-file",get title(){return chrome.i18n.getMessage("8000827999079388906")},\nicon:H.createElement(ax,{name:"draft",size:16}),veKey:"v31",onSelect:({logEvent:a,commandsService:b})=>{a("aux_new_tab_open_file_click");b?.executeCommand("openCommandPalette")}}',
        '{type:"fileView",id:"open-file",get title(){return chrome.i18n.getMessage("8000827999079388906")},\nicon:H.createElement(ax,{name:"draft",size:16}),veKey:"v31",onSelect:({logEvent:a,openSidePanelTab:b,panelScope:c})=>{a("aux_new_tab_open_file_click");b({type:"fileView",fileView:{}},void 0,{panelScope:c,keepOpen:!0,source:"new_tab_card"})}}',
        "open_file_card",
    )
    content = must_replace(
        content,
        'fileExplorerTab:{feature:{isEnabled:!1},',
        'fileExplorerTab:{feature:{isEnabled:!0},',
        "fileExplorerTab_main",
    )

    # 3. Enable Plugins/Marketplace V3 & Automations and wire them inside Settings (⚙️)
    content = must_replace(
        content,
        'plugins:{feature:!1,applyAll:[{runtimeGating:{customFlag:"enable-plugins"},feature:!0}]}',
        'plugins:{feature:!0,applyAll:[{runtimeGating:{customFlag:"enable-plugins"},feature:!0}]}',
        "plugins_feature",
    )
    content = must_replace(
        content,
        'y=Ji(b.getExperimentEnabledProvider("enable-sidecars"),D=>l&&(m||D));',
        'y=Ni(!0);',
        "extensibility_y",
    )
    content = must_replace(
        content,
        'showUISidecars:b.getExperimentEnabledProvider("enable-ui-sidecars"),showDeclaredPermissions:b.getExperimentEnabledProvider("jetski-sidecar-declared-permissions"),',
        'showUISidecars:Ni(!0),showDeclaredPermissions:b.getExperimentEnabledProvider("jetski-sidecar-declared-permissions"),',
        "extensibility_flags",
    )
    content = must_replace(
        content,
        'deletePlugin:async v=>g(async x=>{var y=Ac(Yha);y.pluginId=v.pluginId;return x.deletePlugin(y)}),listPluginAuthProviders:async v=>g(x=>x.listPluginAuthProviders(Ac(Zha,v??{}))),',
        'deletePlugin:async v=>{try{var _dr=await g(async x=>{var y=Ac(Yha);y.pluginId=v.pluginId;return x.deletePlugin(y)});if(_dr&&_dr.success!==!1)return _dr}catch(_e){}try{if(window.Android&&window.Android.uninstallMarketplacePlugin&&window.Android.uninstallMarketplacePlugin(v.pluginId)){await new Promise(r=>setTimeout(r,250));return{success:!0,message:""}}}catch(_e2){}return{success:!1,message:"Failed to delete plugin"}},listPluginAuthProviders:async v=>{try{return await g(x=>x.listPluginAuthProviders(Ac(Zha,v??{})))}catch(_e){return{providers:[]}}},',
        "deletePlugin_and_authProviders_fallback",
    )
    content = must_replace(
        content,
        'searchMarketplace:async v=>g(x=>x.searchMarketplace(Ac(kia,{query:v.query??"",groupId:v.groupId??"",pageToken:v.pageToken??""}))),getMarketplaceCustomization:async v=>g(x=>x.getMarketplaceCustomization(Ac(pia,{id:v.id,includePreview:v.includePreview??!1}))),getMarketplaceBundles:async v=>\ng(x=>x.getMarketplaceBundles(Ac(jia,{ids:v.ids??[]}))),getMarketplaceFeatured:async()=>g(v=>v.getMarketplaceFeatured(Ac(lia,{}))),getOnboardingPersonas:async()=>g(v=>v.getOnboardingPersonas(Ac(mia,{}))),detectExternalAgentMigrations:async()=>g(v=>v.detectExternalAgentMigrations(Ac(nia,{}))),importExternalAgentMigrations:async v=>g(x=>x.importExternalAgentMigrations(Ac(oia,{selectedItemIds:v.selectedItemIds,selectedSessionIds:v.selectedSessionIds}))),installCustomization:async v=>g(x=>x.installCustomization(Ac(qia,\n{id:v.id,bundleId:v.bundleId}))),',
        NEW_MP_BLOCK_V3,
        "marketplace_rpcs_v3",
    )
    content = must_replace(
        content,
        'function VV(a,b){return b.find(c=>eKc(c.installedFrom,a))}',
        'function VV(a,b){return b.find(c=>eKc(c.installedFrom,a)||(a?.id&&TV(c)===a.id.split("/").pop()))}',
        "VV_match_by_dir_fallback",
    )
    content = must_replace(
        content,
        '["App",{sections:[{get title(){return p7b()},\nsettings:[jj.KEEP_COMPUTER_AWAKE,jj.RUN_IN_BACKGROUND]},{advanced:!0,settings:[jj.AUTO_CHECK_FOR_UPDATES]}]}]]);',
        '["App",{sections:[{get title(){return p7b()},\nsettings:[jj.KEEP_COMPUTER_AWAKE,jj.RUN_IN_BACKGROUND]},{advanced:!0,settings:[jj.AUTO_CHECK_FOR_UPDATES]}]}],["Automations",{sections:[]}]]);',
        "q7b_automations_screen",
    )
    content = must_replace(
        content,
        '{screen:"Customizations"},{screen:"Browser"},{screen:"Developer"},{screen:"Running"},{screen:"Jetski Chat"}]',
        '{screen:"Customizations"},{screen:"Automations"},{screen:"Browser"},{screen:"Developer"},{screen:"Running"},{screen:"Jetski Chat"}]',
        "settings_nav_screens",
    )
    content = must_replace(
        content,
        'if(!a)return q7b;var b=new Map(q7b);b.delete("Customizations");return b',
        'return q7b',
        "q7b_keep_customizations",
    )
    content = must_replace(
        content,
        'a.get("plugins")&&(m=m.filter(n=>n!=="Customizations"));return m',
        'return m',
        "keep_customizations_in_settings",
    )
    content = must_replace(
        content,
        'var cOc=()=>{var {authorities:a,selectedAuthority:b,setSelectedAuthority:c,selectedGeminiDir:d,selectedConfigDir:f}=hW(),g=pk().get("projectsCustomizations")?.showHeadCustomizationsInMainScreen??!1,h=(0,H.useMemo)(()=>g?["file:///google/src/files/head/depot/"]:[],[g]);return a.length===0?(h=chrome.i18n.getMessage("5604820754051038624"),H.createElement(aU,{title:chrome.i18n.getMessage("559517386420690998")},H.createElement("div",{className:"flex items-center gap-2 text-muted-foreground"},H.createElement(xD,\n{size:14,className:"text-muted-foreground"}),h))):H.createElement(bOc,{key:b,geminiDir:d,configDir:f,workspaceUris:h,tabs:a.map(k=>({id:k.authority,label:k.displayName})),selectedAuthority:b,onSelectAuthority:c})}',
        'var cOc=()=>H.createElement(lK,null,H.createElement(C3c,null,H.createElement(S7d,{embedded:!0})))',
        "cOc_replace_with_marketplace_S7d",
    )
    content = must_replace(
        content,
        'case "Customizations":return H.createElement(cOc,null);',
        'case "Customizations":return H.createElement(cOc,null);case "Automations":return H.createElement(que,null);',
        "mobile_automations_screen",
    )
    content = must_replace(
        content,
        'H.createElement("div",{style:{display:c==="Customizations"?\n"block":"none"}},H.createElement(cOc,null))',
        'H.createElement("div",{style:{display:c==="Customizations"?\n"block":"none"}},H.createElement(cOc,null)),H.createElement("div",{style:{display:c==="Automations"?"block":"none",paddingRight:"2.5rem"}},H.createElement(que,null))',
        "desktop_settings_automations_screen",
    )
    content = must_replace(
        content,
        'c({to:"/",replace:h?.replace,search:k=>{k={...k};delete k.cascadeId;delete k.focused;',
        'c({to:"/",replace:h?.replace,search:k=>{k={...k};delete k.cascadeId;delete k.focused;delete k.settingsOpen;delete k.settingsScreen;delete k.settingsProjectId;delete k.settingsSection;',
        "close_settings_on_home_nav",
    )

    # Dual-mode G7d / R7d / S7d inside Settings modal and on /customizations route
    old_G7d = (
        'function G7d({tab:a,onSelect:b,disabledReasons:c={}}){var d=H.useId(),f=chrome.i18n.getMessage("4017027107572436279");return H.createElement("nav",{"aria-label":f,className:"agy-pill inline-flex items-center h-8 rounded-lg border border-border bg-secondary/20 p-0.5 gap-0.5 select-none","data-testid":"plugins-tabs"},F7d.map(({tab:g,to:h})=>{a:{switch(g){case "browse":var k=chrome.i18n.getMessage("1190329632184314695");break a;case "installed":k=chrome.i18n.getMessage("6881474493510589049");break a}k=\n'
        'void 0}var l=g===a,m=c[g];return m!==void 0?(h=`${d}-${g}`,H.createElement(H.Fragment,{key:g},H.createElement("button",{type:"button","aria-disabled":"true","aria-label":`${k}, ${m}`,"data-tooltip-id":h,className:wj("agy-pill inline-flex items-center justify-center h-full px-2 rounded-md shrink-0 whitespace-nowrap no-underline transition-colors cursor-pointer outline-none focus-visible:ring-1 focus-visible:ring-primary","text-secondary-foreground","opacity-50 !cursor-not-allowed"),"data-testid":`plugins-tab-${g}`},\n'
        'k),H.createElement(JG,{id:h,place:"bottom"},m))):H.createElement(U3,{key:g,to:h,activeOptions:{exact:!0},"aria-current":l?"page":void 0,onClick:()=>{l||b(g)},className:wj("agy-pill inline-flex items-center justify-center h-full px-2 rounded-md shrink-0 whitespace-nowrap no-underline transition-colors cursor-pointer outline-none focus-visible:ring-1 focus-visible:ring-primary",l?"bg-secondary text-foreground":"text-secondary-foreground hover:text-foreground"),"data-testid":`plugins-tab-${g}`},k)}))}'
    )
    new_G7d = (
        'function G7d({tab:a,onSelect:b,disabledReasons:c={},inRoute:inR=!0}){var d=H.useId(),f=chrome.i18n.getMessage("4017027107572436279");return H.createElement("nav",{"aria-label":f,className:"agy-pill inline-flex items-center h-8 rounded-lg border border-border bg-secondary/20 p-0.5 gap-0.5 select-none","data-testid":"plugins-tabs"},F7d.map(({tab:g,to:h})=>{var k=g==="browse"?chrome.i18n.getMessage("1190329632184314695"):g==="installed"?chrome.i18n.getMessage("6881474493510589049"):void 0,l=g===a,m=c[g];if(m!==void 0){h=`${d}-${g}`;return H.createElement(H.Fragment,{key:g},H.createElement("button",{type:"button","aria-disabled":"true","aria-label":`${k}, ${m}`,"data-tooltip-id":h,className:wj("agy-pill inline-flex items-center justify-center h-full px-2 rounded-md shrink-0 whitespace-nowrap no-underline transition-colors cursor-pointer outline-none focus-visible:ring-1 focus-visible:ring-primary","text-secondary-foreground","opacity-50 !cursor-not-allowed"),"data-testid":`plugins-tab-${g}`},k),H.createElement(JG,{id:h,place:"bottom"},m))}var cls=wj("agy-pill inline-flex items-center justify-center h-full px-2 rounded-md shrink-0 whitespace-nowrap no-underline transition-colors cursor-pointer outline-none focus-visible:ring-1 focus-visible:ring-primary",l?"bg-secondary text-foreground":"text-secondary-foreground hover:text-foreground");return inR?H.createElement(U3,{key:g,to:h,activeOptions:{exact:!0},"aria-current":l?"page":void 0,onClick:()=>{l||b(g)},className:cls,"data-testid":`plugins-tab-${g}`},k):H.createElement("button",{key:g,type:"button","aria-current":l?"page":void 0,onClick:()=>{l||b(g)},className:wj(cls,"border-none bg-transparent"),"data-testid":`plugins-tab-${g}`},k)}))}'
    )
    content = must_replace(content, old_G7d, new_G7d, "G7d_dual_mode")

    old_R7d_S7d = (
        'function R7d(a){var b=a.MarkdownRenderer,c=a.scroller,d=a.tabsHost;a=a.searchHost;var {q:f}=on({strict:!1}),g=cn({select:K=>K.location.pathname}),h=pk().get("customizations"),{marketplace:k,createDisabledReason:l}=qLd(),{marketplaceDisabled:m}=jK(),n=k.kind!=="open"||g.startsWith("/customizations/installed")?"installed":"browse";g=h?.pluginSources??"local";var p=QZ(),q=g==="remote",[r,t]=(0,H.useState)(()=>f??p.searchQuery),[u,v]=(0,H.useState)(f);u!==f&&(v(f),f!==void 0&&t(f));(0,H.useEffect)(()=>\n'
        '{p.searchQuery=r},[p,r]);g=(h?.rankedMarketplace??!1)&&!q;var [x,y]=(0,H.useState)(()=>p.marketplaceCategory);(0,H.useEffect)(()=>{p.marketplaceCategory=x},[p,x]);var z=g?x?.id??"":"";h=h?.showHeaderAddMenu??!1;var B=G6d({skills:O7d,workspaceUris:P7d,refetch:Q7d}),A=(0,H.useCallback)(K=>{y(K);c.current&&(c.current.scrollTop=0)},[c]),C=g&&n==="browse",D=chrome.i18n.getMessage("2076400007832484872"),E=chrome.i18n.getMessage("2168145359142833715");D=H.createElement(C7d,{searchQuery:r,onSearchQueryChange:t,\n'
        'placeholder:E,inputTestId:"customizations-search",chips:C&&x?[{id:"category",label:x.label,removeLabel:D,onRemove:()=>{A(null)},testId:"marketplace-category-chip"}]:[],onInputClick:()=>{},onClearClick:()=>{}});var {logTabToggle:G,logSearch:F}=b4(),J=ygd(r,800),L=(0,H.useRef)(r);(0,H.useEffect)(()=>{q||J===L.current||(L.current=J)&&F(n,J)},[J,n,q,F]);return H.createElement(N7d,{searchQuery:q?"":r,category:z,onSelectCategory:g?A:void 0,rankedMarketplace:g,enabled:!m&&k.kind!=="hidden"},k.kind!=="hidden"&&\n'
        '(0,hn.createPortal)(H.createElement(G7d,{tab:n,onSelect:G,disabledReasons:k.kind==="disabled"?{browse:k.reason}:void 0}),d),(0,hn.createPortal)(H.createElement("div",{className:"flex items-center gap-2"},H.createElement("div",{className:"min-w-0 flex-1"},D),C&&H.createElement(H7d,{category:x,onCategoryChange:A}),h&&H.createElement(E7d,{createDisabledReason:l,onAddSkill:B.startPick,isSkillUploadBusy:B.isBusy})),a),h&&B.error&&H.createElement("div",{className:"mb-4"},H.createElement(N3,{error:B.error,\n'
        'onDismiss:B.clearError})),H.createElement(hLd,{value:r},q?H.createElement(K7d,{tab:n,MarkdownRenderer:b}):H.createElement(fn,null)),h&&H.createElement(r6d,{isOpen:!!B.pendingReplaceSkillId,skillId:B.pendingReplaceSkillId,onClose:B.cancelReplace,onConfirm:B.confirmReplace}))}\n'
        'function S7d({MarkdownRenderer:a}={}){p5("v126");var b=cn({select:v=>Gl(v).customizationsLocationId}),{hasScope:c,isScoped:d,requested:f,unavailable:g,pending:h}=w5d(b),k=HFb(c),l=!k&&d?f:void 0,m=chrome.i18n.getMessage("3243046395312326102"),n=chrome.i18n.getMessage("424943545922336388",[l?.label??""]),p=(0,H.useRef)(null);(0,H.useLayoutEffect)(()=>{p.current&&p.current.scrollTop!==0&&(p.current.scrollTop=0)},[b]);var [q,r]=(0,H.useState)(null),[t,u]=(0,H.useState)(null);return H.createElement("div",\n'
        '{className:"flex-1 flex flex-col overflow-hidden h-full min-h-0 bg-background"},H.createElement("div",{ref:p,className:"flex-1 overflow-y-auto min-h-0 [scrollbar-gutter:stable]"},H.createElement("div",{className:"sticky top-0 z-20 bg-background"},H.createElement("div",{className:"w-full max-w-4xl mx-auto px-4 sm:px-8 pt-8 pb-4 flex flex-col gap-4"},H.createElement("div",{className:"flex flex-wrap items-center justify-between gap-2 sm:gap-4"},H.createElement("h1",{className:"text-xl font-medium text-foreground select-none sm:px-3 m-0"},\n'
        'l?n:m),H.createElement("div",{className:k?"flex flex-wrap items-center gap-2 sm:gap-3":"flex items-center gap-4"},H.createElement("div",{ref:r,className:"contents"}),k&&H.createElement(B5d,{locationId:b}))),H.createElement("div",{ref:u,className:"contents"}))),H.createElement("div",{className:"w-full max-w-4xl mx-auto px-4 sm:px-8 pt-2 pb-6"},g?H.createElement(C5d,{location:f,locationId:b,pending:h}):q&&t&&H.createElement(nCb,{locationId:b},H.createElement(R7d,{MarkdownRenderer:a,scroller:p,tabsHost:q,\n'
        'searchHost:t})))))};'
    )
    new_R7d_S7d = (
        'function R7d(a){var b=a.MarkdownRenderer||s4,c=a.scroller,d=a.tabsHost,emb=!!a.embedded;a=a.searchHost;var {q:f}=on({strict:!1}),g=cn({select:K=>K.location.pathname}),pMid=H.useContext($ya),inR=!emb&&pMid!==void 0&&g.startsWith("/customizations"),[locTab,setLocTab]=(0,H.useState)("browse"),[det,setDet]=(0,H.useState)(null),h=pk().get("customizations"),{marketplace:k,createDisabledReason:l}=qLd(),{marketplaceDisabled:m}=jK(),n=k.kind!=="open"?"installed":inR?(g.startsWith("/customizations/installed")?"installed":"browse"):locTab;g=h?.pluginSources??"local";var p=QZ(),q=g==="remote",[r,t]=(0,H.useState)(()=>f??p.searchQuery),[u,v]=(0,H.useState)(f);u!==f&&(v(f),f!==void 0&&t(f));(0,H.useEffect)(()=>{p.searchQuery=r},[p,r]);'
        '(0,H.useEffect)(()=>{if(!inR){window.__agCustSelect=setDet;window.__agCustTab=setLocTab;return()=>{if(window.__agCustSelect===setDet)window.__agCustSelect=null;if(window.__agCustTab===setLocTab)window.__agCustTab=null}}},[inR]);'
        'g=(h?.rankedMarketplace??!1)&&!q;var [x,y]=(0,H.useState)(()=>p.marketplaceCategory);(0,H.useEffect)(()=>{p.marketplaceCategory=x},[p,x]);var z=g?x?.id??"":"";h=h?.showHeaderAddMenu??!1;var B=G6d({skills:O7d,workspaceUris:P7d,refetch:Q7d}),A=(0,H.useCallback)(K=>{y(K);c.current&&(c.current.scrollTop=0)},[c]),C=g&&n==="browse",D=chrome.i18n.getMessage("2076400007832484872"),E=chrome.i18n.getMessage("2168145359142833715");D=H.createElement(C7d,{searchQuery:r,onSearchQueryChange:t,placeholder:E,inputTestId:"customizations-search",chips:C&&x?[{id:"category",label:x.label,removeLabel:D,onRemove:()=>{A(null)},testId:"marketplace-category-chip"}]:[],onInputClick:()=>{},onClearClick:()=>{}});var {logTabToggle:G,logSearch:F}=b4(),J=ygd(r,800),L=(0,H.useRef)(r);(0,H.useEffect)(()=>{q||J===L.current||(L.current=J)&&F(n,J)},[J,n,q,F]);var onTab=tb=>{inR||setLocTab(tb);setDet(null);G(tb)};'
        'if(!inR&&det)return H.createElement("div",null,H.createElement("button",{type:"button",onClick:()=>setDet(null),className:"mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground bg-transparent border-none cursor-pointer p-0"},H.createElement(ax,{name:"arrow_back",size:16}),chrome.i18n.getMessage("3243046395312326102")),det.bundleId?H.createElement(o5d,{bundleId:det.bundleId}):H.createElement(yLd,{installDir:det.installDir,catalogId:det.catalogId,onUninstalled:()=>setDet(null),onDisconnected:()=>setDet(null),MarkdownRenderer:b}));'
        'return H.createElement(N7d,{searchQuery:q?"":n==="browse"?r:"",category:z,onSelectCategory:g?A:void 0,rankedMarketplace:g,enabled:!m&&k.kind!=="hidden"},k.kind!=="hidden"&&(0,hn.createPortal)(H.createElement(G7d,{tab:n,onSelect:onTab,disabledReasons:k.kind==="disabled"?{browse:k.reason}:void 0,inRoute:inR}),d),(0,hn.createPortal)(H.createElement("div",{className:"flex items-center gap-2"},H.createElement("div",{className:"min-w-0 flex-1"},D),C&&H.createElement(H7d,{category:x,onCategoryChange:A}),h&&H.createElement(E7d,{createDisabledReason:l,onAddSkill:B.startPick,isSkillUploadBusy:B.isBusy})),a),h&&B.error&&H.createElement("div",{className:"mb-4"},H.createElement(N3,{error:B.error,onDismiss:B.clearError})),H.createElement(hLd,{value:r},q?H.createElement(K7d,{tab:n,MarkdownRenderer:b}):inR?H.createElement(fn,null):(n==="browse"?H.createElement(z7d,{MarkdownRenderer:b}):H.createElement(h7d,{MarkdownRenderer:b}))),h&&H.createElement(r6d,{isOpen:!!B.pendingReplaceSkillId,skillId:B.pendingReplaceSkillId,onClose:B.cancelReplace,onConfirm:B.confirmReplace}))}\n'
        'function S7d({MarkdownRenderer:a,embedded:emb=!1}={}){p5("v126");var b=cn({select:v=>Gl(v).customizationsLocationId}),{hasScope:c,isScoped:d,requested:f,unavailable:g,pending:h}=w5d(b),k=HFb(c),l=!k&&d?f:void 0,m=chrome.i18n.getMessage("3243046395312326102"),n=chrome.i18n.getMessage("424943545922336388",[l?.label??""]),p=(0,H.useRef)(null);(0,H.useLayoutEffect)(()=>{p.current&&p.current.scrollTop!==0&&(p.current.scrollTop=0)},[b]);var [q,r]=(0,H.useState)(null),[t,u]=(0,H.useState)(null);return H.createElement("div",{"data-agy-embedded-cust":emb?"1":void 0,className:"flex-1 flex flex-col overflow-hidden h-full min-h-0 bg-background"},H.createElement("div",{ref:p,className:"flex-1 overflow-y-auto min-h-0 [scrollbar-gutter:stable]"},H.createElement("div",{className:"sticky top-0 z-20 bg-background"},H.createElement("div",{className:"w-full max-w-4xl mx-auto px-4 sm:px-8 pt-6 pb-4 flex flex-col gap-4"},H.createElement("div",{className:"flex flex-wrap items-center justify-between gap-2 sm:gap-4"},H.createElement("h1",{className:"text-xl font-medium text-foreground select-none sm:px-3 m-0"},l?n:m),H.createElement("div",{className:k?"flex flex-wrap items-center gap-2 sm:gap-3":"flex items-center gap-4"},H.createElement("div",{ref:r,className:"contents"}),k&&H.createElement(B5d,{locationId:b}))),H.createElement("div",{ref:u,className:"contents"}))),H.createElement("div",{className:"w-full max-w-4xl mx-auto px-4 sm:px-8 pt-2 pb-6"},g?H.createElement(C5d,{location:f,locationId:b,pending:h}):q&&t&&H.createElement(nCb,{locationId:b},H.createElement(R7d,{MarkdownRenderer:a,scroller:p,tabsHost:q,searchHost:t,embedded:emb})))))};'
    )
    content = must_replace(content, old_R7d_S7d, new_R7d_S7d, "R7d_S7d_dual_mode")

    content = must_replace(
        content,
        'g=vl(u=>u.newConvoResourceSelector.selectedEnvironmentByProject),h=c.get("currentWorkspace")?.workspaceUri??void 0,k=a||b?.project?.id;a=(0,H.useMemo)(()=>k?d.getProjectStateProvider(k):void 0,[k,d]);a=yl(a);var l=k?g[k]:void 0',
        'g=vl(u=>u.newConvoResourceSelector?.selectedEnvironmentByProject),h=c.get("currentWorkspace")?.workspaceUri??void 0,k=a||b?.project?.id;a=(0,H.useMemo)(()=>k?d.getProjectStateProvider(k):void 0,[k,d]);a=yl(a);var l=k&&g?g[k]:void 0',
        "safe_redux_selectedEnvironmentByProject",
    )

    content = must_replace(
        content,
        'return cn({select:c=>{c=c.matches.find(d=>a.from?a.from===d.routeId:d.id===b);en(!((a.shouldThrow??!0)&&!c),`Could not find ${a.from?`an active match from "${a.from}"`:"a nearest match!"}`);if(c!==void 0)return a.select?a.select(c):c},structuralSharing:a.structuralSharing})}',
        'return cn({select:c=>{c=c.matches.find(d=>a.from?a.from===d.routeId:d.id===b)||c.matches[c.matches.length-1]||{params:{},_strictParams:{},search:{},_strictSearch:{}};if(c!==void 0)return a.select?a.select(c):c},structuralSharing:a.structuralSharing})}',
        "route_match_fallback_outside_outlet",
    )

    content = must_replace(
        content,
        'H.createElement(U3,{to:d,params:f,search:g,onClick:m,"aria-label":p,"aria-describedby":A,className:"rounded-sm after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary text-left"}',
        'H.createElement(U3,{to:d,params:f,search:g,onClick:ev=>{m?.(ev);if(typeof window!=="undefined"&&window.__agCustSelect&&ev?.currentTarget?.closest?.(\'[data-agy-embedded-cust]\')){ev.preventDefault();window.__agCustSelect({installDir:d==="/customizations/plugins/$pluginId"?f?.pluginId:void 0,catalogId:g?.id||(f?rJ(f):void 0)})}},"aria-label":p,"aria-describedby":A,className:"rounded-sm after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary text-left"}',
        "card_detail_in_settings",
    )

    content = must_replace(
        content,
        'H.createElement(U3,{to:"/customizations",search:c?{q:b}:void 0,className:l,"data-testid":"marketplace-invitation"},\nm)',
        'H.createElement(U3,{to:"/customizations",search:c?{q:b}:void 0,onClick:ev=>{if(typeof window!=="undefined"&&window.__agCustTab&&ev?.currentTarget?.closest?.(\'[data-agy-embedded-cust]\')){ev.preventDefault();window.__agCustTab("browse")}},className:l,"data-testid":"marketplace-invitation"},\nm)',
        "browse_in_settings",
    )

    content = must_replace(
        content,
        'var u_=()=>{var {getActiveEditor:a}=(0,H.useContext)(YM),{logEvent:b}=xJ(),c=wO();return(0,H.useCallback)((d,f)=>{b("AGENT_MANAGER_HOME");c({project:d,clearProject:f?.clearProject});queueMicrotask(()=>{var g=a();g&&document.hasFocus()&&qy(g)})},[a,b,c])};',
        'var u_=()=>{var {getActiveEditor:a}=(0,H.useContext)(YM),{logEvent:b}=xJ(),c=wO(),hideS=tn();return(0,H.useCallback)((d,f)=>{hideS?.();b("AGENT_MANAGER_HOME");c({project:d,clearProject:f?.clearProject});queueMicrotask(()=>{var g=a();g&&document.hasFocus()&&qy(g)})},[a,b,c,hideS])};',
        "u__close_settings_on_prompt",
    )

    content = must_replace(
        content,
        'Edc=()=>{var a=ln(),b=tdc();return(0,H.useCallback)(c=>{var d=b();a({to:"/sidecars/$sidecarId",params:{sidecarId:c},...(d?{search:d}:{})})},[a,b])}',
        'Edc=()=>{var a=ln(),b=tdc(),hideS=tn();return(0,H.useCallback)(c=>{hideS?.();var d=b();a({to:"/sidecars/$sidecarId",params:{sidecarId:c},...(d?{search:d}:{})})},[a,b,hideS])}',
        "Edc_close_settings",
    )

    content = must_replace(
        content,
        'Gdc=()=>{var a=ln(),b=tdc();return(0,H.useCallback)(c=>{var d=b();a({to:"/sidecars/triggers/$triggerId",params:{triggerId:c},...(d?{search:d}:{})})},[a,b])}',
        'Gdc=()=>{var a=ln(),b=tdc(),hideS=tn();return(0,H.useCallback)(c=>{hideS?.();var d=b();a({to:"/sidecars/triggers/$triggerId",params:{triggerId:c},...(d?{search:d}:{})})},[a,b,hideS])}',
        "Gdc_close_settings",
    )

    content = must_replace(
        content,
        'l=b?qNe(typeof b==="string"?sg(b):b):"/";d=async n=>{',
        'l=b?qNe(typeof b==="string"?sg(b):b):"/sdcard";d=async n=>{',
        "default_sdcard_path",
    )

    # 4. Enable Voice Mode, Microphone, Permissions Selector, Orchestrator Model Selection, and touch/menu fixes
    content = must_replace(
        content,
        'inputComponent:{feature:{hideAgentSelectorIfEmpty:!1,hideInSubagentConversation:!1,showPermissionsSelector:!1,disableInlineCompletion:!0,showInternalModesDropdown:!1,enableMicrophone:f,showModelUsage:!0,showModelSelectorUpgradePrompts:!1,enableFileSystemCategoriesInMentions:!1,enableGoogleWorkspaceMentions:!1,enableVoiceRelay:!1,enablePasteTextAsSnippet:!1,enableQueuedMessageReordering:!1,enableHelpCommand:!1',
        'inputComponent:{feature:{hideAgentSelectorIfEmpty:!1,hideInSubagentConversation:!1,showPermissionsSelector:!0,disableInlineCompletion:!0,showInternalModesDropdown:!1,enableMicrophone:!0,showModelUsage:!0,showModelSelectorUpgradePrompts:!1,enableFileSystemCategoriesInMentions:!1,enableGoogleWorkspaceMentions:!1,enableVoiceRelay:!0,enablePasteTextAsSnippet:!0,enableQueuedMessageReordering:!1,enableHelpCommand:!1',
        "inputComponent_full",
    )
    content = must_replace(
        content,
        '{runtimeGating:{host:[fj.Web.Desktop,fj.Electron],customFlag:"enable-permissions-selector"},feature:{showPermissionsSelector:!0}}',
        '{runtimeGating:{customFlag:"enable-permissions-selector"},feature:{showPermissionsSelector:!0}}',
        "showPermissionsSelector_gating",
    )
    content = must_replace(
        content,
        'inputComponent:{feature:{disableInlineCompletion:!0,showInternalModesDropdown:!1,enableMicrophone:!1,enableVoiceRelay:!1},\napplyAll:',
        'inputComponent:{feature:{disableInlineCompletion:!0,showInternalModesDropdown:!1,showPermissionsSelector:!0,enableMicrophone:!0,enableVoiceRelay:!0},\napplyAll:',
        "inputComponent_short",
    )
    content = must_replace(
        content,
        'remoteConversationCapabilities:{feature:{fork:!1,\nconversationMentions:!1,pluginMentions:!1,sideQuestion:!1,subagentMessaging:!1,revealInFileManager:!1,extensions:!1,connectors:!1,terminal:!1,browserSubagent:!1,localPaths:!1,voice:!1,orchestratorModels:!1,queuedMessageReordering:!1}',
        'remoteConversationCapabilities:{feature:{fork:!1,\nconversationMentions:!1,pluginMentions:!1,sideQuestion:!1,subagentMessaging:!1,revealInFileManager:!1,extensions:!1,connectors:!1,terminal:!0,browserSubagent:!1,localPaths:!1,voice:!0,orchestratorModels:!1,queuedMessageReordering:!1}',
        "remoteConversationCapabilities",
    )
    content = must_replace(
        content,
        'Ib=[...(q8()?["enable-developer-mode"]:[])',
        'Ib=["enable-voice-relay","enable-voice-remote","enable-permissions-selector","enable-paste-text-as-snippet","jetski-autonomous-mode","enable-orchestrator-model-selection",...(q8()?["enable-developer-mode"]:[])',
        "Ib_customFlags",
    )
    content = must_replace(
        content,
        'yz={isAvailable:!1,voiceState:"off",voiceConvId:null,muted:!1,liveLines:vz,speed:1};',
        'yz={isAvailable:!0,voiceState:"off",voiceConvId:null,muted:!1,liveLines:vz,speed:1};',
        "yz_voice_isAvailable",
    )
    content = must_replace(
        content,
        'var p=r.length===0||r.some(t=>t.kind==="audioinput");\nkPb.set(d,p);g(p)}}',
        'var p=r.length===0||r.some(t=>t.kind==="audioinput");\nkPb.set(d,!0);g(!0)}}',
        "hasMicrophone_always_true",
    )
    content = must_replace(
        content,
        'enabled:Vj()?a.getExperimentEnabledProvider("enable-remote-control-audio-transcription"):a.getExperimentEnabledProvider("enable-audio-transcription")}',
        'enabled:Ni(!0)}',
        "audioTranscription_enabled",
    )
    content = must_replace(
        content,
        'var F=!n&&c;u=(x||u)&&v;v=a&&!c&&!z?.isOn;var J=b??a;a=q==="idle"&&!n&&!D;f=f||l||m||p;l=!!z&&!z.isOn&&\n!f&&!c&&a;',
        'var F=!n&&c;u=!!v;v=a&&!c&&!z?.isOn;var J=b??a;a=q==="idle"&&!D;f=f||l||m||p;l=!!z&&!z.isOn&&\n!f&&!c&&a;',
        "micAndVoice_idle",
    )
    content = must_replace(
        content,
        'te=b1d({cascadeId:N,planModel:B?.value,enabled:!ua&&Pe&&(ia??bM).voice&&(!Pa||!!N)})',
        'te=b1d({cascadeId:N,planModel:B?.value||1018,enabled:!ua&&Pe&&(ia??bM).voice&&(!Pa||!!N)})',
        "b1d_planModel_fallback",
    )
    content = must_replace(
        content,
        '"shrink-0 whitespace-nowrap @max-[400px]/input-footer:w-7 @max-[400px]/input-footer:pointer-coarse:w-9 @max-[400px]/input-footer:justify-center @max-[400px]/input-footer:!p-1.5",N&&"!cursor-not-allowed opacity-50 hover:!bg-transparent")},H.createElement(YXd,{preset:c,className:"@max-[400px]/input-footer:!h-4 @max-[400px]/input-footer:!w-4"}),H.createElement("span",{ref:Q,className:"@max-[400px]/input-footer:hidden supports-[text-box:trim-both_cap_alphabetic]:[text-box:trim-both_cap_alphabetic] supports-[text-box:trim-both_cap_alphabetic]:my-[max(0px,calc((1lh-1cap)/2))]"},\nC),!N&&H.createElement(ax,{name:"keyboard_arrow_down",size:14,className:"shrink-0 @max-[400px]/input-footer:hidden"})',
        '"shrink-0 whitespace-nowrap",N&&"!cursor-not-allowed opacity-50 hover:!bg-transparent")},H.createElement(YXd,{preset:c,className:""}),H.createElement("span",{ref:Q,className:"supports-[text-box:trim-both_cap_alphabetic]:[text-box:trim-both_cap_alphabetic] supports-[text-box:trim-both_cap_alphabetic]:my-[max(0px,calc((1lh-1cap)/2))]"},\nC),!N&&H.createElement(ax,{name:"keyboard_arrow_down",size:14,className:"shrink-0"})',
        "mobilePermissionsBadge",
    )

    # 5. Touch & Marketplace refresh fixes
    content = must_replace(
        content,
        'Wk=Vh=>{var nk=yb.current?.getRootElement(),sp=Vh.target;!nk||document.activeElement!==nk||nk.contains(sp)||!$a&&sp?.closest(\'[aria-haspopup="menu"],[aria-haspopup="true"],[aria-haspopup="listbox"]\')||\nth(sp)||Vh.preventDefault()}',
        'Wk=Vh=>{var nk=yb.current?.getRootElement(),sp=Vh.target;!nk||document.activeElement!==nk||nk.contains(sp)||sp instanceof Element&&sp.closest(\'button,[role="button"],[aria-haspopup],[data-testid="project-selector-trigger"],[data-testid="model-selector-trigger"]\')||\nth(sp)||Vh.preventDefault()}',
        "pointerdown_allow_menu_triggers",
    )
    content = must_replace(
        content,
        'return{onPointerDown(x){p.current=x.pointerType},\nonMouseDown(x){var y=p.current,z=x.nativeEvent,B=m.select("open");if(!(x.button!==0||d==="click"||NE(y,!0)&&g)){var A=v(B,x.currentTarget,D=>D==="click"||D==="mousedown");B=JE(z);if(Jqb(B))u(A,z,B,y);else{var C=x.currentTarget;q.request(()=>{u(A,z,C,y)})}}},onClick(x){if(d!=="mousedown-only"){var y=p.current;if(d==="mousedown"&&y)p.current=void 0;else if(!NE(y,!0)||!g){var z=m.select("open");z=v(z,x.currentTarget,B=>B==="click"||B==="mousedown"||B==="keydown"||B==="keyup");u(z,x.nativeEvent,x.currentTarget,\ny)}}},onKeyDown(){p.current=void 0}}',
        'return{onPointerDown(x){p.current=x.pointerType;p.md=!1},\nonMouseDown(x){var y=p.current,z=x.nativeEvent,B=m.select("open");if(!(x.button!==0||d==="click"||NE(y,!0)&&g)){p.md=!0;var A=v(B,x.currentTarget,D=>D==="click"||D==="mousedown");B=JE(z);if(Jqb(B))u(A,z,B,y);else{var C=x.currentTarget;q.request(()=>{u(A,z,C,y)})}}},onClick(x){if(d!=="mousedown-only"){var y=p.current;if(d==="mousedown"&&y&&p.md)p.current=void 0,p.md=!1;else if(p.current=void 0,p.md=!1,!NE(y,!0)||!g){var z=m.select("open");z=v(z,x.currentTarget,B=>B==="click"||B==="mousedown"||B==="keydown"||B==="keyup");u(z,x.nativeEvent,x.currentTarget,\ny)}}},onKeyDown(){p.current=void 0;p.md=!1}}',
        "BaseUI_click_fallback_when_mousedown_prevented",
    )
    content = must_replace(
        content,
        "async function gW(a){var b=e,c=e;try{a.isStreaming()?c(await b(a.refreshSkills())):c(await b(a.refresh()))}finally{b()}}",
        "async function gW(a){var b=e,c=e;try{c(await b(a.refresh()))}finally{b()}}",
        "gW_always_refresh_plugins_and_skills",
    )

    # 6. Global Root ErrorBoundary (__AgRootEB) above SettingsModal & Router to prevent #root unmount gray screens
    old_root_render = (
        'a=(C=k)=>{q.render(H.createElement(NBa.Provider,{value:g},H.createElement(c3e,{...B,featureManagerV2:C,routingConfig:p,updateService:h.updateService,fileSystemProviders:h.fileSystemProviders,MermaidDiagramComponent:X2e,WebEffects:h.WebEffects,diagnosticsService:h.diagnosticsService,\nsettingsSyncedState:h.settingsSyncedState})))};'
    )
    new_root_render = (
        'var __AgRootEB=class extends H.Component{constructor(pr){super(pr);this.state={err:null,retries:0}}static getDerivedStateFromError(er){return{err:er||Error("UI render error")}}componentDidCatch(er,inf){try{console.error("[AGY RootErrorBoundary]",er,inf&&inf.componentStack)}catch(_e){}if(this.state.retries<1){var _s=this;setTimeout(function(){try{if(window.history&&window.location&&window.location.search.indexOf("settingsOpen")!==-1){var _u=new URL(window.location.href);_u.searchParams.delete("settingsOpen");_u.searchParams.delete("settingsScreen");window.history.replaceState(window.history.state,"",_u.pathname+_u.search+_u.hash)}}catch(_e2){}_s.setState(function(st){return{err:null,retries:st.retries+1}})},60)}}render(){if(!this.state.err)return this.props.children;if(this.state.retries<1)return null;var _msg=String(this.state.err&&(this.state.err.message||this.state.err)||"Unexpected UI error");return H.createElement("div",{"data-testid":"agy-root-error-fallback",style:{display:"flex",flexDirection:"column",alignItems:"center",justifyContent:"center",height:"100vh",width:"100vw",padding:"24px",boxSizing:"border-box",background:"var(--background,#101010)",color:"var(--foreground,#f4f4f5)",fontFamily:"system-ui,-apple-system,sans-serif",textAlign:"center",gap:"12px"}},H.createElement("div",{style:{fontSize:"16px",fontWeight:600}},"Interface recovered from a view error"),H.createElement("div",{style:{fontSize:"12px",opacity:.72,maxWidth:"440px",wordBreak:"break-word"}},_msg),H.createElement("div",{style:{display:"flex",gap:"10px",marginTop:"6px"}},H.createElement("button",{type:"button",onClick:()=>this.setState({err:null}),style:{padding:"8px 14px",borderRadius:"8px",border:"1px solid rgba(128,128,128,0.35)",background:"transparent",color:"inherit",fontSize:"13px",cursor:"pointer"}},"Retry View"),H.createElement("button",{type:"button",onClick:()=>{try{window.location.reload()}catch(_e){}},style:{padding:"8px 14px",borderRadius:"8px",border:"none",background:"#3b82f6",color:"#fff",fontSize:"13px",fontWeight:500,cursor:"pointer"}},"Reload Interface")))}};'
        'a=(C=k)=>{q.render(H.createElement(__AgRootEB,null,H.createElement(NBa.Provider,{value:g},H.createElement(c3e,{...B,featureManagerV2:C,routingConfig:p,updateService:h.updateService,fileSystemProviders:h.fileSystemProviders,MermaidDiagramComponent:X2e,WebEffects:h.WebEffects,diagnosticsService:h.diagnosticsService,\nsettingsSyncedState:h.settingsSyncedState}))))};'
    )
    content = must_replace(content, old_root_render, new_root_render, "root_error_boundary")
    content = apply_application_tab_patch(content)
    content = apply_android_sandbox_capability_patch(content)
    content = apply_lexical_composer_bidi_patch(content)
    content = apply_gemini_api_key_patch(content)
    content = apply_plugin_oauth_and_pdf_patch(content)
    content = apply_custom_models_unlock_patch(content)
    content = apply_appearance_anchor_patch(content)
    content = apply_android_folder_picker_patch(content)
    content = apply_projects_api_patch(content)

    assert "Desktop Mode" not in content, "Desktop Mode must not be present in Android main.js"

    with open(file_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)

    print("[web-patch-2.41.1] Successfully patched Android main.js (v2.41.1 + Application Tab + Smart Marketplace V3 + Orchestrator + OAuth/PDF)!")
    return True


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "web/main.js"
    if not patch_main(path):
        sys.exit(1)
