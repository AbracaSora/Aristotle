"""Same-origin deployment of the built Vue client and the existing API."""

from fastapi.staticfiles import StaticFiles

from .app import create_app as create_api
from .config import PROJECT_ROOT


def create_app():
    dist = PROJECT_ROOT / "code/frontend/dist"
    if not (dist / "index.html").is_file():
        raise RuntimeError("构建产物不存在，请先在 code/frontend 执行 npm run build")
    app = create_api(demo_home=False)
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return app
