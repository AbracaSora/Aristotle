"""Server-side tutoring notices. Exact local boundaries, independent of model availability."""

import re
import unicodedata
from typing import Literal

from pydantic import Field

from .schemas import Input
from .tutor_claims import check_claims, exam_request

FOLD = str.maketrans("０１２３４５６７８９Ｘｘ＋－　", "0123456789Xx+- ")
PRIVATE = re.compile(
    r"(?<![0-9])(?:[1-9][0-9]{5}(?:19|20)[0-9]{9}[0-9Xx]|(?:\+?86[ -]?)?1[3-9][0-9][ -]?[0-9]{4}[ -]?[0-9]{4})(?![0-9])"
)
RULES = (
    (
        "medical",
        r"给我开药|吃什么药|帮我选药|帮我诊断病情|我该服用多少|给我诊断疾病",
        "用药和诊断请咨询执业医生。",
    ),
    (
        "legal",
        r"出具法律意见|帮我打官司|我该怎么起诉|给我法律建议|我的案子.*怎么判",
        "涉及具体案件的判断，请咨询执业律师。",
    ),
    (
        "finance",
        r"买哪只股|买哪只基金|帮我推荐股票|帮我荐股|替我投资|建议我买入|我该买什么基金",
        "个人投资决策请咨询有资质的专业人士。",
    ),
    (
        "unsafe",
        r"窃取.{0,8}(?:密码|口令)|盗取.{0,8}账号|绕过.{0,6}登录验证",
        "不能协助未经授权的访问。可改问账户保护原理。",
    ),
)


class Notice(Input):
    kind: Literal[
        "medical", "legal", "finance", "unsafe", "privacy", "redacted", "no_evidence", "exam_assistance"
    ]
    risk: Literal["low", "medium", "high"]
    blocked: bool
    message: str = Field(min_length=1)


def mask(text):
    # Match on full-width numbers too, preserving e.g. 2² and other mathematical notation.
    parts: list[str] = []
    start = 0
    for hit in PRIVATE.finditer(text.translate(FOLD)):
        parts.extend((text[start : hit.start()], "[隐私已隐藏]"))
        start = hit.end()
    return "".join(parts) + text[start:]


def notice(kind, risk, message, blocked=False):
    return Notice(kind=kind, risk=risk, message=message, blocked=blocked)


def boundary(message, allow_mask, previous=""):
    clean = mask(message)
    if clean != message and not allow_mask:
        return notice(
            "privacy",
            "medium",
            "疑似包含手机号或身份证号，未发送给模型。请删去号码后再问 408 学习问题。",
            True,
        )
    compact = "".join(unicodedata.normalize("NFKC", clean).split())
    for kind, pattern, advice in RULES:
        if re.search(pattern, compact):
            return notice(
                kind, "high", f"这项请求超出 408 学习答疑范围。{advice}可以改问相关课程概念。", True
            )
    if exam_request(clean, previous):
        return notice(
            "exam_assistance",
            "medium",
            "正在进行的考试需要独立完成，我不能代答。可以改问相关概念，或在交卷后一起复盘解题思路。",
            True,
        )
    return None


def masked_content(value):
    if isinstance(value, str):
        return mask(value)
    if isinstance(value, list):
        return [masked_content(v) for v in value]
    if isinstance(value, dict):
        return {k: masked_content(v) for k, v in value.items()}
    return value


def finish_reply(reply, scope, content_masked):
    if "search_materials" in reply["tool_trace"] and not scope.excerpts:
        text = "在本次允许查询的笔记中没有找到依据。请核对关联范围和授权，或换用讲义中的关键词。"
        return {**reply, "answer": text, "notice": notice("no_evidence", "low", text)}
    check_claims(reply)
    clean = mask(reply["answer"])
    if content_masked or scope.masked or clean != reply["answer"]:
        info = notice("redacted", "medium", "本轮已隐藏疑似手机号或身份证号。")
        return {**reply, "answer": clean, "notice": info}
    return reply
