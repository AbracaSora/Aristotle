"""Bounded model inputs and rechecked student authorization for record features."""

import json

from .db import User
from .providers import ProviderFailure


def check_size(content):
    if len(json.dumps(content, ensure_ascii=False)) > 200000:
        raise ProviderFailure("scope_too_large", "完整学习时序超过单次模型范围；未截断历史")


def authorize(db, user_id):
    user = db.get(User, user_id, populate_existing=True)
    if user is None or user.role != "student":
        raise ProviderFailure("forbidden", "学生权限已变化，请重新登录")
