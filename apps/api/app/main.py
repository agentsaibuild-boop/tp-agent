from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import structlog

from app.database import init_db
from app.routers import projects, files, outline, schedule, drafting, export, chat, legislation, jobs, auth

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    logger.info("tp_agent_api_started", version="1.3.0")
    yield


app = FastAPI(
    title="TP Agent API",
    description="AI агент за съставяне на Технически предложения",
    version="1.3.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://web:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(files.router)
app.include_router(outline.router)
app.include_router(schedule.router)
app.include_router(drafting.router)
app.include_router(export.router)
app.include_router(chat.router)
app.include_router(legislation.router)
app.include_router(jobs.router)


@app.get("/health")
async def health():
    return {"status": "ok", "version": "1.3.0", "schema_version": "v1.3"}
