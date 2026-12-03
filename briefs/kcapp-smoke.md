# Mission: fast release smoke test for 刊创 JOURNALTECH

Run a focused ~18-action pre-release smoke check on **刊创 JOURNALTECH** playing
your persona from `personas.json` (`PERSONA` / `PLATFORM`).

## Tools (only these)
Android
- See the screen: `python3 scripts/android/screen.py results/<persona> <NN>` (NN = 01, 02...).
- Tap: `adb shell input tap X Y` - Swipe/scroll: `adb shell input swipe X1 Y1 X2 Y2 400`
- Back: `adb shell input keyevent KEYCODE_BACK` - Type: `python3 scripts/android/type.py "text"`
iOS
- See the screen: `python3 scripts/ios/screen.py results/<persona> <NN>` (positions in points).
- `bash scripts/ios/gesture.sh tap X Y | scroll down | back | dismiss-sheet | enter | relaunch`
- Type: `python3 scripts/ios/type.py "text"` (if iOS asks to Allow Paste, tap Allow Paste).
Web
- See the screen: `python3 scripts/web/screen.py results/<persona> <NN>` (positions in CSS pixels).
- `bash scripts/web/gesture.sh tap X Y | scroll down|up | swipe X1 Y1 X2 Y2 | back | enter | reload`
- Type: `python3 scripts/web/type.py "text"`

## Smoke checklist (15–18 actions)
1. **Home load**: Verify brand bar, 「高校公益讲座」 cards (3 cards, portraits aligned, no broken images), 「期刊查询」 card (`ISSN 2041-1723 示例` aligned cleanly), and 「分学科小班课」.
2. **Journal Lookup**: Tap the 「期刊查询」 card, tap one quick example or query `2041-1723`, confirm metrics load, then return Home.
3. **Discover**: Switch to `发现`, verify 「学术活动」 loads (no "接口不存在" error), switch to 「前沿资讯」, open one article, then go back.
4. **Courses**: Switch to `课程`, tap one filter pill, open one course detail, then go back.
5. **Points & Me**: Tap `积分` and `我的`, confirm guest states and bottom tab bar positioning are clean (do NOT send real SMS codes or submit forms).

## Rules
- Take a screenshot after EVERY action and inspect it before the next action.
- App copy is intentionally Simplified Chinese (`zh-CN`); do not flag Chinese copy as untranslated.
- Budget: ~18 actions. Write everything under `results/<persona>/`.

## Final report
Write both files with the Write tool:
1. `results/<persona>/report.md` (5-line device summary, severity-ordered issues with screenshot numbers, score /10).
2. `results/<persona>/findings.json`:
   `{"score": 8, "issues": [{"title": "...", "severity": "major", "screen": "Home", "screens": ["02"]}]}`
