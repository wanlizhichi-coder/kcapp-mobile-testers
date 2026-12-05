"""Tests for Capacitor 6 Android system Back handling in cap-shell."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
ANDROID_MAIN_JAVA = (
    REPO_ROOT
    / "cap-shell"
    / "android"
    / "app"
    / "src"
    / "main"
    / "java"
    / "com"
    / "kanchuang"
    / "journaltech"
)
ANDROID_TEST_JAVA = (
    REPO_ROOT
    / "cap-shell"
    / "android"
    / "app"
    / "src"
    / "test"
    / "java"
    / "com"
    / "kanchuang"
    / "journaltech"
)
MAIN_ACTIVITY_JAVA = ANDROID_MAIN_JAVA / "MainActivity.java"
BACK_HELPER_JAVA = ANDROID_MAIN_JAVA / "BackNavigationHelper.java"
BACK_HELPER_TEST_JAVA = ANDROID_TEST_JAVA / "BackNavigationHelperTest.java"


JAVA_STUBS: dict[str, str] = {
    "android/content/res/Configuration.java": """
package android.content.res;
public class Configuration {
    public static final int UI_MODE_NIGHT_MASK = 0x30;
    public static final int UI_MODE_NIGHT_NO = 0x10;
    public static final int UI_MODE_NIGHT_YES = 0x20;
    public int uiMode = UI_MODE_NIGHT_NO;
}
""",
    "android/content/res/Resources.java": """
package android.content.res;
public class Resources {
    private final Configuration configuration = new Configuration();
    public Configuration getConfiguration() { return configuration; }
}
""",
    "android/os/Build.java": """
package android.os;
public class Build {
    public static class VERSION {
        public static int SDK_INT = 31;
    }
}
""",
    "android/os/Bundle.java": """
package android.os;
public class Bundle {}
""",
    "android/view/View.java": """
package android.view;
public class View {}
""",
    "android/view/WindowManager.java": """
package android.view;
public class WindowManager {
    public static class LayoutParams {
        public static final int FLAG_TRANSLUCENT_STATUS = 0x04000000;
        public static final int FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS = 0x80000000;
    }
}
""",
    "android/view/Window.java": """
package android.view;
public class Window {
    public int statusBarColor = 0;
    public int navigationBarColor = 0;
    public int flags = 0;
    public final View decorView = new View();
    public boolean lightStatusBars = false;
    public boolean lightNavigationBars = false;
    public void addFlags(int f) { flags |= f; }
    public void clearFlags(int f) { flags &= ~f; }
    public void setStatusBarColor(int color) { statusBarColor = color; }
    public void setNavigationBarColor(int color) { navigationBarColor = color; }
    public View getDecorView() { return decorView; }
}
""",
    "android/webkit/JavascriptInterface.java": """
package android.webkit;
import java.lang.annotation.Retention;
import java.lang.annotation.RetentionPolicy;
@Retention(RetentionPolicy.RUNTIME)
public @interface JavascriptInterface {}
""",
    "androidx/core/view/WindowInsetsControllerCompat.java": """
package androidx.core.view;
import android.view.Window;
public class WindowInsetsControllerCompat {
    private final Window window;
    public WindowInsetsControllerCompat(Window window) { this.window = window; }
    public void setAppearanceLightStatusBars(boolean isLight) { window.lightStatusBars = isLight; }
    public void setAppearanceLightNavigationBars(boolean isLight) { window.lightNavigationBars = isLight; }
}
""",
    "androidx/core/view/WindowCompat.java": """
package androidx.core.view;
import android.view.View;
import android.view.Window;
public class WindowCompat {
    public static WindowInsetsControllerCompat getInsetsController(Window window, View view) {
        return new WindowInsetsControllerCompat(window);
    }
}
""",
    "android/webkit/ValueCallback.java": """
package android.webkit;
public interface ValueCallback<T> {
    void onReceiveValue(T value);
}
""",
    "android/webkit/WebHistoryItem.java": """
package android.webkit;
public class WebHistoryItem {
    private final String url;
    public WebHistoryItem(String url) { this.url = url; }
    public String getUrl() { return url; }
}
""",
    "android/webkit/WebBackForwardList.java": """
package android.webkit;
public class WebBackForwardList {
    private final WebHistoryItem[] items;
    private final int currentIndex;
    public WebBackForwardList(WebHistoryItem[] items, int currentIndex) {
        this.items = items;
        this.currentIndex = currentIndex;
    }
    public int getCurrentIndex() { return currentIndex; }
    public WebHistoryItem getItemAtIndex(int index) {
        if (items == null || index < 0 || index >= items.length) return null;
        return items[index];
    }
}
""",
    "android/webkit/WebView.java": """
package android.webkit;
import java.util.ArrayList;
import java.util.List;
public class WebView {
    public String url;
    public boolean canGoBackValue;
    public WebBackForwardList backForwardList;
    public int goBackCalls = 0;
    public int backgroundColor = 0;
    public final java.util.Map<String, Object> jsInterfaces = new java.util.HashMap<String, Object>();
    public final List<String> evaluatedScripts = new ArrayList<String>();
    public String getUrl() { return url; }
    public boolean canGoBack() { return canGoBackValue; }
    public void goBack() { goBackCalls++; }
    public void setBackgroundColor(int color) { backgroundColor = color; }
    public void addJavascriptInterface(Object obj, String name) { jsInterfaces.put(name, obj); }
    public WebBackForwardList copyBackForwardList() { return backForwardList; }
    public void evaluateJavascript(String script, ValueCallback<String> callback) {
        evaluatedScripts.add(script);
        if (callback != null) callback.onReceiveValue("null");
    }
}
""",
    "androidx/lifecycle/LifecycleOwner.java": """
package androidx.lifecycle;
public interface LifecycleOwner {}
""",
    "androidx/activity/OnBackPressedCallback.java": """
package androidx.activity;
public abstract class OnBackPressedCallback {
    private boolean enabled;
    public OnBackPressedCallback(boolean enabled) { this.enabled = enabled; }
    public final boolean isEnabled() { return enabled; }
    public final void setEnabled(boolean enabled) { this.enabled = enabled; }
    public abstract void handleOnBackPressed();
}
""",
    "androidx/activity/OnBackPressedDispatcher.java": """
package androidx.activity;
import androidx.lifecycle.LifecycleOwner;
import java.util.ArrayList;
import java.util.List;
public class OnBackPressedDispatcher {
    private final List<OnBackPressedCallback> callbacks = new ArrayList<OnBackPressedCallback>();
    public int systemFallbackCalls = 0;
    public void addCallback(LifecycleOwner owner, OnBackPressedCallback callback) {
        callbacks.add(callback);
    }
    public OnBackPressedCallback getLatestCallback() {
        return callbacks.isEmpty() ? null : callbacks.get(callbacks.size() - 1);
    }
    public void onBackPressed() {
        for (int i = callbacks.size() - 1; i >= 0; i--) {
            OnBackPressedCallback cb = callbacks.get(i);
            if (cb.isEnabled()) {
                cb.handleOnBackPressed();
                return;
            }
        }
        systemFallbackCalls++;
    }
}
""",
    "com/getcapacitor/Bridge.java": """
package com.getcapacitor;
import android.webkit.WebView;
public class Bridge {
    private final WebView webView;
    public Bridge(WebView webView) { this.webView = webView; }
    public WebView getWebView() { return webView; }
}
""",
    "com/getcapacitor/BridgeActivity.java": """
package com.getcapacitor;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.os.Bundle;
import android.view.Window;
import androidx.activity.OnBackPressedDispatcher;
import androidx.lifecycle.LifecycleOwner;
public class BridgeActivity implements LifecycleOwner {
    protected Bridge bridge;
    private final Resources resources = new Resources();
    private final Window window = new Window();
    private final OnBackPressedDispatcher dispatcher = new OnBackPressedDispatcher();
    protected void onCreate(Bundle savedInstanceState) {}
    public void onConfigurationChanged(Configuration newConfig) {}
    public void onResume() {}
    public Bridge getBridge() { return bridge; }
    public Resources getResources() { return resources; }
    public Window getWindow() { return window; }
    public void runOnUiThread(Runnable r) { r.run(); }
    public OnBackPressedDispatcher getOnBackPressedDispatcher() { return dispatcher; }
    public void setTestBridge(Bridge b) { this.bridge = b; }
}
""",
    "org/junit/Test.java": """
package org.junit;
import java.lang.annotation.Retention;
import java.lang.annotation.RetentionPolicy;
@Retention(RetentionPolicy.RUNTIME)
public @interface Test {}
""",
    "org/junit/Assert.java": """
package org.junit;
import java.util.Objects;
public class Assert {
    public static void assertEquals(Object expected, Object actual) {
        if (!Objects.equals(expected, actual)) {
            throw new AssertionError("Expected <" + expected + "> but got <" + actual + ">");
        }
    }
    public static void assertEquals(String msg, Object expected, Object actual) {
        if (!Objects.equals(expected, actual)) {
            throw new AssertionError(msg + ": expected <" + expected + "> but got <" + actual + ">");
        }
    }
    public static void assertTrue(boolean cond) {
        if (!cond) throw new AssertionError("Expected true");
    }
    public static void assertFalse(boolean cond) {
        if (cond) throw new AssertionError("Expected false");
    }
}
""",
    "com/kanchuang/journaltech/MainActivityRuntimeHarness.java": """
package com.kanchuang.journaltech;

import android.os.Bundle;
import android.webkit.WebBackForwardList;
import android.webkit.WebHistoryItem;
import android.webkit.WebView;
import androidx.activity.OnBackPressedCallback;
import androidx.activity.OnBackPressedDispatcher;
import com.getcapacitor.Bridge;
import java.lang.reflect.Method;
import org.junit.Assert;
import org.junit.Test;

public class MainActivityRuntimeHarness {
    private static WebBackForwardList history(String... urls) {
        WebHistoryItem[] items = new WebHistoryItem[urls.length];
        for (int i = 0; i < urls.length; i++) {
            items[i] = new WebHistoryItem(urls[i]);
        }
        return new WebBackForwardList(items, urls.length - 1);
    }

    public static void main(String[] args) throws Exception {
        // 1. Run every @Test method in BackNavigationHelperTest
        BackNavigationHelperTest helperTest = new BackNavigationHelperTest();
        int helperTestsRun = 0;
        for (Method m : BackNavigationHelperTest.class.getDeclaredMethods()) {
            if (m.isAnnotationPresent(Test.class)) {
                m.invoke(helperTest);
                helperTestsRun++;
            }
        }
        Assert.assertTrue(helperTestsRun >= 5);

        // 2. Run MainActivity's actual OnBackPressedCallback across navigation states
        MainActivity activity = new MainActivity();
        activity.onCreate(new Bundle());
        OnBackPressedDispatcher dispatcher = activity.getOnBackPressedDispatcher();
        OnBackPressedCallback callback = dispatcher.getLatestCallback();
        Assert.assertTrue(callback != null && callback.isEnabled());

        // Case A: Null bridge safely falls through to system back and stays enabled
        dispatcher.onBackPressed();
        Assert.assertEquals(1, dispatcher.systemFallbackCalls);
        Assert.assertTrue(callback.isEnabled());

        WebView webView = new WebView();
        activity.setTestBridge(new Bridge(webView));

        // Case B: Journal Lookup detail page with history pops WebView history
        webView.url = "http://localhost/#/pages/tools/journal?q=Nature Communications";
        webView.canGoBackValue = true;
        webView.backForwardList = history("http://localhost/#/", webView.url);
        dispatcher.onBackPressed();
        Assert.assertEquals(1, webView.goBackCalls);
        Assert.assertEquals(1, dispatcher.systemFallbackCalls);
        Assert.assertEquals(0, webView.evaluatedScripts.size());

        // Case C: News detail page with history pops WebView history
        webView.url = "http://localhost/#/pages/news/detail?id=42";
        webView.canGoBackValue = true;
        webView.backForwardList = history("http://localhost/#/pages/discover/index", webView.url);
        dispatcher.onBackPressed();
        Assert.assertEquals(2, webView.goBackCalls);
        Assert.assertEquals(1, dispatcher.systemFallbackCalls);

        // Case D: Same-document SPA history where canGoBack=true & currentIndex=0 still goes back
        webView.url = "http://localhost/#/pages/course/detail?id=188";
        webView.canGoBackValue = true;
        webView.backForwardList = history(webView.url);
        dispatcher.onBackPressed();
        Assert.assertEquals(3, webView.goBackCalls);
        Assert.assertEquals(1, dispatcher.systemFallbackCalls);

        // Case E: Detail page with no history navigates in-app to Home instead of exiting
        webView.url = "http://localhost/#/pages/course/detail?id=188";
        webView.canGoBackValue = false;
        webView.backForwardList = history(webView.url);
        dispatcher.onBackPressed();
        Assert.assertEquals(3, webView.goBackCalls);
        Assert.assertEquals(1, dispatcher.systemFallbackCalls);
        Assert.assertEquals(1, webView.evaluatedScripts.size());
        Assert.assertEquals(
            "window.location.replace('#/pages/home/index');",
            webView.evaluatedScripts.get(0)
        );

        // Case F: Detail page whose only previous entry is about:blank (or about:blank#frag / ?q)
        // falls back to Home instead of stepping into a blank page
        webView.url = "http://localhost/#/pages/tools/journal";
        webView.canGoBackValue = true;
        webView.backForwardList = history("about:blank#fragment", webView.url);
        dispatcher.onBackPressed();
        Assert.assertEquals(3, webView.goBackCalls);
        Assert.assertEquals(2, webView.evaluatedScripts.size());
        Assert.assertEquals(1, dispatcher.systemFallbackCalls);

        // Case G: Root tab (Home) delegates to system back even if prior tab history exists,
        // and re-enables callback for singleTask relaunch.
        webView.url = "http://localhost/#/pages/home/index";
        webView.canGoBackValue = true;
        webView.backForwardList = history("http://localhost/#/pages/courses/index", webView.url);
        dispatcher.onBackPressed();
        Assert.assertEquals(3, webView.goBackCalls);
        Assert.assertEquals(2, dispatcher.systemFallbackCalls);
        Assert.assertTrue(callback.isEnabled());

        // Case H: Secondary root tab (Discover) delegates to system back and stays enabled
        webView.url = "http://localhost/#/pages/discover/index?section=events";
        webView.canGoBackValue = true;
        webView.backForwardList = history("http://localhost/#/", webView.url);
        dispatcher.onBackPressed();
        Assert.assertEquals(3, webView.goBackCalls);
        Assert.assertEquals(3, dispatcher.systemFallbackCalls);
        Assert.assertTrue(callback.isEnabled());

        // Case I: Non-app file:// authority and encoded path traversal are NOT treated as app origin
        webView.url = "file://evil.com/#/pages/news/detail";
        webView.canGoBackValue = false;
        webView.backForwardList = history(webView.url);
        dispatcher.onBackPressed();
        Assert.assertEquals(3, webView.goBackCalls);
        Assert.assertEquals(2, webView.evaluatedScripts.size());
        Assert.assertEquals(4, dispatcher.systemFallbackCalls);
        Assert.assertTrue(callback.isEnabled());

        webView.url = "file:///android_asset/%2e%2e/sdcard/evil.html#/pages/news/detail";
        webView.canGoBackValue = false;
        webView.backForwardList = history(webView.url);
        dispatcher.onBackPressed();
        Assert.assertEquals(3, webView.goBackCalls);
        Assert.assertEquals(2, webView.evaluatedScripts.size());
        Assert.assertEquals(5, dispatcher.systemFallbackCalls);
        Assert.assertTrue(callback.isEnabled());

        // Light & dark mode initial WebView background avoids pure black cold-start flash
        MainActivity lightAct = new MainActivity();
        WebView lightWv = new WebView();
        lightAct.setTestBridge(new Bridge(lightWv));
        lightAct.getResources().getConfiguration().uiMode = android.content.res.Configuration.UI_MODE_NIGHT_NO;
        lightAct.onCreate(new Bundle());
        Assert.assertEquals(0xFFF6F8FC, lightWv.backgroundColor);
        Assert.assertEquals(0xFFFFFFFF, lightAct.getWindow().statusBarColor);
        Assert.assertTrue(lightAct.getWindow().lightStatusBars);
        Assert.assertTrue(lightAct.getWindow().lightNavigationBars);
        MainActivity.NativeThemeBridge lightBridge =
            (MainActivity.NativeThemeBridge) lightWv.jsInterfaces.get("KcNativeTheme");
        Assert.assertTrue(lightBridge != null);
        Assert.assertFalse(lightBridge.isSystemDark());

        MainActivity darkAct = new MainActivity();
        WebView darkWv = new WebView();
        darkAct.setTestBridge(new Bridge(darkWv));
        darkAct.getResources().getConfiguration().uiMode = android.content.res.Configuration.UI_MODE_NIGHT_YES;
        darkAct.onCreate(new Bundle());
        Assert.assertEquals(0xFF0D111A, darkWv.backgroundColor);
        Assert.assertEquals(0xFF0D111A, darkAct.getWindow().statusBarColor);
        Assert.assertFalse(darkAct.getWindow().lightStatusBars);
        Assert.assertFalse(darkAct.getWindow().lightNavigationBars);
        MainActivity.NativeThemeBridge darkBridge =
            (MainActivity.NativeThemeBridge) darkWv.jsInterfaces.get("KcNativeTheme");
        Assert.assertTrue(darkBridge != null);
        Assert.assertTrue(darkBridge.isSystemDark());

        // Switching theme from JS updates WebView background + status/nav bar appearance; bogus values ignored
        lightBridge.setResolvedTheme("dark");
        Assert.assertEquals(0xFF0D111A, lightWv.backgroundColor);
        Assert.assertEquals(0xFF0D111A, lightAct.getWindow().statusBarColor);
        Assert.assertFalse(lightAct.getWindow().lightStatusBars);
        lightBridge.setResolvedTheme("invalid-value");
        Assert.assertEquals(0xFF0D111A, lightAct.getWindow().statusBarColor);
        lightBridge.setResolvedTheme("light");
        Assert.assertEquals(0xFFF6F8FC, lightWv.backgroundColor);
        Assert.assertEquals(0xFFFFFFFF, lightAct.getWindow().statusBarColor);
        Assert.assertTrue(lightAct.getWindow().lightStatusBars);

        // Live system night mode change updates isSystemDark() and dispatches kc-native-theme-change event
        android.content.res.Configuration nightCfg = new android.content.res.Configuration();
        nightCfg.uiMode = android.content.res.Configuration.UI_MODE_NIGHT_YES;
        lightAct.onConfigurationChanged(nightCfg);
        Assert.assertTrue(lightBridge.isSystemDark());
        Assert.assertEquals(1, lightWv.evaluatedScripts.size());
        Assert.assertTrue(lightWv.evaluatedScripts.get(0).contains("kc-native-theme-change"));
        Assert.assertTrue(lightWv.evaluatedScripts.get(0).contains("dark:true"));
        // Explicit JS-synced light chrome stays until JS handler calls setResolvedTheme
        Assert.assertEquals(0xFFFFFFFF, lightAct.getWindow().statusBarColor);

        // Pre-JS onResume picks up external uiMode flip and updates chrome + notifies WebView
        darkAct.getResources().getConfiguration().uiMode = android.content.res.Configuration.UI_MODE_NIGHT_NO;
        darkAct.onResume();
        Assert.assertFalse(darkBridge.isSystemDark());
        Assert.assertEquals(0xFFFFFFFF, darkAct.getWindow().statusBarColor);
        Assert.assertTrue(darkAct.getWindow().lightStatusBars);
        Assert.assertEquals(1, darkWv.evaluatedScripts.size());
        Assert.assertTrue(darkWv.evaluatedScripts.get(0).contains("dark:false"));

        // Android 15 (API 35) edge-to-edge leaves statusBarColor untouched while still updating icon contrast
        int prevSdk = android.os.Build.VERSION.SDK_INT;
        try {
            android.os.Build.VERSION.SDK_INT = 35;
            MainActivity api35Act = new MainActivity();
            WebView api35Wv = new WebView();
            api35Act.setTestBridge(new Bridge(api35Wv));
            api35Act.getResources().getConfiguration().uiMode = android.content.res.Configuration.UI_MODE_NIGHT_YES;
            api35Act.onCreate(new Bundle());
            Assert.assertEquals(0, api35Act.getWindow().statusBarColor);
            Assert.assertFalse(api35Act.getWindow().lightStatusBars);
        } finally {
            android.os.Build.VERSION.SDK_INT = prevSdk;
        }

        System.out.println("ALL_JAVA_BACK_TESTS_PASSED:" + helperTestsRun);
    }
}
""",
}


class CapShellAndroidBackTest(unittest.TestCase):
    def test_java_sources_exist_and_use_androidx_back_dispatcher(self) -> None:
        self.assertTrue(MAIN_ACTIVITY_JAVA.is_file(), f"Missing {MAIN_ACTIVITY_JAVA}")
        self.assertTrue(BACK_HELPER_JAVA.is_file(), f"Missing {BACK_HELPER_JAVA}")
        self.assertTrue(BACK_HELPER_TEST_JAVA.is_file(), f"Missing {BACK_HELPER_TEST_JAVA}")

        main_src = MAIN_ACTIVITY_JAVA.read_text(encoding="utf-8")
        self.assertIn("extends BridgeActivity", main_src)
        self.assertIn("getOnBackPressedDispatcher().addCallback", main_src)
        self.assertIn("OnBackPressedCallback", main_src)
        self.assertIn("BackNavigationHelper.decideBackAction", main_src)
        self.assertIn("webView.goBack()", main_src)
        self.assertIn("callback.setEnabled(false)", main_src)
        self.assertIn("finally", main_src)
        self.assertIn("callback.setEnabled(true)", main_src)

    def test_compile_and_execute_main_activity_and_back_helper_on_jvm(self) -> None:
        javac = shutil.which("javac")
        java = shutil.which("java")
        if not javac or not java:
            self.skipTest("JDK (javac/java) not available in PATH")

        with tempfile.TemporaryDirectory(prefix="cap-back-test-") as tmp:
            tmp_path = Path(tmp)
            src_root = tmp_path / "src"
            out_dir = tmp_path / "classes"
            out_dir.mkdir(parents=True, exist_ok=True)

            java_files: list[str] = [
                str(BACK_HELPER_JAVA),
                str(MAIN_ACTIVITY_JAVA),
                str(BACK_HELPER_TEST_JAVA),
            ]
            for rel_path, content in JAVA_STUBS.items():
                target = src_root / rel_path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content.lstrip(), encoding="utf-8")
                java_files.append(str(target))

            compile_proc = subprocess.run(
                [javac, "-encoding", "UTF-8", "-d", str(out_dir), *java_files],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                compile_proc.returncode,
                0,
                f"javac failed:\nSTDOUT:\n{compile_proc.stdout}\nSTDERR:\n{compile_proc.stderr}",
            )

            run_proc = subprocess.run(
                [java, "-cp", str(out_dir), "com.kanchuang.journaltech.MainActivityRuntimeHarness"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                run_proc.returncode,
                0,
                f"Java harness failed:\nSTDOUT:\n{run_proc.stdout}\nSTDERR:\n{run_proc.stderr}",
            )
            self.assertIn("ALL_JAVA_BACK_TESTS_PASSED:", run_proc.stdout)


if __name__ == "__main__":
    unittest.main()
