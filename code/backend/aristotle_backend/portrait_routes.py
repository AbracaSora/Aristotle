"""Student-only portrait reads never recompute or invoke external models."""

from uuid import UUID

from fastapi import Depends
from pydantic import BaseModel, ConfigDict

from .api_access import student_session
from .learning_portrait import generate_portrait, latest_portrait
from .portrait_schemas import PortraitResponse


class PortraitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID


def install_portrait_routes(app):
    @app.get("/api/v1/me/learning-portrait", response_model=PortraitResponse, tags=["学习记录"])
    def latest(ctx=Depends(student_session)):
        return {"portrait": latest_portrait(ctx.db, ctx.user.id)}

    @app.post("/api/v1/me/learning-portrait", response_model=PortraitResponse, tags=["学习记录"])
    def generate(body: PortraitRequest, ctx=Depends(student_session)):
        return {
            "portrait": generate_portrait(
                ctx.db, ctx.user.id, str(body.request_id), ctx.request.app.state.clock()
            )
        }
