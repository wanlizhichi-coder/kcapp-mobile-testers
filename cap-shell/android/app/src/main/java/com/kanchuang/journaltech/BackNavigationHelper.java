package com.kanchuang.journaltech;

import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;

/**
 * Pure-Java Android system Back decision logic for the Capacitor WebView shell.
 *
 * <p>Detail/sub-pages pop WebView history (or fall back to the home route if history is empty)
 * instead of exiting straight to the Android launcher. Top-level tab roots delegate back to the
 * system so the user can exit the app normally without ping-ponging across prior tab switches.
 */
public final class BackNavigationHelper {

    public enum Action {
        GO_BACK,
        NAVIGATE_HOME,
        EXIT_APP
    }

    public static final String HOME_ROUTE = "/pages/home/index";

    private static final Set<String> ROOT_TAB_ROUTES = Collections.unmodifiableSet(
        new HashSet<String>(
            Arrays.asList(
                "",
                "/",
                "/index.html",
                "/android_asset/public/index.html",
                "/pages/home/index",
                "/pages/courses/index",
                "/pages/discover/index",
                "/pages/me/points",
                "/pages/me/index"
            )
        )
    );

    private BackNavigationHelper() {}

    /**
     * Decides what Android Back should do for the current WebView URL and history state.
     */
    public static Action decideBackAction(String currentUrl, boolean canGoBack) {
        if (currentUrl == null || currentUrl.trim().isEmpty()) {
            return canGoBack ? Action.GO_BACK : Action.EXIT_APP;
        }
        if (isAppOriginUrl(currentUrl)) {
            String route = extractRoutePath(currentUrl);
            if (isRootTabRoute(route)) {
                return Action.EXIT_APP;
            }
            return canGoBack ? Action.GO_BACK : Action.NAVIGATE_HOME;
        }
        return canGoBack ? Action.GO_BACK : Action.EXIT_APP;
    }

    /**
     * Extracts the normalized in-app route path from a Capacitor hash or path URL.
     * Query strings, redundant slashes, and non-route trailing slashes are removed.
     */
    public static String extractRoutePath(String url) {
        if (url == null) {
            return "";
        }
        String trimmed = url.trim();
        if (trimmed.isEmpty()) {
            return "";
        }
        String lower = trimmed.toLowerCase(Locale.ROOT);
        if (lower.startsWith("about:") || lower.startsWith("javascript:") || lower.startsWith("data:")) {
            return "";
        }

        int hashIdx = trimmed.indexOf('#');
        if (hashIdx >= 0) {
            String fragment = trimmed.substring(hashIdx + 1).trim();
            String fragPath = stripQuery(fragment);
            if (fragPath.startsWith("/") || fragPath.startsWith("pages/")) {
                return normalizeRoutePath(fragPath);
            }
        }

        String withoutFragment = hashIdx >= 0 ? trimmed.substring(0, hashIdx) : trimmed;
        String withoutQuery = stripQuery(withoutFragment);
        int schemeIdx = withoutQuery.indexOf("://");
        String path;
        if (schemeIdx >= 0) {
            int pathStart = withoutQuery.indexOf('/', schemeIdx + 3);
            path = pathStart >= 0 ? withoutQuery.substring(pathStart) : "/";
        } else {
            path = withoutQuery;
        }
        return normalizeRoutePath(path);
    }

    /**
     * Returns true when the normalized route corresponds to one of the 5 top-level tabs or entry root.
     */
    public static boolean isRootTabRoute(String route) {
        if (route == null) {
            return true;
        }
        String normalized = normalizeRoutePath(route);
        return ROOT_TAB_ROUTES.contains(normalized.toLowerCase(Locale.ROOT));
    }

    /**
     * Returns true when the URL belongs to the local Capacitor WebView origin rather than an external host.
     */
    public static boolean isAppOriginUrl(String url) {
        if (url == null) {
            return false;
        }
        String trimmed = url.trim();
        int schemeEnd = trimmed.indexOf("://");
        if (schemeEnd <= 0) {
            return false;
        }
        String scheme = trimmed.substring(0, schemeEnd).toLowerCase(Locale.ROOT);
        int authorityStart = schemeEnd + 3;
        int authorityEnd = findAuthorityEnd(trimmed, authorityStart);
        String authority = trimmed.substring(authorityStart, authorityEnd).toLowerCase(Locale.ROOT);

        if ("file".equals(scheme)) {
            // Only allow empty authority (file:///android_asset/...) or localhost authority
            // pointing into the packaged Android asset bundle; reject remote/arbitrary file URLs
            // and any literal or percent-encoded path traversal.
            if (!authority.isEmpty() && !"localhost".equals(authority)) {
                return false;
            }
            int hashIdx = trimmed.indexOf('#', authorityEnd);
            String pathAndQuery = hashIdx >= 0
                ? trimmed.substring(authorityEnd, hashIdx)
                : trimmed.substring(authorityEnd);
            String pathOnly = stripQuery(pathAndQuery);
            return isSafeAndroidAssetPath(pathOnly);
        }
        if (!"http".equals(scheme) && !"https".equals(scheme) && !"capacitor".equals(scheme)) {
            return false;
        }
        if (authority.isEmpty() || authority.indexOf('@') >= 0 || authority.indexOf('\\') >= 0) {
            return false;
        }
        String host = authority;
        int colonIdx = authority.indexOf(':');
        if (colonIdx >= 0) {
            host = authority.substring(0, colonIdx);
            String portStr = authority.substring(colonIdx + 1);
            if (!isValidPort(portStr)) {
                return false;
            }
        }
        return "localhost".equals(host) || "127.0.0.1".equals(host);
    }

    /**
     * Guards against stepping back into an empty, about:* (including about:blank#... / about:blank?...),
     * javascript:*, or data:* WebView history entry.
     */
    public static boolean isNavigableBackEntry(String prevUrl) {
        if (prevUrl == null) {
            return false;
        }
        String trimmed = prevUrl.trim();
        if (trimmed.isEmpty()) {
            return false;
        }
        String lower = trimmed.toLowerCase(Locale.ROOT);
        return !lower.startsWith("about:")
            && !lower.startsWith("javascript:")
            && !lower.startsWith("data:");
    }

    private static boolean isValidPort(String portStr) {
        if (portStr == null || portStr.isEmpty() || portStr.length() > 5) {
            return false;
        }
        int port = 0;
        for (int i = 0; i < portStr.length(); i++) {
            char c = portStr.charAt(i);
            if (c < '0' || c > '9') {
                return false;
            }
            port = port * 10 + (c - '0');
        }
        return port >= 1 && port <= 65535;
    }

    private static boolean isSafeAndroidAssetPath(String rawPath) {
        if (rawPath == null || rawPath.isEmpty()) {
            return false;
        }
        String current = rawPath;
        for (int pass = 0; pass < 4; pass++) {
            if (containsForbiddenFilePathChars(current)) {
                return false;
            }
            if (!hasSafeAssetSegments(current)) {
                return false;
            }
            String decoded = percentDecodeStrict(current);
            if (decoded == null) {
                return false;
            }
            if (decoded.equals(current)) {
                return true;
            }
            current = decoded;
        }
        // Reject deeply nested multi-encoding attempts that still did not stabilize.
        return false;
    }

    private static boolean containsForbiddenFilePathChars(String path) {
        for (int i = 0; i < path.length(); i++) {
            char c = path.charAt(i);
            if (c <= 0x1F || c == 0x7F || c == '\\') {
                return true;
            }
        }
        return false;
    }

    private static boolean hasSafeAssetSegments(String path) {
        if (!path.startsWith("/android_asset/")) {
            return false;
        }
        String[] segments = path.split("/", -1);
        for (int i = 1; i < segments.length; i++) {
            String seg = segments[i];
            if (".".equals(seg) || "..".equals(seg)) {
                return false;
            }
        }
        return true;
    }

    private static String percentDecodeStrict(String input) {
        int pctIdx = input.indexOf('%');
        if (pctIdx < 0) {
            return input;
        }
        StringBuilder out = new StringBuilder(input.length());
        for (int i = 0; i < input.length(); i++) {
            char c = input.charAt(i);
            if (c == '%') {
                if (i + 2 >= input.length()) {
                    return null;
                }
                int hi = hexVal(input.charAt(i + 1));
                int lo = hexVal(input.charAt(i + 2));
                if (hi < 0 || lo < 0) {
                    return null;
                }
                int byteVal = (hi << 4) | lo;
                if (byteVal <= 0x1F || byteVal == 0x7F) {
                    return null;
                }
                out.append((char) byteVal);
                i += 2;
            } else {
                out.append(c);
            }
        }
        return out.toString();
    }

    private static int hexVal(char c) {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        if (c >= 'A' && c <= 'F') return c - 'A' + 10;
        return -1;
    }

    private static final String DISMISS_DIALOG_SCRIPT =
        "(function(){"
            + "try{"
            + "if(typeof window.__kcHandleBack==='function'&&window.__kcHandleBack()===true){return '1';}"
            + "}catch(e){}"
            + "try{"
            + "if(!document||typeof document.querySelectorAll!=='function'){return '0';}"
            + "var dialogs=document.querySelectorAll('[role=\"dialog\"],[role=\"alertdialog\"]');"
            + "for(var i=dialogs.length-1;i>=0;i--){"
            + "var d=dialogs[i];"
            + "if(!d){continue;}"
            + "if(d.getAttribute&&d.getAttribute('aria-hidden')==='true'){continue;}"
            + "if(d.closest&&d.closest('[aria-hidden=\"true\"]')){continue;}"
            + "var st=window.getComputedStyle?window.getComputedStyle(d):null;"
            + "if(st&&(st.display==='none'||st.visibility==='hidden'||st.visibility==='collapse')){continue;}"
            + "var r=d.getBoundingClientRect?d.getBoundingClientRect():null;"
            + "if(!r||r.width<=0||r.height<=0){continue;}"
            + "window.dispatchEvent(new KeyboardEvent('keydown',{"
            + "key:'Escape',code:'Escape',keyCode:27,which:27,bubbles:true,cancelable:true"
            + "}));"
            + "return '1';"
            + "}"
            + "}catch(e){}"
            + "return '0';"
            + "})();";

    /**
     * Builds an ES5 JavaScript snippet that lets an in-page hook or the topmost visible ARIA dialog
     * consume Android system Back before route-level back navigation or app exit runs.
     *
     * <p>Visibility uses computed style and layout bounding boxes rather than {@code offsetParent},
     * which is {@code null} for {@code position: fixed} overlays.
     */
    public static String buildDismissDialogScript() {
        return DISMISS_DIALOG_SCRIPT;
    }

    /**
     * Parses the JSON-encoded return value produced by {@code WebView.evaluateJavascript} for
     * {@link #buildDismissDialogScript()}.
     */
    public static boolean wasOverlayDismissed(String rawResult) {
        if (rawResult == null) {
            return false;
        }
        String trimmed = rawResult.trim();
        return "\"1\"".equals(trimmed) || "true".equals(trimmed);
    }

    /**
     * Builds the JavaScript snippet that replaces the current detail route with the Home tab when
     * no WebView back history is available.
     */
    public static String buildHomeFallbackScript(String currentUrl) {
        if (currentUrl != null && !hasHashRoute(currentUrl)) {
            String route = extractRoutePath(currentUrl);
            if (route.startsWith("/pages/")) {
                return "window.location.replace('" + HOME_ROUTE + "');";
            }
        }
        return "window.location.replace('#" + HOME_ROUTE + "');";
    }

    private static int findAuthorityEnd(String url, int start) {
        for (int i = start; i < url.length(); i++) {
            char c = url.charAt(i);
            if (c == '/' || c == '?' || c == '#') {
                return i;
            }
        }
        return url.length();
    }

    private static boolean hasHashRoute(String url) {
        int hashIdx = url.indexOf('#');
        if (hashIdx < 0) {
            return false;
        }
        String fragPath = stripQuery(url.substring(hashIdx + 1).trim());
        return fragPath.startsWith("/") || fragPath.startsWith("pages/");
    }

    private static String stripQuery(String input) {
        int queryIdx = input.indexOf('?');
        return queryIdx >= 0 ? input.substring(0, queryIdx) : input;
    }

    private static String normalizeRoutePath(String rawPath) {
        if (rawPath == null) {
            return "";
        }
        String s = rawPath.trim();
        if (s.isEmpty()) {
            return "";
        }
        StringBuilder collapsed = new StringBuilder(s.length() + 1);
        if (s.charAt(0) != '/') {
            collapsed.append('/');
        }
        boolean prevSlash = false;
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '/') {
                if (!prevSlash) {
                    collapsed.append(c);
                    prevSlash = true;
                }
            } else {
                collapsed.append(c);
                prevSlash = false;
            }
        }
        int len = collapsed.length();
        if (len > 1 && collapsed.charAt(len - 1) == '/') {
            collapsed.setLength(len - 1);
        }
        return collapsed.toString();
    }
}
