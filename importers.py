"""epub / markdown 导入，只用标准库。

epub_chapters(raw) -> (书名, [(章节标题, 正文), ...])
md_chapters(text)  -> [(章节标题, 正文), ...]，按 # 标题拆，拆不出返回 None
md_clean(text)     -> 去掉 markdown 记号后的纯文本
"""
import io
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import unquote

_BLOCK = {"p", "div", "br", "hr", "li", "tr", "pre", "blockquote", "section",
          "article", "h1", "h2", "h3", "h4", "h5", "h6"}
_SKIP = {"script", "style", "head"}
_HEADS = {"h1", "h2", "h3"}
_XML_ENC = re.compile(rb"(?:\xef\xbb\xbf)?\s*<\?xml[^>]*encoding=[\x22\x27]([A-Za-z0-9_-]+)")
_MD_HEAD = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)(?:\s+#+)?\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")
_RULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")


def _squash(s):
    return re.sub(r"\s+", " ", s).strip()


class _HtmlText(HTMLParser):
    """一页 xhtml 转成按段落分行的纯文本，顺手记下第一个 h1-h3 和页里的链接。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = 0
        self.head = None
        self.heading = ""
        self.links = []
        self._a = None

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self.skip += 1
            return
        if tag in _BLOCK:
            self.parts.append("\n")
        if tag in _HEADS and not self.heading and self.head is None:
            self.head = []
        if tag == "a":
            href = dict(attrs).get("href")
            self._a = (href, []) if href else None

    def handle_startendtag(self, tag, attrs):
        if tag in _BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if tag in _BLOCK:
            self.parts.append("\n")
        if tag in _HEADS and self.head is not None:
            self.heading = _squash("".join(self.head))
            self.head = None
        if tag == "a" and self._a:
            self.links.append((self._a[0], _squash("".join(self._a[1]))))
            self._a = None

    def handle_data(self, data):
        if self.skip:
            return
        self.parts.append(data)
        if self.head is not None:
            self.head.append(data)
        if self._a:
            self._a[1].append(data)

    def lines(self):
        return [x for x in (_squash(s) for s in "".join(self.parts).split("\n")) if x]


def _html(raw):
    m = _XML_ENC.match(raw)
    enc = m.group(1).decode("ascii").lower() if m else "utf-8"
    if enc.replace("-", "") == "utf8":
        enc = "utf-8-sig"
    try:
        text = raw.decode(enc)
    except (LookupError, UnicodeDecodeError):
        text = raw.decode("utf-8-sig", errors="replace")
    page = _HtmlText()
    page.feed(text)
    page.close()
    return page


def _resolve(base_dir, href):
    path = unquote((href or "").split("#", 1)[0])
    if not path:
        return ""
    return posixpath.normpath(posixpath.join(base_dir, path))


def _toc_labels(read, toc_files):
    """目录（ncx 或 epub3 的 nav）里，每个文件对应的第一个标题。"""
    labels = {}
    for toc in toc_files:
        data = read(toc)
        if data is None:
            continue
        tdir = posixpath.dirname(toc)
        pairs = []
        if toc.lower().endswith(".ncx"):
            try:
                root = ET.fromstring(data)
            except ET.ParseError:
                continue
            for point in root.iter():
                if not str(point.tag).endswith("navPoint"):
                    continue
                text = point.find("{*}navLabel/{*}text")
                src = point.find("{*}content")
                if text is not None and src is not None:
                    pairs.append((src.get("src"), text.text or ""))
        else:
            pairs = _html(data).links
        for href, text in pairs:
            path, text = _resolve(tdir, href), _squash(text)
            if path and text and path not in labels:
                labels[path] = text
    return labels


def _looks_like_toc(page, lines):
    linked = sum(len(t) for _, t in page.links)
    total = sum(len(x) for x in lines)
    return len(page.links) >= 3 and linked >= total * 0.6


def epub_chapters(raw):
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise ValueError("这不是有效的 epub 文件")
    names = {n.lower(): n for n in z.namelist()}

    def read(path):
        real = names.get((path or "").lower())
        return z.read(real) if real else None

    opf_path = None
    container = read("META-INF/container.xml")
    if container:
        try:
            node = ET.fromstring(container).find(".//{*}rootfile")
            opf_path = node.get("full-path") if node is not None else None
        except ET.ParseError:
            pass
    if read(opf_path) is None:
        opf_path = next((n for n in z.namelist() if n.lower().endswith(".opf")), None)
    if read(opf_path) is None:
        raise ValueError("epub 里找不到 opf 文件")
    try:
        opf = ET.fromstring(read(opf_path))
    except ET.ParseError:
        raise ValueError("epub 的 opf 文件坏了")
    base = posixpath.dirname(opf_path)

    node = opf.find(".//{*}metadata/{*}title")
    book_title = _squash(node.text or "") if node is not None else ""

    items, toc_files = {}, []
    for it in opf.findall(".//{*}manifest/{*}item"):
        path = _resolve(base, it.get("href"))
        mtype = it.get("media-type") or ""
        items[it.get("id")] = (path, mtype)
        if mtype == "application/x-dtbncx+xml":
            toc_files.insert(0, path)
        elif "nav" in (it.get("properties") or "").split():
            toc_files.append(path)
    spine = opf.find(".//{*}spine")
    if spine is None:
        raise ValueError("epub 里没有阅读顺序（spine）")
    labels = _toc_labels(read, toc_files)

    chapters = []
    for ref in spine.findall("{*}itemref"):
        if ref.get("linear") == "no":
            continue
        path, mtype = items.get(ref.get("idref"), ("", ""))
        if "html" not in mtype and not path.lower().endswith((".xhtml", ".html", ".htm")):
            continue
        data = read(path)
        if data is None:
            continue
        page = _html(data)
        lines = page.lines()
        if sum(len(x) for x in lines) < 20 or _looks_like_toc(page, lines):
            continue  # 封面、插图页、目录页
        title = labels.get(path) or page.heading or "第%d部分" % (len(chapters) + 1)
        if lines and lines[0] in (title, page.heading):
            lines = lines[1:]
        if lines:
            chapters.append((title, "\n".join(lines)))
    if not chapters:
        raise ValueError("epub 里没读到正文")
    return book_title, chapters


def md_clean(text):
    out, fence = [], False
    for line in text.splitlines():
        if _FENCE.match(line):
            fence = not fence
            continue
        if not fence:
            if _RULE.match(line):
                continue
            m = _MD_HEAD.match(line)
            if m:
                line = m.group(2)
            line = re.sub(r"^\s*>\s?", "", line)
            line = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)
            line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line)
            line = re.sub(r"\*\*|__|~~|`", "", line)
        out.append(line)
    return "\n".join(out)


def md_chapters(text):
    lines = text.splitlines()
    heads, fence = [], False
    for i, line in enumerate(lines):
        if _FENCE.match(line):
            fence = not fence
            continue
        m = None if fence else _MD_HEAD.match(line)
        if m and len(m.group(1)) <= 3:
            heads.append((i, len(m.group(1)), _squash(m.group(2))))
    marks = []
    for level in (1, 2, 3):
        marks = [(i, t) for i, lv, t in heads if lv == level]
        if len(marks) >= 2:
            break
    if len(marks) < 2:
        return None
    chapters = []
    lead = md_clean("\n".join(lines[:marks[0][0]])).strip()
    if len(lead) > 200:
        chapters.append(("开篇", lead))
    for j, (i, title) in enumerate(marks):
        end = marks[j + 1][0] if j + 1 < len(marks) else len(lines)
        body = md_clean("\n".join(lines[i + 1:end])).strip()
        if body:
            chapters.append((title, body))
    return chapters if len(chapters) >= 2 else None
