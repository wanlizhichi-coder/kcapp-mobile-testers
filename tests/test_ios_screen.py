"""scripts/ios/screen.py: AXe native tree + `--agent --web` WKWebView exposure and AGENT_BRIEF sync."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

spec = importlib.util.spec_from_file_location("ios_screen", ROOT / "scripts" / "ios" / "screen.py")
ios_screen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ios_screen)

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


SAMPLE_NATIVE_TREE = [
    {
        "type": "Application",
        "AXLabel": "刊创",
        "frame": {"x": 0, "y": 0, "width": 375, "height": 667},
        "children": [
            {
                "type": "ScrollBar",
                "frame": {"x": 370, "y": 40, "width": 3, "height": 200},
                "children": [],
            }
        ],
    }
]

SAMPLE_AGENT_WEB_PAGE_1 = {
    "schema": "axe.output.agent-result",
    "schemaVersion": "1",
    "didError": False,
    "data": {
        "cache": {"status": "refreshed", "requiresRefresh": False},
        "capture": {
            "type": "runtime-snapshot",
            "rs": "1",
            "snapshotID": "3FF70D78-26DA-4314-B37B-4CB57D2A1A85",
            "truncated": True,
            "nextRowOffset": 64,
            "webContent": {"controls": 4},
            "targets": [
                "e1|tap|button|Native Ignored||",
                "w1|tap|button|搜索||",
                "w2|typeText|text-field|手机号|1380000|",
                "w3|tap|switch|我已阅读并同意|0|",
            ],
        },
    },
    "nextSteps": [],
}

SAMPLE_AGENT_WEB_PAGE_2 = {
    "schema": "axe.output.agent-result",
    "schemaVersion": "1",
    "didError": False,
    "data": {
        "cache": {"status": "reused", "requiresRefresh": False},
        "capture": {
            "type": "runtime-snapshot",
            "rs": "1",
            "snapshotID": "3FF70D78-26DA-4314-B37B-4CB57D2A1A85",
            "truncated": False,
            "webContent": {"controls": 1},
            "targets": [
                "w4|tap|link|《用户服务协议》||",
            ],
        },
    },
    "nextSteps": [],
}

FAKE_XCRUN = """#!/usr/bin/env bash
if [ "$1" = "simctl" ] && [ "$2" = "io" ]; then
  cp "$FAKE_PNG" "$6"
elif [ "$1" = "simctl" ] && [ "$2" = "spawn" ]; then
  echo "com.kanchuang.journaltech"
fi
"""

FAKE_AXE = """#!/usr/bin/env bash
if echo "$*" | grep -q -- "--agent"; then
  if [ "${FAKE_AXE_AGENT_FAIL:-0}" = "1" ]; then
    echo "Error: unknown option --web" >&2
    exit 64
  fi
  if echo "$*" | grep -q -- "--row-offset 64"; then
    cat "$FAKE_WEB_P2"
  else
    cat "$FAKE_WEB_P1"
  fi
else
  cat "$FAKE_NATIVE"
fi
"""


class IosScreenWebControlsTest(unittest.TestCase):
    def test_parse_web_rows_extracts_only_w_refs_and_pagination(self):
        rows, next_page = ios_screen.parse_web_rows(SAMPLE_AGENT_WEB_PAGE_1)
        self.assertEqual(
            rows,
            [
                ("w1", "button", "搜索", "", ""),
                ("w2", "field", "手机号", "1380000", ""),
                ("w3", "button", "我已阅读并同意", "0", ""),
            ],
        )
        self.assertEqual(next_page, ("3FF70D78-26DA-4314-B37B-4CB57D2A1A85", 64))

    def test_parse_web_rows_ignores_error_envelope(self):
        rows, next_page = ios_screen.parse_web_rows({"didError": True, "error": {"code": "busy"}})
        self.assertEqual(rows, [])
        self.assertIsNone(next_page)

    def test_has_webview_detects_nested_wkwebview_nodes(self):
        self.assertFalse(ios_screen.has_webview(SAMPLE_NATIVE_TREE))
        nested = [{"type": "Application", "children": [{"type": "WebView", "children": []}]}]
        self.assertTrue(ios_screen.has_webview(nested))
        role_desc = [{"type": "Group", "AXRoleDescription": "web area"}]
        self.assertTrue(ios_screen.has_webview(role_desc))

    def test_fetch_web_controls_paginates_and_formats_unnamed_warning(self):
        calls = []

        def fake_runner(*args, **_kwargs):
            calls.append(args)
            if "--row-offset" in args:
                return json.dumps({
                    "didError": False,
                    "data": {
                        "capture": {
                            "truncated": False,
                            "targets": ["w4|tap|button|||"],
                        }
                    },
                })
            return json.dumps(SAMPLE_AGENT_WEB_PAGE_1)

        controls = ios_screen.fetch_web_controls("SIM-123", runner=fake_runner, max_pages=2)
        self.assertEqual(len(calls), 2)
        self.assertIn("--agent", calls[0])
        self.assertIn("--web", calls[0])
        lines, unnamed = ios_screen.format_web_control_lines(controls)
        self.assertEqual(
            lines,
            [
                '- web button "搜索" [w1]',
                '- web field "手机号" value "1380000" [w2]',
                '- web button "我已阅读并同意" value "0" [w3]',
                '- web button "" [w4]',
            ],
        )
        self.assertEqual(unnamed, ["w4"])

    def test_is_scrollbar_handles_english_and_zh_cn_labels(self):
        self.assertTrue(ios_screen.is_scrollbar("ScrollBar", ""))
        self.assertTrue(ios_screen.is_scrollbar("GenericElement", "垂直滚动条"))
        self.assertTrue(ios_screen.is_scrollbar("GenericElement", "水平滚动条"))
        self.assertTrue(ios_screen.is_scrollbar("Group", "vertical scroll bar, 9 pages"))
        self.assertFalse(ios_screen.is_scrollbar("Button", "首页"))
        self.assertFalse(ios_screen.is_scrollbar("StaticText", "期刊查询"))

    def test_count_native_interactive_ignores_scrollbars_text_and_keyboards(self):
        zh_webview_tree = [
            {
                "type": "Application",
                "AXLabel": "刊创",
                "frame": {"x": 0, "y": 0, "width": 375, "height": 667},
                "children": [
                    {
                        "type": "GenericElement",
                        "AXLabel": "垂直滚动条",
                        "AXValue": "0%",
                        "frame": {"x": 369, "y": 40, "width": 6, "height": 500},
                    },
                    {
                        "type": "GenericElement",
                        "AXLabel": "水平滚动条",
                        "AXValue": "0%",
                        "frame": {"x": 0, "y": 650, "width": 375, "height": 6},
                    },
                    {
                        "type": "StaticText",
                        "AXLabel": "静态提示",
                        "frame": {"x": 20, "y": 100, "width": 120, "height": 20},
                    },
                    {
                        "type": "Group",
                        "role_description": "键盘",
                        "frame": {"x": 0, "y": 420, "width": 375, "height": 247},
                        "children": [
                            {
                                "type": "Button",
                                "AXLabel": "a",
                                "frame": {"x": 10, "y": 450, "width": 32, "height": 42},
                            }
                        ],
                    },
                ],
            }
        ]
        self.assertEqual(ios_screen.count_native_interactive(zh_webview_tree, 375, 667), 0)
        native_alert = [
            {
                "type": "Application",
                "frame": {"x": 0, "y": 0, "width": 375, "height": 667},
                "children": [
                    {
                        "type": "Button",
                        "AXLabel": "好",
                        "frame": {"x": 120, "y": 320, "width": 135, "height": 44},
                    }
                ],
            }
        ]
        self.assertEqual(ios_screen.count_native_interactive(native_alert, 375, 667), 1)

    def test_agent_brief_uses_updated_nature_communications_if(self):
        brief = (ROOT / "AGENT_BRIEF.md").read_text(encoding="utf-8")
        self.assertIn("1区 | Q1 | 18.1", brief)
        self.assertNotIn("1区 | Q1 | 14.7", brief)

    @unittest.skipUnless(HAS_PIL, "Pillow is not installed")
    def test_cli_outputs_web_controls_and_gracefully_falls_back_on_axe_error(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bin_dir = tmp / "bin"
            bin_dir.mkdir()
            for name, content in (("xcrun", FAKE_XCRUN), ("axe", FAKE_AXE)):
                p = bin_dir / name
                p.write_text(content, encoding="utf-8")
                p.chmod(0o755)
            fake_png = tmp / "in.png"
            Image.new("RGB", (750, 1334), (240, 240, 240)).save(fake_png)
            fake_native = tmp / "native.json"
            fake_native.write_text(json.dumps(SAMPLE_NATIVE_TREE), encoding="utf-8")
            fake_web_p1 = tmp / "web1.json"
            fake_web_p1.write_text(json.dumps(SAMPLE_AGENT_WEB_PAGE_1), encoding="utf-8")
            fake_web_p2 = tmp / "web2.json"
            fake_web_p2.write_text(json.dumps(SAMPLE_AGENT_WEB_PAGE_2), encoding="utf-8")

            base_env = dict(
                os.environ,
                PATH=f"{bin_dir}:{os.environ['PATH']}",
                UDID="TEST-UDID",
                APP_ID="com.kanchuang.journaltech",
                RUNNER_TEMP=str(tmp),
                FAKE_PNG=str(fake_png),
                FAKE_NATIVE=str(fake_native),
                FAKE_WEB_P1=str(fake_web_p1),
                FAKE_WEB_P2=str(fake_web_p2),
            )
            base_env.pop("COLOR_FILTER", None)

            # 1. Normal path: native tree has only ScrollBar -> queries `--agent --web` (2 pages)
            out1 = tmp / "out1"
            done1 = subprocess.run(
                [sys.executable, str(ROOT / "scripts/ios/screen.py"), str(out1), "01"],
                cwd=ROOT,
                env=base_env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(done1.returncode, 0, done1.stderr)
            self.assertIn("screenshot:", done1.stdout)
            self.assertIn("375x667 points", done1.stdout)
            self.assertIn('- web button "搜索" [w1]', done1.stdout)
            self.assertIn('- web field "手机号" value "1380000" [w2]', done1.stdout)
            self.assertIn('- web button "《用户服务协议》" [w4]', done1.stdout)
            self.assertNotIn("Native Ignored", done1.stdout)

            # 2. Localized zh-CN WKWebView tree with 垂直滚动条/水平滚动条 (non-ScrollBar type)
            #    must filter scrollbars and still trigger `--agent --web`.
            zh_native = tmp / "zh_native.json"
            zh_native.write_text(
                json.dumps([
                    {
                        "type": "Application",
                        "AXLabel": "刊创",
                        "frame": {"x": 0, "y": 0, "width": 375, "height": 667},
                        "children": [
                            {
                                "type": "GenericElement",
                                "AXLabel": "垂直滚动条",
                                "AXValue": "0%",
                                "frame": {"x": 369, "y": 40, "width": 6, "height": 400},
                            },
                            {
                                "type": "GenericElement",
                                "AXLabel": "水平滚动条",
                                "AXValue": "0%",
                                "frame": {"x": 0, "y": 650, "width": 375, "height": 6},
                            },
                        ],
                    }
                ]),
                encoding="utf-8",
            )
            out_zh = tmp / "out_zh"
            zh_env = dict(base_env, FAKE_NATIVE=str(zh_native))
            done_zh = subprocess.run(
                [sys.executable, str(ROOT / "scripts/ios/screen.py"), str(out_zh), "03"],
                cwd=ROOT,
                env=zh_env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(done_zh.returncode, 0, done_zh.stderr)
            self.assertNotIn("滚动条", done_zh.stdout)
            self.assertIn('- web button "搜索" [w1]', done_zh.stdout)
            self.assertIn('- web field "手机号" value "1380000" [w2]', done_zh.stdout)

            # 3. Fallback path: older AXe rejects `--agent --web` -> screen.py still succeeds cleanly
            out2 = tmp / "out2"
            fail_env = dict(base_env, FAKE_AXE_AGENT_FAIL="1")
            done2 = subprocess.run(
                [sys.executable, str(ROOT / "scripts/ios/screen.py"), str(out2), "02"],
                cwd=ROOT,
                env=fail_env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(done2.returncode, 0, done2.stderr)
            self.assertIn("375x667 points", done2.stdout)
            self.assertTrue((out2 / "02.png").is_file())


if __name__ == "__main__":
    unittest.main()
