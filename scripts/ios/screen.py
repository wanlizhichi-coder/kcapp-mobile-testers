"""Screenshot of the iOS simulator + visible elements (AXe accessibility tree).
Usage: python3 scripts/ios/screen.py <dir> <NN>
The PNG is resized to the screen size in POINTS, so a position read on the
image goes straight to `bash scripts/ios/gesture.sh tap X Y`. When the front
app renders a WKWebView (such as a Capacitor shell), AXe's `--agent --web`
capture is also queried so hosted web controls appear in the element list.
Also warns when the app is no longer running or a crash report just appeared,
and prints an accessibility check (controls with no name, touch targets under 44 pt)."""
import json, os, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import a11y  # noqa: E402
import color_filter  # noqa: E402


def run(*a, timeout=60):
    return subprocess.run(list(a), capture_output=True, text=True, timeout=timeout).stdout


def run_checked_detail(*a, timeout=25):
    try:
        proc = subprocess.run(list(a), capture_output=True, text=True, timeout=timeout, check=False)
    except (subprocess.SubprocessError, OSError) as exc:
        return -1, "", type(exc).__name__
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def run_checked(*a, timeout=25):
    rc, stdout, _stderr = run_checked_detail(*a, timeout=timeout)
    return stdout if rc == 0 else None


def walk(n, acc):
    if isinstance(n, list):
        for c in n:
            walk(c, acc)
        return
    if not isinstance(n, dict):
        return
    f, label = n.get("frame") or {}, (n.get("AXLabel") or n.get("title") or "").strip()
    value, kind = str(n.get("AXValue") or "").strip(), (n.get("type") or n.get("role_description") or "").strip()
    if f and (label or value or "Field" in kind or kind in ("Button", "TextArea")):
        acc.append((kind, label, value, f))
    walk(n.get("children") or [], acc)


def is_scrollbar(kind, label):
    """True for native UIKit / WKWebView scroll indicator nodes in English or zh-CN."""
    k = (kind or "").lower()
    l = (label or "").lower()
    return (
        k == "scrollbar"
        or "scroll bar" in k
        or "scrollbar" in k
        or "滚动条" in k
        or "scroll bar" in l
        or "scrollbar" in l
        or "滚动条" in l
    )


def _is_keyboard_node(n):
    for key in ("type", "role_description", "AXRoleDescription"):
        val = str(n.get(key) or "").strip().lower()
        if "keyboard" in val or "键盘" in val or val in ("key", "按键"):
            return True
    return False


def count_native_interactive(tree, wpt, hpt):
    """Count on-screen native interactive UIKit controls, ignoring scrollbars and keyboards."""
    seen = set()

    def visit(n):
        if isinstance(n, list):
            for c in n:
                visit(c)
            return
        if not isinstance(n, dict):
            return
        if _is_keyboard_node(n):
            return
        f = n.get("frame") or {}
        label = (n.get("AXLabel") or n.get("title") or "").strip()
        value = str(n.get("AXValue") or "").strip()
        kind = (n.get("type") or n.get("role_description") or "").strip()
        if (
            f
            and f.get("width", 0) > 0
            and f.get("height", 0) > 0
            and kind not in ("Application", "Window")
            and not is_scrollbar(kind, label)
            and ("Field" in kind or kind in ("TextArea", "Button", "Link", "Switch", "Cell", "Tab"))
        ):
            cx, cy = round(f["x"] + f["width"] / 2), round(f["y"] + f["height"] / 2)
            if 0 <= cx <= wpt and 0 <= cy <= hpt:
                seen.add((kind, label, value, cx, cy))
        visit(n.get("children") or [])

    visit(tree)
    return len(seen)


def has_webview(n):
    if isinstance(n, list):
        return any(has_webview(c) for c in n)
    if not isinstance(n, dict):
        return False
    for key in ("type", "role_description", "AXRoleDescription", "AXIdentifier"):
        val = str(n.get(key) or "").lower()
        if "webview" in val or "web area" in val:
            return True
    return has_webview(n.get("children") or [])


def has_scroll_area(n):
    """True when the native tree contains a WKWebView-like scroll container or scrollbar."""
    if isinstance(n, list):
        return any(has_scroll_area(c) for c in n)
    if not isinstance(n, dict):
        return False
    kind = str(n.get("type") or n.get("role_description") or "").strip()
    label = str(n.get("AXLabel") or n.get("title") or "").strip()
    if kind in ("ScrollArea", "AXScrollArea", "ScrollView") or is_scrollbar(kind, label):
        return True
    return has_scroll_area(n.get("children") or [])


def should_query_web_controls(tree, wpt, hpt):
    """Decide whether to query AXe `--agent --web` for hosted WKWebView controls.

    A Capacitor/WKWebView screen often exposes zero native interactive controls, or only
    3-4 iOS keyboard accessory buttons (e.g. 上一个/下一个/完成) alongside a scroll area.
    """
    native_count = count_native_interactive(tree, wpt, hpt)
    if native_count == 0 or has_webview(tree):
        return True
    return native_count <= 5 and has_scroll_area(tree)


def _as_dict(value):
    return value if isinstance(value, dict) else {}


def parse_web_rows(envelope):
    """Extract hosted WKWebView (`w*`) control rows from an AXe `--agent --web` JSON envelope."""
    if not isinstance(envelope, dict) or envelope.get("didError"):
        return [], None
    data = _as_dict(envelope.get("data"))
    capture = data.get("capture")
    if not isinstance(capture, dict):
        return [], None
    targets = capture.get("targets")
    if not isinstance(targets, list):
        targets = []
    rows = []
    for raw in targets:
        if not isinstance(raw, str):
            continue
        parts = raw.split("|")
        if len(parts) < 5:
            continue
        ref = parts[0].strip()
        if not ref.startswith("w"):
            continue
        action = parts[1].strip()
        role = parts[2].strip().lower()
        label = parts[3].strip()
        value = parts[4].strip()
        elem_id = parts[5].strip() if len(parts) > 5 else ""
        if "field" in role or "text-area" in role or "textarea" in role or "typeText" in action:
            kind = "field"
        elif role in ("button", "link", "switch", "checkbox", "tab", "slider", "pop-up-button", "radio", "menuitem", "option") or "tap" in action:
            kind = "button"
        else:
            kind = "web"
        rows.append((ref, kind, label, value, elem_id))
    next_page = None
    if capture.get("truncated") and isinstance(capture.get("nextRowOffset"), int) and capture.get("snapshotID"):
        next_page = (str(capture["snapshotID"]), capture["nextRowOffset"])
    return rows, next_page


def _extract_error_code(envelope):
    if not isinstance(envelope, dict):
        return ""
    err = envelope.get("error")
    if isinstance(err, dict):
        code = str(err.get("code") or "").strip()
        if code:
            return code
    cache = _as_dict(envelope.get("data")).get("cache")
    if isinstance(cache, dict):
        reason = str(cache.get("reason") or "").strip()
        if reason:
            return reason
    return ""


def _parse_json_dict(raw):
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def fetch_web_controls_with_diag(udid, runner=None, max_pages=2):
    """Query AXe `--agent --web` for WKWebView controls and return `(controls, diag)`.

    `diag` records structured non-sensitive transport/AXe status so callers can distinguish
    an AXe/broker failure from a healthy empty accessibility tree.
    """
    cmd = (
        "axe", "describe-ui", "--agent", "--web", "--view", "full",
        "--row-limit", "64", "--udid", udid,
    )
    if runner is None:
        rc, out, stderr = run_checked_detail(*cmd)
    else:
        res = runner(*cmd)
        if isinstance(res, tuple) and len(res) == 3:
            rc, out, stderr = res
        elif res is None:
            rc, out, stderr = 1, "", ""
        else:
            rc, out, stderr = 0, str(res), ""

    diag = {
        "status": "empty",
        "rc": rc,
        "error_code": "",
        "web_present": False,
        "web_reported_controls": 0,
        "web_failure": "",
        "controls": 0,
        "targets": 0,
        "scroll_count": 0,
        "text_count": 0,
        "pages_truncated": False,
    }
    envelope = _parse_json_dict(out)
    if envelope is None:
        diag["status"] = "exec_error" if rc != 0 else "invalid_json"
        if stderr:
            first_line = " ".join(stderr.strip().splitlines()[:1])[:120]
            if first_line:
                diag["stderr_hint"] = first_line
        return [], diag

    if envelope.get("didError"):
        diag["status"] = "axe_error"
        diag["error_code"] = _extract_error_code(envelope) or "unknown"
        return [], diag

    if rc != 0:
        diag["status"] = "exec_error"
        diag["error_code"] = _extract_error_code(envelope)
        return [], diag

    data_obj = envelope.get("data")
    capture = data_obj.get("capture") if isinstance(data_obj, dict) else None
    if not isinstance(capture, dict):
        diag["status"] = "invalid_json"
        return [], diag

    web_content = capture.get("webContent")
    if isinstance(web_content, dict):
        diag["web_present"] = True
        reported = web_content.get("controls")
        if isinstance(reported, int) and not isinstance(reported, bool):
            diag["web_reported_controls"] = reported
        wf = str(web_content.get("failure") or "").strip()
        if wf:
            diag["web_failure"] = wf
    targets = capture.get("targets")
    diag["targets"] = len(targets) if isinstance(targets, list) else 0
    scroll_count = capture.get("scrollCount")
    if isinstance(scroll_count, int):
        diag["scroll_count"] = scroll_count
    elif isinstance(capture.get("scroll"), list):
        diag["scroll_count"] = len(capture["scroll"])
    text_count = capture.get("textCount")
    if isinstance(text_count, int):
        diag["text_count"] = text_count
    elif isinstance(capture.get("text"), list):
        diag["text_count"] = len(capture["text"])

    rows, next_page = parse_web_rows(envelope)
    pages_fetched = 1
    while next_page and pages_fetched < max_pages:
        snapshot_id, offset = next_page
        page_cmd = (
            "axe", "describe-ui", "--agent", "--web", "--view", "full",
            "--snapshot-id", snapshot_id, "--row-offset", str(offset),
            "--row-limit", "64", "--udid", udid,
        )
        if runner is None:
            p_rc, more, _ = run_checked_detail(*page_cmd)
            if p_rc != 0 or not more:
                diag["pages_truncated"] = True
                break
        else:
            p_res = runner(*page_cmd)
            if isinstance(p_res, tuple) and len(p_res) == 3:
                p_rc, more, _ = p_res
                if p_rc != 0 or not more:
                    diag["pages_truncated"] = True
                    break
            elif not p_res:
                diag["pages_truncated"] = True
                break
            else:
                more = str(p_res)
        env_more = _parse_json_dict(more)
        if env_more is None or env_more.get("didError"):
            diag["pages_truncated"] = True
            break
        more_rows, next_page = parse_web_rows(env_more)
        if not more_rows:
            break
        rows.extend(more_rows)
        pages_fetched += 1

    deduped, seen = [], set()
    for item in rows:
        key = (item[0], item[1], item[2], item[3])
        if key not in seen:
            seen.add(key)
            deduped.append(item)

    diag["controls"] = len(deduped)
    if deduped:
        diag["status"] = "ok"
    elif diag["web_failure"]:
        diag["status"] = "web_failure"
    else:
        diag["status"] = "empty"
    return deduped, diag


def fetch_web_controls(udid, runner=run_checked, max_pages=2):
    """Query AXe `--agent --web` for WKWebView controls, falling back cleanly if unsupported."""
    controls, _diag = fetch_web_controls_with_diag(udid, runner=runner, max_pages=max_pages)
    return controls


def format_web_diag_note(diag):
    """Return a concise stdout note only when AXe `--agent --web` itself errored or failed."""
    if not isinstance(diag, dict):
        return None
    status = diag.get("status")
    if status in ("ok", "empty"):
        return None
    if status == "axe_error":
        detail = f"error={diag.get('error_code') or 'unknown'}"
    elif status == "web_failure":
        detail = f"web_failure={diag.get('web_failure') or 'unknown'}"
    elif status == "exec_error":
        code = diag.get("error_code")
        detail = f"rc={diag.get('rc')}, error={code}" if code else f"rc={diag.get('rc')}"
    else:
        detail = str(status or "unknown")
    return (
        f"note: AXe --agent --web unavailable ({detail}); "
        "only native UIKit elements are listed (do not assume VoiceOver is broken without manual verification)"
    )


def record_web_diag(out_dir, nn, diag):
    """Append one compact, non-sensitive diagnostic line inside the encrypted results folder."""
    if not isinstance(diag, dict):
        return
    reported = diag.get("web_reported_controls", 0)
    entry = {
        "screen": str(nn),
        "status": diag.get("status", ""),
        "rc": diag.get("rc", 0),
        "error_code": diag.get("error_code", ""),
        "web_present": bool(diag.get("web_present", False)),
        "web_reported_controls": reported if isinstance(reported, int) and not isinstance(reported, bool) else 0,
        "web_failure": diag.get("web_failure", ""),
        "controls": diag.get("controls", 0),
        "targets": diag.get("targets", 0),
        "scroll_count": diag.get("scroll_count", 0),
        "text_count": diag.get("text_count", 0),
        "pages_truncated": bool(diag.get("pages_truncated", False)),
    }
    try:
        with (Path(out_dir) / "axe-web-diag.log").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=True, sort_keys=True) + "\n")
    except OSError:
        pass


def format_web_control_lines(web_controls):
    lines = []
    unnamed_refs = []
    for ref, kind, label, value, elem_id in web_controls:
        display = (label or value or elem_id)[:70]
        if not display:
            unnamed_refs.append(ref)
        extra = f' value "{value[:40]}"' if value and value != display else ""
        lines.append(f'- web {kind} "{display}"{extra} [{ref}]')
    return lines, unnamed_refs


def main(argv=None):
    from PIL import Image

    args = sys.argv[1:] if argv is None else argv
    udid = os.environ["UDID"]
    app = os.environ.get("APP_ID", "")
    out, nn = Path(args[0]), args[1]
    out.mkdir(parents=True, exist_ok=True)
    raw = out / f"{nn}-raw.png"
    run("xcrun", "simctl", "io", udid, "screenshot", "--type=png", str(raw))
    try:
        tree = json.loads(run("axe", "describe-ui", "--udid", udid))
    except json.JSONDecodeError:
        tree = []
    els = []
    walk(tree, els)
    img = color_filter.apply(Image.open(raw).convert("RGB"))
    memo = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "width_points"
    root = tree[0] if isinstance(tree, list) and tree else tree
    wpt = int((root.get("frame") or {}).get("width", 0)) if isinstance(root, dict) else 0
    if wpt >= 300 and img.size[0] % wpt == 0:
        memo.write_text(str(wpt))           # app in front: trust its frame
    elif memo.exists():
        wpt = int(memo.read_text())         # system alert / home screen: reuse
    else:
        wpt = img.size[0] // 3
    scale = img.size[0] / wpt
    hpt = img.size[1] / scale
    img.resize((round(img.size[0] / scale), round(hpt))).save(out / f"{nn}.png")
    raw.unlink()
    print(f"screenshot: {out}/{nn}.png ({wpt}x{round(hpt)} points; positions on the image = positions to tap)")
    seen = set()
    for kind, label, value, f in els:
        if kind in ("Application", "Window") or is_scrollbar(kind, label) or f.get("width", 0) <= 0:
            continue
        cx, cy = round(f["x"] + f["width"] / 2), round(f["y"] + f["height"] / 2)
        if not (0 <= cx <= wpt and 0 <= cy <= hpt) or (label, value, cx, cy) in seen:
            continue
        seen.add((label, value, cx, cy))
        name = "field" if "Field" in kind or kind == "TextArea" else ("button" if kind in ("Button", "Link", "Switch", "Cell", "Tab") else "text")
        extra = f' value "{value[:40]}"' if value and value != label else ""
        print(f'- {name} "{(label or value)[:70]}"{extra} centre=({cx},{cy})')
    unnamed_web = []
    if should_query_web_controls(tree, wpt, hpt):
        try:
            web_controls, web_diag = fetch_web_controls_with_diag(udid)
            record_web_diag(out, nn, web_diag)
            web_lines, unnamed_web = format_web_control_lines(web_controls)
            for line in web_lines:
                print(line)
            diag_note = format_web_diag_note(web_diag)
            if diag_note:
                print(diag_note)
        except Exception:
            pass
    try:
        check = a11y.ios(tree, wpt, hpt)
        if check:
            print(check)
    except Exception:  # the check must never break seeing the screen
        pass
    if unnamed_web:
        listed = " ".join(unnamed_web[:4])
        more = f" and {len(unnamed_web) - 4} more" if len(unnamed_web) > 4 else ""
        plural = "s" if len(unnamed_web) > 1 else ""
        print(f"accessibility check (confirm on the screenshot): {len(unnamed_web)} web control{plural} with no name ({listed}{more})")
    if app and app not in run("xcrun", "simctl", "spawn", udid, "launchctl", "list"):
        print("WARNING: the app is no longer running (crash or closed).")
    reports = Path.home() / "Library/Logs/DiagnosticReports"
    for p in (reports.glob("*.ips") if reports.exists() else []):
        if time.time() - p.stat().st_mtime < 120:
            print(f"CRASH REPORT: {p.name} (less than 2 min ago)")


if __name__ == "__main__":
    main()
