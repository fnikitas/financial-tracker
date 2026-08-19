"""Точка входа FastAPI-приложения."""

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app import __version__
from app.api.routes import router
from app.api.schemas import HealthResponse
from app.config import configure_logging
from app.database.database import SessionLocal, engine, init_db


logger = logging.getLogger(__name__)


def create_app(
    session_factory: sessionmaker = SessionLocal,
    database_engine: Optional[Engine] = engine,
) -> FastAPI:
    """Создать API; параметры позволяют изолировать базу данных в тестах."""

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        configure_logging()
        if database_engine is not None:
            init_db(database_engine)
        logger.info("REST API финансового трекера запущен")
        yield
        logger.info("REST API финансового трекера остановлен")

    application = FastAPI(
        title="Финансовый трекер",
        description="Учебный REST API для простого учёта личных финансов.",
        version=__version__,
        lifespan=lifespan,
    )
    application.state.session_factory = session_factory
    application.include_router(router)

    @application.get(
        "/",
        response_class=HTMLResponse,
        include_in_schema=False,
    )
    def root() -> HTMLResponse:
        return HTMLResponse(
            content="""
<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Финансовый трекер</title>
  <style>
    :root { color-scheme: light; font-family: Inter, system-ui, sans-serif; }
    body { margin: 0; min-height: 100vh; display: grid; place-items: center;
           background: linear-gradient(135deg, #eef7f2, #eef3ff); color: #18312a; }
    main { width: min(560px, calc(100% - 48px)); padding: 42px;
           border-radius: 24px; background: rgba(255,255,255,.94);
           box-shadow: 0 20px 55px rgba(26, 62, 51, .14); }
    h1 { margin: 0 0 12px; font-size: clamp(2rem, 6vw, 3rem); }
    p { color: #52645f; line-height: 1.6; }
    nav { display: flex; gap: 12px; flex-wrap: wrap; margin-top: 26px; }
    a { padding: 11px 16px; border-radius: 12px; text-decoration: none;
        color: white; background: #236b55; font-weight: 650; }
    a.secondary { color: #236b55; background: #e6f3ed; }
    .status { display: inline-flex; align-items: center; gap: 8px; font-weight: 650; }
    .dot { width: 10px; height: 10px; border-radius: 50%; background: #2fb176; }
  </style>
</head>
<body>
  <main>
    <div class="status"><span class="dot"></span>Сервис успешно запущен</div>
    <h1>Финансовый трекер</h1>
    <p>Простой учебный сервис для учёта доходов и расходов через Telegram и REST API.</p>
    <nav>
      <a href="/docs">Открыть REST API</a>
      <a class="secondary" href="/health">Проверить состояние</a>
    </nav>
  </main>
</body>
</html>
            """.strip()
        )

    @application.get(
        "/health",
        response_model=HealthResponse,
        tags=["Служебные"],
        summary="Проверить состояние сервиса",
    )
    def health() -> HealthResponse:
        return HealthResponse(status="ok", service="financial-tracker")

    return application


app = create_app()


def main() -> None:
    """Запустить API с адресом и портом из переменных окружения."""

    import uvicorn

    from app.config import get_settings

    settings = get_settings()
    uvicorn.run(
        app,
        host=settings.api_host,
        port=settings.api_port,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
