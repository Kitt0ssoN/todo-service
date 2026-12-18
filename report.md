# Отчёт по лабораторной работе «Разработка микросервиса»

**Выполнил:** Сидоренко Егор, группа 8К33
**Преподаватель:** Коровкин
**Тема:** сервис управления задачами (todo)
**Репозиторий:** <https://github.com/Kitt0ssoN/todo-service> (публичный)

## 1. Цель работы

Разработать микросервис с REST API (не менее 4 запросов) и реляционной базой данных, упаковать его в Docker (multi-stage сборка, запуск через docker-compose), разместить в публичном GitHub-репозитории, развернуть на виртуальной машине в VK Cloud, проверить работу API в Postman и реализовать обработку ошибок.

## 2. Стек и архитектура

- Python 3.12, FastAPI, Uvicorn
- SQLAlchemy 2.0, psycopg 3, Pydantic
- PostgreSQL 16
- Docker (multi-stage Dockerfile), docker-compose

Сервис состоит из двух контейнеров:

- `todo-api` — FastAPI-приложение (порт 8000, Swagger: `/docs`);
- `todo-db` — PostgreSQL 16 с volume `pgdata` и скриптом инициализации `db/init.sql`.

API обращается к БД по внутренней сети Docker: `postgresql+psycopg://todo:todo@db:5432/todo`. Запуск API выполняется только после успешной проверки готовности БД (`depends_on` + healthcheck).

Структура репозитория:

```
todo-service/
├── app/
│   ├── config.py      # настройки из переменных окружения
│   ├── database.py    # подключение к БД, сессии
│   ├── errors.py      # обработчики ошибок
│   ├── main.py        # эндпоинты REST API
│   ├── models.py      # модель SQLAlchemy
│   └── schemas.py     # Pydantic-схемы запросов/ответов
├── db/init.sql        # создание таблицы tasks и начальные данные
├── postman/           # коллекция и окружение Postman
├── scripts/smoke-test.py
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

## 3. База данных

Таблица `tasks` создаётся в `db/init.sql` при первой инициализации контейнера PostgreSQL:

```sql
CREATE TABLE IF NOT EXISTS tasks (
    id          SERIAL PRIMARY KEY,
    title       VARCHAR(200) NOT NULL,
    description TEXT,
    status      VARCHAR(20)  NOT NULL DEFAULT 'todo'
                CHECK (status IN ('todo', 'in_progress', 'done')),
    priority    INTEGER      NOT NULL DEFAULT 3
                CHECK (priority BETWEEN 1 AND 5),
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);
```

| Поле | Тип | Ограничения |
|------|-----|-------------|
| `id` | SERIAL | первичный ключ |
| `title` | VARCHAR(200) | NOT NULL |
| `description` | TEXT | может быть NULL |
| `status` | VARCHAR(20) | NOT NULL, по умолчанию `todo`, CHECK: `todo`, `in_progress`, `done` |
| `priority` | INTEGER | NOT NULL, по умолчанию 3, CHECK: от 1 до 5 |
| `created_at` | TIMESTAMPTZ | NOT NULL, по умолчанию `now()` |
| `updated_at` | TIMESTAMPTZ | NOT NULL, обновляется при изменении записи |

После создания таблицы в неё добавляются 3 тестовые задачи. Те же ограничения продублированы в Pydantic-схемах (`app/schemas.py`), поэтому некорректные данные отсекаются ещё до запроса в БД.

## 4. REST API

| Метод | Путь | Назначение | Успешный ответ |
|-------|------|------------|----------------|
| GET | `/health` | проверка сервиса и соединения с БД | 200 `{"status":"ok","database":"ok"}` |
| GET | `/tasks` | список задач (фильтры и пагинация) | 200 |
| POST | `/tasks` | создание задачи | 201 |
| GET | `/tasks/{id}` | задача по id | 200 |
| PUT | `/tasks/{id}` | полное обновление | 200 |
| PATCH | `/tasks/{id}` | частичное обновление | 200 |
| DELETE | `/tasks/{id}` | удаление задачи | 204 |

Параметры `GET /tasks`: `status` (`todo`, `in_progress`, `done`), `priority` (1–5), `limit` (1–100, по умолчанию 20), `offset` (по умолчанию 0). Ответ:

```json
{"items": [...], "total": 3, "limit": 20, "offset": 0}
```

Поля задачи: `id`, `title` (1–200 символов), `description` (до 2000 символов), `status`, `priority` (1–5), `created_at`, `updated_at`. Для `PUT` передаются все поля, для `PATCH` — только изменяемые.

Примеры запросов:

```bash
curl -X POST http://localhost:8000/tasks \
  -H "Content-Type: application/json" \
  -d '{"title":"Проверить API","priority":4}'

curl "http://localhost:8000/tasks?status=todo&limit=10"
```

## 5. Обработка ошибок

Все ошибки возвращаются в едином формате: `{"error": "...", "message": "...", "details": [...]}`. Обработчики зарегистрированы в `app/errors.py`.

| Код | Код ошибки (`error`) | Когда возникает |
|-----|----------------------|-----------------|
| 400 | `empty_patch` | PATCH-запрос без полей |
| 404 | `task_not_found` | задача с указанным id не найдена |
| 422 | `validation_error` | не прошла валидация данных (есть `details`) |
| 500 | `database_error` | ошибка при работе с БД |
| 500 | `internal_error` | непредвиденная ошибка |
| 503 | — | `/health`: БД недоступна (`{"status":"error","database":"unavailable"}`) |

Примеры ответов:

```text
404: {"error":"task_not_found","message":"Задача с id=999999 не найдена"}

422: {"error":"validation_error","message":"Некорректные данные запроса",
      "details":[{"field":"priority","message":"Input should be less than or equal to 5"}]}

400: {"error":"empty_patch","message":"Не передано ни одного поля для обновления"}

500: {"error":"database_error","message":"Ошибка при работе с базой данных"}
```

Дополнительно в `app/main.py` подключён middleware, которое пишет в лог каждый запрос (метод, путь, код ответа, время выполнения).

## 6. Docker

`Dockerfile` — multi-stage: на первой стадии зависимости ставятся в виртуальное окружение `/opt/venv`, на второй в чистый `python:3.12-slim` копируется только это окружение и код приложения. Контейнер запускается от непривилегированного пользователя `app`.

```dockerfile
# ---- Стадия 1: сборка зависимостей ----
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install -r requirements.txt

# ---- Стадия 2: минимальный runtime-образ ----
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

RUN groupadd --system app && useradd --system --gid app app

COPY --from=builder /opt/venv /opt/venv

WORKDIR /app
COPY app ./app

USER app
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

`docker-compose.yml`:

```yaml
services:
  db:
    image: postgres:16-alpine
    container_name: todo-db
    environment:
      POSTGRES_DB: todo
      POSTGRES_USER: todo
      POSTGRES_PASSWORD: todo
    volumes:
      - pgdata:/var/lib/postgresql/data
      - ./db/init.sql:/docker-entrypoint-initdb.d/init.sql:ro
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U todo -d todo"]
      interval: 5s
      timeout: 3s
      retries: 10
    restart: unless-stopped

  api:
    build:
      context: .
      target: runtime
    container_name: todo-api
    environment:
      DATABASE_URL: postgresql+psycopg://todo:todo@db:5432/todo
      LOG_LEVEL: INFO
    ports:
      - "8000:8000"
    depends_on:
      db:
        condition: service_healthy
    restart: unless-stopped

volumes:
  pgdata:
```

## 7. Развёртывание на виртуальной машине

Виртуальная машина в VK Cloud: Ubuntu 24.04, публичный IP `213.219.215.232`. В firewall открыт входящий TCP-порт 8000.

```bash
sudo apt update
sudo apt install -y docker.io docker-compose-v2 git
git clone https://github.com/Kitt0ssoN/todo-service.git
cd todo-service
sudo docker compose up -d --build
sudo docker compose ps
```

После сборки контейнеры `todo-db` и `todo-api` переходят в состояние `healthy`, порт проброшен как `0.0.0.0:8000->8000/tcp`. Фактический вывод команд на ВМ:

```text
$ sudo docker compose ps --format "table {{.Name}}\t{{.Status}}\t{{.Ports}}"
NAME      STATUS                    PORTS
todo-api  Up 52 minutes (healthy)   0.0.0.0:8000->8000/tcp, [::]:8000->8000/tcp
todo-db   Up 53 minutes (healthy)   5432/tcp

$ curl -s http://127.0.0.1:8000/health
{"status":"ok","database":"ok"}

$ sudo docker images --format "table {{.Repository}}:{{.Tag}}\t{{.Size}}"
REPOSITORY:TAG                                         SIZE
todo-service-main-api:latest                           309MB
postgres:16-alpine                                     435MB
dockerhub.timeweb.cloud/library/postgres:16-alpine     435MB
python:3.12-slim                                       179MB
dockerhub.timeweb.cloud/library/python:3.12-slim       179MB
```

> Примечание: в использованной ВМ официальные зеркала Docker Hub и зеркала пакетов Ubuntu были недоступны. Поэтому APT был переключён на `mirror.yandex.ru`, а образы `postgres:16-alpine` и `python:3.12-slim` загружены через зеркало `dockerhub.timeweb.cloud` и перетегированы локально:
>
> ```bash
> for img in postgres:16-alpine python:3.12-slim; do
>   sudo docker pull dockerhub.timeweb.cloud/library/$img
>   sudo docker tag dockerhub.timeweb.cloud/library/$img $img
> done
> ```
>
> После этого `docker compose up -d --build` работает без изменений. На машине с обычным доступом к Docker Hub эти шаги не нужны.

## 8. Проверка работы

### 8.1. Smoke-тест

На ВМ выполнен `python3 scripts/smoke-test.py` (стандартная библиотека Python, 12 проверок):

```
$ python3 scripts/smoke-test.py
[PASS] GET /health -> 200
[PASS] GET /tasks -> 200, items array
[PASS] POST /tasks -> 201
[PASS] GET /tasks/{id} -> 200
[PASS] PUT /tasks/{id} -> 200
[PASS] PATCH /tasks/{id} -> 200
[PASS] PATCH /tasks/{id} empty -> 400
[PASS] DELETE /tasks/{id} -> 204
[PASS] GET удалённой -> 404 task_not_found
[PASS] GET /tasks/999999 -> 404
[PASS] POST invalid -> 422 details
[PASS] GET /tasks?status=done -> 200

ИТОГ: passed=12, failed=0
```

Проверены: `GET /health`, `GET /tasks`, `POST /tasks` (201), `GET /tasks/{id}`, `PUT`, `PATCH`, пустой `PATCH` (400), `DELETE` (204), получение удалённой задачи (404), `GET /tasks/999999` (404), невалидный `POST` (422), фильтр `status=done`.

### 8.2. Postman

Коллекция `postman/todo-service.postman-collection.json` (10 запросов с тестами) и окружение `postman/local.postman-environment.json` (`baseUrl = http://127.0.0.1:8000`). Коллекцию можно импортировать в Postman или прогнать через Newman:

```bash
newman run postman/todo-service.postman-collection.json \
  -e postman/local.postman-environment.json
```

Результат прогона на ВМ (Newman 6.2.3):

| Запрос | Метод |
|--------|-------|
| 01. Health | GET `/health` |
| 02. Создать задачу | POST `/tasks` |
| 03. Список задач | GET `/tasks?limit=10&offset=0` |
| 04. Фильтр по статусу | GET `/tasks?status=done` |
| 05. Получить задачу по id | GET `/tasks/{id}` |
| 06. Полное обновление | PUT `/tasks/{id}` |
| 07. Частичное обновление | PATCH `/tasks/{id}` |
| 08. Удалить задачу | DELETE `/tasks/{id}` |
| 09. Ошибка 404 | GET `/tasks/{id}` |
| 10. Ошибка 422 | POST `/tasks` (некорректные данные) |

| Показатель | Значение |
|------------|----------|
| Запросов | 10 |
| Проверок (assertions) | 17 |
| Ошибок | 0 |
| Длительность | 670 мс |
| Среднее время ответа | 22 мс (мин. 9 мс, макс. 51 мс) |

Вывод прогона на ВМ (Newman 6.2.3, `--reporter-cli-no-banner --reporter-cli-no-assertions`):

```text
Todo Service (LR Microservice)

→ 01. Health
  GET http://127.0.0.1:8000/health [200 OK, 156B, 51ms]

→ 02. Создать задачу
  POST http://127.0.0.1:8000/tasks [201 Created, 341B, 26ms]

→ 03. Список задач
  GET http://127.0.0.1:8000/tasks?limit=10&offset=0 [200 OK, 1.05kB, 12ms]

→ 04. Фильтр по статусу
  GET http://127.0.0.1:8000/tasks?status=done [200 OK, 376B, 12ms]

→ 05. Получить задачу по id
  GET http://127.0.0.1:8000/tasks/7 [200 OK, 336B, 9ms]

→ 06. Полное обновление (PUT)
  PUT http://127.0.0.1:8000/tasks/7 [200 OK, 360B, 27ms]

→ 07. Частичное обновление (PATCH)
  PATCH http://127.0.0.1:8000/tasks/7 [200 OK, 360B, 23ms]

→ 08. Удалить задачу
  DELETE http://127.0.0.1:8000/tasks/7 [204 No Content, 81B, 27ms]

→ 09. Ошибка: задача не найдена (404)
  GET http://127.0.0.1:8000/tasks/7 [404 Not Found, 211B, 19ms]

→ 10. Ошибка: некорректные данные (422)
  POST http://127.0.0.1:8000/tasks [422 Unprocessable Entity, 471B, 19ms]

┌──────────────────────────┬──────────┬──────────┐
│                          │ executed │  failed  │
├──────────────────────────┼──────────┼──────────┤
│ iterations               │        1 │        0 │
├──────────────────────────┼──────────┼──────────┤
│ requests                 │       10 │        0 │
├──────────────────────────┼──────────┼──────────┤
│ test-scripts             │       10 │        0 │
├──────────────────────────┼──────────┼──────────┤
│ prerequest-scripts       │        0 │        0 │
├──────────────────────────┼──────────┼──────────┤
│ assertions               │       17 │        0 │
└──────────────────────────┴──────────┴──────────┘

total run duration: 670ms
total data received: 2.5kB (approx)
average response time: 22ms [min: 9ms, max: 51ms, s.d.: 11ms]
```

### 8.3. Внешняя доступность

Через сервис Check-Host с узлов в разных странах отправлен запрос `http://213.219.215.232:8000/health`: узлы `jp1` (Япония) и `tr1` (Турция) получили `HTTP 200 OK` (0.39 с и 0.16 с). Узлы `pl2`, `ru1`, `vn1` вернули `Connection timed out` — ограничение маршрутизации на стороне этих узлов; сервис доступен из внешней сети.

### 8.4. Репозиторий на GitHub

Проект опубликован в публичном репозитории <https://github.com/Kitt0ssoN/todo-service> (ветка `main`), в репозитории лежат код, `Dockerfile`, `docker-compose.yml`, Postman-коллекция, скрипт проверки и этот отчёт:

![Репозиторий todo-service на GitHub](docs/screenshots/06-github-repo.png)

## 9. Вывод

В ходе лабораторной работы разработан микросервис управления задачами на Python (FastAPI) с базой данных PostgreSQL, упакованный в Docker-образ multi-stage сборкой и запускаемый через docker-compose. Реализовано 7 REST-эндпоинтов (CRUD, фильтрация, пагинация, health-check) и единая обработка ошибок (400, 404, 422, 500, 503). Проект размещён в публичном репозитории GitHub, развёрнут на виртуальной машине в VK Cloud. Проверка на ВМ прошла успешно: smoke-тест — 12 из 12, Postman-коллекция (Newman) — 10 запросов, 17 проверок, 0 ошибок.

**Сидоренко Егор, 8К33**
