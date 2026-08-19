# Матрица трассируемости

Матрица связывает требования с целевыми файлами реализации и автоматическими
проверками. Указанные пути должны существовать в итоговом репозитории; после изменения
структуры их необходимо актуализировать, а не оставлять условные ссылки.

## Функциональные требования

| Требование | Реализация | Основная проверка |
|---|---|---|
| FR-01 — Telegram ID | `app/bot/handlers.py`, `app/repositories/transaction_repository.py`, `app/database/models.py` | `tests/test_repository.py`, сценарий повторного `/start` |
| FR-02 — автоматическое создание пользователя | `app/bot/handlers.py`, `app/repositories/transaction_repository.py` | `tests/test_repository.py` |
| FR-03 — доход | `app/constants.py`, `app/bot/parser.py`, `app/bot/handlers.py`, `app/services/finance_service.py` | `tests/test_parser.py`, `tests/test_finance_service.py`, `tests/test_bot_integration.py` |
| FR-04 — расход | `app/constants.py`, `app/bot/parser.py`, `app/bot/handlers.py`, `app/services/finance_service.py` | `tests/test_parser.py`, `tests/test_finance_service.py`, `tests/test_bot_integration.py` |
| FR-05 — реляционная БД | `app/database/database.py`, `app/database/models.py` | `tests/test_repository.py` |
| FR-06 — CRUD | `app/repositories/transaction_repository.py`, `app/services/finance_service.py`, `app/api/routes.py`, `app/api/schemas.py` | `tests/test_repository.py`, `tests/test_api.py` |
| FR-07 — баланс | `app/services/finance_service.py`, `app/bot/handlers.py`, `app/api/routes.py` | `tests/test_finance_service.py`, `tests/test_api.py` |
| FR-08 — месячная статистика | `app/services/finance_service.py`, `app/bot/handlers.py`, `app/api/routes.py` | `tests/test_finance_service.py`, `tests/test_api.py` |
| FR-09 — CSV | `app/services/export_service.py`, `app/bot/handlers.py` | `tests/test_export.py` |
| FR-10 — REST API | `app/api/main.py`, `app/api/routes.py`, `app/api/schemas.py` | `tests/test_api.py` |
| FR-11 — browser-visible status page | `app/api/main.py` | `tests/test_api.py` (`GET /`) |

## Нефункциональные требования

| Требование | Реализация или артефакт | Проверка |
|---|---|---|
| NFR-01 — Python 3.8+ | Python-код и `requirements.txt` | `python -m compileall .`, запуск тестов на заявленной версии |
| NFR-02 — SQLite по умолчанию | `app/config.py`, `app/database/database.py`, `.env.example` | тестовая SQLite БД в repository/API tests |
| NFR-03 — изоляция данных | `app/repositories/transaction_repository.py`, `app/services/finance_service.py`, `app/services/export_service.py` | два пользователя в `tests/test_repository.py`, `tests/test_export.py`, `tests/test_api.py` |
| NFR-04 — без секретов | `app/config.py`, `.env.example`, `.gitignore` | поиск реальных токенов; проверка отсутствия `.env` в репозитории |
| NFR-05 — понятные ошибки | `app/bot/parser.py`, `app/bot/handlers.py`, `app/api/schemas.py`, `app/api/routes.py` | invalid parser cases и API `404`/`422` в тестах |
| NFR-06 — автотесты | каталог `tests/` | фактический запуск `pytest` |
| NFR-07 — воспроизводимая установка | `requirements.txt`, `README.md` | установка в чистом виртуальном окружении |
| NFR-08 — готовность приложения к будущей контейнеризации | `app/config.py`, `app/api/main.py`, `.env.example`, `README.md` | независимый запуск API; `GET /`, `/health`, `/docs`; отсутствие абсолютных путей |

## Детализация тестового покрытия

### `tests/test_parser.py`

- доход и расход;
- целые и десятичные суммы;
- многословное описание;
- отсутствие знака или описания;
- нечисловая и нулевая сумма;
- одиночные `+` и `-`;
- некорректные пробелы и десятичное значение.

### `tests/test_finance_service.py`

- доходы и расходы;
- общий, пустой и отрицательный баланс;
- границы текущего календарного месяца;
- пустой месяц;
- число операций;
- правила изменения и удаления владельцем.

### `tests/test_repository.py`

- find-or-create без дублирования `telegram_id`;
- создание, чтение одной записи, список, изменение и удаление;
- сохранение данных в SQLite;
- пользователь A не получает и не удаляет операцию пользователя B.

### `tests/test_export.py`

- точные заголовки `id,date,type,amount,description`;
- UTF-8 и кириллица;
- значения и формат суммы;
- календарная дата в настроенном часовом поясе;
- нейтрализация формул электронных таблиц;
- отсутствие операций другого пользователя;
- поведение при пустом наборе.

### `tests/test_api.py`

- HTML-ответ `GET /`;
- JSON `GET /health` без Telegram-токена;
- создание (`201`), список и получение операции;
- изменение и удаление;
- `404` для отсутствующей или чужой операции;
- `422` для некорректного тела;
- баланс и месячная статистика;
- доступность OpenAPI, на котором основан `/docs`.

### `tests/test_bot_integration.py`

- сборка Telegram router без сетевого подключения;
- отдельная SQLAlchemy-сессия на действие;
- форматирование денег и CSV-контракт;
- разбиение длинной истории в пределах лимита Telegram.

### `tests/test_hypothesis_analysis.py`

- пустой шаблон не выдаётся за наблюдения;
- агрегаты анализатора считаются на явно помеченных unit-test значениях.

## Ручные проверки Telegram

Автотесты слоёв дополняются короткой проверкой интерфейса с локальным токеном:

```text
/start
/start
+50000 зарплата
-1200 продукты
-350 кофе
/balance
/month
/history
/export
/delete <ID собственной операции>
```

Также проверяются некорректные `hello`, `+abc test`, `+0 test`, `+` и `-`. Реальный
BOT_TOKEN хранится только локально. Успешный ручной сценарий фиксируется только после
фактического выполнения.

## Правило актуальности

Требование нельзя считать покрытым только потому, что путь указан в таблице. Перед
финальной передачей нужно убедиться, что файл существует, тест проверяет именно
критерий требования, а полный `pytest` проходит. При переименовании файла матрица
обновляется одновременно с кодом.
