#!/usr/bin/env python3
"""共读小屋的启动入口：在原版 app.py 上加 epub / md 导入。

用 python3 nook.py 启动，代替 python3 app.py。app.py 本身没改，
这里替换掉它的 save_book 和书架页上的上传按钮。
"""
import os
import re
import time
from http.server import ThreadingHTTPServer

import app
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
app.HOME_HTML = (app.HOME_HTML
                 .replace("accept=\x22.txt\x22", "accept=\x22.txt,.epub,.md,.markdown\x22")
                 .replace("传一本新书（txt）", "传一本新书（txt / epub / md）"))

if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", app.PORT), app.Handler)
    print("共读小屋 running on :%d" % app.PORT)
    server.serve_forever()
