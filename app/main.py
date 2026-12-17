import logging
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Query, Request, Response, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .config import settings
from .database import Base, engine, get_db
from .errors import TaskNotFound, register_exception_handlers
from .models import Task
from .schemas import TaskCreate, TaskOut, TaskReplace, TaskStatus, TaskUpdate

logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("todo")


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    logger.info("service started")
    yield
    logger.info("service stopped")


app = FastAPI(
    title="Todo Service",
    version="1.0.0",
    description="Микросервис управления задачами (лабораторная работа).",
    lifespan=lifespan,
)
register_exception_handlers(app)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - started) * 1000
    logger.info(
        "%s %s -> %s (%.1f ms)",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response


@app.get("/health", tags=["service"])
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("health check failed")
        return Response(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content='{"status":"error","database":"unavailable"}',
            media_type="application/json",
        )
    return {"status": "ok", "database": "ok"}


@app.get("/tasks", response_model=dict, tags=["tasks"])
def list_tasks(
    db: Session = Depends(get_db),
    task_status: TaskStatus | None = Query(default=None, alias="status"),
    priority: int | None = Query(default=None, ge=1, le=5),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    filters = []
    if task_status is not None:
        filters.append(Task.status == task_status)
    if priority is not None:
        filters.append(Task.priority == priority)

    total = db.scalar(select(func.count()).select_from(Task).where(*filters))
    tasks = db.scalars(
        select(Task).where(*filters).order_by(Task.id).limit(limit).offset(offset)
    ).all()

    return {
        "items": [TaskOut.model_validate(task) for task in tasks],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@app.get("/tasks/{task_id}", response_model=TaskOut, tags=["tasks"])
def get_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if task is None:
        raise TaskNotFound(task_id)
    return task


@app.post("/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED, tags=["tasks"])
def create_task(payload: TaskCreate, db: Session = Depends(get_db)):
    task = Task(**payload.model_dump())
    db.add(task)
    db.commit()
    db.refresh(task)
    logger.info("task created: id=%s", task.id)
    return task


@app.put("/tasks/{task_id}", response_model=TaskOut, tags=["tasks"])
def replace_task(task_id: int, payload: TaskReplace, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if task is None:
        raise TaskNotFound(task_id)

    for field, value in payload.model_dump().items():
        setattr(task, field, value)

    db.commit()
    db.refresh(task)
    logger.info("task replaced: id=%s", task.id)
    return task


@app.patch("/tasks/{task_id}", response_model=TaskOut, tags=["tasks"])
def update_task(task_id: int, payload: TaskUpdate, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if task is None:
        raise TaskNotFound(task_id)

    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        return Response(
            status_code=status.HTTP_400_BAD_REQUEST,
            content='{"error":"empty_patch","message":"Не передано ни одного поля для обновления"}',
            media_type="application/json",
        )

    for field, value in changes.items():
        setattr(task, field, value)

    db.commit()
    db.refresh(task)
    logger.info("task updated: id=%s fields=%s", task.id, list(changes))
    return task


@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["tasks"])
def delete_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if task is None:
        raise TaskNotFound(task_id)

    db.delete(task)
    db.commit()
    logger.info("task deleted: id=%s", task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
