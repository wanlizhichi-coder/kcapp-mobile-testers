package com.kanchuang.journaltech;

import android.os.Bundle;
import android.webkit.WebBackForwardList;
import android.webkit.WebHistoryItem;
import android.webkit.WebView;
import androidx.activity.OnBackPressedCallback;
import com.getcapacitor.Bridge;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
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
