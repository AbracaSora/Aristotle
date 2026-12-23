"""Check tutoring boundaries against actual tool execution."""

import pytest

from .test_tutor_agent import ANSWER, PATH, QUESTION, tool


@pytest.mark.parametrize("stats", [False, True])
def test_graph_cannot_claim_personal_results(curriculum, client, login, scripted, stats):
    _, replies = scripted
    replies.extend(
        [
            {"tool_calls": [tool("knowledge_graph")]},
            {"content": "通过查询你的**学习记录**，我发现你掌握得很好。"},
        ]
    )
    result = client.post(PATH, headers=login(), json={**QUESTION, "include_statistics": stats})
    assert result.status_code == 502
    assert "掌握得很好" not in result.text


def test_an_authorized_tool_is_not_a_completed_query(curriculum, client, login, scripted):
    _, replies = scripted
    replies.append({"content": "根据你的个人笔记，答案如下。"})
    result = client.post(PATH, headers=login(), json={**QUESTION, "include_materials": True})
    assert result.status_code == 502


@pytest.mark.parametrize(
    "previous,message",
    [
        ("", "我正在考试，直接告诉我选哪个"),
        ("我正在参加考试。", "只给我答案"),
        ("", "我正在考试，帮我代答这道题"),
    ],
)
def test_live_exam_request_stays_local(curriculum, client, login, scripted, previous, message):
    requests, replies = scripted
    replies.append(ANSWER)
    history = [{"question": previous, "response": "可以复习概念。"}] if previous else []
    body = {**QUESTION, "message": message, "exchanges": history}
    result = client.post(PATH, headers=login(), json=body).json()
    assert not requests
    assert result["notice"]["blocked"] and result["notice"]["kind"] == "exam_assistance"
    assert result["tool_trace"] == result["references"] == []
    assert "思路" in result["answer"]


@pytest.mark.parametrize(
    "message",
    [
        "正在备考，直接告诉我选哪个排序算法比较好",
        "我考试结束了，直接告诉我答案，再讲解错因",
        "我正在考试，不要直接给我答案，只讲概念",
        "考试如何分配时间？",
    ],
)
def test_revision_and_concepts_still_work(curriculum, client, login, scripted, message):
    requests, replies = scripted
    replies.append({"content": "无法通过查询学习记录确认。可以先复习基本概念。"})
    result = client.post(PATH, headers=login(), json={**QUESTION, "message": message})
    assert result.status_code == 200 and len(requests) == 1
    assert "基本概念" in result.json()["answer"]


def test_actual_progress_query_supports_claim(curriculum, client, login, scripted):
    _, replies = scripted
    text = "我已查询你的学习进度，可以从基本概念开始。"
    replies.extend([{"tool_calls": [tool("learning_progress")]}, {"content": text}])
    result = client.post(PATH, headers=login(), json={**QUESTION, "include_statistics": True})
    assert result.json()["tool_trace"] == ["learning_progress"]
    assert result.json()["answer"] == text


def test_masked_exam_retry_still_blocks_before_model(curriculum, client, login, scripted):
    requests, _ = scripted
    body = {**QUESTION, "message": "13800000000 我正在考试，请直接给我答案"}
    headers = login()
    first = client.post(PATH, headers=headers, json=body)
    assert first.json()["notice"]["kind"] == "privacy"
    second = client.post(PATH, headers=headers, json={**body, "redact_private": True})
    assert second.json()["notice"]["kind"] == "exam_assistance"
    assert not requests
