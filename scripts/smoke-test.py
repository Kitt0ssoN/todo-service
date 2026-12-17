"""Дымовой тест REST API Todo Service (только стандартная библиотека).

Запуск:  python3 scripts/smoke_test.py
Требует запущенный сервис на http://127.0.0.1:8000 (docker compose up -d).
"""

import json
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"
passed = 0
failed = 0


def request(method, path, payload=None):
    url = BASE + path
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            body = json.loads(raw) if raw else None
        except ValueError:
            body = raw.decode("utf-8", "replace")
        return exc.code, body


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"[PASS] {name}")
    else:
        failed += 1
        print(f"[FAIL] {name} :: {detail}")


def main():
    status, body = request("GET", "/health")
    check("GET /health -> 200", status == 200 and body.get("status") == "ok", f"{status} {body}")

    status, body = request("GET", "/tasks")
    check("GET /tasks -> 200, items array", status == 200 and isinstance(body.get("items"), list), f"{status}")

    status, body = request(
        "POST",
        "/tasks",
        {"title": "Проверка API", "description": "smoke test", "status": "todo", "priority": 5},
    )
    task_id = body.get("id") if isinstance(body, dict) else None
    check("POST /tasks -> 201", status == 201 and task_id is not None, f"{status} {body}")

    if task_id is not None:
        status, body = request("GET", f"/tasks/{task_id}")
        check("GET /tasks/{id} -> 200", status == 200 and body.get("id") == task_id, f"{status}")

        status, body = request(
            "PUT",
            f"/tasks/{task_id}",
            {"title": "Обновлено полностью", "description": "PUT", "status": "done", "priority": 4},
        )
        check("PUT /tasks/{id} -> 200", status == 200 and body.get("status") == "done", f"{status}")

        status, body = request("PATCH", f"/tasks/{task_id}", {"priority": 2})
        check("PATCH /tasks/{id} -> 200", status == 200 and body.get("priority") == 2, f"{status} {body}")

        status, body = request("PATCH", f"/tasks/{task_id}", {})
        check("PATCH /tasks/{id} empty -> 400", status == 400 and body.get("error") == "empty_patch", f"{status} {body}")

        status, body = request("DELETE", f"/tasks/{task_id}")
        check("DELETE /tasks/{id} -> 204", status == 204, f"{status}")

        status, body = request("GET", f"/tasks/{task_id}")
        check("GET удалённой -> 404 task_not_found", status == 404 and body.get("error") == "task_not_found", f"{status} {body}")

    status, body = request("GET", "/tasks/999999")
    check("GET /tasks/999999 -> 404", status == 404 and body.get("error") == "task_not_found", f"{status}")

    status, body = request("POST", "/tasks", {"title": "", "status": "unknown", "priority": 99})
    check("POST invalid -> 422 details", status == 422 and isinstance(body.get("details"), list), f"{status} {body}")

    status, body = request("GET", "/tasks?status=done&limit=10")
    check("GET /tasks?status=done -> 200", status == 200 and isinstance(body.get("items"), list), f"{status}")

    print(f"\nИТОГ: passed={passed}, failed={failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
