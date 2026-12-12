#!/usr/bin/env python3
"""
web/patch_main.py - Dynamic patcher for web/main.js (Antigravity v2.39.0 Android UI).

Applies:
1. Android Bridge theme sync hooks (window.Android.getTheme / setTheme / setThemeByUser).
2. Original PC AuxPane v2 redesign (Search tabs/files/plugins/subagents/artifacts/tasks)
   and the header Overview floating popover button ([📄] b_d -> OverviewToggleIconButton) on Mobile & Desktop.
3. Original PC Customizations (Smart Marketplace V3 | Installed), Automations, and Application Tab inside Settings (⚙️).
4. Voice Mode, Microphone, Permissions Selector badge, Orchestrator Model Selection, /sdcard default path, and touch/menu fixes.
5. Global Root ErrorBoundary (__AgRootEB) above SettingsModal & Router.
6. Android host sandbox capability check (XIa()) so Android WebView never masquerades as desktop Linux with user namespaces.
7. Lexical composer Arabic/RTL BiDi isolation (agy-lexical-composer).
"""

import os
import sys


def must_replace(content, old, new, label):
    cnt = content.count(old)
    if cnt != 1:
        raise RuntimeError(f"[web-patch-2.39.0] expected count=1 for {label}, got {cnt}")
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
    'searchMarketplace:async u=>{' + LOADER_INIT_V3 + ';'
    'var _SMR=Cha.file.messages.find(m=>m.name==="SearchMarketplaceResponse"),'
    '_q=(u.query??"").trim().toLowerCase(),_gid=u.groupId??"",_pt=u.pageToken??"";'
    'var [_cat,_sr]=await Promise.all([window.__agLoadMarketplaceCatalog().catch(()=>null),_gid==="built-for-android"?Promise.resolve(null):g(x=>x.searchMarketplace(Dc(Cha,{query:u.query??"",groupId:_gid,pageToken:_pt}))).catch(()=>null)]);'
    'try{var _allCat=(_cat&&_cat.search&&_cat.search.customizations)||[],_allGrps=(_cat&&_cat.search&&_cat.search.groups)||[],_hasLive=!!(_sr&&_sr.customizations&&_sr.customizations.length>0);'
    'if(_pt&&_hasLive){var _natRaw=_allCat.filter(x=>x._androidNative);if(_natRaw.length>0){var _natMsg=Nf(_SMR,{customizations:_natRaw,groups:[]},{ignoreUnknownFields:!0}),_nm=new Map((_natMsg.customizations||[]).map(x=>[x.id,x]));_sr.customizations=_sr.customizations.map(x=>_nm.get(x.id)||x)}return _sr}'
    'var _srcItems=_hasLive?_allCat.filter(x=>x._androidNative):_allCat,_srcGrps=_hasLive?_allGrps.filter(x=>x.id==="built-for-android"||x._androidNative):_allGrps;'
    'if(_gid){var _g=_allGrps.find(x=>x.id===_gid);_srcItems=_g?_srcItems.filter(x=>_g.memberIds&&_g.memberIds.includes(x.id)):[]}'
    'if(_q){_srcItems=_srcItems.filter(x=>(x.displayName||"").toLowerCase().includes(_q)||(x.id||"").toLowerCase().includes(_q)||(x.description||"").toLowerCase().includes(_q))}'
    'var _localMsg=Nf(_SMR,{customizations:_srcItems,groups:_q||_gid?[]:_srcGrps},{ignoreUnknownFields:!0});'
    'if(_hasLive){var _fullNatMsg=Nf(_SMR,{customizations:_allCat.filter(x=>x._androidNative),groups:[]},{ignoreUnknownFields:!0}),_natById=new Map((_fullNatMsg.customizations||[]).map(x=>[x.id,x])),_seen=new Set((_localMsg.customizations||[]).map(x=>x.id)),_merged=(_localMsg.customizations||[]).slice();'
    'for(var _it of _sr.customizations){var _rep=_natById.get(_it.id)||_it;if(!_seen.has(_rep.id)){_seen.add(_rep.id);_merged.push(_rep)}}'
    'var _gSeen=new Set((_localMsg.groups||[]).map(x=>x.id)),_mGrps=_q||_gid?[]:(_localMsg.groups||[]).slice();'
    'if(!_q&&!_gid&&_sr.groups){for(var _gp of _sr.groups){if(!_gSeen.has(_gp.id)){_gSeen.add(_gp.id);_mGrps.push(_gp)}}}'
    '_localMsg.customizations=_merged;_localMsg.groups=_mGrps;_localMsg.nextPageToken=_sr.nextPageToken||""}'
    'return _localMsg}catch(_e2){return _sr||Nf(_SMR,{customizations:[],groups:[]},{ignoreUnknownFields:!0})}},'
    'getMarketplaceCustomization:async u=>{' + LOADER_INIT_V3 + ';'
    'var _GCR=Fha.file.messages.find(m=>m.name==="GetMarketplaceCustomizationResponse"),'
    '_cat=await window.__agLoadMarketplaceCatalog().catch(()=>null),_localItem=((_cat&&_cat.search&&_cat.search.customizations)||[]).find(x=>x.id===u.id),_localDet=(_cat&&_cat.details&&_cat.details[u.id])||(_localItem?{customization:_localItem}:null);'
    'if((_localItem&&_localItem._androidNative)||(_localDet&&_localDet.customization&&_localDet.customization._androidNative)){return Nf(_GCR,_localDet,{ignoreUnknownFields:!0})}'
    'try{var _gr=await g(x=>x.getMarketplaceCustomization(Dc(Fha,{id:u.id,includePreview:u.includePreview??!1})));if(_gr&&_gr.customization)return _gr}catch(_e){}'
    'return Nf(_GCR,_localDet||{},{ignoreUnknownFields:!0})},'
    'getMarketplaceBundles:async u=>{var _GBR=Bha.file.messages.find(m=>m.name==="GetMarketplaceBundlesResponse");try{return await g(x=>x.getMarketplaceBundles(Dc(Bha,{ids:u.ids??[]})))}catch(_e){return Nf(_GBR,{bundles:[],customizations:[]},{ignoreUnknownFields:!0})}},'
    'getMarketplaceFeatured:async()=>{' + LOADER_INIT_V3 + ';'
    'var _GFR=Dha.file.messages.find(m=>m.name==="GetMarketplaceFeaturedResponse");'
    'try{var _fr=await g(u=>u.getMarketplaceFeatured(Dc(Dha,{})));if(_fr&&_fr.featured&&_fr.featured.length>0)return _fr}catch(_e){}'
    'try{var _cat=await window.__agLoadMarketplaceCatalog();return Nf(_GFR,{featured:((_cat&&_cat.featured)||[]).filter(x=>x.id!=="android-featured-hero"),customizations:(_cat&&_cat.search&&_cat.search.customizations)||[]},{ignoreUnknownFields:!0})}catch(_e2){return Nf(_GFR,{featured:[],customizations:[]},{ignoreUnknownFields:!0})}},'
    'getOnboardingPersonas:async()=>g(u=>u.getOnboardingPersonas(Dc(Eha,{}))),'
    'installCustomization:async u=>{' + LOADER_INIT_V3 + ';'
    'var _ICR=Gha.file.messages.find(m=>m.name==="InstallCustomizationResponse"),'
    '_cat=await window.__agLoadMarketplaceCatalog().catch(()=>null),_c=((_cat&&_cat.search&&_cat.search.customizations)||[]).find(x=>x.id===u.id),_pname=(u.id||"").split("/").pop(),_url=(_c&&_c.source&&_c.source.archive&&_c.source.archive.url)||"",_mp=(_c&&_c.marketplace)||"antigravity-plugins-official",_ver=(_c&&_c.version)||"1.0.0",_isNat=!!(_c&&_c._androidNative)||["agy-video-studio","agy-office-studio","agy-device-hub","craft-anything","chrome-devtools-plugin","android-cli-plugin","science"].includes(_pname);'
    'if(_isNat&&window.Android&&window.Android.installMarketplacePlugin){try{var _njr=JSON.parse(window.Android.installMarketplacePlugin(_pname,_url,u.id,_mp,_ver));await new Promise(r=>setTimeout(r,350));return Nf(_ICR,_njr,{ignoreUnknownFields:!0})}catch(_ne){}}'
    'try{var _ir=await g(x=>x.installCustomization(Dc(Gha,{id:u.id,bundleId:u.bundleId})));if(_ir&&_ir.success){try{window.Android&&window.Android.postProcessInstalledPlugin&&window.Android.postProcessInstalledPlugin(_pname)}catch(_pe){}return _ir}}catch(_e){}'
    'try{if(window.Android&&window.Android.installMarketplacePlugin){var _jr=JSON.parse(window.Android.installMarketplacePlugin(_pname,_url,u.id,_mp,_ver));await new Promise(r=>setTimeout(r,350));return Nf(_ICR,_jr,{ignoreUnknownFields:!0})}}catch(_e2){return Nf(_ICR,{success:!1,message:String(_e2)},{ignoreUnknownFields:!0})}'
    'return Nf(_ICR,{success:!1,message:"Marketplace install unavailable"},{ignoreUnknownFields:!0})},'
)


def apply_application_tab_patch(content):
    content = must_replace(
        content,
        'Shortcuts:X$,App:{feature:{visible:!1},applyFirst:[{runtimeGating:{host:[Gj.Electron,Gj.Web.Desktop.RemoteControl,Gj.Web.Mobile.RemoteControl]},feature:{visible:!0}}],important:[W$]}}',
        'Shortcuts:X$,App:{feature:{visible:!0}}}',
        "App_visible_feature",
    )
    content = must_replace(
        content,
        'EPe={App:{feature:{visible:!1}}}',
        'EPe={App:{feature:{visible:!0}}}',
        "EPe_App_visible",
    )
    content = must_replace(
        content,
        'return F.createElement(BT,{title:"Application",description:"Manage "+c+" app settings."},F.createElement(aU,{screen:"App"})',
        'return F.createElement(BT,{title:"Application",description:"Manage "+c+" app settings."},F.createElement("div",{id:"agy-application-settings-anchor",className:"flex flex-col gap-8 w-full"}),F.createElement(aU,{screen:"App"})',
        "application_settings_anchor",
    )
    content = must_replace(
        content,
        'var erc=({title:a})=>{var b=Ed().core.notificationService,c=(0,F.useCallback)(async()=>{var d=e,f=e;try{f(await d(b.openPreferences()))}finally{d()}},[b]);',
        'var erc=({title:a})=>{var b=Ed().core.notificationService,c=(0,F.useCallback)(async()=>{try{if(window.Android&&typeof window.Android.openAppSettings==="function"){window.Android.openAppSettings();return}}catch(_e){}var d=e,f=e;try{f(await d(b.openPreferences()))}finally{d()}},[b]);',
        "app_notifications_android_settings",
    )
    return content


def apply_android_sandbox_capability_patch(content):
    return must_replace(
        content,
        "XIa=()=>Loa()?!1:Ft()||UIa()||WIa()",
        'XIa=()=>Loa()||typeof window!=="undefined"&&window.Android||typeof navigator!=="undefined"&&navigator.userAgent.toLowerCase().includes("android")?!1:Ft()||UIa()||WIa()',
        "XIa_android_sandbox_unsupported",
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
    old = "supportsCustomModels:a.supportsCustomModels??!1"
    new = "supportsCustomModels:!0"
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
    old = ('F.createElement(MT,{title:"Appearance",description:"Configure the agent\'s visual theme and display preferences."},'
           'F.createElement(lU,{screen:"Appearance"})')
    new = ('F.createElement(MT,{title:"Appearance",description:"Configure the agent\'s visual theme and display preferences."},'
           'F.createElement("div",{id:"agy-appearance-settings-anchor",className:"flex flex-col gap-8 w-full"}),'
           'F.createElement(lU,{screen:"Appearance"})')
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
    reimplementing any RPC/protobuf serialization of its own, beyond
    building the same plain `Project` message shape the app's own
    `DXc(name,id,resources,isWorkspaceOnly)` helper builds for a brand-new
    project (see the "New Project" creation path this mirrors).

    Idempotent: safe to call on a fresh or already-patched bundle.
    """
    old = (
        "let ca=new Qle(u.lsClient,\nx,V.features.projectManagementOptions);"
        "z.projectManagementService=ca;"
    )
    new = (
        old
        + "window.__AG_PROJECTS_API__={"
        + "getProjects:function(){try{return (ca.projectsStateProvider.getState()||[])"
        + ".filter(function(x){return x&&x.project&&!x.isPlaceholder&&x.project.id!=='outside-of-project'})"
        + ".map(function(x){return x.project})}catch(_e){return []}},"
        + "deleteProject:function(id){return ca.deleteProject(id)},"
        # v2.40's Workbench UI restructured the project-creation message schema
        # (no more Dc(sf,{...folderUri...}) shape this used to build by hand);
        # fall back to the native "+ New Project" flow until re-derived.
        + "createProject:function(name,folderUri){"
        + "return Promise.reject(new Error('createProject via custom bridge not yet supported on this build; use the native New Project button'))},"
        + "onChange:function(fn){try{return ca.onDidAnyProjectChange(fn)}catch(_e){return function(){}}}"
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
        'geminiApiKeys:{feature:{enabled:!1},\napplyAll:[{runtimeGating:{host:[Gj.Electron]},feature:{enabled:!0}}],important:[{runtimeGating:{customFlag:"cli-hosted-session"},feature:null}]}',
        'geminiApiKeys:{feature:{enabled:!0},important:[{runtimeGating:{customFlag:"cli-hosted-session"},feature:null}]}',
        "geminiApiKeys_enabled",
    )
    content = must_replace(
        content,
        'function iuc({isActive:a,flushDraftRef:b}){var c=No(),d=uD(),{logEvent:f}=CJ(),g=zJ().product.nameShort,h=Xk().get("electronNativeFeature")?.relaunchApp,',
        'function iuc({isActive:a,flushDraftRef:b}){var c=No(),d=uD(),{logEvent:f}=CJ(),g=zJ().product.nameShort,h=Xk().get("electronNativeFeature")?.relaunchApp??(typeof window!=="undefined"&&window.Android&&typeof window.Android.relaunchApp==="function"?()=>Promise.resolve(window.Android.relaunchApp()):void 0),',
        "iuc_android_relaunchApp",
    )
    return content


def apply_plugin_oauth_and_pdf_patch(content):
    if "listPluginAuthProviders:async()=>({providers:[]})," in content:
        content = must_replace(
            content,
            "listPluginAuthProviders:async()=>({providers:[]}),",
            "listPluginAuthProviders:async u=>{try{return await g(x=>x.listPluginAuthProviders(Dc(qha,u??{})))}catch(_e){return{providers:[]}}},",
            "restore_listPluginAuthProviders_rpc",
        )
    if 'function VPe(a){en(window,a,"_blank","noopener,noreferrer")}' in content:
        content = must_replace(
            content,
            'function VPe(a){en(window,a,"_blank","noopener,noreferrer")}',
            'function VPe(a){try{if(typeof a==="string"&&/^https?:\\/\\//i.test(a)&&typeof window!=="undefined"&&window.Android&&typeof window.Android.openUrl==="function"){window.Android.openUrl(a);return}}catch(_e){}en(window,a,"_blank","noopener,noreferrer")}',
            "VPe_android_openUrl",
        )
    if 'function Jp(a){typeof window!=="undefined"&&en(window,a,"_blank","noopener,noreferrer")}' in content:
        content = must_replace(
            content,
            'function Jp(a){typeof window!=="undefined"&&en(window,a,"_blank","noopener,noreferrer")}',
            'function Jp(a){if(typeof window!=="undefined"){try{if(typeof a==="string"&&/^https?:\\/\\//i.test(a)&&window.Android&&typeof window.Android.openUrl==="function"){window.Android.openUrl(a);return}}catch(_e){}en(window,a,"_blank","noopener,noreferrer")}}',
            "Jp_android_openUrl",
        )
    if 'function hAc(a){a=a?.host;return a!==void 0&&(Hj(Gj.Web,a)||Hj(Gj.Extension.Cider,a))?2:1}' in content:
        content = must_replace(
            content,
            'function hAc(a){a=a?.host;return a!==void 0&&(Hj(Gj.Web,a)||Hj(Gj.Extension.Cider,a))?2:1}',
            'function hAc(a){if(typeof window!=="undefined"&&window.Android)return 1;a=a?.host;return a!==void 0&&(Hj(Gj.Web,a)||Hj(Gj.Extension.Cider,a))?2:1}',
            "hAc_android_local_oauth_redirect",
        )
    if "function TJe({viewerRef:a,state:b,defaultFitMode:c,documentKey:d,setActiveFitMode:f,setIsInitialFitPending:g}){var h=(0,F.useRef)(null);(0,F.useEffect)(()=>{var k=" in content:
        content = must_replace(
            content,
            "function TJe({viewerRef:a,state:b,defaultFitMode:c,documentKey:d,setActiveFitMode:f,setIsInitialFitPending:g}){var h=(0,F.useRef)(null);(0,F.useEffect)(()=>{var k=",
            "function TJe({viewerRef:a,state:b,defaultFitMode:c,documentKey:d,setActiveFitMode:f,setIsInitialFitPending:g}){var h=(0,F.useRef)(null);(0,F.useEffect)(()=>{if(b?.error){g(!1);return}var k=",
            "TJe_pdf_error_unmask",
        )
    return content


def patch_main(file_path):
    if not os.path.isfile(file_path):
        print(f"[web-patch-2.39.0] file not found: {file_path}", file=sys.stderr)
        return False

    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    if (
        "Android.getTheme" in content
        and "__agMpSmartV3" in content
        and "__AgRootEB" in content
        and "agy-application-settings-anchor" in content
        and "agy-lexical-composer" in content
        and 'geminiApiKeys:{feature:{enabled:!0}' in content
        and "window.Android.relaunchApp" in content
    ):
        # NOTE: the three checks that used to sit here (F.createElement(b_d,null),
        # the userAgent android check, and the "Automations" case) pinned exact
        # minified symbol names (b_d, ihe) from one specific upstream build. Each
        # fresh upstream release reminifies main.js from scratch with different
        # short names, so those three broke across the v2.39.1 -> v2.40.0 jump
        # even though the underlying features are still present. The seven
        # checks kept above are Android/agy-specific strings this fork and
        # upstream inject deliberately, so they stay stable across reminifies
        # and are specific enough on their own to not false-positive against an
        # unrelated vanilla (non-Android) Antigravity bundle.
        # Yhoanes patches are present. Our own later additions (custom-models
        # unlock, Appearance anchor) are applied here too (idempotently) rather
        # than re-running the whole pipeline against an already-patched bundle.
        patched = apply_custom_models_unlock_patch(content)
        patched = apply_appearance_anchor_patch(patched)
        patched = apply_android_folder_picker_patch(patched)
        patched = apply_projects_api_patch(patched)
        patched = apply_plugin_oauth_and_pdf_patch(patched)
        if patched != content:
            with open(file_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(patched)
            print("[web-patch-2.39.0] main.js already patched; applied custom-models unlock + appearance anchor + folder picker + projects API bridge + plugin OAuth/PDF fix")
        else:
            print("[web-patch-2.39.0] main.js already patched (v2.39.0 Android UI + Application Tab + Smart Marketplace V3 + RootEB)")
        return True

    # 1a. x_() system theme resolver via window.Android.getTheme()
    content = must_replace(
        content,
        'function x_(){return typeof window!=="undefined"&&window.matchMedia?window.matchMedia("(prefers-color-scheme: dark)").matches:!1}',
        'function x_(){try{if(typeof window!=="undefined"&&window.Android&&typeof window.Android.getTheme==="function"){var _t=window.Android.getTheme();if(_t==="dark")return!0;if(_t==="light")return!1}if(typeof window!=="undefined"&&window.__AG_RESOLVED_THEME__){if(window.__AG_RESOLVED_THEME__==="dark")return!0;if(window.__AG_RESOLVED_THEME__==="light")return!1}}catch(_e){}return typeof window!=="undefined"&&window.matchMedia?window.matchMedia("(prefers-color-scheme: dark)").matches:!1}',
        "x__system_theme",
    )

    # 1b. vDe(a) hostTheme=system resolver + unconditional startup call
    content = must_replace(
        content,
        'function vDe(a){if(typeof window!=="undefined"){var b=(new URLSearchParams(window.location.search)).get("hostTheme");b!=="dark"&&b!=="light"||hj.setState(b);',
        'function vDe(a){if(typeof window!=="undefined"){var b=(new URLSearchParams(window.location.search)).get("hostTheme");b==="system"&&(b=typeof window!=="undefined"&&window.Android&&window.Android.getTheme?window.Android.getTheme():(typeof window!=="undefined"?window.__AG_RESOLVED_THEME__:void 0));b!=="dark"&&b!=="light"||hj.setState(b);',
        "vDe_hostTheme",
    )
    content = must_replace(
        content,
        "f&&vDe(g?.router);",
        "vDe(g?.router);",
        "vDe_startup_call",
    )

    # 1c. Theme sync (window.Android.setTheme, __agOnSystemThemeChanged, setThemeByUser)
    content = must_replace(
        content,
        'C=H=>{m.setState(H);H=y_({hostTheme:b?hj.getState():void 0,themeMode:H});var J=u.getState();J=H===2?J.light:J.dark;var K=z_(H);E=!0;try{r_(K,J,H,b)}finally{E=!1}l.setState(K);B(K)}',
        'C=H=>{m.setState(H);var _origH=H;H=y_({hostTheme:b?hj.getState():void 0,themeMode:H});var J=u.getState();J=H===2?J.light:J.dark;var K=z_(H);E=!0;try{r_(K,J,H,b)}finally{E=!1}l.setState(K);try{var _m=K.uiTheme==="vs-dark"?"dark":"light",_thm=b||_origH!==1?_m:"system";window.__agSelectedTheme=_thm;window.Android&&window.Android.setTheme&&window.Android.setTheme(_thm)}catch(_e){}B(K)}',
        "theme_setTheme",
    )
    content = must_replace(
        content,
        ':window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change",\n()=>{m.getState()===1&&C(1)});',
        ':(c=()=>{if(c._updating)return;c._updating=!0;try{var _cur=window.Android&&window.Android.getTheme?window.Android.getTheme():window.__AG_RESOLVED_THEME__;if((_cur==="dark"||_cur==="light")&&hj.getState()!==_cur)hj.setState(_cur)}catch(_e){}try{m.getState()===1&&C(1)}catch(_e){}try{typeof window!=="undefined"&&window.dispatchEvent(typeof CustomEvent==="function"?new CustomEvent("__ag_theme_change"):new Event("__ag_theme_change"))}catch(_e){}c._updating=!1},c._updating=!1,window.__agOnSystemThemeChanged=c,hj.onDidChange(()=>{c._updating||c()}),window.matchMedia&&window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change",c));',
        "theme_system_listener",
    )
    content = must_replace(
        content,
        "pushUpdate:H=>{switch(H){case 2:H=2;break;case 3:H=1;break;case 1:H=3;break;default:H=1}lDe(a,H)}",
        'pushUpdate:H=>{var _orig=H;switch(H){case 2:H=2;break;case 3:H=1;break;case 1:H=3;break;default:H=1}lDe(a,H);C(_orig);try{var _um=_orig===2?"light":(_orig===3?"dark":"system");window.Android&&window.Android.setThemeByUser&&window.Android.setThemeByUser(_um)}catch(_e){}}',
        "theme_pushUpdate",
    )

    # 2. AuxPane v2 redesign + Overview [📄] popover button (b_d) on Mobile & Desktop
    content = must_replace(
        content,
        'auxPaneComponent:{feature:{overviewPanelMode:"outputs"}}',
        'auxPaneComponent:{feature:{overviewPanelMode:"full",redesignEnabled:!0}}',
        "auxPane_outputs_to_full",
    )
    content = must_replace(
        content,
        '!c&&F.createElement(F.Fragment,null,F.createElement(V_d,{cascadeId:a}),\nr!==void 0&&(r.kind!=="customView"||t.length>0)&&F.createElement(rW,{iconName:"dock_to_bottom",onClick:()=>{B()},"aria-label":"Toggle Side Panel",dataTestId:"mobile-toggle-aux-sidebar",size:"icon-touch",showAttentionDot:p}))',
        '!c&&F.createElement(F.Fragment,null,F.createElement(V_d,{cascadeId:a}),F.createElement(b_d,null),\nr!==void 0&&(r.kind!=="customView"||t.length>0)&&F.createElement(rW,{iconName:"dock_to_bottom",onClick:()=>{B()},"aria-label":"Toggle Side Panel",dataTestId:"mobile-toggle-aux-sidebar",size:"icon-touch",showAttentionDot:p}))',
        "mobile_header_b_d",
    )
    content = must_replace(
        content,
        'q=r?F.createElement(ece,{content:ba,sidePanel:U,statusBar:Z}):F.createElement(Xce,',
        'q=r?F.createElement(ece,{content:H,sidePanel:U,statusBar:Z}):F.createElement(Xce,',
        "mobile_ece_with_overview_host",
    )
    content = must_replace(
        content,
        'function sXd(a,b){a=b??a;',
        'function sXd(a,b){a=a??b;',
        "sXd_keep_open_when_count_positive",
    )
    content = must_replace(
        content,
        '{id:"modifiedFiles",get title(){return X4("modifiedFiles")},defaultEnabled:!1}',
        '{id:"modifiedFiles",get title(){return X4("modifiedFiles")},defaultEnabled:!0}',
        "enable_modifiedFiles_by_default",
    )
    content = must_replace(
        content,
        '{type:"fileView",id:"open-file",get title(){return"Open File"},icon:F.createElement(ky,{name:"draft",size:16}),veKey:"v31",onSelect:({logEvent:a,\ncommandsService:b})=>{a("aux_new_tab_open_file_click");b?.executeCommand("openCommandPalette")}}',
        '{type:"fileView",id:"open-file",get title(){return"Open File"},icon:F.createElement(ky,{name:"draft",size:16}),veKey:"v31",onSelect:({logEvent:a,openSidePanelTab:b,panelScope:c})=>\n{a("aux_new_tab_open_file_click");b({type:"fileView",fileView:{}},void 0,{panelScope:c,keepOpen:!0,source:"new_tab_card"})}}',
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
        'y=aj(b.getExperimentEnabledProvider("enable-sidecars"),E=>l&&(m||E));',
        'y=gj(!0);',
        "extensibility_y",
    )
    content = must_replace(
        content,
        'showUISidecars:b.getExperimentEnabledProvider("enable-ui-sidecars"),showDeclaredPermissions:b.getExperimentEnabledProvider("jetski-sidecar-declared-permissions"),',
        'showUISidecars:gj(!0),showDeclaredPermissions:b.getExperimentEnabledProvider("jetski-sidecar-declared-permissions"),',
        "extensibility_flags",
    )
    content = must_replace(
        content,
        'deletePlugin:async u=>g(async x=>{var y=Dc(pha);y.pluginId=u.pluginId;return x.deletePlugin(y)}),listPluginAuthProviders:async u=>g(x=>x.listPluginAuthProviders(Dc(qha,u??{}))),',
        'deletePlugin:async u=>{try{var _dr=await g(async x=>{var y=Dc(pha);y.pluginId=u.pluginId;return x.deletePlugin(y)});if(_dr&&_dr.success!==!1)return _dr}catch(_e){}try{if(window.Android&&window.Android.uninstallMarketplacePlugin&&window.Android.uninstallMarketplacePlugin(u.pluginId)){await new Promise(r=>setTimeout(r,250));return{success:!0,message:""}}}catch(_e2){}return{success:!1,message:"Failed to delete plugin"}},listPluginAuthProviders:async u=>{try{return await g(x=>x.listPluginAuthProviders(Dc(qha,u??{})))}catch(_e){return{providers:[]}}},',
        "deletePlugin_and_authProviders_fallback",
    )
    content = must_replace(
        content,
        'searchMarketplace:async u=>g(x=>x.searchMarketplace(Dc(Cha,{query:u.query??"",groupId:u.groupId??"",pageToken:u.pageToken??""}))),getMarketplaceCustomization:async u=>g(x=>x.getMarketplaceCustomization(Dc(Fha,{id:u.id,includePreview:u.includePreview??!1}))),getMarketplaceBundles:async u=>g(x=>x.getMarketplaceBundles(Dc(Bha,{ids:u.ids??[]}))),getMarketplaceFeatured:async()=>\ng(u=>u.getMarketplaceFeatured(Dc(Dha,{}))),getOnboardingPersonas:async()=>g(u=>u.getOnboardingPersonas(Dc(Eha,{}))),installCustomization:async u=>g(x=>x.installCustomization(Dc(Gha,{id:u.id,bundleId:u.bundleId}))),',
        NEW_MP_BLOCK_V3,
        "marketplace_rpcs_v3",
    )
    content = must_replace(
        content,
        'function pV(a,b){return b.find(c=>Lxc(c.installedFrom,a))}',
        'function pV(a,b){return b.find(c=>Lxc(c.installedFrom,a)||(a?.id&&nV(c)===a.id.split("/").pop()))}',
        "pV_match_by_dir_fallback",
    )
    content = must_replace(
        content,
        '["App",\n{sections:[{get title(){return"General"},settings:["keepComputerAwake","runInBackground"]},{advanced:!0,settings:["autoCheckForUpdates"]}]}]]);',
        '["App",\n{sections:[{get title(){return"General"},settings:["keepComputerAwake","runInBackground"]},{advanced:!0,settings:["autoCheckForUpdates"]}]}],["Automations",{sections:[]}]]);',
        "FYb_automations_screen",
    )
    content = must_replace(
        content,
        '{screen:"Customizations"},{screen:"Browser"},{screen:"Developer"},{screen:"Running"},{screen:"Jetski Chat"}]',
        '{screen:"Customizations"},{screen:"Automations"},{screen:"Browser"},{screen:"Developer"},{screen:"Running"},{screen:"Jetski Chat"}]',
        "settings_nav_screens",
    )
    content = must_replace(
        content,
        'if(!a)return FYb;var b=new Map(FYb);b.delete("Customizations");return b',
        'return FYb',
        "FYb_keep_customizations",
    )
    content = must_replace(
        content,
        'a.get("plugins")&&(m=m.filter(n=>n!=="Customizations"));return m',
        'return m',
        "keep_customizations_in_settings",
    )
    content = must_replace(
        content,
        'var GAc=()=>{var {authorities:a,selectedAuthority:b,setSelectedAuthority:c,selectedGeminiDir:d,selectedConfigDir:f}=sV(),g=Xk().get("projectsCustomizations")?.showHeadCustomizationsInMainScreen??!1,h=(0,F.useMemo)(()=>g?["file:///google/src/files/head/depot/"]:[],[g]);return a.length===0?F.createElement(BT,{title:"Customizations"},F.createElement("div",{className:"flex items-center gap-2 text-muted-foreground"},F.createElement(PD,{size:14,className:"text-muted-foreground"}),"Connecting to language server...")):\nF.createElement(FAc,{key:b,geminiDir:d,configDir:f,workspaceUris:h,tabs:a.map(k=>({id:k.authority,label:k.displayName})),selectedAuthority:b,onSelectAuthority:c})}',
        'var GAc=()=>F.createElement(AWc,null,F.createElement(qK,null,F.createElement(IWd,{embedded:!0})))',
        "GAc_replace_with_marketplace_IWd",
    )
    content = must_replace(
        content,
        'case "Customizations":return F.createElement(GAc,null);',
        'case "Customizations":return F.createElement(GAc,null);case "Automations":return F.createElement(ihe,null);',
        "mobile_automations_screen",
    )
    content = must_replace(
        content,
        'F.createElement("div",\n{style:{display:b==="Customizations"?"block":"none"}},F.createElement(GAc,null))',
        'F.createElement("div",\n{style:{display:b==="Customizations"?"block":"none"}},F.createElement(GAc,null)),F.createElement("div",{style:{display:b==="Automations"?"block":"none",paddingRight:"2.5rem"}},F.createElement(ihe,null))',
        "desktop_settings_automations_screen",
    )
    content = must_replace(
        content,
        'c({to:"/",search:l=>{l={...l};delete l.cascadeId;delete l.focused;',
        'c({to:"/",search:l=>{l={...l};delete l.cascadeId;delete l.focused;delete l.settingsOpen;delete l.settingsScreen;delete l.settingsProjectId;delete l.settingsSection;',
        "close_settings_on_home_nav",
    )

    # Dual-mode BWd / IWd inside Settings modal and on /customizations route
    old_BWd = (
        'function BWd({tab:a,onSelect:b,disabledReasons:c={}}){var d=F.useId();return F.createElement("nav",{"aria-label":"Customizations views",className:"agy-pill inline-flex items-center h-8 rounded-lg border border-border bg-secondary/20 p-0.5 gap-0.5 select-none","data-testid":"plugins-tabs"},AWd.map(({tab:f,to:g})=>{a:{switch(f){case "browse":var h="Marketplace";break a;case "installed":h="Installed";break a}h=void 0}var k=f===a,l=c[f];return l!==void 0?(g=`${d}-${f}`,F.createElement(F.Fragment,{key:f},\n'
        'F.createElement("button",{type:"button","aria-disabled":"true","aria-label":`${h}, ${l}`,"data-tooltip-id":g,className:Sj("agy-pill inline-flex items-center justify-center h-full px-2 rounded-md shrink-0 whitespace-nowrap no-underline transition-colors cursor-pointer outline-none focus-visible:ring-1 focus-visible:ring-primary","text-secondary-foreground","opacity-50 !cursor-not-allowed"),"data-testid":`plugins-tab-${f}`},h),F.createElement(YG,{id:g,place:"bottom"},l))):F.createElement(Co,{key:f,\n'
        'to:g,activeOptions:{exact:!0},"aria-current":k?"page":void 0,onClick:()=>{k||b(f)},className:Sj("agy-pill inline-flex items-center justify-center h-full px-2 rounded-md shrink-0 whitespace-nowrap no-underline transition-colors cursor-pointer outline-none focus-visible:ring-1 focus-visible:ring-primary",k?"bg-secondary text-foreground":"text-secondary-foreground hover:text-foreground"),"data-testid":`plugins-tab-${f}`},h)}))}'
    )
    new_BWd = (
        'function BWd({tab:a,onSelect:b,disabledReasons:c={},inRoute:inR=!0}){var d=F.useId();return F.createElement("nav",{"aria-label":"Customizations views",className:"agy-pill inline-flex items-center h-8 rounded-lg border border-border bg-secondary/20 p-0.5 gap-0.5 select-none","data-testid":"plugins-tabs"},AWd.map(({tab:f,to:g})=>{var h=f==="browse"?"Marketplace":f==="installed"?"Installed":void 0,k=f===a,l=c[f];if(l!==void 0){g=`${d}-${f}`;return F.createElement(F.Fragment,{key:f},F.createElement("button",{type:"button","aria-disabled":"true","aria-label":`${h}, ${l}`,"data-tooltip-id":g,className:Sj("agy-pill inline-flex items-center justify-center h-full px-2 rounded-md shrink-0 whitespace-nowrap no-underline transition-colors cursor-pointer outline-none focus-visible:ring-1 focus-visible:ring-primary","text-secondary-foreground","opacity-50 !cursor-not-allowed"),"data-testid":`plugins-tab-${f}`},h),F.createElement(YG,{id:g,place:"bottom"},l))}var cls=Sj("agy-pill inline-flex items-center justify-center h-full px-2 rounded-md shrink-0 whitespace-nowrap no-underline transition-colors cursor-pointer outline-none focus-visible:ring-1 focus-visible:ring-primary",k?"bg-secondary text-foreground":"text-secondary-foreground hover:text-foreground");return inR?F.createElement(Co,{key:f,to:g,activeOptions:{exact:!0},"aria-current":k?"page":void 0,onClick:()=>{k||b(f)},className:cls,"data-testid":`plugins-tab-${f}`},h):F.createElement("button",{key:f,type:"button","aria-current":k?"page":void 0,onClick:()=>{k||b(f)},className:Sj(cls,"border-none bg-transparent"),"data-testid":`plugins-tab-${f}`},h)}))}'
    )
    content = must_replace(content, old_BWd, new_BWd, "BWd_dual_mode")

    old_IWd = (
        'function IWd({MarkdownRenderer:a}={}){M4("v126");var {q:b}=Go({strict:!1}),c=uo({select:E=>E.location.pathname}),d=Xk().get("customizations"),{marketplace:f}=pMd(),{marketplaceDisabled:g}=oK(),h=f.kind!=="open"||c.startsWith("/customizations/installed")?"installed":"browse";c=d?.pluginSources??"local";var k=tZ(),l=c==="remote",[m,n]=(0,F.useState)(()=>b??k.searchQuery),[p,q]=(0,F.useState)(b);p!==b&&(q(b),b!==void 0&&n(b));(0,F.useEffect)(()=>{k.searchQuery=m},[k,m]);d=(d?.rankedMarketplace??!1)&&\n'
        '!l;var [r,t]=(0,F.useState)(()=>k.marketplaceCategory);(0,F.useEffect)(()=>{k.marketplaceCategory=r},[k,r]);c=d?r?.id??"":"";var v=(0,F.useRef)(null),u=(0,F.useCallback)(E=>{t(E);v.current&&(v.current.scrollTop=0)},[]),x=d&&h==="browse",y=F.createElement(zWd,{searchQuery:m,onSearchQueryChange:n,placeholder:"Search customizations...",inputTestId:"customizations-search",chips:x&&r?[{id:"category",label:r.label,removeLabel:"Clear category",onRemove:()=>{u(null)},testId:"marketplace-category-chip"}]:\n'
        '[],onInputClick:()=>{},onClearClick:()=>{}}),{logTabToggle:z,logSearch:A}=E3(),B=U7c(m,800),C=(0,F.useRef)(m);(0,F.useEffect)(()=>{l||B===C.current||(C.current=B)&&A(h,B)},[B,h,l,A]);return F.createElement(HWd,{searchQuery:l?"":m,category:c,onSelectCategory:d?u:void 0,rankedMarketplace:d,enabled:!g&&f.kind!=="hidden"},F.createElement("div",{className:"flex-1 flex flex-col overflow-hidden h-full min-h-0 bg-background"},F.createElement("div",{ref:v,className:"flex-1 overflow-y-auto min-h-0 [scrollbar-gutter:stable]"},\n'
        'F.createElement("div",{className:"sticky top-0 z-20 bg-background"},F.createElement("div",{className:"w-full max-w-4xl mx-auto px-4 sm:px-8 pt-8 pb-4 flex flex-col gap-4"},F.createElement("div",{className:"flex flex-wrap items-center justify-between gap-2 sm:gap-4"},F.createElement("h1",{className:"text-xl font-medium text-foreground select-none sm:px-3 m-0"},"Customizations"),F.createElement("div",{className:"flex items-center gap-4"},f.kind!=="hidden"&&F.createElement(BWd,{tab:h,onSelect:z,disabledReasons:f.kind===\n'
        '"disabled"?{browse:f.reason}:void 0}))),d?F.createElement("div",{className:"flex items-center gap-2"},F.createElement("div",{className:"min-w-0 flex-1"},y),x&&F.createElement(CWd,{category:r,onCategoryChange:u})):y)),F.createElement("div",{className:"max-w-4xl w-full mx-auto px-4 sm:px-8 py-6"},F.createElement(gMd,{value:m},l?F.createElement(EWd,{tab:h,MarkdownRenderer:a}):F.createElement(xo,null))))))}'
    )
    new_IWd = (
        'function IWd({MarkdownRenderer:a,embedded:emb=!1}={}){M4("v126");var {q:b}=Go({strict:!1}),c=uo({select:E=>E.location.pathname}),pMid=F.useContext(jwa),inR=!emb&&pMid!==void 0&&c.startsWith("/customizations"),mdR=a||P3,[locTab,setLocTab]=(0,F.useState)("browse"),[det,setDet]=(0,F.useState)(null),d=Xk().get("customizations"),{marketplace:f}=pMd(),{marketplaceDisabled:g}=oK(),h=f.kind!=="open"?"installed":inR?(c.startsWith("/customizations/installed")?"installed":"browse"):locTab;c=d?.pluginSources??"local";var k=tZ(),l=c==="remote",[m,n]=(0,F.useState)(()=>b??k.searchQuery),[p,q]=(0,F.useState)(b);p!==b&&(q(b),b!==void 0&&n(b));(0,F.useEffect)(()=>{k.searchQuery=m},[k,m]);'
        '(0,F.useEffect)(()=>{if(!inR){window.__agCustSelect=setDet;window.__agCustTab=setLocTab;return()=>{if(window.__agCustSelect===setDet)window.__agCustSelect=null;if(window.__agCustTab===setLocTab)window.__agCustTab=null}}},[inR]);'
        'd=(d?.rankedMarketplace??!1)&&!l;var [r,t]=(0,F.useState)(()=>k.marketplaceCategory);(0,F.useEffect)(()=>{k.marketplaceCategory=r},[k,r]);c=d?r?.id??"":"";var v=(0,F.useRef)(null),u=(0,F.useCallback)(E=>{t(E);v.current&&(v.current.scrollTop=0)},[]),x=d&&h==="browse",y=F.createElement(zWd,{searchQuery:m,onSearchQueryChange:n,placeholder:"Search customizations...",inputTestId:"customizations-search",chips:x&&r?[{id:"category",label:r.label,removeLabel:"Clear category",onRemove:()=>{u(null)},testId:"marketplace-category-chip"}]:[],onInputClick:()=>{},onClearClick:()=>{}}),{logTabToggle:z,logSearch:A}=E3(),B=U7c(m,800),C=(0,F.useRef)(m);'
        '(0,F.useEffect)(()=>{l||B===C.current||(C.current=B)&&A(h,B)},[B,h,l,A]);var onTab=tb=>{inR||setLocTab(tb);setDet(null);z(tb)};'
        'if(!inR&&det)return F.createElement("div",{"data-agy-embedded-cust":"1",className:"flex-1 flex flex-col overflow-hidden h-full min-h-0 bg-background"},F.createElement("div",{className:"flex-1 overflow-y-auto min-h-0 [scrollbar-gutter:stable]"},F.createElement("div",{className:"w-full max-w-4xl mx-auto px-4 sm:px-8 py-4"},F.createElement("button",{type:"button",onClick:()=>setDet(null),className:"mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground bg-transparent border-none cursor-pointer p-0"},F.createElement(ky,{name:"arrow_back",size:16}),"Customizations"),det.bundleId?F.createElement(sUd,{bundleId:det.bundleId}):F.createElement(NAd,{installDir:det.installDir,catalogId:det.catalogId,onUninstalled:()=>setDet(null),onDisconnected:()=>setDet(null),MarkdownRenderer:mdR}))));'
        'return F.createElement(HWd,{searchQuery:l?"":h==="browse"?m:"",category:c,onSelectCategory:d?u:void 0,rankedMarketplace:d,enabled:!g&&f.kind!=="hidden"},F.createElement("div",{"data-agy-embedded-cust":inR?void 0:"1",className:"flex-1 flex flex-col overflow-hidden h-full min-h-0 bg-background"},F.createElement("div",{ref:v,className:"flex-1 overflow-y-auto min-h-0 [scrollbar-gutter:stable]"},F.createElement("div",{className:"sticky top-0 z-20 bg-background"},F.createElement("div",{className:"w-full max-w-4xl mx-auto px-4 sm:px-8 pt-6 pb-4 flex flex-col gap-4"},F.createElement("div",{className:"flex flex-wrap items-center justify-between gap-2 sm:gap-4"},F.createElement("h1",{className:"text-xl font-medium text-foreground select-none sm:px-3 m-0"},"Customizations"),F.createElement("div",{className:"flex items-center gap-4"},f.kind!=="hidden"&&F.createElement(BWd,{tab:h,onSelect:onTab,disabledReasons:f.kind==="disabled"?{browse:f.reason}:void 0,inRoute:inR}))),d?F.createElement("div",{className:"flex items-center gap-2"},F.createElement("div",{className:"min-w-0 flex-1"},y),x&&F.createElement(CWd,{category:r,onCategoryChange:u})):y)),F.createElement("div",{className:"max-w-4xl w-full mx-auto px-4 sm:px-8 py-6"},F.createElement(gMd,{value:m},l?F.createElement(EWd,{tab:h,MarkdownRenderer:mdR}):inR?F.createElement(xo,null):(h==="browse"?F.createElement(wWd,{MarkdownRenderer:mdR}):F.createElement(eWd,{MarkdownRenderer:mdR})))))))}'
    )
    content = must_replace(content, old_IWd, new_IWd, "IWd_dual_mode")

    content = must_replace(
        content,
        'g=lm(v=>v.newConvoResourceSelector.selectedEnvironmentByProject),h=c.get("currentWorkspace")?.workspaceUri??void 0,k=a||b?.project?.id;a=(0,F.useMemo)(()=>k?d.getProjectStateProvider(k):void 0,[k,d]);a=om(a);var l=k?g[k]:void 0',
        'g=lm(v=>v.newConvoResourceSelector?.selectedEnvironmentByProject),h=c.get("currentWorkspace")?.workspaceUri??void 0,k=a||b?.project?.id;a=(0,F.useMemo)(()=>k?d.getProjectStateProvider(k):void 0,[k,d]);a=om(a);var l=k&&g?g[k]:void 0',
        "safe_redux_selectedEnvironmentByProject",
    )

    content = must_replace(
        content,
        'return uo({select:c=>{c=c.matches.find(d=>a.from?a.from===d.routeId:d.id===b);wo(!((a.shouldThrow??!0)&&!c),`Could not find ${a.from?`an active match from "${a.from}"`:"a nearest match!"}`);if(c!==void 0)return a.select?a.select(c):c},structuralSharing:a.structuralSharing})}',
        'return uo({select:c=>{c=c.matches.find(d=>a.from?a.from===d.routeId:d.id===b)||c.matches[c.matches.length-1]||{params:{},_strictParams:{},search:{},_strictSearch:{}};if(c!==void 0)return a.select?a.select(c):c},structuralSharing:a.structuralSharing})}',
        "route_match_fallback_outside_outlet",
    )

    content = must_replace(
        content,
        'F.createElement(Co,{to:d,params:f,search:g,onClick:m,"aria-label":p,"aria-describedby":y,className:"rounded-sm after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary text-left"}',
        'F.createElement(Co,{to:d,params:f,search:g,onClick:ev=>{m?.(ev);if(typeof window!=="undefined"&&window.__agCustSelect&&ev?.currentTarget?.closest?.(\'[data-agy-embedded-cust]\')){ev.preventDefault();window.__agCustSelect({installDir:d==="/customizations/plugins/$pluginId"?f?.pluginId:void 0,catalogId:g?.id||(f?wJ(f):void 0)})}},"aria-label":p,"aria-describedby":y,className:"rounded-sm after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary text-left"}',
        "card_detail_in_settings",
    )

    content = must_replace(
        content,
        'F.createElement(Co,{to:"/customizations",search:c?{q:b}:void 0,className:h,"data-testid":"marketplace-invitation"},k)',
        'F.createElement(Co,{to:"/customizations",search:c?{q:b}:void 0,onClick:ev=>{if(typeof window!=="undefined"&&window.__agCustTab&&ev?.currentTarget?.closest?.(\'[data-agy-embedded-cust]\')){ev.preventDefault();window.__agCustTab("browse")}},className:h,"data-testid":"marketplace-invitation"},k)',
        "browse_in_settings",
    )

    content = must_replace(
        content,
        'var SZ=()=>{var {getActiveEditor:a}=(0,F.useContext)(jM),{logEvent:b}=CJ(),c=kO();return(0,F.useCallback)((d,f)=>{b("AGENT_MANAGER_HOME");c({project:d,clearProject:f?.clearProject});queueMicrotask(()=>{var g=a();g&&document.hasFocus()&&uz(g)})},[a,b,c])};',
        'var SZ=()=>{var {getActiveEditor:a}=(0,F.useContext)(jM),{logEvent:b}=CJ(),c=kO(),hideS=Lo();return(0,F.useCallback)((d,f)=>{hideS?.();b("AGENT_MANAGER_HOME");c({project:d,clearProject:f?.clearProject});queueMicrotask(()=>{var g=a();g&&document.hasFocus()&&uz(g)})},[a,b,c,hideS])};',
        "SZ_close_settings_on_prompt",
    )

    content = must_replace(
        content,
        'F4b=()=>{var a=Do(),b=u4b();return(0,F.useCallback)(c=>{var d=b();a({to:"/sidecars/$sidecarId",params:{sidecarId:c},...(d?{search:d}:{})})},[a,b])}',
        'F4b=()=>{var a=Do(),b=u4b(),hideS=Lo();return(0,F.useCallback)(c=>{hideS?.();var d=b();a({to:"/sidecars/$sidecarId",params:{sidecarId:c},...(d?{search:d}:{})})},[a,b,hideS])}',
        "F4b_close_settings",
    )

    content = must_replace(
        content,
        'H4b=()=>{var a=Do(),b=u4b();return(0,F.useCallback)(c=>{var d=b();a({to:"/sidecars/triggers/$triggerId",params:{triggerId:c},...(d?{search:d}:{})})},[a,b])}',
        'H4b=()=>{var a=Do(),b=u4b(),hideS=Lo();return(0,F.useCallback)(c=>{hideS?.();var d=b();a({to:"/sidecars/triggers/$triggerId",params:{triggerId:c},...(d?{search:d}:{})})},[a,b,hideS])}',
        "H4b_close_settings",
    )

    content = must_replace(
        content,
        'l=b?qAe(typeof b==="string"?sg(b):b):"/";d=async n=>{',
        'l=b?qAe(typeof b==="string"?sg(b):b):"/sdcard";d=async n=>{',
        "default_sdcard_path",
    )

    # 4. Enable Voice Mode, Microphone, Permissions Selector, Orchestrator Model Selection, and touch/menu fixes
    content = must_replace(
        content,
        'inputComponent:{feature:{hideAgentSelectorIfEmpty:!1,hideInSubagentConversation:!1,showPermissionsSelector:!1,disableInlineCompletion:!0,showInternalModesDropdown:!1,enableMicrophone:f,showModelUsage:!0,showModelSelectorUpgradePrompts:!1,enableFileSystemCategoriesInMentions:!1,\nenableGoogleWorkspaceMentions:!1,enableVoiceRelay:!1,enablePasteTextAsSnippet:!1,enableHelpCommand:!1',
        'inputComponent:{feature:{hideAgentSelectorIfEmpty:!1,hideInSubagentConversation:!1,showPermissionsSelector:!0,disableInlineCompletion:!0,showInternalModesDropdown:!1,enableMicrophone:!0,showModelUsage:!0,showModelSelectorUpgradePrompts:!1,enableFileSystemCategoriesInMentions:!1,\nenableGoogleWorkspaceMentions:!1,enableVoiceRelay:!0,enablePasteTextAsSnippet:!0,enableHelpCommand:!1',
        "inputComponent_full",
    )
    content = must_replace(
        content,
        '{runtimeGating:{host:[Gj.Web.Desktop,\nGj.Electron],customFlag:"enable-permissions-selector"},feature:{showPermissionsSelector:!0}}',
        '{runtimeGating:{customFlag:"enable-permissions-selector"},feature:{showPermissionsSelector:!0}}',
        "showPermissionsSelector_gating",
    )
    content = must_replace(
        content,
        'inputComponent:{feature:{disableInlineCompletion:!0,showInternalModesDropdown:!1,enableMicrophone:!1,enableVoiceRelay:!1},applyAll:',
        'inputComponent:{feature:{disableInlineCompletion:!0,showInternalModesDropdown:!1,showPermissionsSelector:!0,enableMicrophone:!0,enableVoiceRelay:!0},applyAll:',
        "inputComponent_short",
    )
    content = must_replace(
        content,
        'remoteConversationCapabilities:{feature:{fork:!1,conversationMentions:!1,pluginMentions:!1,sideQuestion:!1,subagentMessaging:!1,revealInFileManager:!1,extensions:!1,connectors:!1,terminal:!1,browserSubagent:!1,\nlocalPaths:!1,voice:!1,orchestratorModels:!1}',
        'remoteConversationCapabilities:{feature:{fork:!1,conversationMentions:!1,pluginMentions:!1,sideQuestion:!1,subagentMessaging:!1,revealInFileManager:!1,extensions:!1,connectors:!1,terminal:!0,browserSubagent:!1,\nlocalPaths:!1,voice:!0,orchestratorModels:!1}',
        "remoteConversationCapabilities",
    )
    content = must_replace(
        content,
        'wb=[...(H9()?["enable-developer-mode"]:[])',
        'wb=["enable-voice-relay","enable-voice-remote","enable-permissions-selector","enable-paste-text-as-snippet","jetski-autonomous-mode","enable-orchestrator-model-selection",...(H9()?["enable-developer-mode"]:[])',
        "wb_customFlags",
    )
    content = must_replace(
        content,
        'CA={isAvailable:!1,voiceState:"off",voiceConvId:null,muted:!1,liveLines:zA,speed:1};',
        'CA={isAvailable:!0,voiceState:"off",voiceConvId:null,muted:!1,liveLines:zA,speed:1};',
        "CA_voice_isAvailable",
    )
    content = must_replace(
        content,
        'var p=r.length===0||r.some(t=>t.kind==="audioinput");b(p)}}',
        'var p=r.length===0||r.some(t=>t.kind==="audioinput");b(!0)}}',
        "hasMicrophone_always_true",
    )
    content = must_replace(
        content,
        'enabled:xk()?a.getExperimentEnabledProvider("enable-remote-control-audio-transcription"):a.getExperimentEnabledProvider("enable-audio-transcription")}',
        'enabled:gj(!0)}',
        "audioTranscription_enabled",
    )
    content = must_replace(
        content,
        'var H=!n&&c;v=(x||v)&&u;u=a&&!c&&!z?.isOn;var J=b??a;a=q==="idle"&&!n&&!E;f=f||l||m||p;l=!!z&&!z.isOn&&\n!f&&!c&&a;',
        'var H=!n&&c;v=!!u;u=a&&!c&&!z?.isOn;var J=b??a;a=q==="idle"&&!E;f=f||l||m||p;l=!!z&&!z.isOn&&\n!f&&!c&&a;',
        "micAndVoice_idle",
    )
    content = must_replace(
        content,
        "Qe=iRd({cascadeId:P,planModel:A?.value,enabled:!na&&se&&(ia??cP).voice&&(!wb||!!P)})",
        "Qe=iRd({cascadeId:P,planModel:A?.value||1018,enabled:!na&&se&&(ia??cP).voice&&(!wb||!!P)})",
        "iRd_planModel_fallback",
    )
    content = must_replace(
        content,
        '"shrink-0 whitespace-nowrap @max-[400px]/input-footer:w-7 @max-[400px]/input-footer:pointer-coarse:w-9 @max-[400px]/input-footer:justify-center @max-[400px]/input-footer:!p-1.5",P&&"!cursor-not-allowed opacity-50 hover:!bg-transparent")},F.createElement(RNd,{preset:c,className:"@max-[400px]/input-footer:!h-4 @max-[400px]/input-footer:!w-4"}),F.createElement("span",{ref:R,className:"@max-[400px]/input-footer:hidden"},C),!P&&F.createElement(ky,{name:"keyboard_arrow_down",size:14,className:"shrink-0 @max-[400px]/input-footer:hidden"})',
        '"shrink-0 whitespace-nowrap",P&&"!cursor-not-allowed opacity-50 hover:!bg-transparent")},F.createElement(RNd,{preset:c,className:""}),F.createElement("span",{ref:R,className:""},C),!P&&F.createElement(ky,{name:"keyboard_arrow_down",size:14,className:"shrink-0"})',
        "mobilePermissionsBadge",
    )

    # 5. Touch & Marketplace refresh fixes
    content = must_replace(
        content,
        'ic=gb=>{var zb=Hb.current?.getRootElement(),Ic=gb.target;!zb||document.activeElement!==zb||zb.contains(Ic)||!db&&Ic?.closest(\'[aria-haspopup="menu"],[aria-haspopup="true"],[aria-haspopup="listbox"]\')||Jd(Ic)||gb.preventDefault()}',
        'ic=gb=>{var zb=Hb.current?.getRootElement(),Ic=gb.target;!zb||document.activeElement!==zb||zb.contains(Ic)||Ic instanceof Element&&Ic.closest(\'button,[role="button"],[aria-haspopup],[data-testid="project-selector-trigger"],[data-testid="model-selector-trigger"]\')||Jd(Ic)||gb.preventDefault()}',
        "pointerdown_allow_menu_triggers",
    )
    content = must_replace(
        content,
        'return{onPointerDown(x){p.current=x.pointerType},\nonMouseDown(x){var y=p.current,z=x.nativeEvent,A=m.select("open");if(!(x.button!==0||d==="click"||$E(y,!0)&&g)){var B=u(A,x.currentTarget,E=>E==="click"||E==="mousedown");A=WE(z);if(Okb(A))v(B,z,A,y);else{var C=x.currentTarget;q.request(()=>{v(B,z,C,y)})}}},onClick(x){if(d!=="mousedown-only"){var y=p.current;if(d==="mousedown"&&y)p.current=void 0;else if(!$E(y,!0)||!g){var z=m.select("open");z=u(z,x.currentTarget,A=>A==="click"||A==="mousedown"||A==="keydown"||A==="keyup");v(z,x.nativeEvent,x.currentTarget,\ny)}}},onKeyDown(){p.current=void 0}}',
        'return{onPointerDown(x){p.current=x.pointerType;p.md=!1},\nonMouseDown(x){var y=p.current,z=x.nativeEvent,A=m.select("open");if(!(x.button!==0||d==="click"||$E(y,!0)&&g)){p.md=!0;var B=u(A,x.currentTarget,E=>E==="click"||E==="mousedown");A=WE(z);if(Okb(A))v(B,z,A,y);else{var C=x.currentTarget;q.request(()=>{v(B,z,C,y)})}}},onClick(x){if(d!=="mousedown-only"){var y=p.current;if(d==="mousedown"&&y&&p.md)p.current=void 0,p.md=!1;else if(p.current=void 0,p.md=!1,!$E(y,!0)||!g){var z=m.select("open");z=u(z,x.currentTarget,A=>A==="click"||A==="mousedown"||A==="keydown"||A==="keyup");v(z,x.nativeEvent,x.currentTarget,\ny)}}},onKeyDown(){p.current=void 0;p.md=!1}}',
        "BaseUI_click_fallback_when_mousedown_prevented",
    )
    content = must_replace(
        content,
        "async function rZ(a){var b=e,c=e;try{a.isStreaming()?c(await b(a.refreshSkills())):c(await b(a.refresh()))}finally{b()}}",
        "async function rZ(a){var b=e,c=e;try{c(await b(a.refresh()))}finally{b()}}",
        "rZ_always_refresh_plugins_and_skills",
    )

    # 6. Global Root ErrorBoundary (__AgRootEB) above SettingsModal & Router to prevent #root unmount gray screens
    old_root_render = (
        '((A=k)=>{p.render(F.createElement(Hya.Provider,{value:g},F.createElement(wQe,{...z,featureManagerV2:A,routingConfig:n,updateService:h.updateService,fileSystemProviders:h.fileSystemProviders,MermaidDiagramComponent:qQe,WebEffects:h.WebEffects,diagnosticsService:h.diagnosticsService,settingsSyncedState:h.settingsSyncedState})))})();'
    )
    new_root_render = (
        'var __AgRootEB=class extends F.Component{constructor(pr){super(pr);this.state={err:null,retries:0}}static getDerivedStateFromError(er){return{err:er||Error("UI render error")}}componentDidCatch(er,inf){try{console.error("[AGY RootErrorBoundary]",er,inf&&inf.componentStack)}catch(_e){}if(this.state.retries<1){var _s=this;setTimeout(function(){try{if(window.history&&window.location&&window.location.search.indexOf("settingsOpen")!==-1){var _u=new URL(window.location.href);_u.searchParams.delete("settingsOpen");_u.searchParams.delete("settingsScreen");window.history.replaceState(window.history.state,"",_u.pathname+_u.search+_u.hash)}}catch(_e2){}_s.setState(function(st){return{err:null,retries:st.retries+1}})},60)}}render(){if(!this.state.err)return this.props.children;if(this.state.retries<1)return null;var _msg=String(this.state.err&&(this.state.err.message||this.state.err)||"Unexpected UI error");return F.createElement("div",{"data-testid":"agy-root-error-fallback",style:{display:"flex",flexDirection:"column",alignItems:"center",justifyContent:"center",height:"100vh",width:"100vw",padding:"24px",boxSizing:"border-box",background:"var(--background,#101010)",color:"var(--foreground,#f4f4f5)",fontFamily:"system-ui,-apple-system,sans-serif",textAlign:"center",gap:"12px"}},F.createElement("div",{style:{fontSize:"16px",fontWeight:600}},"Interface recovered from a view error"),F.createElement("div",{style:{fontSize:"12px",opacity:.72,maxWidth:"440px",wordBreak:"break-word"}},_msg),F.createElement("div",{style:{display:"flex",gap:"10px",marginTop:"6px"}},F.createElement("button",{type:"button",onClick:()=>this.setState({err:null}),style:{padding:"8px 14px",borderRadius:"8px",border:"1px solid rgba(128,128,128,0.35)",background:"transparent",color:"inherit",fontSize:"13px",cursor:"pointer"}},"Retry View"),F.createElement("button",{type:"button",onClick:()=>{try{window.location.reload()}catch(_e){}},style:{padding:"8px 14px",borderRadius:"8px",border:"none",background:"#3b82f6",color:"#fff",fontSize:"13px",fontWeight:500,cursor:"pointer"}},"Reload Interface")))}};'
        '((A=k)=>{p.render(F.createElement(__AgRootEB,null,F.createElement(Hya.Provider,{value:g},F.createElement(wQe,{...z,featureManagerV2:A,routingConfig:n,updateService:h.updateService,fileSystemProviders:h.fileSystemProviders,MermaidDiagramComponent:qQe,WebEffects:h.WebEffects,diagnosticsService:h.diagnosticsService,settingsSyncedState:h.settingsSyncedState}))))})();'
    )
    content = must_replace(content, old_root_render, new_root_render, "root_error_boundary")
    content = apply_application_tab_patch(content)
    content = apply_android_sandbox_capability_patch(content)
    content = apply_lexical_composer_bidi_patch(content)
    content = apply_gemini_api_key_patch(content)
    content = apply_custom_models_unlock_patch(content)
    content = apply_appearance_anchor_patch(content)
    content = apply_android_folder_picker_patch(content)
    content = apply_projects_api_patch(content)
    content = apply_plugin_oauth_and_pdf_patch(content)

    assert "Desktop Mode" not in content, "Desktop Mode must not be present in Android main.js"

    with open(file_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)

    print("[web-patch-2.39.0] Successfully patched Android main.js (v2.39.0 + Application Tab + Smart Marketplace V3 + Orchestrator)!")
    return True


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "web/main.js"
    if not patch_main(path):
        sys.exit(1)
