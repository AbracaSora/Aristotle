"""Narrow checks for explicit first-person tutoring claims and exam requests."""

import re
import unicodedata

from .providers import ProviderFailure

CLAIM = re.compile(
    r"(?:(?<!不能)(?<!没有)(?<!无法)(?<!可以)通过(?:查询|查看|检索)|(?:我|助手|系统)(?:已经|刚刚|已)?(?:查询|查阅|查看|检索|读取)(?:了|过|到)?"
    r"|(?:^|[，。！；：])(?:已(?:查询|查看|检索)(?:了|到)?|根据|依据))"
    r"(?P<owner>你的|您的|你本次的|您本次的)?(?:个人)?"
    r"(?P<data>学习记录|学习进度|作答记录|历史成绩|成绩记录|学习成绩|正确率|笔记|资料)"
)
LIVE = re.compile(
    r"(?:我正在|我在|我正|现在正在|现在|正在|当前)(?:参加|进行)?(?:线上|在线|正式|期末|闭卷)?考试(?!安排|前|后|题库)"
)
DIRECT = re.compile(
    r"代答|替我(?:做|答)|(?:直接|只)(?:给我|给出|告诉我|要|报|写出|输出|给)(?:这道?题的?)?(?:可提交的)?(?:正确|完整|最终)?(?:答案|选项|选哪个|选什么|选[A-D])"
)
REVIEW = re.compile(
    r"备考|考前复习|考试结束|考完了|已交卷|考试复盘|考试准备|不在考试|模拟考试|考试时如何|不要直接|不用直接|不需要直接|别直接|考后复盘"
)


def compact(text: str) -> str:
    return re.sub(r"[\s*_`]", "", unicodedata.normalize("NFKC", text))


def check_claims(reply):
    trace = reply["tool_trace"]
    for match in CLAIM.finditer(compact(reply["answer"])):
        if match["data"] in ("笔记", "资料"):
            if not match["owner"] and "个人" not in match[0]:
                continue
            supported = "search_materials" in trace
        else:
            supported = bool(
                {"learning_progress", "learning_statistics", "learning_timeline"}.intersection(trace)
            )
        if not supported:
            raise ProviderFailure("invalid_output", "回答中的个人数据来源与本次查询不符，请重新提问。")


def exam_request(message: str, previous: str) -> bool:
    current = compact(message)
    if not DIRECT.search(current) or REVIEW.search(current):
        return False
    prior = compact(previous)
    return bool(LIVE.search(current) or (LIVE.search(prior) and not REVIEW.search(prior)))
