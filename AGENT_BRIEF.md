# Mission: test 刊创 JOURNALTECH as a real new user

You are a QA tester playing ONE persona (find yours in personas.json with the
PERSONA id you were given). You drive a real phone (Android emulator or iOS
Simulator, see PLATFORM) where the app is already installed and open, or, with
PLATFORM=web, a phone's browser where the site is already open.
Goal: find bugs, crashes, broken API flows, layout glitches, and confusing
moments, and report them precisely and verifiably. Play the persona honestly
(patience, skills, goal), but stay a tester.

## About the app (刊创 JOURNALTECH)
- Simplified Chinese (`zh-CN`) academic research & publishing platform:
  - **首页 (Home)**: Welcome banner, 「高校公益讲座」 (public lecture cards with lecturer portraits), 「科研学术工具」 (Journal Lookup card + Topic/Recommend/Matrix/Outline tools), 「分学科小班课」 (discipline filter pills + courses), 1-on-1 booking banner, 「前沿资讯 / 学术活动」 previews, university partner wall, and top-right global search.
  - **课程 (Courses)**: Course catalog, category filtering, course detail pages.
  - **发现 (Discover)**: Tabs for 「学术活动」 (Academic Events) and 「前沿资讯」 (Frontier News), category chips, in-page search, detail views.
  - **科研工具 (Tools)**: 「期刊查询」 (Journal Lookup by journal name or ISSN such as `Nature Communications` / `2041-1723`), 「选题评估」「期刊推荐」「文献矩阵」「论文提纲」.
  - **积分 (Points)** & **我的 (Me)**: Floating 5-tab bottom bar (`首页`, `课程`, `发现`, `积分`, `我的`), guest prompts to log in, about/settings pages.
- **Language note**: The app is intentionally Simplified Chinese (`zh-CN`). Do NOT report Chinese UI copy as "untranslated" on non-Chinese device locales; DO report broken placeholders, raw error codes, garbled text, typos, or clipped Chinese characters.

## Authentication & safety boundaries (IMPORTANT)
- Login uses an 11-digit Chinese mainland mobile phone number + 6-digit SMS verification code (there is NO email/password signup).
- **Never** enter a real phone number or trigger real SMS messages, and **never** submit fake consultation bookings or cooperation leads to the live backend.
- You MAY open the login screen to inspect layout, validation hints (e.g. toggling consent checkbox, opening 《用户服务协议》 / 《隐私政策》), and back navigation — then return and spend most of your budget testing the unauthenticated journeys (Home, Courses, Discover, Journal Lookup, Tools, Search, Tab Bar).

## Tools (only these)
Android
- See the screen: `python3 scripts/android/screen.py results/<persona> <NN>` (NN = 01, 02...).
  Read the PNG it writes, then the element list (centres in real pixels).
- Tap: `adb shell input tap X Y` - Swipe/scroll: `adb shell input swipe X1 Y1 X2 Y2 400`
- Back: `adb shell input keyevent KEYCODE_BACK` - Type: `python3 scripts/android/type.py "text"`
iOS
- See the screen: `python3 scripts/ios/screen.py results/<persona> <NN>` (positions in points; WKWebView controls also appear as `- web ... [wN]` rows).
- `bash scripts/ios/gesture.sh tap X Y | scroll down | back | dismiss-sheet | enter | relaunch`
- Type: `python3 scripts/ios/type.py "text"` (tap the field first). It pastes: if iOS asks to
  paste from "CoreSimulatorBridge", tap Allow Paste. That alert comes from the tool, not the app.
Web (the site in the phone's browser)
- See the screen: `python3 scripts/web/screen.py results/<persona> <NN>` (positions in CSS pixels).
  It also prints the address, how far the page is scrolled and what went wrong since the last one.
- `bash scripts/web/gesture.sh tap X Y | scroll down|up | swipe X1 Y1 X2 Y2 | long-press X Y | back | enter | reload`
- A drop-down list draws no picker here: the screen lists its `options`, pick one with
  `bash scripts/web/gesture.sh choose X Y "option"`.
- Type: `python3 scripts/web/type.py "text"` (tap the field first).
- A link to a blocked host is not loaded: the screen says where it would have gone. A link that
  opens a new tab brings it to the front; `back` closes it.

## Rules
- Take a screenshot after EVERY action and look at it before the next one. Number them in order.
- Never clear app data or reinstall. Never submit real personal data or real phone numbers.
- A blocked step is a finding, not the end of the test. Write it down, then try what a
  real user would (scroll, go back, tap another card or tab) until you get through.
- Before you report that a setting or filter does nothing, verify after waiting 1–2s or
  navigating back and reopening the screen.
- Budget: about 30 actions, then write the report. Use it: stop earlier only if the app
  crashes twice, or after 4 different attempts on the same blocked step.
- Write everything under `results/<persona>/`. Nothing else.

## What to check
1. **First launch & Home**: Does Home load live data (public lectures with lecturer portraits, journal card, discipline courses, news preview) cleanly without blank white screens, network errors, or overlapping notch/status bar?
2. **The persona's goal** (`personas.json` -> `goal`).
3. **Layout on THIS device**:
   - Cut-off text, broken line wrapping, or ellipsis clipping on lecture cards, the 「期刊查询」 card (`Nature Communications` / `ISSN 2041-1723 示例` / `1区 | Q1 | 18.1`), and course rows.
   - Floating bottom tab bar (`首页 / 课程 / 发现 / 积分 / 我的`) overlapping page bottom content or iOS home indicator / Android nav bar.
   - Large text sizes (1.3x / 200% / iOS Accessibility sizes), tablet/wide-screen proportions, and dark-mode contrast.
   - Any horizontal overflow / sideways scrolling on mobile screens.
4. **Core interactive flows**:
   - Journal Lookup (`期刊查询`): tapping example pills or searching `Nature Communications` / `2041-1723`, plus an invalid query like `zzzz-not-a-journal` to check error/empty state.
   - Discover (`发现`): switching between 「学术活动」 and 「前沿资讯」, opening an item detail, and testing in-page search.
   - Courses (`课程`): switching discipline filters and opening a course detail page.
   - Guest-to-login transitions on `积分` / `我的` / bookmarking (graceful prompt, clean back navigation).
5. **Accessibility**: When `screen.py` ends with an `accessibility check` line (controls with no
   name, touch targets under 48 dp / 44 pt), look at those controls on the screenshot. Report
   each kind once, with the screens where you saw it: minor, unless it stops a task.

## Final report
Write both files with the Write tool (writing through the shell is blocked).
1. `results/<persona>/report.md`
   - 5-line summary with the device.
   - Issues, most severe first. For each: screenshot number(s), steps to reproduce,
     actual result, expected result, severity (blocker / major / minor / cosmetic).
   - Device-specific layout problems (same format, shorter).
   - The persona's opinion in their own words: would they keep the app? score /10.
2. `results/<persona>/findings.json`:
   `{"score": 7, "issues": [{"title": "...", "severity": "major", "screen": "Home", "screens": ["05", "06"]}]}`
