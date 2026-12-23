#!/usr/bin/env python3
"""共读小屋的启动入口。

用 python3 nook.py 启动，代替 python3 app.py。app.py 保持原样，改动都在这里，
启动前替换掉：

- 导入：加 epub / md（见 importers.py）。
- 不用 DeepSeek：拆章不再找它兜底，传书后也不在后台生成剧情笔记；
  DeepSeek 工作台和记忆园丁两页下线。
- 署名：批注气泡里写 yuki 和 沉渊（config.json 里另写了 user_name / ai_name 就用它的）。
- 主题：加一套 iOS，按钮是液态玻璃（见 ios_theme.py）。
- 只听本机：默认监听 127.0.0.1，外面只能经 Caddy 的 https 进来。
- 密码限速：经 Caddy 进来的请求按 X-Forwarded-For 认真实 IP。原版把本机来的请求
  一律放过，套了 Caddy 以后所有人都像是本机，限速就失效了。
"""
import os
import re
import time
from http.server import ThreadingHTTPServer
from urllib.parse import unquote, urlparse

import app
import ios_theme  # noqa: F401  导入时往 app 里加 iOS 主题
from importers import epub_chapters, md_chapters, md_clean

_save_txt = app.save_book


def _write_book(title, chapters):
    """和 app.save_book 写一样的目录结构，只是章节已经拆好。"""
    slug = re.sub(r"[^\w一-鿿-]+", "-", title).strip("-") or "book-%d" % time.time()
    bdir = os.path.join(app.BOOKS_DIR, slug)
    os.makedirs(os.path.join(bdir, "chapters"), exist_ok=True)
    os.makedirs(os.path.join(bdir, "annotations"), exist_ok=True)
    for i, (_t, body) in enumerate(chapters):
        with open(os.path.join(bdir, "chapters", "%03d.txt" % i), "w", encoding="utf-8") as f:
            f.write(body)
    meta = {
        "title": title,
        "chapters": [t for t, _ in chapters],
        "created": time.strftime("%Y-%m-%d %H:%M"),
    }
    app.save_json(os.path.join(bdir, "meta.json"), meta)
    return slug, meta


def save_book(filename, raw):
    low = filename.lower()
    if low.endswith(".epub"):
        book_title, chapters = epub_chapters(raw)
        title = book_title or filename[:-5].strip() or "未命名"
        return _write_book(title, chapters)
    if low.endswith((".md", ".markdown")):
        title = re.sub(r"\.(md|markdown)$", "", filename, flags=re.I).strip() or "未命名"
        text = app.decode_text(raw)
        chapters = md_chapters(text)
        if chapters:
            return _write_book(title, chapters)
        return _save_txt(title + ".txt", md_clean(text).encode("utf-8"))
    return _save_txt(filename, raw)


app.save_book = save_book

# ---- 不用 DeepSeek ----
app.ai_split = lambda text: None
app.gen_notes_async = lambda slug: None


# ---- 署名 ----
def _name(key, default, stale):
    v = str(app.CFG.get(key) or "").strip()
    return default if not v or v in stale else v


app.USER_NAME = _name("user_name", "yuki", ("我",))
app.AI_NAME = _name("ai_name", "沉渊", ("AI", "Rhys"))

# ---- 书架页：去掉 DeepSeek 工作台和记忆园丁两个按钮，上传按钮收 txt / epub / md ----
app.HOME_HTML = re.sub(
    r"<div style=\"display:flex;gap:10px;margin-top:16px\">\s*<button[^>]*/ds\x27.*?</div>\s*",
    "", app.HOME_HTML, count=1, flags=re.S)
app.HOME_HTML = (app.HOME_HTML
                 .replace("accept=\".txt\"", "accept=\".txt,.epub,.md,.markdown\"")
                 .replace("传一本新书（txt）", "传一本新书（txt / epub / md）"))

# ---- 下线的页面和接口 ----
_GONE = {"/ds", "/gardener", "/api/dslog", "/api/gardener"}


class Handler(app.Handler):
    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path in _GONE or path.startswith(("/api/noteslist/", "/api/note/")):
            return self.send_json({"error": "not found"}, 404)
        return super().do_GET()

    def authed(self):
        ip = self.client_address[0]
        fwd = self.headers.get("X-Forwarded-For", "")
        if fwd:
            ip = fwd.split(",")[-1].strip() or ip
        local = ip == "127.0.0.1" and not fwd
        if not local and app._client_blocked(ip):
            return False
        m = re.search(r"(?:^|;)\s*rk=(\d+)", self.headers.get("Cookie", ""))
        if not m:
            return False
        if m.group(1) == app.PASSCODE:
            return True
        if not local:
            app._record_fail(ip)
        return False


if __name__ == "__main__":
    host = str(app.CFG.get("host") or "127.0.0.1")
    server = ThreadingHTTPServer((host, app.PORT), Handler)
    print("共读小屋 running on %s:%d" % (host, app.PORT))
    server.serve_forever()
