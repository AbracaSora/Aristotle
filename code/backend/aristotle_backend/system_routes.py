from uuid import uuid4

from fastapi import Depends, Request
from sqlalchemy import select

from .api_access import administrator_session
from .db import (
    LoginSession,
    SystemSetting,
    User,
)
from .flow_schemas import (
    ProviderSettings,
    RoleChange,
)
from .flow_support import provider_settings
from .model_policy import POLICIES, policy_view, resolve_limits
from .model_selection import generation_options
from .providers import ProviderFailure, provider_config
from .workflow import (
    reject,
)


def raw_settings(db):
    row = db.get(SystemSetting, "provider")
    return row.data if row else {}


def active_limits(db, group="interactive"):
    settings = raw_settings(db)
    if settings.get("mode") == "disabled":
        return None
    try:
        config = resolve_limits(group, provider_config("generation"), settings)
    except ProviderFailure:
        return None
    return {
        "timeout_seconds": config.timeout,
        "retries": config.retries,
        "total_budget_seconds": config.total_budget,
        "daily_annotation_limit": config.annotation_limit,
    }


def policies(settings):
    cfg = provider_config("generation")
    return {name: policy_view(name, cfg, settings) for name in POLICIES}


def configuration(db):
    try:
        cfg = provider_config("generation", db)
        generation = {"model": cfg.model, "configured": cfg.configured}
    except ProviderFailure:
        generation = {
            "model": None,
            "configured": False,
            "error": "生成模型配置无效，请重新选择或检查服务端配置",
        }
    limits = active_limits(db)
    try:
        groups = policies(raw_settings(db))
    except ProviderFailure:
        groups = {}
    return {
        "settings": {**provider_settings(db), **(limits or {})},
        "implementation": "runtime-config",
        "real_provider": "openai-compatible",
        "generation": {**generation, "models": generation_options()},
        "active_limits": limits,
        "final_test_limits": active_limits(db, "long_generation"),
        "policy_limits": groups,
    }


def merged_settings(db, body):
    current = {**provider_settings(db), **(active_limits(db) or {})}
    data = {**current, **body.model_dump(exclude_unset=True), "revision": str(uuid4())}
    if body.generation_model and body.generation_model not in generation_options():
        reject(422, "请选择后端已开放的生成模型")
    data = {k: v for k, v in data.items() if v is not None}
    if data["mode"] != "disabled":
        validate_settings(data)
    return data


def validate_settings(data):
    try:
        policies(data)
    except ProviderFailure as exc:
        reject(422, str(exc))
    for policy in POLICIES.values():
        timeout, budget = data.get(policy.timeout_field), data.get(policy.budget_field)
        if timeout and budget and timeout > budget:
            reject(422, "单次超时不得超过任务总预算")


def install(app, dependencies, services):
    get_db = dependencies.get_db
    administrator = dependencies.administrator
    state_of, graph_of, task_view, owned, audit_record = services

    @app.get("/api/v1/admin/provider-settings", tags=["系统管理"])
    def get_settings(user=Depends(administrator), db=Depends(get_db)):
        return configuration(db)

    @app.patch("/api/v1/admin/provider-settings", tags=["系统管理"])
    def set_settings(
        body: ProviderSettings, request: Request, user=Depends(administrator), db=Depends(get_db)
    ):
        row = db.get(SystemSetting, "provider", with_for_update=True)
        data = merged_settings(db, body)
        if row:
            row.data = data
        else:
            db.add(SystemSetting(key="provider", data=data))
        db.add(audit_record(user, "provider_config_changed", data["revision"], request.app.state.clock()))
        db.commit()
        return configuration(db)

    @app.post("/api/v1/admin/providers/live", tags=["系统管理"])
    def live_provider_status(user=Depends(administrator), db=Depends(get_db)):
        cfg = provider_config("generation", db)
        if not cfg.configured:
            reject(501, "真实模型尚未配置，请在后端环境变量中填写地址、模型名和密钥")
        return {
            "implementation": "openai-compatible",
            "model": cfg.model,
            "configured": True,
            "notice": "配置已就绪；此接口不发起付费调用，标注需显式建立任务。",
        }

    @app.get("/api/v1/admin/users", tags=["系统管理"])
    def users(user=Depends(administrator), db=Depends(get_db)):
        return {
            "items": [{"id": u.id, "username": u.username, "role": u.role} for u in db.scalars(select(User))]
        }

    @app.patch("/api/v1/admin/users/{user_id}/role", tags=["系统管理"])
    def change_role(user_id: str, body: RoleChange, ctx=Depends(administrator_session)):
        row = ctx.db.get(User, user_id)
        if not row:
            reject(404, "用户不存在")
        if row.id == ctx.user.id:
            reject(409, "原型中不允许修改当前管理员自身角色")
        row.role = body.role
        for session in ctx.db.scalars(select(LoginSession).where(LoginSession.user_id == row.id)):
            ctx.db.delete(session)
        ctx.db.add(
            audit_record(ctx.user, "role_changed", row.id + ":" + body.role, ctx.request.app.state.clock())
        )
        ctx.db.commit()
        return {"id": row.id, "role": row.role, "sessions_revoked": True}
