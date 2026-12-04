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

    def test_should_query_web_controls_keeps_querying_with_keyboard_accessory_bar(self):
        # Keyboard accessory bar exposes 3 native buttons alongside WKWebView's scrollbars
        tree_with_accessory = [
            {
                "type": "Application",
                "frame": {"x": 0, "y": 0, "width": 375, "height": 667},
                "children": [
                    {"type": "ScrollArea", "frame": {"x": 0, "y": 0, "width": 375, "height": 667}},
                    {"type": "Button", "AXLabel": "上一个", "frame": {"x": 10, "y": 400, "width": 44, "height": 44}},
                    {"type": "Button", "AXLabel": "下一个", "frame": {"x": 60, "y": 400, "width": 44, "height": 44}},
                    {"type": "Button", "AXLabel": "完成", "frame": {"x": 320, "y": 400, "width": 44, "height": 44}},
                ],
            }
        ]
        self.assertTrue(ios_screen.should_query_web_controls(tree_with_accessory, 375, 667))
        # A full native screen with many buttons and no WebView/ScrollArea skips --web
        native_many = [
            {
                "type": "Application",
                "frame": {"x": 0, "y": 0, "width": 375, "height": 667},
                "children": [
                    {"type": "Button", "AXLabel": f"Btn{i}", "frame": {"x": 10, "y": 50 + i * 50, "width": 100, "height": 44}}
                    for i in range(6)
                ],
            }
        ]
        self.assertFalse(ios_screen.should_query_web_controls(native_many, 375, 667))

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

    def test_fetch_web_controls_with_diag_distinguishes_tool_failure_from_empty_tree(self):
        # 1. Healthy empty capture: AXe succeeded cleanly with 0 web controls -> NO disclaimer note
        def healthy_empty(*_args):
            return (
                0,
                json.dumps({
                    "didError": False,
                    "data": {
                        "capture": {
                            "truncated": False,
                            "webContent": {"controls": 0},
                            "targets": [],
                        }
                    },
                }),
                "",
            )

        controls, diag = ios_screen.fetch_web_controls_with_diag("SIM-123", runner=healthy_empty)
        self.assertEqual(controls, [])
        self.assertEqual(diag["status"], "empty")
        self.assertIs(diag["web_present"], True)
        self.assertEqual(diag["web_reported_controls"], 0)
        self.assertIsNone(ios_screen.format_web_diag_note(diag))

        # 1b. Capture with no webContent block at all (web_present=False)
        def no_web_block(*_args):
            return (
                0,
                json.dumps({"didError": False, "data": {"capture": {"truncated": False, "targets": []}}}),
                "",
            )

        _, diag_absent = ios_screen.fetch_web_controls_with_diag("SIM-123", runner=no_web_block)
        self.assertEqual(diag_absent["status"], "empty")
        self.assertIs(diag_absent["web_present"], False)
        self.assertEqual(diag_absent["web_reported_controls"], 0)

        # 1c. Boolean controls field is ignored (not treated as int 1)
        def bool_controls(*_args):
            return (
                0,
                json.dumps({"didError": False, "data": {"capture": {"truncated": False, "webContent": {"controls": True}, "targets": []}}}),
                "",
            )

        _, diag_bool = ios_screen.fetch_web_controls_with_diag("SIM-123", runner=bool_controls)
        self.assertIs(diag_bool["web_present"], True)
        self.assertEqual(diag_bool["web_reported_controls"], 0)

        # 2. AXe agent-mode error (AXe writes didError JSON on stdout AND exits rc=1)
        def axe_did_error(*_args):
            return (
                1,
                json.dumps({
                    "didError": True,
                    "error": {"code": "observationFailed", "message": "display unavailable"},
                    "data": {"cache": {"reason": "observationFailed"}},
                }),
                "",
            )

        controls2, diag2 = ios_screen.fetch_web_controls_with_diag("SIM-123", runner=axe_did_error)
        self.assertEqual(controls2, [])
        self.assertEqual(diag2["status"], "axe_error")
        self.assertEqual(diag2["error_code"], "observationFailed")
        note2 = ios_screen.format_web_diag_note(diag2)
        self.assertIn("error=observationFailed", note2)
        self.assertIn("do not assume VoiceOver is broken", note2)

        # 3. AXe capture succeeded but webContent.failure is set (e.g. readFailed)
        def web_read_failed(*_args):
            return (
                0,
                json.dumps({
                    "didError": False,
                    "data": {
                        "capture": {
                            "truncated": False,
                            "webContent": {"controls": 0, "failure": "readFailed"},
                            "targets": [],
                        }
                    },
                }),
                "",
            )

        controls3, diag3 = ios_screen.fetch_web_controls_with_diag("SIM-123", runner=web_read_failed)
        self.assertEqual(controls3, [])
        self.assertEqual(diag3["status"], "web_failure")
        self.assertEqual(diag3["web_failure"], "readFailed")
        note3 = ios_screen.format_web_diag_note(diag3)
        self.assertIn("web_failure=readFailed", note3)

        # 4. Non-zero CLI failure (older AXe without --web)
        def older_axe(*_args):
            return (64, "", "Error: unknown option --web\n")

        controls4, diag4 = ios_screen.fetch_web_controls_with_diag("SIM-123", runner=older_axe)
        self.assertEqual(controls4, [])
        self.assertEqual(diag4["status"], "exec_error")
        note4 = ios_screen.format_web_diag_note(diag4)
        self.assertIn("rc=64", note4)

        # 5. record_web_diag writes compact non-sensitive JSON lines without Pillow
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td)
            ios_screen.record_web_diag(out_dir, "01", diag2)
            ios_screen.record_web_diag(out_dir, "02", diag3)
            ios_screen.record_web_diag(out_dir, "03", {"status": "ok", "web_present": True, "web_reported_controls": 4, "controls": 4})
            lines = (out_dir / "axe-web-diag.log").read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 3)
            row1 = json.loads(lines[0])
            row2 = json.loads(lines[1])
            row3 = json.loads(lines[2])
            self.assertEqual(row1["screen"], "01")
            self.assertEqual(row1["status"], "axe_error")
            self.assertEqual(row1["error_code"], "observationFailed")
            self.assertIs(row1["web_present"], False)
            self.assertEqual(row1["web_reported_controls"], 0)
            self.assertNotIn("stderr_hint", row1)
            self.assertEqual(row2["screen"], "02")
            self.assertEqual(row2["status"], "web_failure")
            self.assertEqual(row2["web_failure"], "readFailed")
            self.assertIs(row2["web_present"], True)
            self.assertEqual(row2["web_reported_controls"], 0)
            self.assertIs(row3["web_present"], True)
            self.assertEqual(row3["web_reported_controls"], 4)

        # 6. Malformed JSON shapes (non-dict data, non-list targets) must never raise
        self.assertEqual(ios_screen.parse_web_rows({"data": [1]}), ([], None))
        self.assertEqual(ios_screen.parse_web_rows({"data": {"capture": {"targets": "bad"}}}), ([], None))

        controls5, diag5 = ios_screen.fetch_web_controls_with_diag(
            "SIM-123", runner=lambda *_a: (0, json.dumps({"data": [1]}), "")
        )
        self.assertEqual(controls5, [])
        self.assertEqual(diag5["status"], "invalid_json")
        self.assertIn("invalid_json", ios_screen.format_web_diag_note(diag5))

        controls6, diag6 = ios_screen.fetch_web_controls_with_diag(
            "SIM-123", runner=lambda *_a: (1, json.dumps({"didError": True, "data": "x"}), "")
        )
        self.assertEqual(controls6, [])
        self.assertEqual(diag6["status"], "axe_error")
        self.assertEqual(diag6["error_code"], "unknown")

        controls7, diag7 = ios_screen.fetch_web_controls_with_diag(
            "SIM-123",
            runner=lambda *_a: (
                0,
                json.dumps({"didError": False, "data": {"capture": {"targets": "not-a-list"}}}),
                "",
            ),
        )
        self.assertEqual(controls7, [])
        self.assertEqual(diag7["status"], "empty")
        self.assertEqual(diag7["targets"], 0)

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
            self.assertNotIn("AXe --agent --web unavailable", done1.stdout)
            diag_log_1 = (out1 / "axe-web-diag.log").read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(diag_log_1), 1)
            diag_entry_1 = json.loads(diag_log_1[0])
            self.assertEqual(diag_entry_1["status"], "ok")
            self.assertEqual(diag_entry_1["controls"], 4)
            self.assertIn("web_present", diag_entry_1)
            self.assertIn("web_reported_controls", diag_entry_1)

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
            self.assertIn("AXe --agent --web unavailable (rc=64)", done2.stdout)
            self.assertTrue((out2 / "02.png").is_file())
            diag_log_2 = (out2 / "axe-web-diag.log").read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(json.loads(diag_log_2[0])["status"], "exec_error")
            self.assertEqual(json.loads(diag_log_2[0])["rc"], 64)


if __name__ == "__main__":
    unittest.main()
