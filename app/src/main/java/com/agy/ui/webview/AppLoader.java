package com.agy.ui.webview;

import android.content.Context;
import android.util.Log;
import android.webkit.WebView;

import com.agy.bridge.AndroidBridge;
import com.agy.theme.ThemeManager;
import com.agy.util.AssetReader;

/**
 * Loads our asset UI (assets/web/index.html) with the app config injected ahead
 * of every app script, based at the core's https origin so relative assets and
 * ConnectRPC are same-origin.
 */
public final class AppLoader {

    private static final String TAG = "WebViewHost";
    private static final String APP_ASSET = "web/index.html";

    private AppLoader() {
    }

    public static void load(Context context, WebView webView, ThemeManager theme,
                            AndroidBridge bridge) {
        String html = AssetReader.readString(context, APP_ASSET);
        if (html == null) {
            Log.e(TAG, "cannot read " + APP_ASSET + "; UI not loaded");
            return;
        }
        int port = bridge.getEnginePort();
        // Paint the WebView in the persisted theme BEFORE loading so any frame
        // shown under the fading splash matches the in-app background (no
        // white/dark mismatch flash).
        if (theme != null) {
            theme.applyToWebView(webView);
        }
        String hostTheme;
        if (theme != null && theme.mode() == com.agy.theme.ThemeColors.MODE_DARK) {
            hostTheme = "dark";
        } else if (theme != null && theme.mode() == com.agy.theme.ThemeColors.MODE_LIGHT) {
            hostTheme = "light";
        } else {
            hostTheme = "system";
        }
        String origin = "https://127.0.0.1:" + port + "/";
        String historyUrl = origin + "?hostTheme=" + hostTheme;
        String page = withAssetVersion(AppHtmlInjector.inject(html, bridge, theme), assetVersion(context));
        webView.loadDataWithBaseURL(origin, page, "text/html", "UTF-8", historyUrl);
    }

    /** Changes on every APK install/update, so the WebView never reuses old UI scripts. */
    static String assetVersion(Context context) {
        try {
            return Long.toString(context.getPackageManager()
                    .getPackageInfo(context.getPackageName(), 0).lastUpdateTime, 36);
        } catch (Exception e) {
            return Long.toString(System.currentTimeMillis() / 86400000L, 36);
        }
    }

    /**
     * Appends ?v=&lt;version&gt; to the page's local script/stylesheet URLs. The page is
     * rebuilt from the APK each launch, but its scripts load by URL from the core
     * origin, where the WebView HTTP cache could otherwise serve a previous build's
     * main.js after an app update (e.g. new settings items not showing up).
     */
    static String withAssetVersion(String html, String version) {
        java.util.regex.Matcher m = java.util.regex.Pattern
                .compile("(\\s(?:src|href)=\")(\\./[^\"?#]+\\.(?:js|css))(\")")
                .matcher(html);
        StringBuffer out = new StringBuffer();
        while (m.find()) {
            m.appendReplacement(out, java.util.regex.Matcher.quoteReplacement(
                    m.group(1) + m.group(2) + "?v=" + version + m.group(3)));
        }
        m.appendTail(out);
        return out.toString();
    }
}
