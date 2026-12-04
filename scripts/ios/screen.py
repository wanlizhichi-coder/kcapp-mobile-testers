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


def run_checked(*a, timeout=25):
    try:
        proc = subprocess.run(list(a), capture_output=True, text=True, timeout=timeout, check=False)
    except (subprocess.SubprocessError, OSError):
        return None
    return proc.stdout if proc.returncode == 0 else None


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


def parse_web_rows(envelope):
    """Extract hosted WKWebView (`w*`) control rows from an AXe `--agent --web` JSON envelope."""
    if not isinstance(envelope, dict) or envelope.get("didError"):
        return [], None
    capture = (envelope.get("data") or {}).get("capture")
    if not isinstance(capture, dict):
        return [], None
    targets = capture.get("targets") or []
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


def fetch_web_controls(udid, runner=run_checked, max_pages=2):
    """Query AXe `--agent --web` for WKWebView controls, falling back cleanly if unsupported."""
    out = runner(
        "axe", "describe-ui", "--agent", "--web", "--view", "full",
        "--row-limit", "64", "--udid", udid,
    )
    if not out:
        return []
    try:
        envelope = json.loads(out)
    except json.JSONDecodeError:
        return []
    rows, next_page = parse_web_rows(envelope)
    pages_fetched = 1
    while next_page and pages_fetched < max_pages:
        snapshot_id, offset = next_page
        more = runner(
            "axe", "describe-ui", "--agent", "--web", "--view", "full",
            "--snapshot-id", snapshot_id, "--row-offset", str(offset),
            "--row-limit", "64", "--udid", udid,
        )
        if not more:
            break
        try:
            env_more = json.loads(more)
        except json.JSONDecodeError:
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
    return deduped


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
    if count_native_interactive(tree, wpt, hpt) == 0 or has_webview(tree):
        web_controls = fetch_web_controls(udid)
        web_lines, unnamed_web = format_web_control_lines(web_controls)
        for line in web_lines:
            print(line)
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
