import UIKit
import WebKit
import Capacitor

/// Custom Capacitor root view controller for 刊创 JOURNALTECH iOS shell.
///
/// Enhances stock `CAPBridgeViewController` with:
/// 1. Reliable left-edge swipe-back on uni-app hash routes (without double-popping native history).
/// 2. iOS Dynamic Type scaling bridged to CSS `font-size` / `line-height` so Accessibility text
///    sizes enlarge copy cleanly while keeping the logical viewport width intact.
/// 3. WebKit inspector enablement (iOS 16.4+) and accessibility layout refresh after page load.
class MainViewController: CAPBridgeViewController, UIGestureRecognizerDelegate {
    private var isLoadingObservation: NSKeyValueObservation?
    private var leftEdgePanRecognizer: UIPanGestureRecognizer?
    private var leftEdgeTouchStartX: CGFloat?
    private var swipeStartHref: String?
    private var swipeSeq: Int = 0
    private var hasInstalledScripts: Bool = false

    /// Maximum x-coordinate (in points from the left edge) where a rightward pan triggers swipe-back.
    /// Set to 40 pt to cover both thumb edge swipes (0–20 pt) and AXe's `swipe-from-left-edge` (starts at 20 pt)
    /// without interfering with mid-screen horizontal carousels.
    static let leftEdgeTriggerWidth: CGFloat = 40.0

    /// Root bottom-tab routes where left-edge swipe-back must not pop further.
    static let rootHashRoutes: [String] = [
        "",
        "#",
        "#/",
        "#/pages/home/index",
        "#/pages/courses/index",
        "#/pages/discover/index",
        "#/pages/me/points",
        "#/pages/me/index"
    ]

    /// Maps iOS Dynamic Type categories to a safe CSS typography multiplier.
    /// Standard and smaller categories remain 1.0; Larger / Accessibility categories scale text
    /// without shrinking the logical viewport width (preserving narrow-phone 375pt layout grids).
    static func textScale(for category: UIContentSizeCategory) -> CGFloat {
        switch category {
        case .extraLarge:
            return 1.12
        case .extraExtraLarge:
            return 1.20
        case .extraExtraExtraLarge:
            return 1.28
        case .accessibilityMedium:
            return 1.35
        case .accessibilityLarge:
            return 1.42
        case .accessibilityExtraLarge:
            return 1.48
        case .accessibilityExtraExtraLarge:
            return 1.52
        case .accessibilityExtraExtraExtraLarge:
            return 1.55
        default:
            return 1.0
        }
    }

    /// JavaScript injected into the main frame at document end to support lossless, idempotent
    /// Dynamic Type scaling across initial and lazily-loaded route stylesheets.
    static let dynamicTypeBootstrapScript: String = """
    (function () {
      if (window.__kcApplyDynamicType) return;
      var RULE_CACHE = typeof WeakMap === 'function' ? new WeakMap() : null;
      var PX_RE = /^(-?\\d+(?:\\.\\d+)?)px$/i;
      var currentScale = 1;
      var scheduled = false;

      function parsePx(val) {
        if (!val) return null;
        var m = PX_RE.exec(String(val).trim());
        return m ? parseFloat(m[1]) : null;
      }

      function walkRules(rules, scale) {
        if (!rules) return;
        for (var i = 0; i < rules.length; i++) {
          var rule = rules[i];
          if (!rule) continue;
          if (rule.cssRules && rule.cssRules.length > 0) {
            walkRules(rule.cssRules, scale);
          }
          if (!rule.style) continue;
          var style = rule.style;
          var cached = RULE_CACHE ? RULE_CACHE.get(rule) : null;
          if (!cached) {
            var fs = parsePx(style.fontSize);
            var lh = parsePx(style.lineHeight);
            if (fs === null && lh === null) continue;
            cached = {
              fs: fs,
              fsImp: style.getPropertyPriority('font-size'),
              lh: lh,
              lhImp: style.getPropertyPriority('line-height')
            };
            if (RULE_CACHE) RULE_CACHE.set(rule, cached);
          }
          if (cached.fs !== null) {
            var nextFs = scale <= 1.001 ? cached.fs : Math.max(cached.fs, Math.min(cached.fs * scale, 38));
            style.setProperty('font-size', nextFs.toFixed(2) + 'px', cached.fsImp);
          }
          if (cached.lh !== null) {
            var nextLh = scale <= 1.001 ? cached.lh : Math.max(cached.lh, Math.min(cached.lh * scale, 52));
            style.setProperty('line-height', nextLh.toFixed(2) + 'px', cached.lhImp);
          }
        }
      }

      function applyScale(scale) {
        var s = Number(scale);
        if (!isFinite(s) || s < 1) s = 1;
        if (s > 1.65) s = 1.65;
        currentScale = s;
        var root = document.documentElement;
        if (root) {
          root.style.webkitTextSizeAdjust = Math.round(s * 100) + '%';
          root.setAttribute('data-kc-text-scale', s.toFixed(2));
          root.setAttribute('data-kc-large-text', s >= 1.2 ? '1' : '0');
          root.setAttribute('data-kc-xl-text', s >= 1.45 ? '1' : '0');
        }
        var sheets = document.styleSheets;
        if (!sheets) return;
        for (var i = 0; i < sheets.length; i++) {
          try {
            walkRules(sheets[i].cssRules, s);
          } catch (e) {}
        }
      }

      function scheduleApply() {
        if (currentScale <= 1.001 || scheduled) return;
        scheduled = true;
        var run = function () {
          scheduled = false;
          applyScale(currentScale);
        };
        if (typeof requestAnimationFrame === 'function') {
          requestAnimationFrame(run);
        } else {
          setTimeout(run, 16);
        }
      }

      window.__kcApplyDynamicType = applyScale;
      if (typeof MutationObserver === 'function' && document.head) {
        var mo = new MutationObserver(function (mutations) {
          for (var i = 0; i < mutations.length; i++) {
            var added = mutations[i].addedNodes;
            for (var j = 0; j < added.length; j++) {
              var node = added[j];
              if (node && node.tagName === 'LINK') {
                node.addEventListener('load', scheduleApply, { once: true });
              }
            }
          }
          scheduleApply();
        });
        mo.observe(document.head, { childList: true, subtree: true });
      }
      window.addEventListener('hashchange', scheduleApply, { passive: true });
      window.addEventListener('load', scheduleApply, { passive: true });
    })();
    """

    override func capacitorDidLoad() {
        super.capacitorDidLoad()
        configureWebView()
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        configureWebView()
        installLeftEdgeBackGesture()
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(handleContentSizeCategoryDidChange),
            name: UIContentSizeCategory.didChangeNotification,
            object: nil
        )
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        applyDynamicTypeScale()
        postAccessibilityRefresh()
    }

    override func traitCollectionDidChange(_ previousTraitCollection: UITraitCollection?) {
        super.traitCollectionDidChange(previousTraitCollection)
        if previousTraitCollection?.preferredContentSizeCategory != traitCollection.preferredContentSizeCategory {
            applyDynamicTypeScale()
        }
    }

    deinit {
        isLoadingObservation?.invalidate()
        NotificationCenter.default.removeObserver(self)
    }

    private func configureWebView() {
        guard let wv = webView else { return }
        wv.allowsBackForwardNavigationGestures = true
        wv.scrollView.contentInsetAdjustmentBehavior = .never
        if #available(iOS 16.4, *) {
            wv.isInspectable = true
        }
        if !hasInstalledScripts {
            hasInstalledScripts = true
            let bootstrap = WKUserScript(
                source: Self.dynamicTypeBootstrapScript,
                injectionTime: .atDocumentEnd,
                forMainFrameOnly: true
            )
            wv.configuration.userContentController.addUserScript(bootstrap)
            let initialScale = currentTextScale()
            if initialScale > 1.001 {
                let formattedInit = Self.formatScale(initialScale)
                let applyInit = WKUserScript(
                    source: "window.__kcApplyDynamicType && window.__kcApplyDynamicType(\(formattedInit));",
                    injectionTime: .atDocumentEnd,
                    forMainFrameOnly: true
                )
                wv.configuration.userContentController.addUserScript(applyInit)
            }
        }
        if isLoadingObservation == nil {
            isLoadingObservation = wv.observe(\.isLoading, options: [.new]) { [weak self] _, change in
                guard let self = self, change.newValue == false else { return }
                DispatchQueue.main.async {
                    self.applyDynamicTypeScale()
                    self.postAccessibilityRefresh()
                }
            }
        }
    }

    private func installLeftEdgeBackGesture() {
        guard leftEdgePanRecognizer == nil, let targetView = webView ?? view else { return }
        let edgePan = UIPanGestureRecognizer(target: self, action: #selector(handleLeftEdgeBackGesture(_:)))
        edgePan.maximumNumberOfTouches = 1
        edgePan.cancelsTouchesInView = false
        edgePan.delegate = self
        targetView.addGestureRecognizer(edgePan)
        leftEdgePanRecognizer = edgePan
    }

    func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer, shouldReceive touch: UITouch) -> Bool {
        guard gestureRecognizer === leftEdgePanRecognizer,
              let targetView = webView ?? view else {
            return true
        }
        let touchX = touch.location(in: targetView).x
        if touchX <= Self.leftEdgeTriggerWidth {
            leftEdgeTouchStartX = touchX
            return true
        }
        leftEdgeTouchStartX = nil
        return false
    }

    func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        guard gestureRecognizer === leftEdgePanRecognizer,
              let pan = gestureRecognizer as? UIPanGestureRecognizer,
              let targetView = webView ?? view else {
            return true
        }
        let currentX = pan.location(in: targetView).x
        let translation = pan.translation(in: targetView)
        let originX = leftEdgeTouchStartX ?? (currentX - translation.x)
        let velocity = pan.velocity(in: targetView)
        let movingRight = velocity.x > 0 || translation.x > 0
        let mostlyHorizontal = abs(velocity.x) > abs(velocity.y) * 1.4
            || abs(translation.x) > abs(translation.y) * 1.4
        let shouldBegin = originX <= Self.leftEdgeTriggerWidth && movingRight && mostlyHorizontal
        if !shouldBegin {
            leftEdgeTouchStartX = nil
        }
        return shouldBegin
    }

    func gestureRecognizer(
        _ gestureRecognizer: UIGestureRecognizer,
        shouldRecognizeSimultaneouslyWith otherGestureRecognizer: UIGestureRecognizer
    ) -> Bool {
        return true
    }

    @objc private func handleLeftEdgeBackGesture(_ recognizer: UIPanGestureRecognizer) {
        guard let wv = webView else { return }
        switch recognizer.state {
        case .began:
            swipeSeq += 1
            let seq = swipeSeq
            swipeStartHref = nil
            wv.evaluateJavaScript("window.location.href") { [weak self] value, _ in
                guard let self = self, self.swipeSeq == seq else { return }
                self.swipeStartHref = value as? String
            }
        case .ended:
            leftEdgeTouchStartX = nil
            let translation = recognizer.translation(in: wv)
            let velocity = recognizer.velocity(in: wv)
            guard translation.x >= 48 || velocity.x >= 300 else { return }
            let seq = swipeSeq
            // Defer briefly so WKWebView's native back-forward gesture completes first if it claimed the swipe.
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { [weak self, weak wv] in
                guard let self = self, let wv = wv, self.swipeSeq == seq else { return }
                let js = Self.makeSwipeBackFallbackScript(expectedStartHref: self.swipeStartHref)
                wv.evaluateJavaScript(js, completionHandler: nil)
            }
        case .cancelled, .failed:
            leftEdgeTouchStartX = nil
            swipeSeq += 1
            swipeStartHref = nil
        default:
            break
        }
    }

    /// Builds JS that triggers SPA `history.back()` (or Home fallback) only when the page is not on
    /// a root tab and native WKWebView navigation did not already change `window.location.href`.
    static func makeSwipeBackFallbackScript(expectedStartHref: String?) -> String {
        let escapedStart: String
        if let start = expectedStartHref,
           let data = try? JSONSerialization.data(withJSONObject: [start], options: []),
           let arr = String(data: data, encoding: .utf8),
           arr.count >= 2 {
            escapedStart = String(arr.dropFirst().dropLast())
        } else {
            escapedStart = "null"
        }
        let rootsJson: String
        if let data = try? JSONSerialization.data(withJSONObject: Self.rootHashRoutes, options: []),
           let str = String(data: data, encoding: .utf8) {
            rootsJson = str
        } else {
            rootsJson = "['','#','#/','#/pages/home/index','#/pages/courses/index','#/pages/discover/index','#/pages/me/points','#/pages/me/index']"
        }
        return """
        (function (startHref, roots) {
          if (startHref !== null && window.location.href !== startHref) return 'native-handled';
          var h = (window.location.hash || '').split('?')[0].replace(/\\/+$/, '');
          if (roots.indexOf(h) !== -1) return 'root';
          if (window.history.length > 1) {
            window.history.back();
            return 'history-back';
          }
          window.location.replace('#/pages/home/index');
          return 'home-fallback';
        })(\(escapedStart), \(rootsJson));
        """
    }

    private func currentTextScale() -> CGFloat {
        let traitCategory = traitCollection.preferredContentSizeCategory
        let category = traitCategory == .unspecified
            ? UIApplication.shared.preferredContentSizeCategory
            : traitCategory
        return Self.textScale(for: category)
    }

    @objc private func handleContentSizeCategoryDidChange() {
        applyDynamicTypeScale()
    }

    private static func formatScale(_ scale: CGFloat) -> String {
        return String(format: "%.2f", locale: Locale(identifier: "en_US_POSIX"), Double(scale))
    }

    private func applyDynamicTypeScale() {
        guard let wv = webView else { return }
        let scale = currentTextScale()
        let formatted = Self.formatScale(scale)
        let js = "\(Self.dynamicTypeBootstrapScript)\nwindow.__kcApplyDynamicType && window.__kcApplyDynamicType(\(formatted));"
        wv.evaluateJavaScript(js, completionHandler: nil)
    }

    private func postAccessibilityRefresh() {
        UIAccessibility.post(notification: .layoutChanged, argument: webView)
    }
}
