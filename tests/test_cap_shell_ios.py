"""Tests for Capacitor 6 iOS MainViewController wiring, swipe-back, Dynamic Type, and a11y."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
IOS_APP_DIR = REPO_ROOT / "cap-shell" / "ios" / "App"
MAIN_VC_SWIFT = IOS_APP_DIR / "App" / "MainViewController.swift"
MAIN_STORYBOARD = IOS_APP_DIR / "App" / "Base.lproj" / "Main.storyboard"
PBXPROJ = IOS_APP_DIR / "App.xcodeproj" / "project.pbxproj"


def _extract_swift_triple_quoted(source: str, marker: str) -> str:
    idx = source.index(marker)
    start = source.index('"""', idx) + 3
    end = source.index('"""', start)
    return source[start:end]


class CapShellIosMainViewControllerTest(unittest.TestCase):
    def test_storyboard_and_pbxproj_wire_main_view_controller(self) -> None:
        self.assertTrue(MAIN_VC_SWIFT.is_file(), f"Missing {MAIN_VC_SWIFT}")
        self.assertTrue(MAIN_STORYBOARD.is_file(), f"Missing {MAIN_STORYBOARD}")
        self.assertTrue(PBXPROJ.is_file(), f"Missing {PBXPROJ}")

        # Verify Main.storyboard is valid XML and points initial VC to MainViewController in App module
        root = ET.parse(MAIN_STORYBOARD).getroot()
        vcs = list(root.iter("viewController"))
        self.assertEqual(len(vcs), 1)
        vc = vcs[0]
        self.assertEqual(vc.attrib.get("customClass"), "MainViewController")
        self.assertEqual(vc.attrib.get("customModule"), "App")
        self.assertEqual(vc.attrib.get("customModuleProvider"), "target")

        # Verify project.pbxproj registers MainViewController.swift in FileRef, BuildFile, Group, and Sources
        pbx = PBXPROJ.read_text(encoding="utf-8")
        self.assertIn("/* MainViewController.swift in Sources */", pbx)
        self.assertIn("/* MainViewController.swift */ = {isa = PBXFileReference; lastKnownFileType = sourcecode.swift; path = MainViewController.swift;", pbx)
        self.assertEqual(pbx.count("MainViewController.swift in Sources"), 2)
        self.assertGreaterEqual(pbx.count("504EC31A1FED79650016851F /* MainViewController.swift */"), 3)

        # On macOS, validate pbxproj syntax via plutil -lint
        plutil = shutil.which("plutil")
        if plutil:
            proc = subprocess.run([plutil, "-lint", str(PBXPROJ)], capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, f"plutil -lint failed:\n{proc.stdout}\n{proc.stderr}")

    def test_swift_syntax_and_required_ios_capabilities(self) -> None:
        src = MAIN_VC_SWIFT.read_text(encoding="utf-8")
        self.assertIn("class MainViewController: CAPBridgeViewController", src)
        self.assertIn("allowsBackForwardNavigationGestures = true", src)
        self.assertIn("wv.scrollView.contentInsetAdjustmentBehavior = .never", src)
        self.assertIn("UIPanGestureRecognizer", src)
        self.assertIn("leftEdgeTriggerWidth: CGFloat = 40.0", src)
        self.assertIn("shouldReceive touch: UITouch", src)
        self.assertIn("currentX - translation.x", src)
        self.assertIn("gestureRecognizerShouldBegin", src)
        self.assertIn("if #available(iOS 16.4, *)", src)
        self.assertIn("wv.isInspectable = true", src)
        self.assertIn("UIContentSizeCategory.didChangeNotification", src)
        self.assertIn("traitCollectionDidChange", src)
        self.assertIn("UIAccessibility.post(notification: .layoutChanged", src)
        self.assertIn("en_US_POSIX", src)

        swiftc = shutil.which("swiftc")
        if swiftc:
            proc = subprocess.run(
                [swiftc, "-parse", str(MAIN_VC_SWIFT)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"swiftc -parse failed:\n{proc.stdout}\n{proc.stderr}")

        xcrun = shutil.which("xcrun")
        if xcrun:
            sdk_proc = subprocess.run(
                [xcrun, "--sdk", "iphonesimulator", "--show-sdk-path"],
                capture_output=True,
                text=True,
                check=False,
            )
            if sdk_proc.returncode == 0 and sdk_proc.stdout.strip():
                sdk_path = sdk_proc.stdout.strip()
                import tempfile
                with tempfile.TemporaryDirectory(prefix="cap-ios-tc-") as tmp:
                    stub = Path(tmp) / "CapStub.swift"
                    stub.write_text(
                        "import UIKit\nimport WebKit\n"
                        "@objc open class CAPBridgeViewController: UIViewController {\n"
                        "    public var webView: WKWebView?\n"
                        "    open func capacitorDidLoad() {}\n"
                        "}\n",
                        encoding="utf-8",
                    )
                    mod = subprocess.run(
                        [
                            xcrun, "--sdk", "iphonesimulator", "swiftc",
                            "-target", "arm64-apple-ios13.0-simulator",
                            "-sdk", sdk_path,
                            "-emit-module", "-module-name", "Capacitor",
                            "-emit-module-path", str(Path(tmp) / "Capacitor.swiftmodule"),
                            str(stub),
                        ],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(mod.returncode, 0, f"Capacitor stub module build failed:\n{mod.stderr}")
                    tc = subprocess.run(
                        [
                            xcrun, "--sdk", "iphonesimulator", "swiftc",
                            "-typecheck",
                            "-target", "arm64-apple-ios13.0-simulator",
                            "-sdk", sdk_path,
                            "-I", tmp,
                            str(MAIN_VC_SWIFT),
                        ],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(tc.returncode, 0, f"iOS Simulator swiftc -typecheck failed:\n{tc.stdout}\n{tc.stderr}")

    def test_embedded_dynamic_type_and_swipe_back_js_behavior(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("node not available in PATH")

        src = MAIN_VC_SWIFT.read_text(encoding="utf-8")
        # Extract the raw JS template from dynamicTypeBootstrapScript (unescape Swift \\d / \\.)
        dt_script = _extract_swift_triple_quoted(src, "static let dynamicTypeBootstrapScript")
        dt_script = dt_script.replace("\\\\", "\\")

        # Extract the swipe-back JS body and unescape Swift \\/ -> \/
        swipe_script_raw = _extract_swift_triple_quoted(src, "static func makeSwipeBackFallbackScript")
        swipe_script_raw = swipe_script_raw.replace("\\\\/", "\\/")
        swipe_fn_src = re.sub(r"\(\\\(escapedStart\), \\\(rootsJson\)\);\s*$", "", swipe_script_raw.strip())

        harness = f"""
const assert = require('node:assert/strict');

// 1. Test Dynamic Type scaling script (lossless scale-up, cap, restore to 1.0, nested @media)
const makeStyle = (init) => {{
  const map = new Map(Object.entries(init));
  return {{
    get fontSize() {{ return map.get('font-size') || ''; }},
    get lineHeight() {{ return map.get('line-height') || ''; }},
    getPropertyPriority() {{ return ''; }},
    setProperty(k, v) {{ map.set(k, v); }},
    dump() {{ return Object.fromEntries(map); }},
  }};
}};

const ruleBody = {{ style: makeStyle({{ 'font-size': '14px', 'line-height': '20px' }}) }};
const ruleHero = {{ style: makeStyle({{ 'font-size': '40px', 'line-height': '54px' }}) }};
const ruleNested = {{ style: makeStyle({{ 'font-size': '12px' }}) }};
const mediaRule = {{ cssRules: [ruleNested] }};

const docEl = {{
  style: {{}},
  attrs: {{}},
  setAttribute(k, v) {{ this.attrs[k] = v; }},
}};
global.window = {{ addEventListener() {{}} }};
global.document = {{
  documentElement: docEl,
  head: null,
  styleSheets: [{{ cssRules: [ruleBody, ruleHero, mediaRule] }}],
}};

{dt_script}

window.__kcApplyDynamicType(1.55);
assert.equal(ruleBody.style.fontSize, '21.70px');
assert.equal(ruleBody.style.lineHeight, '31.00px');
assert.equal(ruleNested.style.fontSize, '18.60px');
// Large heading (>=38px) must never shrink below its original base size
assert.equal(ruleHero.style.fontSize, '40.00px');
assert.equal(ruleHero.style.lineHeight, '54.00px');
assert.equal(docEl.attrs['data-kc-text-scale'], '1.55');
assert.equal(docEl.attrs['data-kc-large-text'], '1');
assert.equal(docEl.attrs['data-kc-xl-text'], '1');
assert.equal(docEl.style.webkitTextSizeAdjust, '155%');

// Exact boundary thresholds: 1.2 -> large=1/xl=0, 1.45 -> large=1/xl=1
window.__kcApplyDynamicType(1.2);
assert.equal(docEl.attrs['data-kc-large-text'], '1');
assert.equal(docEl.attrs['data-kc-xl-text'], '0');
window.__kcApplyDynamicType(1.45);
assert.equal(docEl.attrs['data-kc-large-text'], '1');
assert.equal(docEl.attrs['data-kc-xl-text'], '1');

// Idempotent re-apply must NOT compound scaling
window.__kcApplyDynamicType(1.55);
assert.equal(ruleBody.style.fontSize, '21.70px');
assert.equal(ruleBody.style.lineHeight, '31.00px');

// Scaling back to 1.0 restores exact original values
window.__kcApplyDynamicType(1.0);
assert.equal(docEl.attrs['data-kc-large-text'], '0');
assert.equal(docEl.attrs['data-kc-xl-text'], '0');
assert.equal(ruleBody.style.fontSize, '14.00px');
assert.equal(ruleBody.style.lineHeight, '20.00px');
assert.equal(ruleNested.style.fontSize, '12.00px');

// 2. Test swipe-back fallback logic
const runSwipeBackFn = {swipe_fn_src};
const ROOTS = ['', '#', '#/', '#/pages/home/index', '#/pages/courses/index', '#/pages/discover/index', '#/pages/me/points', '#/pages/me/index'];
const runSwipeBack = (startHref) => runSwipeBackFn(startHref, ROOTS);

let backCalls = 0;
let replaced = null;
const setLoc = (href, histLen) => {{
  const hashIdx = href.indexOf('#');
  global.window.location = {{
    href,
    hash: hashIdx >= 0 ? href.slice(hashIdx) : '',
    replace(u) {{ replaced = u; }},
  }};
  global.window.history = {{
    length: histLen,
    back() {{ backCalls++; }},
  }};
}};

// Case A: Native WKWebView already navigated -> no-op (prevents double-pop)
setLoc('capacitor://localhost/#/pages/home/index', 3);
assert.equal(runSwipeBack('capacitor://localhost/#/pages/tools/journal'), 'native-handled');
assert.equal(backCalls, 0);

// Case B: Pushed detail page with history, native did not handle -> calls history.back()
setLoc('capacitor://localhost/#/pages/tools/journal?q=Nature', 3);
assert.equal(runSwipeBack('capacitor://localhost/#/pages/tools/journal?q=Nature'), 'history-back');
assert.equal(backCalls, 1);

// Case C: Pushed detail page with no history -> replaces to Home
setLoc('capacitor://localhost/#/pages/course/detail?id=188', 1);
assert.equal(runSwipeBack('capacitor://localhost/#/pages/course/detail?id=188'), 'home-fallback');
assert.equal(replaced, '#/pages/home/index');

// Case D: Root tab -> no-op even with history
setLoc('capacitor://localhost/#/pages/discover/index?tab=news', 4);
assert.equal(runSwipeBack('capacitor://localhost/#/pages/discover/index?tab=news'), 'root');
assert.equal(backCalls, 1);

console.log('IOS_CAP_SHELL_JS_OK');
"""
        proc = subprocess.run([node, "-e", harness], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, f"JS harness failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
        self.assertIn("IOS_CAP_SHELL_JS_OK", proc.stdout)

    def test_capacitor_ios_content_inset_never_and_no_gms_emoji_provider(self) -> None:
        source_cfg = REPO_ROOT / "cap-shell" / "capacitor.config.json"
        self.assertTrue(source_cfg.is_file(), f"Missing {source_cfg}")
        synced_cfgs = [
            REPO_ROOT / "cap-shell" / "ios" / "App" / "App" / "capacitor.config.json",
            REPO_ROOT / "cap-shell" / "android" / "app" / "src" / "main" / "assets" / "capacitor.config.json",
        ]
        for path in [source_cfg, *[p for p in synced_cfgs if p.is_file()]]:
            cfg = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(
                (cfg.get("ios") or {}).get("contentInset"),
                "never",
                f"{path} must set ios.contentInset = 'never' to prevent double safe-area top dead band",
            )

        manifest_path = REPO_ROOT / "cap-shell" / "android" / "app" / "src" / "main" / "AndroidManifest.xml"
        root = ET.parse(manifest_path).getroot()
        android_ns = "{http://schemas.android.com/apk/res/android}"
        tools_ns = "{http://schemas.android.com/tools}"
        init_providers = [
            p for p in root.iter("provider")
            if p.attrib.get(f"{android_ns}name") == "androidx.startup.InitializationProvider"
        ]
        self.assertEqual(len(init_providers), 1)
        provider = init_providers[0]
        self.assertEqual(provider.attrib.get(f"{tools_ns}node"), "merge")
        self.assertEqual(provider.attrib.get(f"{android_ns}authorities"), "${applicationId}.androidx-startup")
        self.assertEqual(provider.attrib.get(f"{android_ns}exported"), "false")
        emoji_meta = [
            m for m in provider.findall("meta-data")
            if m.attrib.get(f"{android_ns}name") == "androidx.emoji2.text.EmojiCompatInitializer"
        ]
        self.assertEqual(len(emoji_meta), 1)
        self.assertEqual(emoji_meta[0].attrib.get(f"{tools_ns}node"), "remove")

        workflow = (REPO_ROOT / ".github" / "workflows" / "agent-testers.yml").read_text(encoding="utf-8")
        self.assertIn("d com.apple.Accessibility AccessibilityEnabled -bool true", workflow)
        self.assertIn("d com.apple.Accessibility ApplicationAccessibilityEnabled -bool true", workflow)
        self.assertIn("d com.apple.Accessibility AutomationEnabled -bool true", workflow)
        self.assertIn("d com.apple.Accessibility IgnoreAXServerEntitlements -bool true", workflow)
        self.assertNotIn("VoiceOverTouchEnabled", workflow)

        run_agent = (REPO_ROOT / "scripts" / "ios" / "run_agent.sh").read_text(encoding="utf-8")
        self.assertIn("notifyutil -p com.apple.accessibility.application.status", run_agent)
        warmup_idx = run_agent.index('["axe", "describe-ui", "--agent", "--web", "--view", "full", "--row-limit", "1"')
        launch_idx = run_agent.index('xcrun simctl launch "$UDID" "$APP_ID"')
        self.assertLess(warmup_idx, launch_idx)
        self.assertIn("timeout=15", run_agent)

        res_dir = REPO_ROOT / "cap-shell" / "android" / "app" / "src" / "main" / "res"
        for xml_path in (
            res_dir / "values" / "kc_colors.xml",
            res_dir / "values" / "styles.xml",
            res_dir / "values-night" / "styles.xml",
            res_dir / "drawable" / "kc_brand_mark.xml",
            res_dir / "drawable" / "kc_splash.xml",
            res_dir / "drawable-night" / "kc_splash.xml",
        ):
            self.assertTrue(xml_path.is_file(), f"Missing {xml_path}")
            ET.parse(xml_path)
        night_styles = (res_dir / "values-night" / "styles.xml").read_text(encoding="utf-8")
        self.assertIn("@drawable/kc_brand_mark", night_styles)
        self.assertIn("@drawable/kc_splash", night_styles)
        self.assertIn("@color/kc_splash_bg_dark", night_styles)
        light_styles = (res_dir / "values" / "styles.xml").read_text(encoding="utf-8")
        self.assertIn("@drawable/kc_brand_mark", light_styles)
        self.assertIn("@drawable/kc_splash", light_styles)
        self.assertIn("@color/kc_splash_bg_light", light_styles)


if __name__ == "__main__":
    unittest.main()
