# LLM-провайдеры

Ключи хранятся per-tenant в `tenant_llm_settings`, шифруются Fernet-ключом `APP_ENCRYPTION_KEY`. В API и UI возвращается только `key_last4`.

## OpenAI-совместимый

`provider=openai_compatible` (или `deepseek`, `ollama`, `vllm`).

- `base_url`: например `https://api.deepseek.com` или `http://localhost:11434/v1`;
- `model`: имя модели;
- `api_key`: ключ провайдера.

## YandexGPT

`provider=yandexgpt`.

- `api_key`: API-ключ или IAM-токен;
- `extra.folder_id`: каталог Yandex Cloud;
- `model`: например `yandexgpt/latest`;
- endpoint: `https://llm.api.cloud.yandex.net/foundationModels/v1/completion`.

## GigaChat

`provider=gigachat`.

- `api_key`: `client_id:client_secret`;
- `extra.scope`: например `GIGACHAT_API_PERS`;
- `extra.ca_bundle`: путь к CA-сертификату, если требуется;
- OAuth: `https://ngw.devices.sberbank.ru:9443/api/v2/oauth`;
- chat: `https://gigachat.devices.sberbank.ru/api/v1/chat/completions`.

## Anthropic

`provider=anthropic`, `api_key`, `model`, опционально `base_url`.

## Custom / Adisa

`provider=custom`, `extra.class_path=module.Class`, `extra.config={...}`.

Класс должен быть в allowlist `LLM_CUSTOM_PROVIDERS` и реализовывать `async complete(messages, model) -> LLMResult`. Для нестандартной авторизации Adisa нужен отдельный адаптер; универсального «любого ключа» без адаптера нет.

## UI/API

- UI: `/settings/llm` (admin session).
- API: `GET/PUT/DELETE /admin/tenants/{tenant_id}/llm`, `POST .../llm/test`.
- Ключ показывается один раз при сохранении; после — только маска.
