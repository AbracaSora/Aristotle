"""Model purposes and their time limits. Shared by the API, workers and administration."""

import os
from dataclasses import dataclass, replace

from .db import SystemSetting

INTERACTIVE_TIMEOUT = 30
SYNC_BUDGET = 65
LONG_MAX = 600


class ProviderFailure(Exception):
    def __init__(self, code, message, retryable=False):
        super().__init__(message)
        self.code, self.retryable = code, retryable


@dataclass(frozen=True)
class Policy:
    timeout_field: str
    budget_field: str
    max_timeout: int
    max_budget: int


# Legacy final_* names remain the public keys for long generation.
POLICIES = {
    "interactive": Policy("timeout_seconds", "total_budget_seconds", INTERACTIVE_TIMEOUT, SYNC_BUDGET),
    "long_generation": Policy("final_timeout_seconds", "final_budget_seconds", LONG_MAX, LONG_MAX),
    "agent": Policy("agent_timeout_seconds", "agent_budget_seconds", SYNC_BUDGET, SYNC_BUDGET),
    "embedding": Policy("embedding_timeout_seconds", "embedding_budget_seconds", SYNC_BUDGET, SYNC_BUDGET),
}
PURPOSES = {
    "annotation": "interactive",
    "explanation": "interactive",
    "practice_hint": "interactive",
    "final_test_feedback": "interactive",
    "final_test_generation": "long_generation",
    "practice_generation": "long_generation",
    "learning_report": "long_generation",
    "learning_chat": "agent",
    "embedding": "embedding",
}
JOB_PURPOSES = {"live_annotation": "annotation", "live_explanation": "explanation", "live_index": "embedding"}


def retry_allowed(error):
    # A lost response can represent a billable request. Only explicit rejection is safe.
    return error.code == "rate_limited"


def policy_name(purpose):
    if purpose not in PURPOSES:
        raise ProviderFailure("invalid_config", "模型调用用途未配置，未发送请求。")
    return PURPOSES[purpose]


def defaults(group, cfg, settings):
    if group == "long_generation":
        return (
            float(os.getenv("ARISTOTLE_FINAL_TEST_TIMEOUT", "120")),
            float(os.getenv("ARISTOTLE_FINAL_TEST_BUDGET", "240")),
        )
    return settings.get("timeout_seconds", cfg.timeout), settings.get(
        "total_budget_seconds", cfg.total_budget
    )


def resolve_limits(group, cfg, settings):
    policy = POLICIES[group]
    try:
        timeout, budget = defaults(group, cfg, settings)
        timeout = settings.get(policy.timeout_field, timeout)
        budget = settings.get(policy.budget_field, budget)
        if not 1 <= timeout <= policy.max_timeout or not 1 <= budget <= policy.max_budget:
            raise ValueError
        if group == "long_generation" and timeout > budget:
            raise ValueError
    except (TypeError, ValueError):
        raise ProviderFailure("invalid_config", "模型时限配置无效，请检查单次超时和任务总预算。") from None
    return replace(
        cfg,
        timeout=min(timeout, budget),
        total_budget=budget,
        retries=settings.get("retries", cfg.retries),
        annotation_limit=settings.get("daily_annotation_limit", cfg.annotation_limit),
    )


def effective_config(db, cfg, purpose):
    row = db.get(SystemSetting, "provider")
    settings = row.data if row else {}
    if settings.get("mode") == "disabled":
        raise ProviderFailure("disabled", "管理员已禁用模型调用。")
    return resolve_limits(policy_name(purpose), cfg, settings)


def policy_view(group, cfg, settings):
    policy = POLICIES[group]
    resolved = resolve_limits(group, cfg, settings)
    return {
        "timeout_seconds": resolved.timeout,
        "total_budget_seconds": resolved.total_budget,
        "timeout_field": policy.timeout_field,
        "budget_field": policy.budget_field,
        "max_timeout": policy.max_timeout,
        "max_budget": policy.max_budget,
    }
