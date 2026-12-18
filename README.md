# Todo Service — микросервис управления задачами

Лабораторная работа: микросервис с RESTful API, PostgreSQL и Docker.

## Стек

- Python 3.12, FastAPI, SQLAlchemy 2.0
- PostgreSQL 16
- Docker, docker-compose (multi-stage сборка)

## Запуск

```bash
git clone https://github.com/Kitt0ssoN/todo-service.git
cd todo-service
docker compose up --build -d
```

Сервис: `http://localhost:8000`, Swagger: `http://localhost:8000/docs`.
Отчёт по лабораторной работе: [report.md](report.md).

## API

| Метод  | Путь          | Описание                    |
|--------|---------------|-----------------------------|
| GET    | /health       | Проверка сервиса и БД       |
| GET    | /tasks        | Список задач (фильтры, пагинация) |
| GET    | /tasks/{id}   | Задача по id                |
| POST   | /tasks        | Создание задачи             |
| PUT    | /tasks/{id}   | Полное обновление           |
| PATCH  | /tasks/{id}   | Частичное обновление        |
| DELETE | /tasks/{id}   | Удаление задачи             |

Фильтры списка: `status` (`todo`, `in_progress`, `done`), `priority` (1–5), `limit`, `offset`.

## Примеры

```bash
curl -X POST http://localhost:8000/tasks \
  -H "Content-Type: application/json" \
  -d '{"title":"Проверить API","priority":4}'

curl "http://localhost:8000/tasks?status=todo&limit=10"
```

## Ошибки

| Код | Когда                                   |
|-----|-----------------------------------------|
| 404 | задача не найдена                       |
| 422 | некорректные данные (валидация)         |
| 400 | пустой PATCH-запрос                     |
| 500 | ошибка БД / непредвиденная ошибка       |

Формат: `{"error": "...", "message": "...", "details": [...]}`.

## Проверка в Postman

Импортировать `postman/todo-service.postman-collection.json`, переменная `baseUrl`
по умолчанию `http://localhost:8000`. Коллекция содержит 10 запросов с тестами,
включая проверки ошибок 404 и 422.

Также коллекцию и окружение `postman/local.postman-environment.json` можно
прогнать из консоли через Newman:

```bash
newman run postman/todo-service.postman-collection.json \
  -e postman/local.postman-environment.json
```

## Дымовой тест

```bash
python3 scripts/smoke-test.py
```
