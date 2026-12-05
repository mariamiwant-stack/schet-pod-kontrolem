# Контракт MCP

Источник: документация MCP-сервера ЮKassa (yookassa.ru/developers, раздел MCP),
проверено 05.12.2026: basics, configuration, tools.

## Подключение

- Транспорт: **Streamable HTTP**, JSON-RPC 2.0.
- URL: `https://mcp.yookassa.ru`
- Авторизация: заголовок `Authorization: Bearer <токен>`.
- Субаккаунты: заголовок `Mcp-Param-Gateway-Id` (или `gateway_id` в запросе).
- Токен: личный кабинет → Интеграция → Доступы к магазину → Токены для MCP-сервера.
  До 5 токенов на магазин, показывается один раз, срок до 3 лет.
- Создание и оплата счетов в тестовом магазине **недоступны** — нужен боевой магазин.

## Инструменты

| Инструмент | Параметры | Ответ | Наше использование |
|---|---|---|---|
| create_invoice | amount{value,currency}, expires_at (≤30 дн.), cart[] {description ≤128, price, quantity}, description ≤128, gateway_id | id, status, amount, url, payment_details, description, expires_at | выставить счёт по заказу |
| get_invoice | id | те же поля | узнать статус и привязку платежа |
| get_payment | id | id, status, amount, confirmation_url, description, payment_method, created_at | детали платежа |
| get_payments_list | created_at_gte/lte, payment_method, status, limit 1–100, next_cursor | items[], next_cursor | найти платежи за период |
| get_refund | id | id, payment_id, status, amount, created_at, description | информация о возврате |
| get_refunds_list | created_at_gte/lte, payment_id, status, limit, next_cursor | items[], next_cursor | учесть возвраты |
| create_payment | amount{value,currency}, description ≤128, gateway_id | id, status, amount, confirmation_url, description, payment_method, created_at | создание платежа (не используется в MVP) |

## Статусы

- Счёт: `pending`, `succeeded`, `canceled` (срок действия — только у pending).
- Платёж: `pending`, `succeeded`, `canceled` (в API также `waiting_for_capture`).
- Связь «счёт → платёж» — только в `payment_details` счёта.

## Чего нет в MCP

Создание возвратов, автоплатежи и сохранение способов оплаты, чеки, двухстадийные
платежи, выплаты, сплит, Безопасная сделка, партнёрская программа.

## Ограничения

- Счёт живёт максимум 30 дней.
- Счёт оплачивается только полностью.
- В платеже нет метаданных (metadata) и реквизитов плательщика — привязка только
  по `payment_details` либо по сумме/дате/описанию.
- `description` платежа и счёта — до 128 символов.

## TODO-VERIFY

- Лимиты на частоту вызовов (rate limits) не задокументированы — заложить
  экспоненциальные ретраи и наблюдать в smoke.