"""OpenAI-compatible HTTP adapters with validation, durable budgets and redacted failures."""

import hashlib
import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from threading import Lock
from urllib.parse import urlparse
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .config import PROJECT_ROOT
from .db import ModelCall, SystemSetting
from .model_selection import credential, selected_model
from .vector_type import checked_vector

_budget_lock = Lock()


class ProviderFailure(Exception):
    def __init__(self, code, message, retryable=False):
        super().__init__(message)
        self.code, self.retryable = code, retryable


def fingerprint(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


@dataclass(frozen=True)
class ModelContext:
    db: Session
    user_id: str
    transport: httpx.BaseTransport | None = None
    expected_namespace: str | None = None


@dataclass(frozen=True)
class GenerationPrompt:
    purpose: str
    system: str
    content: dict
    max_output_tokens: int = 1600


@dataclass(frozen=True)
class ProviderConfig:
    kind: str
    base_url: str
    model: str
    api_key: str
    dimensions: int = 0
    timeout: float = 30
    retries: int = 0
    daily_limit: int = 200
    personal_limit: int = 100
    annotation_limit: int = 200
    total_budget: float = 65
    proxy: str | None = None
    local: bool = False
    token_field: str = "max_tokens"

    @property
    def configured(self):
        return bool(self.base_url and self.model and (self.api_key or self.local))

    @property
    def namespace(self):
        return fingerprint([self.kind, self.base_url, self.model, self.dimensions])


def validate_url(base_url):
    if base_url:
        url = urlparse(base_url)
        if (
            url.scheme not in ("https", "http")
            or not url.hostname
            or any((url.username, url.password, url.query, url.fragment))
        ):
            raise ValueError()


def validate_config(cfg):
    if not 1 <= cfg.timeout <= 30 or cfg.retries not in (0, 1) or not 1 <= cfg.daily_limit <= 2000:
        raise ValueError()
    if not 0 <= cfg.dimensions <= 4096 or cfg.token_field not in ("max_tokens", "max_completion_tokens"):
        raise ValueError()
    validate_url(cfg.base_url)


def provider_config(kind: str, db=None) -> ProviderConfig:
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    prefix = "ARISTOTLE_EMBEDDING" if kind == "embedding" else "ARISTOTLE_LLM"
    try:
        local = os.getenv(prefix + "_LOCAL", "0") == "1"
        cfg = ProviderConfig(
            kind=kind,
            base_url=os.getenv(prefix + "_BASE_URL", "").rstrip("/"),
            model=selected_model(db, prefix),
            api_key=credential(prefix),
            dimensions=int(os.getenv("ARISTOTLE_EMBEDDING_DIMENSIONS", "0")) if kind == "embedding" else 0,
            timeout=float(os.getenv("ARISTOTLE_MODEL_TIMEOUT", "30")),
            retries=int(os.getenv("ARISTOTLE_MODEL_RETRIES", "0")),
            daily_limit=int(os.getenv("ARISTOTLE_MODEL_DAILY_LIMIT", "200")),
            proxy=None if local else os.getenv("ARISTOTLE_MODEL_PROXY") or None,
            local=local,
            token_field=os.getenv("ARISTOTLE_LLM_TOKEN_FIELD", "max_tokens"),
        )
        validate_config(cfg)
        return cfg
    except (ValueError, TypeError):
        raise ProviderFailure("invalid_config", "模型服务配置无效，请管理员检查后端环境变量。") from None


def check_quota(context, purpose, cfg, midnight):
    db, user_id = context.db, context.user_id
    used = db.scalar(
        select(func.coalesce(func.sum(ModelCall.reserved_requests), 0)).where(
            ModelCall.created_at >= midnight
        )
    )
    personal = db.scalar(
        select(func.coalesce(func.sum(ModelCall.reserved_requests), 0)).where(
            ModelCall.user_id == user_id, ModelCall.created_at >= midnight
        )
    )
    annotation_used = db.scalar(
        select(func.coalesce(func.sum(ModelCall.reserved_requests), 0)).where(
            ModelCall.created_at >= midnight, ModelCall.purpose == "annotation"
        )
    )
    reserved = cfg.retries + 1
    exhausted = used + reserved > cfg.daily_limit or personal + reserved > cfg.personal_limit
    if exhausted or (purpose == "annotation" and annotation_used + reserved > cfg.annotation_limit):
        db.rollback()
        raise ProviderFailure("quota_exceeded", "今日模型调用配额已用尽；已发布内容的学习仍可继续。")


def reserve_call(context, purpose, cfg, payload):
    db, user_id = context.db, context.user_id
    now = time.time()
    midnight = (
        datetime.fromtimestamp(now, ZoneInfo("Asia/Shanghai"))
        .replace(hour=0, minute=0, second=0, microsecond=0)
        .timestamp()
    )
    with _budget_lock:
        if db.bind.dialect.name == "postgresql":
            lock_id = int(fingerprint(["model-budget", midnight])[:15], 16)
            db.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": lock_id})
        check_quota(context, purpose, cfg, midnight)
        row = ModelCall(
            id=str(uuid4()),
            user_id=user_id,
            purpose=purpose,
            namespace=cfg.namespace,
            model=cfg.model,
            input_hash=fingerprint(payload),
            status="reserved",
            reserved_requests=cfg.retries + 1,
            external_calls=0,
            usage={},
            error_code="",
            duration_seconds=0,
            created_at=now,
        )
        db.add(row)
        db.commit()
        return row


def start_task_budget(db, created_at, *, final=False):
    """One deadline shared by all calls in this task, including queue wait."""
    cfg = effective_config(db, provider_config("generation"), final=final)
    remaining = cfg.total_budget - max(0, time.time() - created_at)
    if remaining <= 0:
        raise ProviderFailure("timeout", "任务含排队时间已超过处理预算，未开始新的外部调用。")
    db.info["model_deadline"] = time.monotonic() + remaining


def final_config(cfg):
    try:
        timeout = float(os.getenv("ARISTOTLE_FINAL_TEST_TIMEOUT", "120"))
        budget = float(os.getenv("ARISTOTLE_FINAL_TEST_BUDGET", "240"))
        if not 1 <= timeout <= budget <= 600:
            raise ValueError()
        return replace(cfg, timeout=timeout, total_budget=budget)
    except ValueError:
        raise ProviderFailure("invalid_config", "小测需满足 1 ≤ 单次超时 ≤ 总预算 ≤ 600 秒") from None


def effective_config(db, cfg, *, final=False):
    """Apply non-secret admin limits at the lowest adapter boundary."""
    if final:
        cfg = final_config(cfg)
    row = db.get(SystemSetting, "provider")
    if not row:
        return cfg
    settings = row.data
    if settings.get("mode") == "disabled":
        raise ProviderFailure("disabled", "管理员已禁用模型调用。")
    return replace(
        cfg,
        timeout=(settings.get("final_timeout_seconds") or cfg.timeout)
        if final
        else settings.get("timeout_seconds", cfg.timeout),
        retries=settings.get("retries", cfg.retries),
        total_budget=(settings.get("final_budget_seconds") or cfg.total_budget)
        if final
        else settings.get("total_budget_seconds", cfg.total_budget),
        annotation_limit=settings.get("daily_annotation_limit", cfg.annotation_limit),
    )


def response_body(response):
    if response.status_code == 429 or response.status_code >= 500:
        code = "rate_limited" if response.status_code == 429 else "unavailable"
        raise ProviderFailure(code, "模型服务暂时繁忙，请稍后重试。", True)
    if response.status_code == 403 and b"free quota exhausted" in response.content.lower():
        raise ProviderFailure("provider_quota_exhausted", "模型服务的免费额度已用完，请联系管理员。")
    if not response.is_success:
        raise ProviderFailure("request_rejected", "模型服务拒绝了请求，请管理员核对模型名、鉴权和接口格式。")
    body = response.json()
    if not isinstance(body, dict) or not isinstance(body.get("usage", {}), dict):
        raise ValueError("Invalid response envelope")
    return body


def model_usage(body):
    raw = body.get("usage", {})
    return {
        key: raw[key]
        for key in ("prompt_tokens", "completion_tokens", "total_tokens")
        if isinstance(raw.get(key), int) and not isinstance(raw[key], bool) and raw[key] >= 0
    }


def send_request(client, cfg, payload, remaining):
    endpoint = "/embeddings" if cfg.kind == "embedding" else "/chat/completions"
    headers = {"Authorization": "Bearer " + cfg.api_key} if cfg.api_key else {}
    # Stream with a cap: an upstream cannot force an unbounded response allocation.
    deadline = time.monotonic() + remaining
    with client.stream(
        "POST",
        cfg.base_url + endpoint,
        json={"model": cfg.model, **payload},
        headers=headers,
        timeout=min(cfg.timeout, remaining),
    ) as response:
        chunks, size = [], 0
        for chunk in response.iter_bytes():
            if time.monotonic() > deadline:
                raise ProviderFailure("timeout", "模型响应读取超过任务预算。", True)
            size += len(chunk)
            if size > 4_000_000:
                raise ProviderFailure("invalid_output", "模型响应超出允许大小，已拒绝使用。")
            chunks.append(chunk)
        return httpx.Response(response.status_code, content=b"".join(chunks))


@dataclass(frozen=True)
class ModelRequest:
    payload: dict
    decode: Callable
    validate_sources: Callable | None = None


def decode_response(response, request, row, deadline):
    body = response_body(response)
    if time.monotonic() > deadline:
        raise ProviderFailure("timeout", "模型处理超过时间预算，请稍后重试。", True)
    row.usage = model_usage(body)
    return request.decode(body)


def request_attempts(client, cfg, row, request):
    started = time.monotonic()
    for attempt in range(cfg.retries + 1):
        if request.validate_sources:
            request.validate_sources()
        remaining = cfg.total_budget - (time.monotonic() - started)
        if remaining <= 0:
            raise ProviderFailure("timeout", "模型处理超过时间预算，请稍后重试。", True)
        row.external_calls += 1
        try:
            return decode_response(
                send_request(client, cfg, request.payload, remaining),
                request,
                row,
                started + cfg.total_budget,
            )
        except (ValueError, KeyError, IndexError, TypeError):
            raise ProviderFailure(
                "invalid_output", "模型返回格式或内容校验失败，未写入学习或发布状态。"
            ) from None
        except (httpx.TimeoutException, httpx.NetworkError):
            failure = ProviderFailure("timeout", "无法在时间预算内连接模型服务。", True)
        except ProviderFailure as exc:
            failure = exc
        if not failure.retryable or attempt == cfg.retries:
            raise failure
    raise RuntimeError("Unreachable retry state")


def request_model(context, purpose, cfg, request):
    db, transport = context.db, context.transport
    cfg = effective_config(db, cfg, final=purpose == "final_test_generation")
    deadline = db.info.get("model_deadline")
    if deadline is not None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ProviderFailure("timeout", "任务处理预算已用尽，未开始新的外部调用。")
        cfg = replace(cfg, total_budget=min(cfg.total_budget, remaining))
    if not cfg.configured:
        raise ProviderFailure("not_configured", "模型服务尚未配置，请管理员填写后端服务地址、模型名和密钥。")
    row = reserve_call(context, purpose, cfg, request.payload)
    started = time.monotonic()
    try:
        with httpx.Client(
            timeout=cfg.timeout,
            transport=transport,
            proxy=cfg.proxy if transport is None else None,
            trust_env=False,
            follow_redirects=False,
        ) as client:
            value = request_attempts(client, cfg, row, request)
        row.status = "succeeded"
    except ProviderFailure as exc:
        row.status, row.error_code = "failed", exc.code
        raise
    except httpx.HTTPError:
        row.status, row.error_code = "failed", "network_error"
        raise ProviderFailure("network_error", "模型网络连接失败，已保留失败状态。", True) from None
    finally:
        row.duration_seconds = time.monotonic() - started
        db.commit()
    return value, {
        "call_id": row.id,
        "model": cfg.model,
        "namespace": cfg.namespace,
        "usage": row.usage,
        "external_calls": row.external_calls,
    }


def embed(context, texts, *, validate_sources=None):
    cfg = provider_config("embedding")

    def decode(body):
        data = body["data"]
        if len(data) != len(texts) or sorted(d["index"] for d in data) != list(range(len(texts))):
            raise ValueError()
        vectors = [checked_vector(d["embedding"]) for d in sorted(data, key=lambda d: d["index"])]
        if len({len(v) for v in vectors}) != 1 or (cfg.dimensions and len(vectors[0]) != cfg.dimensions):
            raise ValueError()
        return vectors

    payload = {"input": texts, "encoding_format": "float"}
    return request_model(context, "embedding", cfg, ModelRequest(payload, decode, validate_sources))


def generate(context, prompt, decode, *, validate_sources=None):
    cfg = provider_config("generation", context.db)
    if context.expected_namespace and cfg.namespace != context.expected_namespace:
        raise ProviderFailure("settings_changed", "模型配置已更换，请重新发起任务。")

    def parse(body):
        value = body["choices"][0]["message"]["content"]
        if not isinstance(value, str) or not value.strip():
            raise ValueError()
        if value.strip().startswith("```json") and value.strip().endswith("```"):
            value = value.strip()[7:-3]
        return decode(json.loads(value))

    return request_model(
        context,
        prompt.purpose,
        cfg,
        ModelRequest(
            {
                "messages": [
                    {"role": "system", "content": prompt.system},
                    {"role": "user", "content": json.dumps(prompt.content, ensure_ascii=False)},
                ],
                cfg.token_field: prompt.max_output_tokens,
            },
            parse,
            validate_sources,
        ),
    )
