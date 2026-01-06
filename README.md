# OCR Overlay

[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows-lightgrey.svg)](https://www.microsoft.com/windows)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Модульное Python-приложение для распознавания текста (OCR) и наложения перевода поверх окон в реальном времени. Поддерживает несколько движков OCR и переводчиков, работает с любыми окнами Windows.

## 📋 Содержание

- [Возможности](#-возможности)
- [Требования](#-требования)
- [Установка](#-установка)
- [Использование](#-использование)
- [Конфигурация](#-конфигурация)
- [Структура проекта](#-структура-проекта)
- [FAQ](#-faq)
- [Разработка](#-разработка)

## ✨ Возможности

- 🔍 **Множественные движки OCR**: PaddleOCR, Tesseract, EasyOCR, HuggingFace TrOCR, docTR
- 🌐 **Перевод текста**: Argos Translate (офлайн), HuggingFace Transformers, Google Translate, Yandex Cloud Translate, Ollama (LLM)
- 📸 **Два режима захвата**: захват окна целиком или интерактивный выбор области
- 🎯 **Умная группировка текста**: автоматическое объединение слов в строки и абзацы
- 🎨 **Наложение перевода**: прозрачный оверлей поверх исходного окна
- ⚙️ **Гибкая конфигурация**: все параметры настраиваются через код
- 🐛 **Режим отладки**: сохранение промежуточных результатов для анализа

## 📦 Требования

- **ОС**: Windows 10/11
- **Python**: 3.8 - 3.11 (для Argos Translate требуется Python ≤3.11)
- **RAM**: минимум 4 GB (рекомендуется 8+ GB для больших моделей)
- **GPU**: опционально, ускоряет работу OCR и перевода

### Дополнительные зависимости

- **Tesseract OCR** (опционально): требуется только при использовании `ocr_backend="tesseract"`
  - Скачать: https://github.com/UB-Mannheim/tesseract/wiki
  - Установить и добавить в PATH

## 🚀 Установка

### 1. Клонирование репозитория

```bash
git clone <repository-url>
cd ocr_overlay
```

### 2. Создание виртуального окружения

**Windows (PowerShell/CMD):**
```bash
# Автоматически
create_venv.bat

# Или вручную
python -m venv .env
.env\Scripts\activate
```

**Linux/Mac:**
```bash
python3 -m venv .env
source .env/bin/activate
```

### 3. Установка зависимостей

**Windows:**
```bash
# Автоматически
install_venv.bat

# Или вручную
pip install --upgrade pip
pip install -r requirements.txt
```

**Linux/Mac:**
```bash
pip install --upgrade pip
pip install -r requirements.txt
```

> **Примечание**: Установка может занять несколько минут, так как включает загрузку моделей машинного обучения.

### 4. Первый запуск

```bash
# Windows
run.bat

# Или вручную
python main.py
```

При первом запуске некоторые модели (например, Argos Translate) могут автоматически загружаться из интернета.

## 💻 Использование

### Быстрый старт

1. Запустите приложение:
   ```bash
   python main.py
   ```

2. Нажмите горячую клавишу по умолчанию: `Ctrl+Alt+Shift+F7`

3. В зависимости от режима захвата:
   - **Режим "region"**: выберите область на экране мышью
   - **Режим "window"**: будет захвачено указанное окно или активное окно

4. Дождитесь обработки (OCR → группировка → перевод → отображение)

5. Результат появится в виде оверлея поверх исходного окна

6. Закройте оверлей: нажмите `ESC`, `Space`, `Enter` или кликните по нему

### Горячие клавиши

- **Горячая клавиша захвата**: настраивается в `config.py` (по умолчанию `Ctrl+Alt+Shift+F7`)
- **Закрытие оверлея**: `ESC`, `Space`, `Enter` или клик мышью
- **Отмена обработки**: `ESC` во время загрузки

## ⚙️ Конфигурация

Все параметры настраиваются в файле `core/config.py` через класс `AppConfig`. Откройте файл и измените нужные параметры:

### Основные параметры

```python
# Горячая клавиша
hotkey: str = "ctrl+alt+shift+F7"

# Режим захвата: "window" или "region"
capture_mode: str = "region"

# Окно для захвата (если пусто - активное окно)
target_exe: str = ""  # например, "chrome.exe"
window_title_hint: str | None = None  # например, "GitHub"
```

### OCR (распознавание текста)

```python
# Движок OCR: "paddleocr", "tesseract", "easyocr", "hf_trocr", "doctr"
ocr_backend: str = "paddleocr"

# Язык для PaddleOCR: "en", "ru", "en,ru" (несколько языков)
paddleocr_lang: str = "ru"

# Модель HuggingFace TrOCR (если ocr_backend="hf_trocr")
hf_ocr_model: str = "microsoft/trocr-base-printed"

# Параметры docTR (если ocr_backend="doctr")
doctr_det_arch: str = "db_resnet50"  # Архитектура детектора
doctr_reco_arch: str = "crnn_vgg16_bn"  # Архитектура распознавателя
doctr_assume_straight_pages: bool = True  # Прямые страницы (быстрее)
```

### Перевод

```python
# Движок перевода: "argos" (офлайн), "hf" (HuggingFace), "googletrans" (онлайн), "yandex" (онлайн) или "ollama" (LLM через Ollama server)
translation_backend: str = "googletrans"

# Языки перевода
source_lang: str | None = "en"  # None = автоопределение (для googletrans использует "auto")
target_lang: str = "ru"

# Модель HuggingFace (если translation_backend="hf")
hf_translation_model: str = "facebook/m2m100_1.2B"

# Путь к локальной модели Argos (опционально, для офлайн-работы)
argos_model_path: str | None = "./.argos/translate-en_ru-1_9.argosmodel"

# URL домены Google Translate (если translation_backend="googletrans")
googletrans_service_urls: list[str] = ["translate.googleapis.com"]

# Параметры Yandex Cloud Translate (если translation_backend="yandex")
yandex_translate_folder_id: str | None = None  # ID каталога Yandex Cloud (обязательно)
yandex_translate_api_key: str | None = None  # API ключ (либо api_key, либо iam_token)
yandex_translate_iam_token: str | None = None  # IAM токен (либо api_key, либо iam_token)
yandex_translate_endpoint: str = "https://translate.api.cloud.yandex.net/translate/v2/translate"
yandex_translate_timeout_s: float = 20.0  # Таймаут запроса в секундах

# Параметры Ollama (если translation_backend="ollama")
ollama_url: str = "localhost:11434"
ollama_model: str = "huihui_ai/hunyuan-mt-abliterated:latest"
ollama_prompt: str = "Ты профессиональный переводчик. Переведи с английского на русский. Верни только перевод"
```

### Группировка текста

```python
# Бэкенд группировки: "spatial" или "dummy"
text_grouping_backend: str = "spatial"

# Объединять ли строки в абзацы
merge_lines: bool = True
```

### Производительность (CPU/GPU)

```python
# Использовать GPU для распознавания текста (OCR)
# True - использовать GPU, если доступен
# False - использовать CPU (по умолчанию)
use_gpu_ocr: bool = False

# Использовать GPU для перевода текста
# True - использовать GPU, если доступен (только для translation_backend="hf")
# False - использовать CPU (по умолчанию)
# Примечание: Argos Translate работает только на CPU
use_gpu_translation: bool = False
```

### Отображение

```python
# Режим вывода: "overlay" (наложение) или "file" (сохранение в файлы)
output_backend: str = "overlay"

# Путь к шрифту для отрисовки текста
font_path: str | None = r"C:/Windows/Fonts/arial.ttf"

# Коэффициент масштабирования при автоматическом переносе текста
autowrap_multiline_font_scale: float = 0.5
```

### Отладка

```python
# Уровень логирования: "info" или "debug"
log_level: str = "debug"
```

В режиме `debug` сохраняются промежуточные результаты в папку `.tmp/`:
- `capture_*.png` - исходные скриншоты
- `paddleocr_*.png/json` - результаты OCR PaddleOCR (если поддерживается)
- `doctr_input_*.png` - входные изображения для docTR
- `doctr_export_*.json` - структурированные результаты docTR (блоки/строки/слова)
- `translation_*.txt` - тексты до и после перевода
- `result_*.png` - финальный результат рендеринга

> **Подробное описание всех параметров** см. в комментариях к классу `AppConfig` в файле `core/config.py`.

## ❓ FAQ

### Как изменить горячую клавишу?

Откройте `core/config.py` и измените параметр `hotkey`:
```python
hotkey: str = "ctrl+alt+shift+F8"  # Ваша комбинация
```

### Почему перевод не работает?

1. **Argos Translate**: требует Python ≤3.11. Если используете Python 3.12+, переключитесь на `translation_backend="hf"`, `"googletrans"` или `"yandex"`.
2. **Модели не загружены**: при первом запуске модели загружаются автоматически. Убедитесь, что есть интернет-соединение.
3. **Неправильные языки**: проверьте, что `source_lang` и `target_lang` поддерживаются выбранным бэкендом.
4. **googletrans заблокирован**: если `translation_backend="googletrans"` не работает, попробуйте изменить `googletrans_service_urls` или переключитесь на другой бэкенд (например, `"yandex"`).
5. **Нет интернета**: googletrans и yandex требуют интернет-соединение. Для офлайн-работы используйте `translation_backend="argos"`, `"hf"` или `"ollama"` (если Ollama сервер запущен локально).
6. **Yandex Translate**: убедитесь, что указаны `yandex_translate_folder_id` и один из способов аутентификации (`yandex_translate_api_key` или `yandex_translate_iam_token`). См. раздел "Как настроить Yandex Cloud Translate?" ниже.
7. **Ollama**: убедитесь, что Ollama сервер запущен и доступен по адресу `ollama_url`, а модель `ollama_model` установлена. См. раздел "Как настроить Ollama?" ниже.

### Как использовать GPU для ускорения?

В `core/config.py` установите параметры:
```python
# Использовать GPU для OCR (распознавание текста)
use_gpu_ocr: bool = True

# Использовать GPU для перевода
use_gpu_translation: bool = True
```

**Примечания:**
- GPU используется только если доступен CUDA и установлены соответствующие драйверы
- Если GPU недоступен, автоматически используется CPU
- Для работы на GPU требуется установленный CUDA Toolkit и совместимая видеокарта NVIDIA
- Argos Translate работает только на CPU (не поддерживает GPU)

### Как сохранить результаты в файлы вместо оверлея?

В `core/config.py` установите:
```python
output_backend: str = "file"
```

Результаты будут сохраняться в папку `outputs/`.

### Как работает режим "region"?

В режиме `capture_mode="region"`:
1. Нажмите горячую клавишу
2. Появится затемнённый экран
3. Зажмите левую кнопку мыши и выделите область
4. Отпустите кнопку - выбранная область будет обработана
5. Нажмите `ESC` для отмены

### Как настроить для работы офлайн?

1. Используйте `translation_backend="argos"` с локальной моделью:
   ```python
   argos_model_path: str = "./.argos/translate-en_ru-1_9.argosmodel"
   ```
2. Скачайте модель Argos заранее и укажите путь к файлу `.argosmodel`
3. Для OCR используйте `ocr_backend="paddleocr"`, `"tesseract"` или `"doctr"` (работают офлайн после первой загрузки моделей)
4. **Важно**: 
   - `translation_backend="googletrans"` и `"yandex"` требуют интернет-соединение и не работают офлайн
   - `translation_backend="ollama"` может работать офлайн, если Ollama сервер запущен локально и модель установлена

### Как настроить Yandex Cloud Translate?

1. **Зарегистрируйтесь в Yandex Cloud**:
   - Перейдите на https://cloud.yandex.ru/
   - Создайте аккаунт или войдите в существующий

2. **Создайте каталог**:
   - В консоли Yandex Cloud создайте новый каталог (folder)
   - Скопируйте ID каталога (обычно начинается с "b1g")

3. **Получите API ключ или IAM токен**:
   
   **Вариант A: API ключ (рекомендуется для долгосрочного использования)**
   - В консоли перейдите в раздел "Сервисные аккаунты"
   - Создайте сервисный аккаунт или выберите существующий
   - Создайте API ключ для сервисного аккаунта
   - Скопируйте ключ (показывается только один раз!)
   
   **Вариант B: IAM токен (временный, срок действия ~12 часов)**
   - Установите Yandex CLI: https://cloud.yandex.ru/docs/cli/quickstart
   - Выполните: `yc iam create-token`
   - Скопируйте токен из вывода

4. **Настройте в config.py**:
   ```python
   translation_backend: str = "yandex"
   yandex_translate_folder_id: str = "b1g1234567890abcdef"  # ID вашего каталога
   yandex_translate_api_key: str = "AQVN1234567890abcdef..."  # Ваш API ключ
   # ИЛИ
   yandex_translate_iam_token: str = "t1.1234567890abcdef..."  # Ваш IAM токен
   ```

5. **Проверьте работу**:
   - Запустите приложение и попробуйте перевести текст
   - При ошибках проверьте логи приложения

**Примечание**: Yandex Cloud Translate может иметь лимиты по количеству запросов в зависимости от тарифа. Проверьте лимиты в консоли Yandex Cloud.

### Как настроить Ollama?

1. **Установите Ollama**:
   - Скачайте и установите Ollama с официального сайта: https://ollama.ai/
   - Для Windows: скачайте установщик и запустите его
   - Для Linux/Mac: следуйте инструкциям на сайте

2. **Запустите Ollama сервер**:
   - После установки Ollama сервер обычно запускается автоматически
   - Проверьте, что сервер работает: откройте http://127.0.0.1:11434 в браузере
   - Или выполните: `curl http://127.0.0.1:11434/api/tags` (должен вернуть список моделей)

3. **Установите модель для перевода**:
   
   **Вариант A: Специализированная модель перевода (рекомендуется)**
   ```bash
   ollama pull huihui_ai/hunyuan-mt-abliterated:latest
   ```
   
   **Вариант B: Универсальная LLM модель**
   ```bash
   ollama pull llama3:latest
   # или
   ollama pull mistral:latest
   # или
   ollama pull qwen2.5:latest
   ```
   
   Проверьте установленные модели: `ollama list`

4. **Настройте в config.py**:
   ```python
   translation_backend: str = "ollama"
   ollama_url: str = "127.0.0.1:11434"  # Локальный сервер
   # или для удалённого сервера:
   # ollama_url: str = "http://192.168.1.10:11434"
   
   ollama_model: str = "huihui_ai/hunyuan-mt-abliterated:latest"  # Ваша модель
   
   ollama_prompt: str = (
       "Ты профессиональный переводчик. "
       "Переведи текст с английского на русский. "
       "Верни только перевод без пояснений."
   )
   
   ollama_timeout_s: float = 60.0  # Таймаут для LLM (может генерировать долго)
   ```

5. **Проверьте работу**:
   - Запустите приложение и попробуйте перевести текст
   - При ошибках проверьте логи приложения
   - Убедитесь, что Ollama сервер запущен и модель установлена

**Примечания**:
- Для локального использования рекомендуется специализированная модель перевода
- Универсальные LLM модели (llama3, mistral) требуют хороший промпт для качественного перевода
- Скорость перевода зависит от модели и железа (CPU/GPU)
- Для удалённого сервера убедитесь, что порт 11434 доступен в сети
- LLM модели могут генерировать ответ долго, особенно для больших текстов - увеличьте `ollama_timeout_s` при необходимости

### Какой бэкенд перевода выбрать?

- **googletrans** (`translation_backend="googletrans"`) - рекомендуется для большинства случаев:
  - Лёгкий, не требует установки моделей
  - Хорошее качество перевода (Google Translate)
  - Поддерживает множество языков
  - Требует интернет-соединение
  - Использует неофициальный API (может быть нестабильным)
  
- **yandex** (`translation_backend="yandex"`) - для стабильной работы:
  - Официальный API Yandex Cloud (стабильный, надёжный)
  - Хорошее качество перевода (Yandex Translate)
  - Пакетный перевод в одном запросе (эффективно)
  - Требует настройки Yandex Cloud (создание каталога, получение ключей)
  - Требует интернет-соединение
  
- **ollama** (`translation_backend="ollama"`) - для использования LLM моделей:
  - Использование локальных или удалённых LLM моделей через Ollama
  - Гибкость в выборе модели (специализированные модели перевода или универсальные LLM)
  - Работа с локальным сервером (приватность данных)
  - Поддержка кастомных промптов для настройки качества перевода
  - Требует запущенный Ollama сервер и установленную модель
  - Может быть медленнее специализированных API перевода
  
- **Argos Translate** (`translation_backend="argos"`) - для офлайн-работы:
  - Работает без интернета после установки моделей
  - Быстрый и лёгкий
  - Требует Python ≤3.11
  
- **HuggingFace** (`translation_backend="hf"`) - для максимального качества:
  - Высокое качество перевода
  - Поддерживает GPU для ускорения
  - Требует больше ресурсов и памяти

### Какой OCR бэкенд выбрать?

- **PaddleOCR** (`ocr_backend="paddleocr"`) - рекомендуется для большинства случаев:
  - Хороший баланс точности и скорости
  - Отличная поддержка кириллицы и латиницы
  - Работает офлайн после установки
  
- **docTR** (`ocr_backend="doctr"`) - для структурированных документов:
  - Двухэтапное распознавание (детекция + распознавание)
  - Точные координаты для каждого элемента
  - Хорошо работает с документами и скриншотами
  
- **TrOCR** (`ocr_backend="hf_trocr"`) - для простого текста:
  - Нейросетевая модель, требует GPU для скорости
  - Может пропускать текст на больших изображениях
  
- **EasyOCR** (`ocr_backend="easyocr"`) - простой в использовании:
  - Легко настроить, но медленнее других
  
- **Tesseract** (`ocr_backend="tesseract"`) - классический вариант:
  - Требует установки Tesseract отдельно
  - Хорошо работает с печатным текстом

### Проблемы с кодировкой в консоли Windows

Если в консоли отображаются кракозябры, установите кодировку UTF-8:
```bash
chcp 65001
```

Или запускайте через PowerShell вместо CMD.

## 🔧 Разработка

### Архитектура

Приложение построено на модульной архитектуре с использованием интерфейсов:
- Каждый модуль реализует соответствующий интерфейс из `common/interfaces.py`
- Модули можно легко заменять, реализуя те же интерфейсы
- Контроллер (`AppController`) оркестрирует работу всех модулей

### Добавление нового модуля OCR

1. Создайте класс, наследующий `OCRModule` из `common/interfaces.py`
2. Реализуйте метод `recognize(screenshot: Screenshot) -> OCRResult`
3. Добавьте создание модуля в `core/module_manager.py`

### Добавление нового модуля перевода

1. Создайте класс, наследующий `TranslationModule`
2. Реализуйте метод `translate_batch(texts, source_lang, target_lang) -> List[str]`
3. Добавьте создание модуля в `core/module_manager.py`

### Запуск в режиме отладки

Установите в `core/config.py`:
```python
log_level: str = "debug"
```

Промежуточные результаты будут сохраняться в `.tmp/` для анализа.

## 📝 Лицензия

Этот проект распространяется под лицензией MIT. См. файл `LICENSE` для подробностей.

## 🤝 Вклад в проект

Вклад приветствуется! Пожалуйста:
1. Создайте форк репозитория
2. Создайте ветку для вашей функции (`git checkout -b feature/AmazingFeature`)
3. Зафиксируйте изменения (`git commit -m 'Add some AmazingFeature'`)
4. Отправьте в ветку (`git push origin feature/AmazingFeature`)
5. Откройте Pull Request

## 📧 Контакты

Если у вас есть вопросы или предложения, создайте Issue в репозитории.

---

**Приятного использования! 🚀**
