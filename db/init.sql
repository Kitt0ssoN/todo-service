-- Схема БД создаётся при первой инициализации контейнера PostgreSQL.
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

INSERT INTO tasks (title, description, status, priority)
VALUES
    ('Подготовить отчёт по ЛР', 'Оформить отчёт в Markdown', 'in_progress', 5),
    ('Собрать Docker-образ', 'Multi-stage сборка сервиса', 'todo', 4),
    ('Импортировать Postman-коллекцию', NULL, 'done', 2)
ON CONFLICT DO NOTHING;
