# HSE Booking

Асинхронный REST API для поиска и бронирования гостиничных номеров.

## Запуск

Нужен Docker с Compose v2. Клонируйте репозиторий.

```bash
git clone https://github.com/darleet/hse-booking.git
cd hse-booking
```

Если [скачали ZIP](https://github.com/darleet/hse-booking/archive/refs/heads/master.zip),
распакуйте его и откройте `hse-booking-master`.

Чтобы изменить настройки, скопируйте [.env.example](.env.example) в `.env`.
Без постоянного `JWT_SECRET` (минимум 32 символа) перезапуск API аннулирует токены доступа.

Запустите сервисы из корня проекта.

```bash
docker compose up --build -d
docker compose ps -a
```

PostgreSQL создаст БД при первом запуске. После успешных миграций Alembic
статус контейнера `migrate` - `Exited (0)`.

Откройте `http://127.0.0.1:8000/api/v1/health` в браузере. API должен вернуть `{"status":"ok"}`.
Если ответа нет, проверьте `docker compose logs migrate api worker`.
`docker compose down` сохраняет том `pgdata`.

## Бронирование в Swagger

Загрузите два отеля, шесть номеров и три учетные записи.
В Bash или Zsh после первой команды введите общий пароль (8-128 символов). Ввод скрыт.

```bash
read -rs DEMO_PASSWORD
export DEMO_PASSWORD
docker compose run --rm --no-deps -e DEMO_PASSWORD api python -m app.demo
unset DEMO_PASSWORD
```

Повторная загрузка с тем же паролем не дублирует данные.

Откройте Swagger UI по адресу `http://127.0.0.1:8000/docs`.
Вызовите `POST /auth/login` отдельно для управляющего и гостя.
Сохраните `access_token` каждой роли. В **Authorize** вставляйте токен текущей роли без префикса Bearer.
Токен действует 15 минут, сессия - 30 дней.

Префикс путей - `/api/v1`. Схема OpenAPI доступна по адресу `http://127.0.0.1:8000/openapi.json`.

| Роль | Запрос | Действие |
|---|---|---|
| Управляющий (`demo-manager`) | `GET /manager/hotels` | Сохраните ID казанского отеля «Маяк» |
| Гость (`demo-guest`) | `GET /rooms` | Укажите hotel_id «Маяка», guests_count=2 и будущие даты check_in, check_out (YYYY-MM-DD). Выберите период с несколькими свободными номерами |
| Гость | `GET /rooms/{room_id}` | Откройте карточку номера |
| Гость | `GET /recommendations` | Повторите параметры поиска, включая hotel_id. Если подборка пуста, выберите свободный номер из поиска |
| Гость | `POST /bookings` | Передайте ID выбранного номера в room_id, даты и число гостей. Сохраните ID брони |
| Управляющий | `GET /manager/bookings` | Найдите заявку в списке |
| Управляющий | `PATCH /manager/bookings/{booking_id}` | Отправьте `{"status":"confirmed"}` |
| Гость | `GET /bookings/{booking_id}` | Проверьте статус и итоговую стоимость |

## Правила бронирования

Только владелец (создатель отеля) назначает и снимает управляющих и удаляет отель.
Действующие брони блокируют удаление. Удаление скрывает отель и сохраняет историю.
Номер нельзя отключить, пока по нему есть заявка на рассмотрении или
подтвержденная бронь с выездом позже сегодняшнего дня по времени отеля.

- При выборе категории передайте `hotel_id` и `room_type_id` вместо room_id. Сервис выберет самый дешевый подходящий номер, при равной цене - с меньшим ID.
- Заявка `pending` удерживает номер до решения управляющего. Срок ожидания - до 24 часов, но не позже 14:00 дня заезда по времени отеля.
- Управляющий не может подтвердить или отклонить собственную заявку.
- Отказ (`rejected`), истечение срока (`expired`) и отмена освобождают номер.
- До заезда гость может отменить действующую бронь через `DELETE /bookings/{booking_id}`. В истории останется запись со статусом `cancelled`.
- До заезда гость может менять даты и число гостей. При смене дат действует текущий тариф, иначе - прежний.
- Если гость изменил подтвержденную бронь, управляющий должен подтвердить ее заново. Правки ожидающей заявки не продлевают срок. Повтор тех же значений сохраняет статус.

## Рекомендации

Нужны авторизация и даты проживания. Действуют фильтры поиска.
Из свободных активных номеров исключаются номера удаленных отелей и номера
из последних 20 просмотров гостя. PostgreSQL сравнивает каждый оставшийся вариант
с номерами из этих просмотров и усредняет оценки. Повторные просмотры учитываются отдельно.

| Признак | Вес | Оценка |
|---|---:|---|
| Город | 35% | 1 при совпадении, иначе 0 |
| Категория | 30% | 1 при совпадении, иначе 0 |
| Цена за ночь | 25% | Меньшая цена, деленная на большую |
| Вместимость | 10% | Меньшая вместимость, деленная на большую |

До пагинации номера сортируются по убыванию сходства. При равных оценках
или пустой истории - по возрастанию цены, затем ID.

## Архитектура

Python 3.13, FastAPI, Uvicorn. [Маршруты](app/api/), [схемы Pydantic](app/schemas/) и [бизнес-логика](app/services/) находятся в [app/](app/).
SQLAlchemy обращается к PostgreSQL 17 через asyncpg.

Redis 7 обслуживает таймеры и Pub/Sub. [Обработчик](app/workers/) сверяет
сроки с БД периодически и при получении событий. Поиск сразу игнорирует просроченные заявки.

Выбор номера и запись заявки проходят в одной транзакции с блокировкой строки отеля.
Ограничение `EXCLUDE` запрещает пересечение активных броней одного номера.
Номер занят со дня заезда включительно. В день выезда возможен новый заезд.

```mermaid
erDiagram
    users ||--o{ sessions : "открывает"
    users ||--o{ hotels : "владеет"
    users ||--o{ hotel_managers : "управляет"
    hotels ||--o{ hotel_managers : "назначения"
    hotels ||--o{ rooms : "содержит"
    room_types ||--o{ rooms : "категория"
    users ||--o{ room_views : "просматривает"
    rooms ||--o{ room_views : "просмотры"
    users ||--o{ bookings : "бронирует"
    users |o--o{ bookings : "принимает решение"
    rooms ||--o{ bookings : "брони"

    users {
        bigint id PK
        string login UK
    }
    sessions {
        bigint id PK
        bigint user_id FK
        string token_hash UK
    }
    hotels {
        bigint id PK
        bigint owner_id FK
    }
    hotel_managers {
        bigint user_id PK, FK
        bigint hotel_id PK, FK
    }
    room_types {
        bigint id PK
        string code UK
    }
    rooms {
        bigint id PK
        bigint hotel_id FK
        bigint room_type_id FK
    }
    room_views {
        bigint id PK
        bigint user_id FK
        bigint room_id FK
    }
    bookings {
        bigint id PK
        bigint user_id FK
        bigint room_id FK
        bigint decided_by FK
    }
```

Схема приведена к третьей нормальной форме (3НФ). Атрибуты зависят от ключа своей таблицы.
Бронь хранит свой тариф, а сведения об отеле получает через номер.
При выдаче брони API умножает тариф за ночь на число ночей.

## Тесты

Нужны [uv](https://docs.astral.sh/uv/) и Docker. Pytest создает и удаляет временную БД.
Пользователю PostgreSQL нужно право создавать БД.
Выберите одну из двух команд Pytest. Вариант с `--cov` покажет покрытие `app` и номера пропущенных строк.

```bash
docker compose up -d --wait db
uv sync --locked
uv run --locked python -m pytest -q
uv run --locked python -m pytest -q --cov
uvx ruff check --select E,F,I app tests alembic Examples
uvx ruff format --check app tests alembic Examples
```

### Сквозные тесты

Чтобы тестовые записи не попали в основную БД, запустите отдельный стенд
из корня проекта в новом терминале.

```bash
export API_PORT=18096 POSTGRES_PORT=55496
docker compose -p hse-booking-e2e up --build -d
curl --retry 12 --retry-all-errors --retry-delay 1 -fsS http://127.0.0.1:18096/api/v1/health
uv run --locked python Examples/e2e.py http://127.0.0.1:18096
```

Проверьте три строки с `OK` и удалите тестовые контейнеры с их томом.

```bash
docker compose -p hse-booking-e2e down --volumes
unset API_PORT POSTGRES_PORT
```
