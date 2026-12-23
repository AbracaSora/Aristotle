"""Read only the v4 content list. Keep page numbers and block boundaries, discard images."""

import json
import zipfile
import zlib
from html.parser import HTMLParser
from io import BytesIO

from fastapi import HTTPException


class TableText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows: list[str] = []
        self.cells: list[str] = []
        self.cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag in ("td", "th"):
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.cells.append(" ".join(self.cell).strip())
            self.cell = None
        if tag == "tr" and self.cells:
            self.rows.append(" | ".join(self.cells))
            self.cells = []


def block_text(row):
    kind = row["type"]
    if kind == "table":
        table = TableText()
        table.feed(row.get("table_body", ""))
        table.close()
        parts = [*row.get("table_caption", []), *table.rows, *row.get("table_footnote", [])]
        return "\n".join(parts)
    if kind == "list":
        return "\n".join(row.get("list_items", []))
    if kind == "code":
        return row.get("code_body", "")
    if kind in ("text", "equation", "title"):
        return row["text"]
    return ""


def read_list(blob):
    with zipfile.ZipFile(BytesIO(blob)) as bundle:
        (entry,) = [e for e in bundle.infolist() if e.filename.endswith("content_list.json")]
        if entry.file_size > 12 * 1024 * 1024:
            raise ValueError("oversized content")
        if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise ValueError("unsupported compression")
        return json.loads(bundle.read(entry))


def grouped(rows, count, limit):
    groups: list[list[str]] = [[] for _ in range(count)]
    for row in rows:
        idx = row["page_idx"]
        if type(idx) is not int or not 0 <= idx < count:
            raise ValueError("invalid page")
        text = block_text(row).strip()
        if not text:
            continue
        limit -= len(text) + 2
        if limit < 0:
            raise HTTPException(413, "MinerU 提取正文超过长度限制")
        groups[idx].append(text)
    return groups


def pieces(blocks):
    buffer = ""
    for block in blocks:
        if buffer and len(buffer) + len(block) > 1198:
            yield buffer
            buffer = ""
        buffer = (buffer + "\n\n" + block).strip()
    yield buffer


def parse_archive(blob, count, limit):
    try:
        groups = grouped(read_list(blob), count, limit)
        if not any(groups):
            raise HTTPException(422, "MinerU 未提取到可检索的文字、公式或表格")
        pages = []
        for number, blocks in enumerate(groups, 1):
            for part, text in enumerate(pieces(blocks), 1):
                location = f"第 {number} 页" + (f" · 分段 {part}" if part > 1 else "")
                pages.append({"text": text, "location": location})
        return pages
    except (KeyError, TypeError, ValueError, AttributeError, RuntimeError, zipfile.BadZipFile, zlib.error):
        raise HTTPException(502, "MinerU 结果不完整或格式异常，未保存资料") from None
