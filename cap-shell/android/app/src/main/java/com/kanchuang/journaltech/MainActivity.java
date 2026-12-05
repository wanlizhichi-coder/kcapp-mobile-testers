package com.kanchuang.journaltech;

import android.content.res.Configuration;
import android.content.res.Resources;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebBackForwardList;
import android.webkit.WebHistoryItem;
import android.webkit.WebView;
import androidx.activity.OnBackPressedCallback;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsControllerCompat;
import com.getcapacitor.Bridge;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    private static final int LIGHT_BG_COLOR = 0xFFF6F8FC;
    private static final int DARK_BG_COLOR = 0xFF0D111A;
    private static final int LIGHT_BAR_COLOR = 0xFFFFFFFF;
    private static final int DARK_BAR_COLOR = 0xFF0D111A;

    private volatile boolean systemDark = false;
    private volatile boolean jsSyncedTheme = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        systemDark = readSystemNightMode(null);
        installNativeThemeBridge();
        applyThemeChrome(systemDark);
        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                final OnBackPressedCallback callback = this;
                Bridge currentBridge = getBridge();
                WebView webView = currentBridge != null ? currentBridge.getWebView() : null;
                if (webView == null) {
                    passBackToSystem(callback);
                    return;
                }
                String currentUrl = webView.getUrl();
                if (!BackNavigationHelper.isAppOriginUrl(currentUrl)) {
                    executeNavigationBack(webView, callback);
                    return;
                }
                webView.evaluateJavascript(
                    BackNavigationHelper.buildDismissDialogScript(),
                    new ValueCallback<String>() {
                        @Override
                        public void onReceiveValue(String value) {
                            if (isFinishing() || isDestroyed()) {
                                return;
                            }
                            if (BackNavigationHelper.wasOverlayDismissed(value)) {
                                return;
                            }
                            Bridge liveBridge = getBridge();
                            WebView liveWebView = liveBridge != null ? liveBridge.getWebView() : null;
                            if (liveWebView == null) {
                                passBackToSystem(callback);
                                return;
                            }
                            executeNavigationBack(liveWebView, callback);
                        }
                    }
                );
            }
        });
    }

    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        boolean nextDark = readSystemNightMode(newConfig);
        systemDark = nextDark;
        if (!jsSyncedTheme) {
            applyThemeChrome(nextDark);
        }
        dispatchNativeThemeChange(nextDark);
    }

    @Override
    public void onResume() {
        super.onResume();
        boolean nextDark = readSystemNightMode(null);
        if (nextDark != systemDark) {
            systemDark = nextDark;
            if (!jsSyncedTheme) {
                applyThemeChrome(nextDark);
            }
            dispatchNativeThemeChange(nextDark);
        }
    }

    private void installNativeThemeBridge() {
        Bridge currentBridge = getBridge();
        WebView webView = currentBridge != null ? currentBridge.getWebView() : null;
        if (webView == null) {
            return;
        }
        webView.addJavascriptInterface(new NativeThemeBridge(), "KcNativeTheme");
    }

    private boolean readSystemNightMode(Configuration overrideConfig) {
        Configuration cfg = overrideConfig;
        if (cfg == null) {
            Resources res = getResources();
            cfg = res != null ? res.getConfiguration() : null;
        }
        int nightFlags = cfg != null ? (cfg.uiMode & Configuration.UI_MODE_NIGHT_MASK) : 0;
        return nightFlags == Configuration.UI_MODE_NIGHT_YES;
    }

    private void applyThemeChrome(boolean isDark) {
        Bridge currentBridge = getBridge();
        WebView webView = currentBridge != null ? currentBridge.getWebView() : null;
        if (webView != null) {
            webView.setBackgroundColor(isDark ? DARK_BG_COLOR : LIGHT_BG_COLOR);
        }
        Window window = getWindow();
        if (window == null) {
            return;
        }
        if (Build.VERSION.SDK_INT >= 21 && Build.VERSION.SDK_INT < 35) {
            window.addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS);
            window.clearFlags(WindowManager.LayoutParams.FLAG_TRANSLUCENT_STATUS);
            int barColor = isDark ? DARK_BAR_COLOR : LIGHT_BAR_COLOR;
            window.setStatusBarColor(barColor);
            if (Build.VERSION.SDK_INT >= 26) {
                window.setNavigationBarColor(barColor);
            }
        }
        View decorView = window.getDecorView();
        if (decorView != null) {
            WindowInsetsControllerCompat controller = WindowCompat.getInsetsController(window, decorView);
            if (controller != null) {
                controller.setAppearanceLightStatusBars(!isDark);
                controller.setAppearanceLightNavigationBars(!isDark);
            }
        }
    }

    private void dispatchNativeThemeChange(boolean isDark) {
        Bridge currentBridge = getBridge();
        WebView webView = currentBridge != null ? currentBridge.getWebView() : null;
        if (webView == null) {
            return;
        }
        String script = "try{window.dispatchEvent(new CustomEvent('kc-native-theme-change',{detail:{dark:"
            + (isDark ? "true" : "false")
            + "}}));}catch(e){}";
        webView.evaluateJavascript(script, null);
    }

    final class NativeThemeBridge {
        @JavascriptInterface
        public boolean isSystemDark() {
            return systemDark;
        }

        @JavascriptInterface
        public void setResolvedTheme(String resolved) {
            final boolean isDark;
            if ("dark".equals(resolved)) {
                isDark = true;
            } else if ("light".equals(resolved)) {
                isDark = false;
            } else {
                return;
            }
            jsSyncedTheme = true;
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    applyThemeChrome(isDark);
                }
            });
        }
    }

    private void executeNavigationBack(WebView webView, OnBackPressedCallback callback) {
        String currentUrl = webView.getUrl();
        boolean canGoBack = hasNavigableBackEntry(webView);
        BackNavigationHelper.Action action =
            BackNavigationHelper.decideBackAction(currentUrl, canGoBack);
        if (action == BackNavigationHelper.Action.GO_BACK) {
            webView.goBack();
        } else if (action == BackNavigationHelper.Action.NAVIGATE_HOME) {
            webView.evaluateJavascript(
                BackNavigationHelper.buildHomeFallbackScript(currentUrl),
                null
            );
        } else {
            passBackToSystem(callback);
        }
    }

    private void passBackToSystem(OnBackPressedCallback callback) {
        callback.setEnabled(false);
        try {
            getOnBackPressedDispatcher().onBackPressed();
        } finally {
            callback.setEnabled(true);
        }
    }

    private static boolean hasNavigableBackEntry(WebView webView) {
        if (!webView.canGoBack()) {
            return false;
        }
        WebBackForwardList history = webView.copyBackForwardList();
        if (history == null) {
            return true;
        }
        int currentIndex = history.getCurrentIndex();
        if (currentIndex <= 0) {
            // Same-document SPA history updates can make canGoBack() true even when
            // copyBackForwardList() reports index 0; trust WebView.canGoBack() in that case.
            return true;
        }
        WebHistoryItem prevItem = history.getItemAtIndex(currentIndex - 1);
        if (prevItem == null) {
            return false;
        }
        return BackNavigationHelper.isNavigableBackEntry(prevItem.getUrl());
    }
}
