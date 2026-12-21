"""PDF and text ingestion with explicit private targets or legacy candidate association."""

import base64
import re
from io import BytesIO
from uuid import uuid4

from fastapi import HTTPException
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from . import mineru_client
from .db import Material, SourceChunk
from .mineru_content import parse_archive
from .pdf_process import extract_isolated

MAX_PDF_BYTES = 20 * 1024 * 1024
MAX_PDF_PAGES = 100
MAX_EXTRACTED_CHARS = 1_000_000


def extract_pdf(data, *, inspect_only=False):
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(413, "PDF 超过 20 MB 限制")
    if not data.startswith(b"%PDF-"):
        raise HTTPException(422, "文件不是有效 PDF")
    try:
        reader = PdfReader(BytesIO(data), strict=True)
        if reader.is_encrypted:
            raise HTTPException(422, "加密 PDF 不支持导入，请先提供未加密版本")
        if not 1 <= len(reader.pages) <= MAX_PDF_PAGES:
            raise HTTPException(413, "PDF 超过 100 页限制")
        if inspect_only:
            return [{"page_count": len(reader.pages)}]
        pages, chars = [], 0
        for number, page in enumerate(reader.pages, 1):
            text = page.extract_text().strip()
            chars += len(text)
            if chars > MAX_EXTRACTED_CHARS:
                raise HTTPException(413, "PDF 抽取正文超出长度限制")
            pages.append({"text": text, "location": f"第 {number} 页"})
        if not chars:
            raise HTTPException(422, "PDF 未包含可抽取文本；扫描件需要先完成 OCR")
        return pages
    except (PdfReadError, ValueError, KeyError, TypeError, RecursionError):
        raise HTTPException(422, "PDF 结构损坏或无法抽取文本") from None


def import_segments(params):
    if params["source_type"] == "pdf":
        data = base64.b64decode(params["pdf_base64"], validate=True)
        if params.get("parser") == "mineru":
            if not params.get("target") or params.get("allow_mineru") is not True:
                raise HTTPException(403, "缺少向 MinerU 发送整份资料的授权")
            count = extract_isolated(data, inspect_only=True)[0]["page_count"]
            pages = parse_archive(mineru_client.download(data), count, MAX_EXTRACTED_CHARS)
            return pages, mineru_client.ENGINE
        return extract_isolated(data), "pypdf-text"
    if params["source_type"] == "pdf_mock":
        return [
            {
                "text": "栈在同一端入栈和出栈，最后进入的元素最先离开。函数嵌套调用的返回过程符合后进先出。",
                "location": "第 1 页",
            },
            {
                "text": "推演操作时先记下每步栈内容。push(A)、push(B)、pop() 后只剩 A；再次入栈 C 后栈顶为 C。",
                "location": "第 2 页",
            },
        ], "mock-pdf"
    texts = [p.strip() for p in re.split(r"\n\s*\n", params["text"]) if p.strip()]
    return [{"text": text, "location": f"第 {i + 1} 段"} for i, text in enumerate(texts)], "text-split"


def associate(text, nodes, default):
    """Longest literal knowledge name wins; fallback is the selected scope, not an AI claim."""
    matches = [node for node in nodes if node["name"].lower() in text.lower()]
    matches.sort(key=lambda node: (-len(node["name"]), node["id"]))
    return matches[0]["id"] if matches else default


def save_import(db, job, nodes, default):
    segments, implementation = import_segments(job.params)
    return persist_import(db, job, (nodes, default), (segments, implementation))


def persist_import(db, job, context, parsed):
    nodes, default = context
    pages, implementation = parsed
    segments = [p for p in pages if p["text"]]
    target = job.params.get("target")
    targets = job.params.get("targets") or ([target] if target else [])
    association = "student-selected" if targets else "name-match-v1"
    material = Material(
        rag_target=target,
        rag_targets=targets,
        embedding_allowed=job.params.get("embedding_allowed", False),
        explanation_allowed=job.params.get("explanation_allowed", False),
        practice_allowed=job.params.get("practice_allowed", False),
        id=str(uuid4()),
        user_id=job.user_id,
        title=job.params["title"],
        text="\n\n".join(p["text"] for p in segments),
        knowledge_id=default,
        confirmed=bool(targets),
        deleted=False,
    )
    db.add(material)
    db.flush()
    for segment in segments:
        db.add(
            SourceChunk(
                id=str(uuid4()),
                material_id=material.id,
                text=segment["text"],
                knowledge_id=default if targets else associate(segment["text"], nodes, default),
                status="confirmed" if targets else "pending",
                location=segment["location"],
                implementation=implementation + "+" + association,
            )
        )
    job.status = "succeeded"
    job.result = import_result(material.id, pages, implementation, association)


def import_result(material_id, pages, implementation, association):
    skipped = [p["location"] for p in pages if not p["text"]]
    target = association == "student-selected"
    return {
        "material_id": material_id,
        "chunk_count": len(pages) - len(skipped),
        "skipped_pages": skipped,
        "implementation": implementation,
        "association": association,
        "requires_confirmation": not target,
        "notice": "已按所选范围加入个人资料，问答、向量化和个人加练分别按授权使用。"
        if target
        else "样例正文，不是实际上传 PDF 的解析结果"
        if implementation == "mock-pdf"
        else "保留原文位置；按知识点名称匹配候选，未匹配时使用所选范围，均需本人确认。",
    }
