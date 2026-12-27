# trackskins

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2-D71F00?style=for-the-badge)](https://www.sqlalchemy.org/)
[![Alembic](https://img.shields.io/badge/Alembic-migrations-6BA539?style=for-the-badge)](https://alembic.sqlalchemy.org/)
[![aiogram](https://img.shields.io/badge/aiogram-3-2AABEE?style=for-the-badge&logo=telegram&logoColor=white)](https://docs.aiogram.dev/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![pytest](https://img.shields.io/badge/pytest-tested-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)](https://docs.pytest.org/)

Сервис отслеживания цен на скины CS2. Пользователь добавляет предмет, указывает желаемую цену и площадки, а сервис периодически проверяет цены на Steam, CSFloat и Lis-Skins. Когда цена опускается до целевой, в Telegram приходит уведомление с ссылкой на покупку.

Проект состоит из FastAPI-бэкенда, встроенного SPA-фронтенда (vibecoded) без сборки и Telegram-бота на aiogram.

## Возможности

- Регистрация и вход по JWT, пароли хранятся в виде bcrypt-хэшей.
- Отслеживание скинов с индивидуальной целевой ценой.
- Выбор площадок для каждого предмета: Steam, CSFloat, Lis-Skins.
- Параллельный опрос цен на трёх площадках.
- История цен и отображение последних цен по каждой площадке.
- Уведомления в Telegram, когда лучшая цена среди выбранных площадок достигает целевой.
- Кнопка «Перестать отслеживать» прямо в чате с ботом при достижении целевой цены.
- Привязка Telegram-аккаунта к аккаунту на сайте через одноразовый код.
- Каталог популярных предметов CS2 с поиском и подсказками во фронтенде.
- Готовый запуск через Docker Compose с PostgreSQL и миграциями.

## Стек

- **Python 3.12+**
- **FastAPI** + **Uvicorn** — HTTP API и раздача статического фронтенда
- **SQLAlchemy 2** + **asyncpg** — асинхронная работа с PostgreSQL
- **Alembic** — миграции базы данных
- **aiogram 3** — Telegram-бот
- **httpx** — запросы к площадкам
- **pydantic-settings** — конфигурация из `.env`
- **aiosqlite** — локальный демо-режим на SQLite
- **pytest** + **pytest-asyncio** — тесты
- **PostgreSQL 17** и **Docker Compose** — окружение для запуска

## Как это работает

1. Пользователь регистрируется и добавляет скин в отслеживание, указывая целевую цену и площадки.
2. Фоновый воркер раз в 30 секунд выбирает предметы, которым пора обновить цену (`next_price_check_at`).
3. Цены на Steam, CSFloat и Lis-Skins запрашиваются параллельно.
4. Результаты сохраняются в `price_history`, а следующая проверка предмета планируется через 5 минут.
5. Для каждого подписчика выбирается лучшая цена только среди его площадок. Если она не выше целевой и отличается от последней отправленной, бот отправляет уведомление.

## Быстрый старт через Docker

Требуются Docker и Docker Compose.

```bash
git clone https://github.com/TheArtur019/track_skins.git
cd track_skins
cp .env.example .env
```

В PowerShell вместо `cp` используйте:

```powershell
Copy-Item .env.example .env
```

Заполните `.env`:

- `POSTGRES_PASSWORD` — пароль базы данных;
- `SECRET_KEY` — длинная случайная строка для подписи JWT;
- `TG_BOT_TOKEN` — токен бота от [@BotFather](https://t.me/BotFather), можно оставить пустым;
- `TG_BOT_USERNAME` — username бота без `@`, нужен для привязки Telegram.

Запуск через Docker Compose:

```bash
docker compose up --build
```

Либо скриптом `run.sh` (macOS и Linux) — он проверит Docker, создаст `.env` со случайными паролями, если файла ещё нет, и запустит тот же Docker Compose:

```bash
./run.sh
```

При старте контейнер приложения автоматически применяет миграции Alembic (`MIGRATE=1`).

После запуска:

- сайт — <http://localhost:8000/app/>
- Swagger UI — <http://localhost:8000/docs>
- проверка состояния — <http://localhost:8000/health>

Остановка:

```bash
docker compose down
```

Удалить контейнеры вместе с данными PostgreSQL:

```bash
docker compose down -v
```

## Локальный запуск

### Вариант 1. Через Docker (macOS и Linux)

Скрипт `run.sh` проверяет наличие Docker и Docker Compose, при отсутствии `.env` создаёт его со случайными `POSTGRES_PASSWORD` и `SECRET_KEY` и запускает `docker compose up --build`.

```bash
./run.sh
```

Дополнительные команды:

```bash
PORT=9000 ./run.sh       # запустить на другом порту
./run.sh up -d           # запустить в фоне
./run.sh logs -f app     # смотреть логи приложения
./run.sh down            # остановить контейнеры
./run.sh down -v         # остановить и удалить данные PostgreSQL
```

На Linux для доступа к Docker без `sudo` пользователь должен входить в группу `docker`.

### Вариант 2. Вручную с PostgreSQL

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
```

Укажите в `.env` рабочий `DATABASE_URL`, например:

```env
DATABASE_URL=postgresql+asyncpg://track_skins:password@localhost:5432/track_skins
SECRET_KEY=your-long-random-secret
```

Создайте базу данных, примените миграции и запустите сервер:

```bash
alembic upgrade head
uvicorn src.main:app --reload
```

Для SQLite вручную потребуется установить `aiosqlite` и создать таблицы через `Base.metadata.create_all` — проще воспользоваться Docker.

Фронтенд отдельно собирать не нужно: FastAPI раздаёт файлы из `frontend/` по адресу `/app/`.

## Каталог популярных предметов

Каталог нужен для поиска и подсказок во фронтенде. Данные хранятся в таблице `catalog_items`, а `GET /catalog/popular` возвращает топ-300 предметов.

Сбор и засев каталога:

```bash
python -m scripts.fetch_catalog_from_market
python -m scripts.seed_catalog --dry-run
python -m scripts.seed_catalog
```

- `fetch_catalog_from_market` собирает метаданные из ByMykel CSGO-API и популярность из Waxpeer, сохраняя снимок в `data/steam_popular_skins.json`.
- `seed_catalog` идемпотентно обновляет `catalog_items` по `market_hash_name`, снимает с топа отсутствующие предметы и может удалить их флагом `--prune`.
- `fetch_popular_skins` — старый вариант через Steam Market Search. Steam блокирует автоматические запросы, поэтому используйте `fetch_catalog_from_market`.

В Docker команды можно выполнить внутри контейнера:

```bash
docker compose exec app python -m scripts.fetch_catalog_from_market
docker compose exec app python -m scripts.seed_catalog
```

## API

Все защищённые эндпоинты принимают заголовок:

```http
Authorization: Bearer <access_token>
```

| Метод | Путь | Описание |
| --- | --- | --- |
| `POST` | `/auth/register` | Регистрация пользователя |
| `POST` | `/auth/login` | Вход, возвращает JWT |
| `GET` | `/auth/me` | Профиль текущего пользователя |
| `POST` | `/auth/telegram/link` | Получить ссылку для привязки Telegram |
| `POST` | `/items/track` | Добавить предмет в отслеживание |
| `GET` | `/items` | Список отслеживаемых предметов с последними ценами |
| `DELETE` | `/items/{item_id}` | Перестать отслеживать предмет |
| `PATCH` | `/items/{item_id}` | Изменить целевую цену |
| `PATCH` | `/items/{item_id}/markets` | Изменить набор площадок |
| `GET` | `/items/{item_id}/prices` | Запросить актуальные цены по площадкам |
| `GET` | `/catalog/popular` | Популярные предметы из каталога |
| `GET` | `/health` | Проверка состояния приложения |
| `GET` | `/app/` | SPA-фронтенд |

Интерактивная документация автоматически доступна по адресу `/docs`.

Пример запроса:

```bash
curl -X POST http://localhost:8000/items/track \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "item_name": "AK-47 | Redline (Field-Tested)",
    "target_price": 35.00,
    "markets": ["steam", "csfloat", "lis_skins"]
  }'
```

Допустимые площадки: `steam`, `csfloat`, `lis_skins`.

## Telegram-бот

1. Создайте бота через [@BotFather](https://t.me/BotFather).
2. Укажите `TG_BOT_TOKEN` и `TG_BOT_USERNAME` в `.env`.
3. На сайте получите ссылку привязки (`POST /auth/telegram/link`) и откройте её.
4. Бот обработает `/start <код>` и привяжет Telegram к аккаунту.

После привязки бот присылает уведомления о достижении целевой цены с кнопками «КУПИТЬ» и «Перестать отслеживать».

## Тесты

Тесты используют временную SQLite-базу в памяти и не требуют PostgreSQL.

```bash
pip install -r requirements.txt -r requirements-test.txt
pytest
```

Запуск одного файла:

```bash
pytest tests/test_prices_service.py -v
```

## Миграции

```bash
alembic upgrade head
alembic revision --autogenerate -m "add something"
alembic downgrade -1
```

Для миграций должен быть задан `DATABASE_URL`. В Docker миграции выполняются автоматически при `MIGRATE=1`.

## Структура проекта

```text
track_skins/
├── src/
│   ├── main.py                 # создание FastAPI, lifespan, роутеры
│   ├── config.py               # настройки из .env
│   ├── logger.py               # настройка логирования
│   ├── telegram_bot.py         # хэндлеры Telegram-бота
│   ├── api/                    # эндпоинты auth, items, catalog
│   ├── database/               # подключение и ORM-модели
│   ├── schemas/                # Pydantic-схемы
│   ├── services/               # авторизация, цены, фоновый воркер
│   └── parsers/                # Steam, CSFloat, Lis-Skins
├── scripts/
│   ├── fetch_catalog_from_market.py
│   ├── fetch_popular_skins.py
│   └── seed_catalog.py
├── frontend/                   # SPA без сборки: HTML, CSS, JS
├── migrations/                 # миграции Alembic
├── tests/                      # pytest-тесты
├── data/                       # снимок каталога предметов
├── compose.yaml
├── Dockerfile
├── requirements.txt
├── requirements-test.txt
├── alembic.ini
├── pytest.ini
└── run.sh
```

## Ограничения и продакшен

- Парсеры работают с публичными страницами и API площадок. Площадки могут ограничивать частоту запросов или менять формат ответа.
- Цены приводятся к USD. Итоговая цена и доступность лота могут отличаться на самой площадке.
- Для продакшена задайте надёжный `SECRET_KEY`, закройте CORS в `src/main.py` и используйте HTTPS через reverse proxy.
- Не запускайте несколько реплик приложения одновременно без координации: каждый экземпляр запускает свой воркер и может отправить повторные уведомления.
- Не коммитьте `.env` и секреты. В репозитории хранится только `.env.example`.
