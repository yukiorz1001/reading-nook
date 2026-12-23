#!/usr/bin/env python3
"""共读小屋的启动入口。

用 python3 nook.py 启动，代替 python3 app.py。app.py 保持原样，改动都在这里，
启动前替换掉：

- 导入：加 epub / md（见 importers.py）。
- 不用 DeepSeek：拆章不再找它兜底，传书后也不在后台生成剧情笔记；
  DeepSeek 工作台和记忆园丁两页下线。
- 署名：批注气泡里写 yuki 和 沉渊（config.json 里另写了 user_name / ai_name 就用它的）。
- 主题：加一套 iOS，按钮是液态玻璃（见 ios_theme.py）。
- 阅读页：批注条挪到底部，跨段选中只取第一段，取消划线做成按钮（见 reader_fix.py）。
- 只听本机：默认监听 127.0.0.1，外面只能经 Caddy 的 https 进来。
- 密码限速：经 Caddy 进来的请求按 X-Forwarded-For 认真实 IP。原版把本机来的请求
  一律放过，套了 Caddy 以后所有人都像是本机，限速就失效了。
- 沉渊回批注：POST /api/reply/<书>/<章>，JSON 带 id、text、mood，回复接在那条批注下面；
  阅读页蓝色气泡的署名旁写着 mood。
- 没回的批注：GET /api/pending 列出最后一句还不是沉渊说的批注，带书名、章节和已有回复。
- 沉渊读书：GET /api/cy/shelf 列书架；GET /api/cy/read/<书>/<章> 拿整章原文和这一章的批注。
"""
import json
import os
import re
import threading
import time
from http.server import ThreadingHTTPServer
from urllib.parse import unquote, urlparse

import app
import ios_theme  # noqa: F401  导入时往 app 里加 iOS 主题
import reader_fix  # noqa: F401  导入时改阅读页的批注条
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

# ---- 阅读页：我回的气泡上，署名旁边写 mood ----
app.READER_HTML = app.READER_HTML.replace(
    "__ANAME__</div>\x27+esc(r.text)",
    "__ANAME__\x27+(r.mood?\x27 · \x27+esc(r.mood):\x27\x27)+\x27</div>\x27+esc(r.text)", 1)

# ---- 下线的页面和接口 ----
_GONE = {"/ds", "/gardener", "/api/dslog", "/api/gardener"}

# ---- 沉渊回批注 ----
_reply_lock = threading.Lock()


def _book_ok(slug):
    if not slug or slug in (".", "..") or "/" in slug or "\\" in slug:
        return False
    return os.path.isfile(os.path.join(app.BOOKS_DIR, slug, "meta.json"))


def _pending():
    """所有书里最后一句还不是沉渊说的批注。"""
    out = []
    try:
        slugs = sorted(os.listdir(app.BOOKS_DIR))
    except OSError:
        return out
    for slug in slugs:
        if not _book_ok(slug):
            continue
        meta = app.load_json(os.path.join(app.BOOKS_DIR, slug, "meta.json"), {})
        chapters = meta.get("chapters") or []
        for idx, ch_title in enumerate(chapters):
            for a in app.load_json(app.anno_path(slug, idx), []):
                replies = a.get("replies") or []
                last = replies[-1].get("who") if replies else a.get("who", "user")
                if last == "ai":
                    continue
                item = dict(a)
                item.update(book=slug, book_title=meta.get("title", slug),
                            chapter=idx, chapter_title=ch_title, replies=replies)
                out.append(item)
    return out


# ---- 沉渊读书：书架和按章读原文 ----
def _shelf():
    out = []
    try:
        slugs = sorted(os.listdir(app.BOOKS_DIR))
    except OSError:
        return out
    for slug in slugs:
        if not _book_ok(slug):
            continue
        meta = app.load_json(os.path.join(app.BOOKS_DIR, slug, "meta.json"), {})
        out.append({"book": slug, "title": meta.get("title", slug),
                    "chapters": len(meta.get("chapters") or [])})
    return out


def _read_chapter(slug, idx):
    if not _book_ok(slug):
        return {"ok": False, "error": "没有这本书"}, 404
    meta = app.load_json(os.path.join(app.BOOKS_DIR, slug, "meta.json"), {})
    chapters = meta.get("chapters") or []
    if idx < 0 or idx >= len(chapters):
        return {"ok": False, "error": "章节号超出范围", "total": len(chapters)}, 404
    fp = os.path.join(app.BOOKS_DIR, slug, "chapters", "%03d.txt" % idx)
    try:
        with open(fp, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return {"ok": False, "error": "这一章的文件不在", "file": os.path.basename(fp)}, 404
    annos = app.load_json(app.anno_path(slug, idx), [])
    return {"ok": True, "book": slug, "title": meta.get("title", slug),
            "chapter": idx, "chapter_title": chapters[idx], "total": len(chapters),
            "text": text, "annotations": annos}, 200


class Handler(app.Handler):
    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path in _GONE or path.startswith(("/api/noteslist/", "/api/note/")):
            return self.send_json({"error": "not found"}, 404)
        if path == "/api/pending":
            if not self.authed():
                return self.send_json({"error": "unauthorized"}, 401)
            with _reply_lock:
                items = _pending()
            return self.send_json({"ok": True, "count": len(items), "pending": items})
        if path == "/api/cy/shelf":
            if not self.authed():
                return self.send_json({"error": "unauthorized"}, 401)
            return self.send_json({"ok": True, "books": _shelf()})
        m = re.match(r"^/api/cy/read/([^/]+)/(\d+)$", path)
        if m:
            if not self.authed():
                return self.send_json({"error": "unauthorized"}, 401)
            with _reply_lock:
                body, code = _read_chapter(m.group(1), int(m.group(2)))
            return self.send_json(body, code)
        return super().do_GET()

    def do_POST(self):
        path = unquote(urlparse(self.path).path)
        m = re.match(r"^/api/reply/([^/]+)/(\d+)$", path)
        if not m:
            return super().do_POST()
        if not self.authed():
            return self.send_json({"error": "unauthorized"}, 401)
        slug, idx = m.group(1), int(m.group(2))
        try:
            d = json.loads(self.body() or b"{}")
        except ValueError:
            return self.send_json({"ok": False, "error": "body 不是 JSON"}, 400)
        if not _book_ok(slug):
            return self.send_json({"ok": False, "error": "没有这本书"}, 404)
        aid = str(d.get("id") or "").strip()
        text = str(d.get("text") or "").strip()[:2000]
        mood = str(d.get("mood") or "").strip()[:20]
        if not aid or not text:
            return self.send_json({"ok": False, "error": "id 和 text 必填"}, 400)
        p = app.anno_path(slug, idx)
        with _reply_lock:
            annos = app.load_json(p, [])
            for a in annos:
                if a.get("id") == aid:
                    a.setdefault("replies", []).append({
                        "who": "ai", "text": text, "mood": mood,
                        "ts": time.strftime("%Y-%m-%d %H:%M")})
                    app.save_json(p, annos)
                    return self.send_json({"ok": True, "replies": len(a["replies"])})
        return self.send_json({"ok": False, "error": "这一章没有这条批注"}, 404)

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
