#!/usr/bin/env python3
"""
web/patch_main.py - Dynamic patcher for web/main.js.

Applies:
1. Appearance settings:
   - Desktop Mode toggle
   - Projects Storage Folder selector (Android Files app / Documents)
2. Interactive Folder Picker (wqc):
   - Direct connection to Android native SAF directory picker (window.dialog.showOpenDialog)
3. Custom models are not exposed: the app keeps its built-in model list only.
"""

import sys
import os
import re

def patch_main(file_path):
    if not os.path.isfile(file_path):
        print(f"[web-patch] file not found: {file_path}", file=sys.stderr)
        return False

    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    if "Desktop Mode" in content and "Projects Storage Folder" in content:
        print("[web-patch] Customizations already present in main.js")
        return True

    # 1. State hook injection pattern in Appearance component:
    hook_pattern = re.compile(r'(var\s+[A-Za-z0-9_$]+=[A-Za-z0-9_$]+!==3,\s*[A-Za-z0-9_$]+=[A-Za-z0-9_$]+!==2,\s*[A-Za-z0-9_$]+=[A-Za-z0-9_$]+=>\s*[A-Za-z0-9_$]+=>\{.*?\};)')
    hook_match = hook_pattern.search(content)

    # 2. JSX Theme element injection: find Theme element in Appearance
    theme_idx = content.find('{label:"Theme"')
    theme_match = None
    react_id = "A"
    if theme_idx != -1:
        window_start = max(0, theme_idx - 100)
        window_end = min(len(content), theme_idx + 500)
        window_text = content[window_start:window_end]
        theme_pattern = re.compile(
            r'([A-Za-z0-9_$]+)\.createElement\(([A-Za-z0-9_$]+),\{label:"Theme",.*?onSelect:[A-Za-z0-9_$]+\}\)'
        )
        theme_match = theme_pattern.search(window_text)
        if theme_match:
            react_id = theme_match.group(1)

    if not hook_match or not theme_match:
        print(f"[web-patch] Appearance patterns not matched: hook={bool(hook_match)}, theme={bool(theme_match)}", file=sys.stderr)
        return False

    orig_hook = hook_match.group(1)
    injected_hook = (
        f"var [isDesktop,setIsDesktop]=(0,{react_id}.useState)(()=>{{"
        "try{if(window.Android&&typeof window.Android.isDesktopMode==='function')return window.Android.isDesktopMode();"
        "var s=localStorage.getItem('ag_desktop_mode');return s===null?!1:s==='true'}catch(_){return !1}});"
        f"var onDesktopToggle=(0,{react_id}.useCallback)(v=>{{"
        "setIsDesktop(v);try{localStorage.setItem('ag_desktop_mode',String(v));"
        "if(window.Android&&typeof window.Android.setDesktopMode==='function')window.Android.setDesktopMode(v)}catch(_){}},[]);"
        f"var [colorTheme,setColorTheme]=(0,{react_id}.useState)(()=>{{"
        "try{return localStorage.getItem('ag_color_theme')||'default'}catch(_){return 'default'}});"
        f"var onColorThemeSelect=(0,{react_id}.useCallback)(id=>{{"
        "var v=typeof window.__AG_SET_COLOR_THEME__==='function'?window.__AG_SET_COLOR_THEME__(id):id;"
        "setColorTheme(v);},[]);"
        + orig_hook
    )

    # Detect switch and setting item components
    item_comp = "v3"
    switch_comp = "dX"
    re_idx = content.find('rightElement:')
    if re_idx != -1:
        re_window = content[max(0, re_idx - 150):min(len(content), re_idx + 150)]
        item_m = re.search(r'([A-Za-z0-9_$]+)\.createElement\(([A-Za-z0-9_$]+),\{label:[^,]+,description:[^,]+,rightElement:', re_window)
        if item_m:
            item_comp = item_m.group(2)
        sw_m = re.search(r'rightElement:[A-Za-z0-9_$]+\.createElement\(([A-Za-z0-9_$]+),\{checked:', re_window)
        if sw_m:
            switch_comp = sw_m.group(1)

    color_themes_list = "(window.__AG_COLOR_THEMES__||[{id:'default',name:'Default',accent:'#007acc',bg:'#101010'}])"
    orig_theme = theme_match.group(0)
    injected_theme = (
        orig_theme
        + f',{react_id}.createElement({item_comp},{{label:"Color Theme",description:"Choose a colorful theme palette for the interface",'
        + f'rightElement:{react_id}.createElement("div",{{className:"flex flex-wrap items-center justify-end gap-1.5 max-w-[340px]"}},'
        + f'{color_themes_list}.map(function(t){{var active=colorTheme===t.id;'
        + f'return {react_id}.createElement("button",{{key:t.id,type:"button",onClick:()=>onColorThemeSelect(t.id),'
        + 'className:"px-2 py-1 text-[11px] rounded-md font-medium cursor-pointer flex items-center gap-1.5 transition-all border "+(active?"border-primary bg-primary/15 text-foreground shadow-xs":"border-border bg-secondary text-secondary-foreground hover:bg-muted")},'
        + f'{react_id}.createElement("span",{{style:{{width:"10px",height:"10px",borderRadius:"9999px",backgroundColor:t.accent,border:"1.5px solid "+t.bg,display:"inline-block",flexShrink:0}}}}),t.name);}}))}})'
        + f',{react_id}.createElement({item_comp},{{label:"Desktop Mode",description:"Use desktop viewport and user agent for the workspace",'
        + f'rightElement:{react_id}.createElement({switch_comp},{{checked:isDesktop,onCheckedChange:onDesktopToggle}})}})'
        + f',{react_id}.createElement({item_comp},{{label:"Projects Storage Folder",description:"Folder accessed by Android Files app for your projects (default: Documents/Antigravity)",'
        + f'rightElement:{react_id}.createElement("button",{{type:"button",onClick:async()=>{{'
        + 'if(typeof window.dialog?.showOpenDialog==="function"){'
        + 'try{'
        + 'let p=await window.dialog.showOpenDialog();'
        + 'if(p){'
        + 'if(window.Android&&typeof window.Android.setDefaultProjectsDirectory==="function"){'
        + 'window.Android.setDefaultProjectsDirectory(p);'
        + '}'
        + 'alert("Projects storage folder set to: "+p);'
        + '}'
        + '}catch(e){alert("Folder selection error: "+e)}'
        + '}'
        + '},className:"px-3 py-1.5 text-xs rounded bg-secondary text-secondary-foreground font-medium cursor-pointer hover:bg-muted border border-border"},"Choose Folder")'
        + f'}})'
        + f',{react_id}.createElement({item_comp},{{label:"Chats Backup & Restore",description:"Save a ZIP backup of your Antigravity chats and settings before uninstalling, or restore a previous backup.",'
        + f'rightElement:{react_id}.createElement("div",{{className:"flex items-center gap-2"}},'
        + f'{react_id}.createElement("button",{{type:"button",onClick:()=>{{'
        + 'if(window.Android&&typeof window.Android.exportChatBackup==="function"){'
        + 'window.__onChatBackupResult=r=>{if(!r||r.cancelled)return;if(r.ok)alert("Backup saved ("+r.files+" files).");else alert("Backup failed: "+(r.error||"Unknown error"));};'
        + 'window.Android.exportChatBackup();'
        + '}else{alert("Chat backup is only available on Android.");}'
        + '},className:"px-3 py-1.5 text-xs rounded bg-secondary text-secondary-foreground font-medium cursor-pointer hover:bg-muted border border-border"},"Save Backup"),'
        + f'{react_id}.createElement("button",{{type:"button",onClick:()=>{{'
        + 'if(window.Android&&typeof window.Android.importChatBackup==="function"){'
        + 'window.__onChatBackupResult=r=>{if(!r||r.cancelled)return;if(r.ok)alert("Restored "+r.files+" files! Please restart Antigravity to load your restored chats.");else alert("Restore failed: "+(r.error||"Unknown error"));};'
        + 'window.Android.importChatBackup();'
        + '}else{alert("Chat restore is only available on Android.");}'
        + '},className:"px-3 py-1.5 text-xs rounded bg-secondary text-secondary-foreground font-medium cursor-pointer hover:bg-muted border border-border"},"Restore Backup")'
        + ')'
        + f'}})'
    )

    content = content.replace(orig_hook, injected_hook, 1)
    content = content.replace(orig_theme, injected_theme, 1)

    # 3. Interactive Folder Picker (wqc) patch
    wqc_target = 'function wqc(a,b){return{label:"Open Folder (Interactive)",id:"add-folder",isImportant:!0,addWorkspace:async c=>{var e=d,f=d;try{let g=c.showInteractiveFolderPicker'
    wqc_replacement = 'function wqc(a,b){return{label:"Open Folder",id:"add-folder",isImportant:!0,addWorkspace:async c=>{if(typeof window.dialog?.showOpenDialog==="function"){try{let picked=await window.dialog.showOpenDialog();if(picked){let u=picked.startsWith("file://")?picked:Se(picked).toString();return{workspaceUri:u}}return}catch(err){console.warn("[OpenDir] dialog error",err)}}var e=d,f=d;try{let g=c.showInteractiveFolderPicker'
    if wqc_target in content:
        content = content.replace(wqc_target, wqc_replacement, 1)
        print("[web-patch] wqc folder picker hooked to Android SAF dialog")
    else:
        print("[web-patch] wqc target not found, skipping", file=sys.stderr)

    # 5. Fix phantom "Unknown Project" bug in tsb
    tsb_target = 'if(b==="project")h=c.map(k=>{var l=f.find(n=>n.uri===k),m=e.filter(n=>n.summary.trajectoryMetadata?.projectId===k).map(n=>n.cascadeId);return{id:k,label:l?.label||g.find(n=>n.project.id===k)?.project.name||"Unknown Project",items:m}});'
    tsb_replacement = 'if(b==="project")h=c.map(k=>{var l=f.find(n=>n.uri===k),m=e.filter(n=>n.summary.trajectoryMetadata?.projectId===k).map(n=>n.cascadeId);var pName=l?.label||g.find(n=>n.project.id===k)?.project.name;return{id:k,label:pName||"Unknown Project",items:m,isReal:Boolean(pName)}}).filter(k=>k.isReal||k.items.length>0);'
    if tsb_target in content:
        content = content.replace(tsb_target, tsb_replacement, 1)
        print("[web-patch] Phantom Unknown Project bug patched in tsb")

    # 6g. Fallback in LXb to first sort group if "recommended" is absent
    lxb_target = 'var b=a.find(c=>c.name.toLowerCase()==="recommended");'
    lxb_replacement = 'var b=a.find(c=>c.name.toLowerCase()==="recommended")||a[0];'
    if lxb_target in content:
        content = content.replace(lxb_target, lxb_replacement, 1)
        print("[web-patch] LXb fallback to first sort group enabled")

    # 8. "+" (Add Context) menu: attach any file or an installed app's APKs.
    #    window.__agAttach comes from web/src/patches/attachments; Ea is the
    #    composer's insert-text callback (the one "Mentions" uses for "@").
    attach_target = 'Ma.push({icon:Fa=>A.createElement(W,{name:"alternate_email",size:Fa.width?Number(Fa.width):14,className:Fa.className}),label:"Mentions",onClick:Aa});'
    attach_replacement = (
        'Ma.push({icon:Fa=>A.createElement(W,{name:"attach_file",size:Fa.width?Number(Fa.width):14,className:Fa.className}),'
        'label:"File",onClick:()=>{window.__agAttach&&window.__agAttach.pickFiles(Ea)}});'
        'Ma.push({icon:Fa=>A.createElement("svg",{width:Fa.width||14,height:Fa.height||14,viewBox:"0 0 24 24",fill:"currentColor",className:Fa.className},'
        'A.createElement("path",{d:"M17.6 9.48l1.84-3.18c.16-.31.04-.69-.26-.85a.637.637 0 0 0-.83.22l-1.88 3.24a11.43 11.43 0 0 0-8.94 0L5.65 5.67a.643.643 0 0 0-.87-.2c-.28.18-.37.54-.22.83L6.4 9.48A10.78 10.78 0 0 0 1 18h22a10.78 10.78 0 0 0-5.4-8.52zM7 15.25a1.25 1.25 0 1 1 0-2.5 1.25 1.25 0 0 1 0 2.5zm10 0a1.25 1.25 0 1 1 0-2.5 1.25 1.25 0 0 1 0 2.5z"})),'
        'label:"Application",onClick:()=>{window.__agAttach&&window.__agAttach.pickApp(Ea)}});'
        + attach_target
    )
    if attach_target in content:
        content = content.replace(attach_target, attach_replacement, 1)
        print("[web-patch] Add Context menu: File and Application attachments injected")
    else:
        print("[web-patch] Add Context menu target not found, skipping attachments", file=sys.stderr)

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)

    print("[web-patch] Successfully patched main.js with appearance settings, folder picker, and clean project list")
    return True

if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "main.js")
    if not patch_main(path):
        sys.exit(1)
