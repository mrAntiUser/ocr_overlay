# Конфигурация OCR Overlay

Актуальная версия формата: `1`. Поле `schema_version` следует указывать в
`config.json` явно. Старые файлы без версии пока читаются как версия `1` с
предупреждением в логе.

При запуске проверяются имена полей, JSON-типы, допустимые backend и числовые
диапазоны. Ошибка больше не заменяется незаметно значением по умолчанию: приложение
выводит список проблемных полей и останавливает загрузку конфигурации.

## Секреты Yandex Cloud

API key и IAM token можно оставить равными `null` в `config.json` и передать через
переменные окружения:

- `OCR_OVERLAY_YANDEX_API_KEY`;
- `OCR_OVERLAY_YANDEX_IAM_TOKEN`.

Значение из окружения используется, только если соответствующее поле конфигурации
не заполнено. Для Yandex backend также обязателен `yandex_translate_folder_id`.
Секреты не записываются в лог.

## Допустимые backend

- OCR: `tesseract`, `easyocr`, `hf_trocr`, `paddleocr`, `doctr`;
- группировка: `dummy`, `spatial`;
- перевод: `dummy`, `argos`, `hf`, `googletrans`, `yandex`, `ollama`;
- layout: `dummy`, `linefit`;
- output: `file`, `overlay`.

Полный пример со всеми полями находится в `config.example.json`. Подробное
назначение отдельных параметров описано рядом с полями `AppConfig` в
`core/config.py`.
