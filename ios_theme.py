"""共读小屋的 iOS 主题：浅色渐变底、白卡片、系统蓝，按钮做成液态玻璃。

nook.py 启动时 import 它，app.py 不动：
- 往 app.THEMES 最前面加一套 ios，白天夜间各一份；
- 把设置脚本里那份主题 JSON 换成新的，没选过主题时默认用 ios；
- 液态玻璃样式追加进 EXTRA_CSS，全挂在 .th-ios 下面，别的主题不受影响。
"""
import json

import app

IOS = {
    "label": "🍎 iOS",
    "day": {
        "--bg": "linear-gradient(135deg,#eaf1fb 0%,#f5f2f8 50%,#edf5f2 100%) fixed",
        "--card": "rgba(255,255,255,.86)", "--ink": "#1c1c1e", "--sub": "#8e8e93",
        "--accent": "#007aff", "--pink": "#ffe8ee", "--pink-line": "#ff8fab",
        "--blue": "#e6f0ff", "--blue-line": "#80b3ff", "--mark": "rgba(255,204,0,.28)",
        "--pink-ink": "#d83a68", "--blue-ink": "#0060d6", "--line": "rgba(60,60,67,.12)",
        "--radius": "22px", "--bradius": "999px",
        "--cbd": "0.5px solid rgba(255,255,255,.9)",
        "--sblur": "blur(24px) saturate(180%)",
        "--shadow": "0 1px 2px rgba(0,0,0,.04),0 10px 30px rgba(31,45,80,.08)",
        "--btnsh": "inset 0 1px 0 rgba(255,255,255,.95),inset 0 -1px 1px rgba(0,0,0,.05),0 6px 16px rgba(31,45,80,.10)",
        "--btnsh-a": "inset 0 1px 2px rgba(0,0,0,.08),0 2px 6px rgba(31,45,80,.08)",
        "--gl1": "rgba(255,255,255,.78)", "--gl2": "rgba(255,255,255,.36)",
        "--glb": "rgba(255,255,255,.92)",
        "--glt": "rgba(0,122,255,.90)", "--glt2": "rgba(0,122,255,.70)",
        "--font": "-apple-system,BlinkMacSystemFont,PingFang SC,Helvetica Neue,sans-serif"},
    "night": {
        "--bg": "linear-gradient(135deg,#05070c 0%,#0e0f17 55%,#070a0d 100%) fixed",
        "--card": "rgba(28,28,30,.82)", "--ink": "#f2f2f7", "--sub": "#98989f",
        "--accent": "#0a84ff", "--pink": "rgba(255,55,95,.16)", "--pink-line": "#ff6f91",
        "--blue": "rgba(10,132,255,.16)", "--blue-line": "#4d9dff", "--mark": "rgba(255,214,10,.22)",
        "--pink-ink": "#ff8fab", "--blue-ink": "#6fb1ff", "--line": "rgba(255,255,255,.10)",
        "--cbd": "0.5px solid rgba(255,255,255,.12)",
        "--shadow": "0 1px 2px rgba(0,0,0,.5),0 10px 30px rgba(0,0,0,.35)",
        "--btnsh": "inset 0 1px 0 rgba(255,255,255,.22),inset 0 -1px 1px rgba(0,0,0,.3),0 6px 16px rgba(0,0,0,.4)",
        "--btnsh-a": "inset 0 1px 2px rgba(0,0,0,.4)",
        "--gl1": "rgba(255,255,255,.16)", "--gl2": "rgba(255,255,255,.05)",
        "--glb": "rgba(255,255,255,.20)",
        "--glt": "rgba(10,132,255,.85)", "--glt2": "rgba(10,132,255,.62)"},
}

# 液态玻璃：上亮下透的渐变、顶边一道高光、底下柔影，再把背后糊开。
# 主按钮（批注共读、存下来、选中的设置项）是系统蓝的玻璃，其余是透明玻璃。
IOS_CSS = """
.th-ios .modes button,.th-ios .srow button,.th-ios .rnbt,.th-ios #rnfab,.th-ios .up,.th-ios #bot button{
background:linear-gradient(180deg,var(--gl1),var(--gl2));color:var(--accent);
border:0.5px solid var(--glb);border-radius:999px;box-shadow:var(--btnsh);
backdrop-filter:blur(20px) saturate(180%);-webkit-backdrop-filter:blur(20px) saturate(180%)}
.th-ios .modes button:active,.th-ios .srow button:active,.th-ios .rnbt:active,.th-ios .up:active{
box-shadow:var(--btnsh-a);transform:scale(.97)}
.th-ios .modes .m2,.th-ios .srow .ok,.th-ios .rnbt.cur{
background:linear-gradient(180deg,var(--glt),var(--glt2));color:#fff;border-color:rgba(255,255,255,.35)}
.th-ios .modes button{font-weight:600;font-size:15px}
.th-ios .srow .cc{color:var(--sub)}
.th-ios .up{border-radius:22px}
.th-ios .card{padding:18px}
.th-ios .bt{letter-spacing:-.2px}
.th-ios .rnth{border-radius:14px;border:0.5px solid var(--line);background:var(--card)}
.th-ios .rnth.cur{outline:2px solid var(--accent)}
.th-ios #bot button{padding:6px 16px;font-size:14px}
"""

_old = json.dumps(app.THEMES, ensure_ascii=False)
if _old in app.SETTINGS_SNIPPET:
    app.THEMES = {"ios": IOS, **app.THEMES}
    app.SETTINGS_SNIPPET = (app.SETTINGS_SNIPPET
                            .replace(_old, json.dumps(app.THEMES, ensure_ascii=False), 1)
                            .replace("\x27puppy\x27", "\x27ios\x27"))
    app.EXTRA_CSS = app.EXTRA_CSS.replace("</style>", IOS_CSS + "</style>", 1)
else:
    print("ios_theme: 设置脚本里找不到主题 JSON，跳过 iOS 主题")
