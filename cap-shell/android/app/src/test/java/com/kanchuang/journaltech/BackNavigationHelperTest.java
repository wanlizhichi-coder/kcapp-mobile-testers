package com.kanchuang.journaltech;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class BackNavigationHelperTest {

    @Test
    public void detailPagesWithHistoryGoBackInsteadOfExiting() {
        assertEquals(
            BackNavigationHelper.Action.GO_BACK,
            BackNavigationHelper.decideBackAction("http://localhost/#/pages/tools/journal", true)
        );
        assertEquals(
            BackNavigationHelper.Action.GO_BACK,
            BackNavigationHelper.decideBackAction(
                "http://localhost/#/pages/news/detail?id=42&src=home",
                true
            )
        );
        assertEquals(
            BackNavigationHelper.Action.GO_BACK,
            BackNavigationHelper.decideBackAction(
                "http://localhost/#/pages/tools/journal?q=Nature Communications",
                true
            )
        );
        assertEquals(
            BackNavigationHelper.Action.GO_BACK,
            BackNavigationHelper.decideBackAction(
                "http://localhost/#/pages/course/detail?id=188",
                true
            )
        );
    }

    @Test
    public void detailPagesWithoutHistoryFallbackToHomeInsteadOfExiting() {
        assertEquals(
            BackNavigationHelper.Action.NAVIGATE_HOME,
            BackNavigationHelper.decideBackAction("http://localhost/#/pages/tools/journal", false)
        );
        assertEquals(
            BackNavigationHelper.Action.NAVIGATE_HOME,
            BackNavigationHelper.decideBackAction("http://localhost/#/pages/news/detail?id=12", false)
        );
        assertEquals(
            "window.location.replace('#/pages/home/index');",
            BackNavigationHelper.buildHomeFallbackScript("http://localhost/#/pages/news/detail?id=12")
        );
        assertEquals(
            "window.location.replace('/pages/home/index');",
            BackNavigationHelper.buildHomeFallbackScript("http://localhost/pages/news/detail?id=12")
        );
        assertEquals(
            "window.location.replace('/pages/home/index');",
            BackNavigationHelper.buildHomeFallbackScript("http://localhost/pages/course/detail#outline")
        );
    }

    @Test
    public void rootTabsAlwaysDelegateBackToSystemExit() {
        String[] rootUrls = new String[] {
            "http://localhost/",
            "http://localhost/#/",
            "http://localhost/index.html",
            "http://localhost/#/pages/home/index",
            "http://localhost/#/pages/home/index?from=tab",
            "http://localhost/#/pages/courses/index?stage=写作",
            "http://localhost/#/pages/discover/index?section=events",
            "http://localhost/#/pages/me/points",
            "http://localhost/#/pages/me/index"
        };
        for (String url : rootUrls) {
            assertEquals(
                "Expected EXIT_APP for root tab URL " + url,
                BackNavigationHelper.Action.EXIT_APP,
                BackNavigationHelper.decideBackAction(url, true)
            );
            assertEquals(
                "Expected EXIT_APP for root tab URL without history " + url,
                BackNavigationHelper.Action.EXIT_APP,
                BackNavigationHelper.decideBackAction(url, false)
            );
        }
    }

    @Test
    public void originAndRouteExtractionHandleEdgeCases() {
        assertTrue(BackNavigationHelper.isAppOriginUrl("http://localhost/#/pages/tools/journal"));
        assertTrue(BackNavigationHelper.isAppOriginUrl("https://localhost:8080/pages/tools/journal"));
        assertTrue(BackNavigationHelper.isAppOriginUrl("capacitor://localhost/#/pages/news/detail"));
        assertTrue(BackNavigationHelper.isAppOriginUrl("http://127.0.0.1:18765/#/pages/course/detail"));
        assertTrue(BackNavigationHelper.isAppOriginUrl("file:///android_asset/public/index.html"));
        assertTrue(BackNavigationHelper.isAppOriginUrl("file:///android_asset/public/index.html#/pages/news/detail?id=9"));
        assertTrue(BackNavigationHelper.isAppOriginUrl("file://localhost/android_asset/public/index.html"));

        assertFalse(BackNavigationHelper.isAppOriginUrl("file://evil.com/#/pages/news/detail"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("file://evil.com/android_asset/public/index.html"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("file:///sdcard/evil.html#/pages/news/detail"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("file:///android_asset/../sdcard/evil.html"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("file:///android_asset/%2e%2e/sdcard/evil.html"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("file:///android_asset/%2E%2E/sdcard/evil.html"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("file:///android_asset/%252e%252e/sdcard/evil.html"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("file:///android_asset/..%2fsdcard/evil.html"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("file:///android_asset/public/%5c..%5cevil.html"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("file:///android_asset/public/index.html%00"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("file:///android_asset/%ZZ/index.html"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("file://"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("http://localhost.evil.com/#/pages/tools/journal"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("http://localhost:notaport/#/pages/tools/journal"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("http://localhost:99999/#/pages/tools/journal"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("http://localhost\\evil.com/#/pages/tools/journal"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("http://localhost@evil.com/#/pages/tools/journal"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("https://www.nature.com/articles/123"));
        assertFalse(BackNavigationHelper.isAppOriginUrl("about:blank"));
        assertFalse(BackNavigationHelper.isAppOriginUrl(null));

        assertEquals(
            "/pages/course/detail",
            BackNavigationHelper.extractRoutePath("http://localhost/pages/course/detail#outline")
        );
        assertEquals(
            "/pages/tools/journal",
            BackNavigationHelper.extractRoutePath("http://localhost/#pages/tools/journal/?q=AI 科研")
        );
        assertEquals(
            "/pages/news/detail",
            BackNavigationHelper.extractRoutePath("file:///android_asset/public/index.html#/pages/news/detail?id=9")
        );

        assertFalse(BackNavigationHelper.isNavigableBackEntry(null));
        assertFalse(BackNavigationHelper.isNavigableBackEntry(""));
        assertFalse(BackNavigationHelper.isNavigableBackEntry("about:blank"));
        assertFalse(BackNavigationHelper.isNavigableBackEntry("about:blank#fragment"));
        assertFalse(BackNavigationHelper.isNavigableBackEntry("about:blank?query=1"));
        assertFalse(BackNavigationHelper.isNavigableBackEntry("ABOUT:BLANK#top"));
        assertFalse(BackNavigationHelper.isNavigableBackEntry("about:srcdoc"));
        assertFalse(BackNavigationHelper.isNavigableBackEntry("javascript:void(0)"));
        assertFalse(BackNavigationHelper.isNavigableBackEntry("data:text/html,<h1>hi</h1>"));
        assertTrue(BackNavigationHelper.isNavigableBackEntry("http://localhost/#/"));
    }

    @Test
    public void externalUrlsRespectWebViewHistoryWithoutInjectingHomeHash() {
        assertEquals(
            BackNavigationHelper.Action.GO_BACK,
            BackNavigationHelper.decideBackAction("https://www.nature.com/articles/123", true)
        );
        assertEquals(
            BackNavigationHelper.Action.EXIT_APP,
            BackNavigationHelper.decideBackAction("https://www.nature.com/articles/123", false)
        );
        assertEquals(
            BackNavigationHelper.Action.EXIT_APP,
            BackNavigationHelper.decideBackAction("file://evil.com/#/pages/news/detail", false)
        );
        assertEquals(
            BackNavigationHelper.Action.GO_BACK,
            BackNavigationHelper.decideBackAction("file://evil.com/#/pages/news/detail", true)
        );
    }

    @Test
    public void dismissDialogScriptUsesLayoutVisibilityAndParsesResults() {
        String script = BackNavigationHelper.buildDismissDialogScript();
        assertTrue(script.contains("__kcHandleBack"));
        assertTrue(script.contains("[role=\"dialog\"],[role=\"alertdialog\"]"));
        assertTrue(script.contains("getComputedStyle"));
        assertTrue(script.contains("getBoundingClientRect"));
        assertTrue(script.contains("aria-hidden"));
        assertTrue(script.contains("KeyboardEvent"));
        assertTrue(script.contains("Escape"));
        assertFalse(script.contains("offsetParent"));
        assertFalse(script.contains("?."));
        assertFalse(script.contains("=>"));

        assertTrue(BackNavigationHelper.wasOverlayDismissed("\"1\""));
        assertTrue(BackNavigationHelper.wasOverlayDismissed(" \"1\" "));
        assertTrue(BackNavigationHelper.wasOverlayDismissed("true"));
        assertFalse(BackNavigationHelper.wasOverlayDismissed("\"0\""));
        assertFalse(BackNavigationHelper.wasOverlayDismissed("false"));
        assertFalse(BackNavigationHelper.wasOverlayDismissed("null"));
        assertFalse(BackNavigationHelper.wasOverlayDismissed(""));
        assertFalse(BackNavigationHelper.wasOverlayDismissed(null));
    }
}
