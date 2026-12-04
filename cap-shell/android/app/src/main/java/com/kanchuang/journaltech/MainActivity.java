package com.kanchuang.journaltech;

import android.content.res.Configuration;
import android.content.res.Resources;
import android.os.Bundle;
import android.webkit.WebBackForwardList;
import android.webkit.WebHistoryItem;
import android.webkit.WebView;
import androidx.activity.OnBackPressedCallback;
import com.getcapacitor.Bridge;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    private static final int LIGHT_BG_COLOR = 0xFFF6F8FC;
    private static final int DARK_BG_COLOR = 0xFF0D111A;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        applyInitialWebViewBackground();
        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                Bridge currentBridge = getBridge();
                WebView webView = currentBridge != null ? currentBridge.getWebView() : null;
                if (webView == null) {
                    passBackToSystem(this);
                    return;
                }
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
                    passBackToSystem(this);
                }
            }
        });
    }

    private void applyInitialWebViewBackground() {
        Bridge currentBridge = getBridge();
        WebView webView = currentBridge != null ? currentBridge.getWebView() : null;
        if (webView == null) {
            return;
        }
        Resources res = getResources();
        int nightFlags = (res != null && res.getConfiguration() != null)
            ? (res.getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
            : 0;
        boolean isDark = nightFlags == Configuration.UI_MODE_NIGHT_YES;
        webView.setBackgroundColor(isDark ? DARK_BG_COLOR : LIGHT_BG_COLOR);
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
