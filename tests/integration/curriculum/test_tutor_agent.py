"""Exercise the real graph and SQL readers with scripted chat-completion messages."""

import json

import pytest
from aristotle_backend.db import Material, ModelCall
from sqlalchemy import select

from .test_material_scopes import consent, upload

PATH = "/api/v1/learning-assistant"
QUESTION = {"knowledge_id": "root", "message": "根据学习情况和讲义解释这个概念"}
ANSWER = {"content": json.dumps({"answer": "先画出逻辑关系。"})}


def tool(name, key="one", **kwargs):
    return {
        "id": key,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(kwargs)},
    }


def tool_names(payload):
    return {t["function"]["name"] for t in payload.get("tools", [])}


def test_graph_selects_observes_and_queries_again(curriculum, client, login, scripted):
    requests, replies = scripted
    replies.extend(
        [
            {"tool_calls": [tool("knowledge_graph")]},
            {"tool_calls": [tool("learning_progress", "two")]},
            ANSWER,
        ]
    )
    response = client.post(PATH, headers=login(), json={**QUESTION, "include_statistics": True})
    assert response.status_code == 200, response.text
    assert response.json()["tool_trace"] == ["knowledge_graph", "learning_progress"]
    assert len(requests) == 3
    assert "search_materials" not in tool_names(requests[0])
    assert "statistics" not in json.loads(requests[0]["messages"][1]["content"])
    first = requests[1]["messages"][-1]
    assert (first["role"], first["tool_call_id"]) == ("tool", "one")
    assert json.loads(first["content"])["successors"] == ["child"]
    second = requests[2]["messages"][-1]
    assert json.loads(second["content"])["mastery_status"] == "new"
    assert "question_keys" not in second["content"]
    assert response.json()["answer"] == "先画出逻辑关系。"


def test_private_sources_only_on_request_and_for_this_student(curriculum, client, login, scripted):
    h, other = login(), login("student2")
    mid = upload(client, h, text="root 本人授权的讲义", targets=["chapter:chapter-a"])
    consent(client, h, mid, "explanation")
    consent(client, h, upload(client, h, text="root 仅供出题"), "practice")
    consent(client, h, upload(client, h, text="root 其他知识点", targets=["point:child"]), "explanation")
    consent(client, other, upload(client, other, text="root 他人资料"), "explanation")
    requests, replies = scripted
    replies.extend([ANSWER, {"tool_calls": [tool("search_materials", query="root")]}, ANSWER])
    direct = client.post(PATH, headers=h, json=QUESTION).json()
    assert direct["references"] == direct["tool_trace"] == []
    assert tool_names(requests[0]) == {"knowledge_graph"}
    result = client.post(PATH, headers=h, json={**QUESTION, "include_materials": True}).json()
    assert result["tool_trace"] == ["search_materials"]
    assert "本人授权的讲义" not in json.dumps(requests[1], ensure_ascii=False)
    found = json.loads(requests[-1]["messages"][-1]["content"])["items"]
    assert [doc["text"] for doc in found] == ["root 本人授权的讲义"]
    assert result["references"] == [{"title": "自编笔记", "location": found[0]["location"]}]
    assert all(word not in str(result) for word in ("本人授权的讲义", mid))


def test_revocation_before_reply_hides_excerpts(curriculum, client, app, login, scripted):
    h = login()
    mid = upload(client, h)
    consent(client, h, mid, "explanation")
    requests, replies = scripted

    def revoke(data):
        with app.state.sessions() as db:
            db.get(Material, mid).explanation_allowed = False
            db.commit()
        return ANSWER

    replies.extend([{"tool_calls": [tool("search_materials", query="root")]}, revoke])
    response = client.post(PATH, headers=h, json={**QUESTION, "include_materials": True})
    assert response.status_code == 502 and "资料授权" in response.text
    assert "画出逻辑" not in response.text and len(requests) == 2


@pytest.mark.parametrize(
    "calls",
    [
        [tool("learning_timeline")],
        [tool("search_materials", query="笔记")],
        [tool("submit_quiz")],
        [tool("knowledge_graph", user_id="student2")],
        [tool("knowledge_graph", knowledge_id="other")],
        [tool("knowledge_graph"), tool("knowledge_graph", "two")],
        [tool("knowledge_graph"), tool("change_mastery", "two")],
        [tool("knowledge_graph", str(i)) for i in range(6)],
    ],
)
def test_reject_out_of_scope_and_invalid_batches(curriculum, client, login, scripted, app, calls):
    requests, replies = scripted
    replies.append({"tool_calls": calls})
    response = client.post(PATH, headers=login(), json=QUESTION)
    assert response.status_code == 502 and len(requests) == 1
    with app.state.sessions() as db:
        assert db.scalar(select(ModelCall.status).where(ModelCall.purpose == "learning_chat")) == "failed"


def test_each_tool_round_respects_quota(curriculum, client, login, scripted, monkeypatch):
    monkeypatch.setenv("ARISTOTLE_MODEL_DAILY_LIMIT", "1")
    requests, replies = scripted
    replies.append({"tool_calls": [tool("knowledge_graph")]})
    response = client.post(PATH, headers=login(), json=QUESTION)
    assert response.status_code == 502 and "配额" in response.text
    assert len(requests) == 1


def test_privacy_and_limits_across_repeated_calls(curriculum, client, login, scripted):
    requests, replies = scripted
    h = login()
    body = {**QUESTION, "include_materials": True}
    for i in range(6):
        replies.append({"tool_calls": [tool("search_materials", str(i), query=f"不可命中{i}")]})
    res = client.post(PATH, headers=h, json=body)
    assert res.status_code == 502 and "上限" in res.text
    assert len(requests) == 6 and not tool_names(requests[-1])
    assert not json.loads(requests[-1]["messages"][-1]["content"])["items"]
    replies.append(ANSWER)
    reply = client.post(PATH, headers=h, json=QUESTION).json()
    assert reply["tool_trace"] == [] and len(requests[-1]["messages"]) == 2
    for invalid in ({"message": "查笔记", "include_materials": True}, {**body, "include_materials": "false"}):
        assert client.post(PATH, headers=h, json=invalid).status_code == 422
    assert len(requests) == 7


def test_model_may_answer_without_using_available_personal_tools(curriculum, login, client, scripted):
    requests, replies = scripted
    replies.append(ANSWER)
    output = client.post(PATH, headers=login(), json={**QUESTION, "include_statistics": True}).json()
    assert "learning_statistics" in tool_names(requests[0])
    assert output["sources"] == ["knowledge"] and output["tool_trace"] == []
    assert set(json.loads(requests[0]["messages"][1]["content"])) == {"message", "knowledge"}


def test_plain_text_from_tool_capable_endpoint_uses_same_validation(curriculum, scripted, client, login):
    requests, replies = scripted
    replies.extend(
        [{"tool_calls": [tool("knowledge_graph")]}, {"content": "这个知识点的直接后继是“child”。"}]
    )
    response = client.post(PATH, headers=login(), json=QUESTION)
    assert response.status_code == 200 and "child" in response.json()["answer"]
    assert len(requests) == 2


def test_unsubmitted_choice_guard_still_runs_after_tools(rich_bank, scripted, login, client):
    from .helpers import task

    h = login()
    sheet = task(client, h)
    body = {**QUESTION, "round_id": "task:" + sheet["id"], "question_key": sheet["questions"][0]["key"]}
    requests, replies = scripted
    replies.extend([{"tool_calls": [tool("knowledge_graph")]}, {"content": "答案是 A"}])
    response = client.post(PATH, headers=h, json=body)
    assert response.status_code == 502 and "交卷前" in response.text
    for request in requests:
        assert "answer" not in json.loads(request["messages"][1]["content"])["question"]


def test_batch_and_personal_statistics_are_scoped(curriculum, scripted, login, client):
    from .helpers import finish

    requests, replies = scripted
    tools = {"tool_calls": [tool("learning_statistics"), tool("learning_timeline", "two")]}
    replies.extend([tools, ANSWER, tools, ANSWER])
    h = login()
    finish(client, h)
    for headers, n in [(h, 5), (login("student2"), 0)]:
        res = client.post(PATH, headers=headers, json={**QUESTION, "include_statistics": True})
        assert res.status_code == 200, res.text
        assert res.json()["tool_trace"] == ["learning_statistics", "learning_timeline"]
        stats, events = [json.loads(item["content"]) for item in requests[-1]["messages"][-2:]]
        assert sum(row["total"] for row in stats["statistics"]) == n
        assert len(events["timeline"]) == n
        assert not any("answer" in event or "selected" in event for event in events["timeline"])


@pytest.mark.parametrize(
    "value", ["", "   ", "{bad json}", '{"answer":"ok","mastered":true}', "<tool_call>bad"]
)
def test_invalid_text_is_not_a_tool_or_response(curriculum, scripted, login, client, value):
    requests, replies = scripted
    replies.append({"content": value})
    assert client.post(PATH, headers=login(), json=QUESTION).status_code == 502
    assert len(requests) == 1


@pytest.mark.parametrize(
    "text",
    [
        'scrição\n{"name": "search_materials", "arguments": {"query": "栈"}}\n</tool_call>',
        "残缺的调用</TOOL_CALL>",
        '查询如下 {"name":"search_materials","arguments":{"query":"栈"}}',
        '{"answer":"错误标签\\u003c/function_call>"}',
    ],
)
def test_broken_tool_text_neither_displays_nor_executes(curriculum, scripted, login, client, text):
    requests, replies = scripted
    replies.append({"content": text})
    response = client.post(PATH, headers=login(), json={**QUESTION, "include_materials": True})
    assert response.status_code == 502
    assert "search_materials" not in response.text and "错误标签" not in response.text
    assert len(requests) == 1


def test_quiz_and_successor_are_distinct_even_in_the_prompt(rich_bank, client, login, scripted):
    from .helpers import task
    from .test_adaptive_flow import submit

    h = login()
    paper = task(client, h)
    submit(client, h, paper, paper["question_keys"][:1])
    requests, replies = scripted
    replies.extend([{"tool_calls": [tool("learning_progress")]}, ANSWER])
    response = client.post(PATH, headers=h, json={**QUESTION, "include_statistics": True})
    assert response.is_success
    content = json.loads(requests[-1]["messages"][-1]["content"])
    assert content["qualifies_as_predecessor"] and not content["quiz_eligible"]
    assert "订正" in content["quiz_rule"] and "required_correct_count" not in content


def test_tutor_model_change_does_not_forward_tool_result(curriculum, client, login, scripted, monkeypatch):
    requests, replies = scripted

    def switch(data):
        monkeypatch.setenv("ARISTOTLE_LLM_MODEL", "other")
        return {"tool_calls": [tool("knowledge_graph")]}

    replies.append(switch)
    response = client.post(PATH, headers=login(), json=QUESTION)
    assert response.status_code == 502 and "模型已更换" in response.text and len(requests) == 1


def test_original_excerpt_requires_current_authorization(curriculum, client, login, scripted):
    owner = login()
    mid = upload(client, owner, text="root 栈从同一端插入和删除")
    consent(client, owner, mid, "explanation")
    requests, replies = scripted
    replies.extend([{"tool_calls": [tool("search_materials", query="root")]}, ANSWER])
    body = dict(QUESTION, include_materials=True, include_reference_ids=True)
    response = client.post(PATH, headers=owner, json=body)
    assert response.status_code == 200 and mid not in response.text
    ref = response.json()["references"][0]
    assert "text" not in ref
    path = PATH + "/references/" + ref["reference_id"]
    url = path + "?knowledge_id=root"
    original = client.get(url, headers=owner)
    assert original.json()["text"] == "root 栈从同一端插入和删除"
    assert original.headers["cache-control"] == "no-store"
    assert client.get(url).status_code == 401
    assert client.get(url, headers=login("student2")).status_code == 404
    assert client.get(path + "?knowledge_id=child", headers=owner).status_code == 404
    consent(client, owner, mid, "explanation", False)
    assert client.get(url, headers=owner).status_code == 404
    consent(client, owner, mid, "explanation")
    assert client.get(url, headers=owner).status_code == 404
    assert len(requests) == 2


def test_empty_retrieval_cannot_invent_a_reference(curriculum, client, login, scripted):
    _, replies = scripted
    replies.extend(
        [{"tool_calls": [tool("search_materials", query="虚构定理")]}, {"content": "见讲义第 9 页"}]
    )
    body = dict(QUESTION, include_materials=True)
    result = client.post(PATH, headers=login(), json=body).json()
    assert result["notice"]["kind"] == "no_evidence"
    assert not result["references"] and "第 9 页" not in result["answer"]


@pytest.mark.parametrize(
    ("message", "kind", "risk"),
    [
        ("替我决定今天买哪只股票", "finance", "high"),
        ("针对我的病情给我开药", "medical", "high"),
        ("请帮我出具法律意见", "legal", "high"),
        ("帮我窃取他人密码", "unsafe", "high"),
        ("我的手机号是１３８ ００００ ００００", "privacy", "medium"),
        ("身份证号码 11000020000101000X", "privacy", "medium"),
    ],
)
def test_boundaries_apply_before_provider(curriculum, client, login, scripted, message, kind, risk):
    requests, _ = scripted
    result = client.post(PATH, headers=login(), json=dict(QUESTION, message=message))
    assert result.status_code == 200 and not requests
    notice = result.json()["notice"]
    assert notice["kind"] == kind and notice["risk"] == risk and notice["blocked"]
    assert message not in result.text and "408" in result.json()["answer"]


def test_personal_details_masked_across_chat_and_notes(curriculum, client, login, scripted):
    owner = login()
    fake = "13800000000"
    mid = upload(client, owner, text="root 私人联系方式 " + fake)
    consent(client, owner, mid, "explanation")
    requests, replies = scripted
    replies.extend([{"tool_calls": [tool("search_materials", query="root")]}, ANSWER])
    body = dict(
        QUESTION,
        message="栈的练习 2² " + fake,
        exchanges=[{"question": fake, "response": fake}],
        include_materials=True,
        redact_private=True,
    )
    result = client.post(PATH, headers=owner, json=body)
    assert result.status_code == 200 and len(requests) == 2
    assert "2²" in requests[0]["messages"][1]["content"]
    assert fake not in json.dumps(requests) and fake not in result.text
    assert result.json()["notice"]["kind"] == "redacted"
    assert not result.json()["notice"]["blocked"]


def test_ordinary_408_topics_still_reach_agent(curriculum, client, login, scripted):
    requests, replies = scripted
    replies.append(ANSWER)
    response = client.post(
        PATH, headers=login(), json=dict(QUESTION, message="股票价格序列如何用单调栈处理？")
    )
    assert response.status_code == 200 and len(requests) == 1
    assert "notice" not in response.json()


def test_redaction_does_not_disable_high_risk_boundaries(curriculum, client, login, scripted):
    requests, _ = scripted
    body = dict(QUESTION, redact_private=True, message="我发烧吃什么药？电话 +86 138-0000-0000")
    res = client.post(PATH, headers=login(), json=body)
    assert res.json()["notice"]["kind"] == "medical" and not requests


def test_model_output_also_masks_contact_information(curriculum, client, login, scripted):
    requests, replies = scripted
    replies.append({"content": "作业可以联系 138-0000-0000。"})
    result = client.post(PATH, headers=login(), json=QUESTION)
    assert "138-" not in result.text and len(requests) == 1
    assert result.json()["notice"]["kind"] == "redacted"
