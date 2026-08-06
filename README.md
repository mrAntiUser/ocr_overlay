# OCR Overlay

[![Python](https://img.shields.io/badge/Python-3.11-blue.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows-lightgrey.svg)](https://www.microsoft.com/windows)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**Choose language:** 🇷🇺[ Русский](#-ocr-overlay) | 🇬🇧 [English](#-ocr-overlay-1)

---

## Демонстрация / Demo

### Примеры работы приложения

<div align="center">

**Cultic**  
![Cultic Demo](doc/screens/cultic.gif)

**Baldur's Gate 3**  
![Baldur's Gate 3 Demo](doc/screens/bg3_2.gif)

**Battlefield 6**  
![Battlefield 6 Demo](doc/screens/bf6_1.gif)

</div>

---

## 🇷🇺 OCR Overlay

Модульное Python-приложение для распознавания текста (OCR) и наложения перевода поверх окон в реальном времени. Поддерживает несколько движков OCR и переводчиков, работает с любыми окнами Windows.

### Содержание

- [Возможности](#-возможности-1)
- [Требования](#-требования-1)
- [Установка](#-установка-1)
- [Использование](#-использование-1)
- [Конфигурация](#-конфигурация-1)
- [Структура проекта](#-структура-проекта-1)
- [FAQ](#-faq-1)
- [Разработка](#-разработка-1)

### Возможности

- **Множественные движки OCR**: PaddleOCR, Tesseract, EasyOCR, HuggingFace TrOCR, docTR
- **Перевод текста**: Argos Translate (офлайн), HuggingFace Transformers, Google Translate, Yandex Cloud Translate, Ollama (LLM)
- **Два режима захвата**: захват окна целиком или интерактивный выбор области
- **Умная группировка текста**: автоматическое объединение слов в строки и абзацы с учётом размера шрифта
- **Гибкое размещение текста**: два алгоритма расчёта размещения перевода (dummy и linefit)
- **Наложение перевода**: прозрачный оверлей поверх исходного окна
- **Гибкая конфигурация**: все параметры настраиваются через код
- **Режим отладки**: сохранение промежуточных результатов для анализа

### Требования

- **ОС**: Windows 10/11
- **Python**: 3.11 x64 (основное проверенное окружение)
- **RAM**: минимум 4 GB (рекомендуется 8+ GB для больших моделей)
- **GPU**: опционально, ускоряет работу OCR и перевода

#### Дополнительные зависимости

- **Tesseract OCR** (опционально): требуется только при использовании `ocr_backend="tesseract"`
  - Скачать: <https://github.com/UB-Mannheim/tesseract/wiki>
  - Установить и добавить в PATH

### Установка

#### 1. Клонирование репозитория

```bash
git clone <repository-url>
cd ocr_overlay
```

#### 2. Создание виртуального окружения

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

#### 3. Установка зависимостей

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

#### 4. Первый запуск

```bash
# Windows
run.bat

# Или вручную
python main.py
```

При первом запуске некоторые модели (например, Argos Translate) могут автоматически загружаться из интернета.

### Использование

#### Быстрый старт

1. Запустите приложение:

   ```bash
   python main.py
   ```

2. Выберите действие:
   - **Для перевода**: нажмите горячую клавишу по умолчанию `Ctrl+Alt+Shift+F7`
   - **Для быстрого копирования**: нажмите `Ctrl+Alt+F7` (копирует текст в буфер обмена без перевода)

3. В зависимости от режима захвата:
   - **Режим "region"**: выберите область на экране мышью
   - **Режим "window"**: будет захвачено указанное окно или активное окно

4. Дождитесь обработки:
   - **При переводе**: OCR → группировка → перевод → отображение
   - **При копировании**: OCR → группировка → копирование в буфер → сообщение "copied" (закрывается автоматически)

5. Результат появится в виде оверлея поверх исходного окна (или сообщение "copied" при копировании)

6. Закройте оверлей: нажмите `ESC`, `Space`, `Enter` или кликните по нему (или дождитесь автозакрытия при копировании)

#### Горячие клавиши

- **Горячая клавиша захвата и перевода**: настраивается в `config.py` (по умолчанию `Ctrl+Alt+Shift+F7`)
  - Запускает полный процесс: захват → OCR → группировка → перевод → отображение
- **Горячая клавиша быстрого копирования**: настраивается в `config.py` (по умолчанию `Ctrl+Alt+F7`)
  - Запускает упрощённый процесс: захват → OCR → группировка → копирование в буфер обмена (без перевода)
  - Показывает сообщение "copied" в overlay и автоматически закрывает его через заданное время
- **Горячая клавиша перезагрузки конфигурации**: настраивается в `config.py` (по умолчанию `Ctrl+Shift+F7`)
  - Перечитывает `config.json` и применяет новые настройки без перезапуска приложения
  - Пересобирает контроллер и перерегистрирует горячие клавиши
- **Закрытие оверлея**: `ESC`, `Space`, `Enter` или клик мышью
- **Отмена обработки**: `ESC` во время загрузки

### Конфигурация

Все параметры настраиваются через файл `config.json` в корне проекта или напрямую в `core/config.py` через класс `AppConfig`.

#### Использование config.json

Приложение автоматически загружает настройки из файла `config.json` при запуске. Если файл не существует, используются значения по умолчанию из `core/config.py`.

**Создание конфигурационного файла:**
1. Скопируйте `config.example.json` в `config.json`
2. Отредактируйте `config.json` и измените нужные параметры
3. Сохраните файл
4. Нажмите горячую клавишу `Ctrl+Shift+F7` (по умолчанию) для применения изменений без перезапуска

**Особенности:**
- Ключи, начинающиеся с `"//"`, считаются комментариями и игнорируются
- Неизвестные ключи, неверные типы и значения останавливают загрузку с понятной ошибкой
- Формат конфигурации версионируется через `schema_version`
- Изменения применяются без перезапуска приложения по горячей клавише `hotkey_reload_config`

**Подробное описание всех параметров** см. в комментариях к классу `AppConfig` в файле `core/config.py`.

#### Основные параметры

```python
# Горячая клавиша для захвата и перевода
hotkey: str = "ctrl+alt+shift+F7"

# Горячая клавиша для быстрого копирования текста в буфер обмена (без перевода)
hotkey_copy_text: str = "ctrl+alt+F7"

# Горячая клавиша для перезагрузки конфигурации из config.json без перезапуска
hotkey_reload_config: str = "ctrl+shift+F7"

# Режим захвата: "window" или "region"
capture_mode: str = "region"

# Окно для захвата (если пусто - активное окно)
target_exe: str = ""  # например, "chrome.exe"
window_title_hint: str | None = None  # например, "GitHub"

# Задержка автозакрытия overlay при копировании текста (в секундах)
overlay_close_delay_s: float = 1.0  # 0.0 = закрыть сразу
```

#### OCR (распознавание текста)

```python
# Движок OCR: "paddleocr", "tesseract", "easyocr", "hf_trocr", "doctr"
ocr_backend: str = "paddleocr"

# Язык для PaddleOCR: "en", "ru", "en,ru" (несколько языков)
paddleocr_lang: str = "ru"

# Модель HuggingFace TrOCR (если ocr_backend="hf_trocr")
hf_ocr_model: str = "microsoft/trocr-base-printed"

# Разбивать ли большое изображение на части для TrOCR (если ocr_backend="hf_trocr")
# True - разбивать на перекрывающиеся регионы (рекомендуется для больших изображений)
# False - обрабатывать изображение целиком
hf_trocr_split_image: bool = True

# Максимальный размер изображения (по большей стороне) перед разбиением для TrOCR
# Если изображение больше и hf_trocr_split_image=True, оно будет разбито на части
hf_trocr_max_image_size: int = 512

# Перекрытие между частями изображения при разбиении для TrOCR (в пикселях)
# Используется только если hf_trocr_split_image=True
hf_trocr_overlap_pixels: int = 50

# Параметры docTR (если ocr_backend="doctr")
doctr_det_arch: str = "db_resnet50"  # Архитектура детектора
doctr_reco_arch: str = "crnn_vgg16_bn"  # Архитектура распознавателя
doctr_assume_straight_pages: bool = True  # Прямые страницы (быстрее)
```

#### Перевод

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

#### Группировка текста

```python
# Бэкенд группировки: "spatial" или "dummy"
text_grouping_backend: str = "spatial"

# Объединять ли строки в абзацы
merge_lines: bool = True

# Погрешность размера шрифта для определения разных абзацев (0.0-1.0)
# Используется в spatial группировке: если разница в размере шрифта больше этой погрешности,
# строки считаются разными абзацами. Значение 0.15 означает 15% погрешности.
font_size_tolerance: float = 0.15
```

#### Производительность (CPU/GPU)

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

#### Отображение и размещение текста

```python
# Режим вывода: "overlay" (наложение) или "file" (сохранение в файлы)
output_backend: str = "overlay"

# Путь к шрифту для отрисовки текста
font_path: str | None = r"C:/Windows/Fonts/arial.ttf"

# Метод расчёта размещения переведённого текста (layout)
# "dummy" - текущий алгоритм: подбирает размер шрифта так, чтобы весь текст поместился в bbox
# "linefit" - новый алгоритм: вычисляет размер шрифта по высоте боксов строк, выводит построчно
layout_backend: str = "dummy"

# Коэффициент масштабирования при автоматическом переносе текста (для layout_backend="dummy")
# Применяется только когда однострочный текст автоматически переносится на несколько строк
autowrap_multiline_font_scale: float = 0.5

# Коэффициент уменьшения размера шрифта для layout_backend="linefit"
# Используется когда перевод занимает больше строк, чем было распознано
# Шрифт уменьшается итеративно на этот коэффициент до тех пор, пока текст не уместится
linefit_shrink_coeff: float = 0.95

# Пытаться ли выводить перевод цветом, похожим на исходный цвет текста
# True - оценивает цвет исходного текста и рисует перевод этим цветом (если контраст достаточен)
# False - использует только чёрный/белый в зависимости от яркости фона
renderer_colorize_text: bool = False

# Порог контраста (по яркости) для решения, использовать ли цветной текст
# Используется только если renderer_colorize_text=True
# Меньше значение -> чаще используется цветной текст, больше -> чаще fallback на ч/б
renderer_contrast_threshold: float = 15.0

# Как подготавливать фон под перевод в bbox
# "blur" - размывать фон (Gaussian blur) для улучшения читаемости
# "solid" - закрашивать bbox оценённым цветом фона (доминирующий цвет в ROI)
renderer_background_mode: str = "blur"
```

#### Отладка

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

### FAQ

#### Как изменить горячие клавиши?

Откройте `config.json` (или `core/config.py`) и измените параметры:

```python
# Горячая клавиша для захвата и перевода
hotkey: str = "ctrl+alt+shift+F8"  # Ваша комбинация

# Горячая клавиша для быстрого копирования текста (без перевода)
hotkey_copy_text: str = "ctrl+alt+F8"  # Ваша комбинация

# Горячая клавиша для перезагрузки конфигурации
hotkey_reload_config: str = "ctrl+shift+F8"  # Ваша комбинация
```

**Примечание**: 
- Если вы используете `config.json`, после изменения нажмите `hotkey_reload_config` для применения без перезапуска
- Для быстрого копирования также можно настроить задержку автозакрытия overlay:
```python
overlay_close_delay_s: float = 2.0  # Окно закроется через 2 секунды после показа "copied"
```

#### Почему перевод не работает?

1. **Argos Translate**: требует Python ≤3.11. Если используете Python 3.12+, переключитесь на `translation_backend="hf"`, `"googletrans"` или `"yandex"`.
2. **Модели не загружены**: при первом запуске модели загружаются автоматически. Убедитесь, что есть интернет-соединение.
3. **Неправильные языки**: проверьте, что `source_lang` и `target_lang` поддерживаются выбранным бэкендом.
4. **googletrans заблокирован**: если `translation_backend="googletrans"` не работает, попробуйте изменить `googletrans_service_urls` или переключитесь на другой бэкенд (например, `"yandex"`).
5. **Нет интернета**: googletrans и yandex требуют интернет-соединение. Для офлайн-работы используйте `translation_backend="argos"`, `"hf"` или `"ollama"` (если Ollama сервер запущен локально).
6. **Yandex Translate**: убедитесь, что указаны `yandex_translate_folder_id` и один из способов аутентификации (`yandex_translate_api_key` или `yandex_translate_iam_token`). См. раздел "Как настроить Yandex Cloud Translate?" ниже.
7. **Ollama**: убедитесь, что Ollama сервер запущен и доступен по адресу `ollama_url`, а модель `ollama_model` установлена. См. раздел "Как настроить Ollama?" ниже.

#### Как использовать config.json для настройки?

1. Скопируйте `config.example.json` в `config.json` в корне проекта
2. Отредактируйте `config.json` и измените нужные параметры
3. Сохраните файл
4. Нажмите горячую клавишу `Ctrl+Shift+F7` (по умолчанию) для применения изменений

**Преимущества:**
- Не нужно редактировать код Python
- Можно комментировать параметры (ключи, начинающиеся с `"//"`)
- Изменения применяются без перезапуска приложения
- Если файл не существует или содержит ошибки, используются значения по умолчанию

**Примечание**: Подробное описание всех параметров см. в комментариях к классу `AppConfig` в файле `core/config.py`.

#### Как использовать GPU для ускорения?

В `config.json` (или `core/config.py`) установите параметры:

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

#### Как сохранить результаты в файлы вместо оверлея?

В `config.json` (или `core/config.py`) установите:

```python
output_backend: str = "file"
```

Результаты будут сохраняться в папку `outputs/`.

#### Как работает режим "region"?

В режиме `capture_mode="region"`:

1. Нажмите горячую клавишу
2. Появится затемнённый экран
3. Зажмите левую кнопку мыши и выделите область
4. Отпустите кнопку - выбранная область будет обработана
5. Нажмите `ESC` для отмены

#### Как перезагрузить конфигурацию без перезапуска?

1. Отредактируйте `config.json` и сохраните изменения
2. Нажмите горячую клавишу `hotkey_reload_config` (по умолчанию `Ctrl+Shift+F7`)
3. Приложение перечитает конфигурацию, пересоберёт контроллер и перерегистрирует горячие клавиши

**Примечание**: Если во время перезагрузки выполняется обработка (OCR/перевод), перезагрузка будет пропущена. Попробуйте ещё раз после завершения обработки.

#### Как работает группировка текста в абзацы?

Модуль `spatial` группировки использует эвристические правила для объединения строк в абзацы:

1. **Размер шрифта**: Строки с разным размером шрифта (с погрешностью `font_size_tolerance`, по умолчанию 15%) считаются разными абзацами. Используется медиана высот исходных элементов для более стабильного сравнения (устойчива к заглавным буквам).

2. **Расстояние между строками**: Если расстояние между строками больше двух третей высоты верхней строки, они считаются разными абзацами.

3. **Короткие строки**: Строка, которая короче двух третей от максимальной ширины всех строк в текущем блоке, считается последней в абзаце. Следующая строка начинает новый абзац.

Эти правила помогают правильно разделять текст на абзацы, учитывая визуальную структуру документа.

#### Как настроить для работы офлайн?

1. Используйте `translation_backend="argos"` с локальной моделью:

   ```python
   argos_model_path: str = "./.argos/translate-en_ru-1_9.argosmodel"
   ```

2. Скачайте модель Argos заранее и укажите путь к файлу `.argosmodel`
3. Для OCR используйте `ocr_backend="paddleocr"`, `"tesseract"` или `"doctr"` (работают офлайн после первой загрузки моделей)
4. **Важно**:
   - `translation_backend="googletrans"` и `"yandex"` требуют интернет-соединение и не работают офлайн
   - `translation_backend="ollama"` может работать офлайн, если Ollama сервер запущен локально и модель установлена

#### Как настроить Yandex Cloud Translate?

1. **Зарегистрируйтесь в Yandex Cloud**:
   - Перейдите на <https://cloud.yandex.ru/>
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
   - Установите Yandex CLI: <https://cloud.yandex.ru/docs/cli/quickstart>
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

#### Как настроить Ollama?

1. **Установите Ollama**:
   - Скачайте и установите Ollama с официального сайта: <https://ollama.ai/>
   - Для Windows: скачайте установщик и запустите его
   - Для Linux/Mac: следуйте инструкциям на сайте

2. **Запустите Ollama сервер**:
   - После установки Ollama сервер обычно запускается автоматически
   - Проверьте, что сервер работает: откройте <http://127.0.0.1:11434> в браузере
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

#### Какой бэкенд перевода выбрать?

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

#### Какой OCR бэкенд выбрать?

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

#### Какой алгоритм размещения текста выбрать?

- **dummy** (`layout_backend="dummy"`) - текущий алгоритм (по умолчанию):
  - Подбирает размер шрифта так, чтобы весь текст поместился в ограничивающий прямоугольник (bbox)
  - При необходимости вставляет переносы строк ('\n')
  - При авто-переносе (когда вход был одной строкой) дополнительно уменьшает шрифт на коэффициент `autowrap_multiline_font_scale` (по умолчанию 0.5)
  - Подходит для большинства случаев

- **linefit** (`layout_backend="linefit"`) - новый алгоритм для точного построчного размещения:
  - Вычисляет базовый размер шрифта по высоте бокса каждой распознанной строки
  - Запоминает координаты строк и выводит перевод построчно в эти координаты
  - Если перевод занимает больше строк, чем было распознано, уменьшает шрифт итеративно на коэффициент `linefit_shrink_coeff` (по умолчанию 0.95) до тех пор, пока весь текст не уместится в исходное количество строк
  - Если перевод занимает меньше строк, использует размер шрифта для фактического количества строк
  - Обеспечивает более точную "привязку" перевода к распознанным строкам
  - Рекомендуется для случаев, когда важно сохранить визуальное соответствие между оригинальными и переведёнными строками

#### Проблемы с кодировкой в консоли Windows

Если в консоли отображаются кракозябры, установите кодировку UTF-8:

```bash
chcp 65001
```

Или запускайте через PowerShell вместо CMD.

### Разработка

#### Архитектура

Приложение построено на модульной архитектуре с использованием интерфейсов:

- Каждый модуль реализует соответствующий интерфейс из `common/interfaces.py`
- Модули можно легко заменять, реализуя те же интерфейсы
- Контроллер (`AppController`) оркестрирует работу всех модулей

#### Добавление нового модуля OCR

1. Создайте класс, наследующий `OCRModule` из `common/interfaces.py`
2. Реализуйте метод `recognize(screenshot: Screenshot) -> OCRResult`
3. Зарегистрируйте фабрику через `register_backend` в `core/module_manager.py`

#### Добавление нового модуля перевода

1. Создайте класс, наследующий `TranslationModule`
2. Реализуйте `translate_batch`; legacy `list[str]` будет адаптирован к `TranslationBatchResult` автоматически
3. Зарегистрируйте фабрику через `register_backend` в `core/module_manager.py`

#### Запуск в режиме отладки

Установите в `core/config.py`:

```python
log_level: str = "debug"
```

Промежуточные результаты будут сохраняться в `.tmp/` для анализа.

### Лицензия

Этот проект распространяется под лицензией MIT. См. файл `LICENSE` для подробностей.

### Вклад в проект

Вклад приветствуется! Пожалуйста:

1. Создайте форк репозитория
2. Создайте ветку для вашей функции (`git checkout -b feature/AmazingFeature`)
3. Зафиксируйте изменения (`git commit -m 'Add some AmazingFeature'`)
4. Отправьте в ветку (`git push origin feature/AmazingFeature`)
5. Откройте Pull Request

### Контакты

Если у вас есть вопросы или предложения, создайте Issue в репозитории.

---

**Приятного использования!**

---

## Demo

### Application Examples

<div align="center">

**Cultic**  
![Cultic Demo](doc/screens/cultic.gif)

**Baldur's Gate 3**  
![Baldur's Gate 3 Demo](doc/screens/bg3_2.gif)

**Battlefield 6**  
![Battlefield 6 Demo](doc/screens/bf6_1.gif)

</div>

---

## 🇬🇧 OCR Overlay

A modular Python application for real-time text recognition (OCR) and translation overlay on windows. Supports multiple OCR engines and translation backends, works with any Windows window.

### Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Usage](#usage)
- [Configuration](#configuration)
- [Project Structure](#project-structure)
- [FAQ](#faq)
- [Development](#development)

### Features

- **Multiple OCR engines**: PaddleOCR, Tesseract, EasyOCR, HuggingFace TrOCR, docTR
- **Text translation**: Argos Translate (offline), HuggingFace Transformers, Google Translate, Yandex Cloud Translate, Ollama (LLM)
- **Two capture modes**: full window capture or interactive region selection
- **Smart text grouping**: automatic word merging into lines and paragraphs with font size awareness
- **Flexible text placement**: two algorithms for translation placement calculation (dummy and linefit)
- **Translation overlay**: transparent overlay over the source window
- **Flexible configuration**: all parameters adjustable via code
- **Debug mode**: saves intermediate results for analysis

### Requirements

- **OS**: Windows 10/11
- **Python**: 3.11 x64 (primary tested environment)
- **RAM**: minimum 4 GB (recommended 8+ GB for large models)
- **GPU**: optional, accelerates OCR and translation

#### Additional dependencies

- **Tesseract OCR** (optional): required only when using `ocr_backend="tesseract"`
  - Download: <https://github.com/UB-Mannheim/tesseract/wiki>
  - Install and add to PATH

### Installation

#### 1. Clone the repository

```bash
git clone <repository-url>
cd ocr_overlay
```

#### 2. Create a virtual environment

**Windows (PowerShell/CMD):**

```bash
# Automatically
create_venv.bat

# Or manually
python -m venv .env
.env\Scripts\activate
```

**Linux/Mac:**

```bash
python3 -m venv .env
source .env/bin/activate
```

#### 3. Install dependencies

**Windows:**

```bash
# Automatically
install_venv.bat

# Or manually
pip install --upgrade pip
pip install -r requirements.txt
```

**Linux/Mac:**

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

> **Note**: Installation may take several minutes as it includes downloading machine learning models.

#### 4. First run

```bash
# Windows
run.bat

# Or manually
python main.py
```

On first run, some models (e.g., Argos Translate) may be downloaded automatically from the internet.

### Usage

#### Quick start

1. Launch the application:

   ```bash
   python main.py
   ```

2. Choose an action:
   - **For translation**: press the default hotkey `Ctrl+Alt+Shift+F7`
   - **For quick copy**: press `Ctrl+Alt+F7` (copies text to clipboard without translation)

3. Depending on capture mode:
   - **"region" mode**: select an area on screen with your mouse
   - **"window" mode**: the specified window or active window will be captured

4. Wait for processing:
   - **For translation**: OCR → grouping → translation → display
   - **For copying**: OCR → grouping → copy to clipboard → "copied" message (closes automatically)

5. The result appears as an overlay over the source window (or "copied" message for copying)

6. Close the overlay: press `ESC`, `Space`, `Enter` or click on it (or wait for auto-close when copying)

#### Hotkeys

- **Capture and translation hotkey**: configured in `config.py` (default `Ctrl+Alt+Shift+F7`)
  - Starts full process: capture → OCR → grouping → translation → display
- **Quick copy hotkey**: configured in `config.py` (default `Ctrl+Alt+F7`)
  - Starts simplified process: capture → OCR → grouping → copy to clipboard (no translation)
  - Shows "copied" message in overlay and auto-closes it after specified time
- **Config reload hotkey**: configured in `config.py` (default `Ctrl+Shift+F7`)
  - Reloads `config.json` and applies new settings without restarting the application
  - Rebuilds controller and re-registers hotkeys
- **Close overlay**: `ESC`, `Space`, `Enter` or mouse click
- **Cancel processing**: `ESC` during loading

### Configuration

All parameters are configured via `config.json` file in the project root or directly in `core/config.py` via the `AppConfig` class.

#### Using config.json

The application automatically loads settings from `config.json` on startup. If the file doesn't exist, default values from `core/config.py` are used.

**Creating configuration file:**
1. Copy `config.example.json` to `config.json`
2. Edit `config.json` and modify needed parameters
3. Save the file
4. Press hotkey `Ctrl+Shift+F7` (default) to apply changes without restart

**Features:**
- Keys starting with `"//"` are treated as comments and ignored
- Unknown keys, invalid types, and invalid values stop loading with a clear error
- On load errors, default values are used
- Changes are applied without restart via `hotkey_reload_config` hotkey

**Detailed description of all parameters** see in comments to the `AppConfig` class in `core/config.py`.

#### Main parameters

```python
# Hotkey for capture and translation
hotkey: str = "ctrl+alt+shift+F7"

# Hotkey for quick text copy to clipboard (without translation)
hotkey_copy_text: str = "ctrl+alt+F7"

# Hotkey for reloading configuration from config.json without restart
hotkey_reload_config: str = "ctrl+shift+F7"

# Capture mode: "window" or "region"
capture_mode: str = "region"

# Window to capture (if empty - active window)
target_exe: str = ""  # e.g., "chrome.exe"
window_title_hint: str | None = None  # e.g., "GitHub"

# Auto-close delay for overlay when copying text (in seconds)
overlay_close_delay_s: float = 1.0  # 0.0 = close immediately
```

#### OCR (text recognition)

```python
# OCR engine: "paddleocr", "tesseract", "easyocr", "hf_trocr", "doctr"
ocr_backend: str = "paddleocr"

# Language for PaddleOCR: "en", "ru", "en,ru" (multiple languages)
paddleocr_lang: str = "ru"

# HuggingFace TrOCR model (if ocr_backend="hf_trocr")
hf_ocr_model: str = "microsoft/trocr-base-printed"

# Whether to split large image into parts for TrOCR (if ocr_backend="hf_trocr")
# True - split into overlapping regions (recommended for large images)
# False - process image as a whole
hf_trocr_split_image: bool = True

# Maximum image size (by larger side) before splitting for TrOCR
# If image is larger and hf_trocr_split_image=True, it will be split into parts
hf_trocr_max_image_size: int = 512

# Overlap between image parts when splitting for TrOCR (in pixels)
# Used only if hf_trocr_split_image=True
hf_trocr_overlap_pixels: int = 50

# docTR parameters (if ocr_backend="doctr")
doctr_det_arch: str = "db_resnet50"  # Detector architecture
doctr_reco_arch: str = "crnn_vgg16_bn"  # Recognizer architecture
doctr_assume_straight_pages: bool = True  # Straight pages (faster)
```

#### Translation

```python
# Translation engine: "argos" (offline), "hf" (HuggingFace), "googletrans" (online), "yandex" (online) or "ollama" (LLM via Ollama server)
translation_backend: str = "googletrans"

# Translation languages
source_lang: str | None = "en"  # None = auto-detect (for googletrans uses "auto")
target_lang: str = "ru"

# HuggingFace model (if translation_backend="hf")
hf_translation_model: str = "facebook/m2m100_1.2B"

# Path to local Argos model (optional, for offline work)
argos_model_path: str | None = "./.argos/translate-en_ru-1_9.argosmodel"

# Google Translate service URLs (if translation_backend="googletrans")
googletrans_service_urls: list[str] = ["translate.googleapis.com"]

# Yandex Cloud Translate parameters (if translation_backend="yandex")
yandex_translate_folder_id: str | None = None  # Yandex Cloud folder ID (required)
yandex_translate_api_key: str | None = None  # API key (either api_key or iam_token)
yandex_translate_iam_token: str | None = None  # IAM token (either api_key or iam_token)
yandex_translate_endpoint: str = "https://translate.api.cloud.yandex.net/translate/v2/translate"
yandex_translate_timeout_s: float = 20.0  # Request timeout in seconds

# Ollama parameters (if translation_backend="ollama")
ollama_url: str = "localhost:11434"
ollama_model: str = "huihui_ai/hunyuan-mt-abliterated:latest"
ollama_prompt: str = "You are a professional translator. Translate from English to Russian. Return only the translation"
```

#### Text grouping

```python
# Grouping backend: "spatial" or "dummy"
text_grouping_backend: str = "spatial"

# Whether to merge lines into paragraphs
merge_lines: bool = True

# Font size tolerance for determining different paragraphs (0.0-1.0)
# Used in spatial grouping: if font size difference exceeds this tolerance,
# lines are considered different paragraphs. Value 0.15 means 15% tolerance.
font_size_tolerance: float = 0.15
```

#### Performance (CPU/GPU)

```python
# Use GPU for text recognition (OCR)
# True - use GPU if available
# False - use CPU (default)
use_gpu_ocr: bool = False

# Use GPU for text translation
# True - use GPU if available (only for translation_backend="hf")
# False - use CPU (default)
# Note: Argos Translate works only on CPU
use_gpu_translation: bool = False
```

#### Display and text placement

```python
# Output mode: "overlay" (overlay) or "file" (save to files)
output_backend: str = "overlay"

# Path to font for text rendering
font_path: str | None = r"C:/Windows/Fonts/arial.ttf"

# Method for calculating translated text placement (layout)
# "dummy" - current algorithm: adjusts font size to fit all text in bbox
# "linefit" - new algorithm: calculates font size based on line box heights, outputs line by line
layout_backend: str = "dummy"

# Scaling factor for automatic text wrapping (for layout_backend="dummy")
# Applied only when single-line text is automatically wrapped to multiple lines
autowrap_multiline_font_scale: float = 0.5

# Font size reduction coefficient for layout_backend="linefit"
# Used when translation takes more lines than were recognized
# Font is iteratively reduced by this coefficient until all text fits
linefit_shrink_coeff: float = 0.95

# Whether to output translation in color similar to original text color
# True - estimates original text color and draws translation in that color (if contrast is sufficient)
# False - uses only black/white depending on background brightness
renderer_colorize_text: bool = False

# Contrast threshold (by brightness) for deciding whether to use colored text
# Used only if renderer_colorize_text=True
# Lower value -> colored text used more often, higher -> more fallback to black/white
renderer_contrast_threshold: float = 15.0

# How to prepare background under translation in bbox
# "blur" - blur background (Gaussian blur) to improve readability
# "solid" - fill bbox with estimated background color (dominant color in ROI)
renderer_background_mode: str = "solid"
```

#### Debugging

```python
# Logging level: "info" or "debug"
log_level: str = "debug"
```

In `debug` mode, intermediate results are saved to `.tmp/` folder:

- `capture_*.png` - original screenshots
- `paddleocr_*.png/json` - PaddleOCR OCR results (if supported)
- `doctr_input_*.png` - input images for docTR
- `doctr_export_*.json` - structured docTR results (blocks/lines/words)
- `translation_*.txt` - texts before and after translation
- `result_*.png` - final rendering result

> **Detailed description of all parameters** see in comments to the `AppConfig` class in `core/config.py`.

### FAQ

#### How to change hotkeys?

Open `config.json` (or `core/config.py`) and modify parameters:

```python
# Hotkey for capture and translation
hotkey: str = "ctrl+alt+shift+F8"  # Your combination

# Hotkey for quick text copy (without translation)
hotkey_copy_text: str = "ctrl+alt+F8"  # Your combination

# Hotkey for reloading configuration
hotkey_reload_config: str = "ctrl+shift+F8"  # Your combination
```

**Note**: 
- If using `config.json`, after changes press `hotkey_reload_config` to apply without restart
- For quick copy, you can also configure overlay auto-close delay:
```python
overlay_close_delay_s: float = 2.0  # Window will close 2 seconds after showing "copied"
```

#### Why doesn't translation work?

1. **Argos Translate**: requires Python ≤3.11. If using Python 3.12+, switch to `translation_backend="hf"`, `"googletrans"` or `"yandex"`.
2. **Models not loaded**: on first run models are downloaded automatically. Ensure internet connection.
3. **Wrong languages**: check that `source_lang` and `target_lang` are supported by the selected backend.
4. **googletrans blocked**: if `translation_backend="googletrans"` doesn't work, try changing `googletrans_service_urls` or switch to another backend (e.g., `"yandex"`).
5. **No internet**: googletrans and yandex require internet connection. For offline work use `translation_backend="argos"`, `"hf"` or `"ollama"` (if Ollama server runs locally).
6. **Yandex Translate**: ensure `yandex_translate_folder_id` and one authentication method (`yandex_translate_api_key` or `yandex_translate_iam_token`) are specified. See "How to set up Yandex Cloud Translate?" below.
7. **Ollama**: ensure Ollama server is running and accessible at `ollama_url`, and model `ollama_model` is installed. See "How to set up Ollama?" below.

#### How to use config.json for configuration?

1. Copy `config.example.json` to `config.json` in the project root
2. Edit `config.json` and modify needed parameters
3. Save the file
4. Press hotkey `Ctrl+Shift+F7` (default) to apply changes

**Advantages:**
- No need to edit Python code
- Can comment parameters (keys starting with `"//"`)
- Changes are applied without restarting the application
- Missing files use defaults; invalid files are rejected by the versioned schema

**Note**: Detailed description of all parameters see in comments to the `AppConfig` class in `core/config.py`.

#### How to use GPU for acceleration?

In `config.json` (or `core/config.py`) set parameters:

```python
# Use GPU for OCR (text recognition)
use_gpu_ocr: bool = True

# Use GPU for translation
use_gpu_translation: bool = True
```

**Notes:**

- GPU is used only if CUDA is available and appropriate drivers are installed
- If GPU is unavailable, CPU is used automatically
- GPU operation requires installed CUDA Toolkit and compatible NVIDIA graphics card
- Argos Translate works only on CPU (doesn't support GPU)

#### How to save results to files instead of overlay?

In `config.json` (or `core/config.py`) set:

```python
output_backend: str = "file"
```

Results will be saved to `outputs/` folder.

#### How does "region" mode work?

In `capture_mode="region"`:

1. Press hotkey
2. Screen becomes dimmed
3. Hold left mouse button and select area
4. Release button - selected area will be processed
5. Press `ESC` to cancel

#### How to reload configuration without restart?

1. Edit `config.json` and save changes
2. Press hotkey `hotkey_reload_config` (default `Ctrl+Shift+F7`)
3. Application will reload configuration, rebuild controller and re-register hotkeys

**Note**: If processing (OCR/translation) is in progress during reload, reload will be skipped. Try again after processing completes.

#### How does text grouping into paragraphs work?

The `spatial` grouping module uses heuristic rules to merge lines into paragraphs:

1. **Font size**: Lines with different font size (with `font_size_tolerance`, default 15%) are considered different paragraphs. Median of original element heights is used for more stable comparison (resistant to capital letters).

2. **Distance between lines**: If distance between lines exceeds two-thirds of the upper line's height, they are considered different paragraphs.

3. **Short lines**: A line shorter than two-thirds of the maximum width of all lines in the current block is considered the last in a paragraph. Next line starts a new paragraph.

These rules help correctly split text into paragraphs, considering visual document structure.

#### How to set up for offline work?

1. Use `translation_backend="argos"` with local model:

   ```python
   argos_model_path: str = "./.argos/translate-en_ru-1_9.argosmodel"
   ```

2. Download Argos model beforehand and specify path to `.argosmodel` file
3. For OCR use `ocr_backend="paddleocr"`, `"tesseract"` or `"doctr"` (work offline after initial model download)
4. **Important**:
   - `translation_backend="googletrans"` and `"yandex"` require internet connection and don't work offline
   - `translation_backend="ollama"` can work offline if Ollama server runs locally and model is installed

#### How to set up Yandex Cloud Translate?

1. **Register in Yandex Cloud**:
   - Go to <https://cloud.yandex.ru/>
   - Create account or log into existing

2. **Create a folder**:
   - In Yandex Cloud console create a new folder
   - Copy folder ID (usually starts with "b1g")

3. **Get API key or IAM token**:

   **Option A: API key (recommended for long-term use)**
   - In console go to "Service accounts"
   - Create service account or select existing
   - Create API key for service account
   - Copy key (shown only once!)

   **Option B: IAM token (temporary, valid ~12 hours)**
   - Install Yandex CLI: <https://cloud.yandex.ru/docs/cli/quickstart>
   - Execute: `yc iam create-token`
   - Copy token from output

4. **Configure in config.py**:

   ```python
   translation_backend: str = "yandex"
   yandex_translate_folder_id: str = "b1g1234567890abcdef"  # Your folder ID
   yandex_translate_api_key: str = "AQVN1234567890abcdef..."  # Your API key
   # OR
   yandex_translate_iam_token: str = "t1.1234567890abcdef..."  # Your IAM token
   ```

5. **Test operation**:
   - Launch application and try to translate text
   - Check application logs if errors occur

**Note**: Yandex Cloud Translate may have request limits depending on tariff. Check limits in Yandex Cloud console.

#### How to set up Ollama?

1. **Install Ollama**:
   - Download and install Ollama from official site: <https://ollama.ai/>
   - For Windows: download installer and run it
   - For Linux/Mac: follow website instructions

2. **Start Ollama server**:
   - After installation Ollama server usually starts automatically
   - Check server is running: open <http://127.0.0.1:11434> in browser
   - Or execute: `curl http://127.0.0.1:11434/api/tags` (should return model list)

3. **Install translation model**:

   **Option A: Specialized translation model (recommended)**

   ```bash
   ollama pull huihui_ai/hunyuan-mt-abliterated:latest
   ```

   **Option B: Universal LLM model**

   ```bash
   ollama pull llama3:latest
   # or
   ollama pull mistral:latest
   # or
   ollama pull qwen2.5:latest
   ```

   Check installed models: `ollama list`

4. **Configure in config.py**:

   ```python
   translation_backend: str = "ollama"
   ollama_url: str = "127.0.0.1:11434"  # Local server
   # or for remote server:
   # ollama_url: str = "http://192.168.1.10:11434"

   ollama_model: str = "huihui_ai/hunyuan-mt-abliterated:latest"  # Your model

   ollama_prompt: str = (
       "You are a professional translator. "
       "Translate text from English to Russian. "
       "Return only translation without explanations."
   )

   ollama_timeout_s: float = 60.0  # Timeout for LLM (may generate slowly)
   ```

5. **Test operation**:
   - Launch application and try to translate text
   - Check application logs if errors occur
   - Ensure Ollama server is running and model installed

**Notes**:

- For local use specialized translation model is recommended
- Universal LLM models (llama3, mistral) require good prompt for quality translation
- Translation speed depends on model and hardware (CPU/GPU)
- For remote server ensure port 11434 is accessible in network
- LLM models may generate responses slowly, especially for large texts - increase `ollama_timeout_s` if needed

#### Which translation backend to choose?

- **googletrans** (`translation_backend="googletrans"`) - recommended for most cases:
  - Lightweight, no model installation required
  - Good translation quality (Google Translate)
  - Supports many languages
  - Requires internet connection
  - Uses unofficial API (may be unstable)

- **yandex** (`translation_backend="yandex"`) - for stable operation:
  - Official Yandex Cloud API (stable, reliable)
  - Good translation quality (Yandex Translate)
  - Batch translation in single request (efficient)
  - Requires Yandex Cloud setup (creating folder, obtaining keys)
  - Requires internet connection

- **ollama** (`translation_backend="ollama"`) - for using LLM models:
  - Use local or remote LLM models via Ollama
  - Flexibility in model choice (specialized translation models or universal LLMs)
  - Work with local server (data privacy)
  - Support for custom prompts to adjust translation quality
  - Requires running Ollama server and installed model
  - May be slower than specialized translation APIs

- **Argos Translate** (`translation_backend="argos"`) - for offline work:
  - Works without internet after model installation
  - Fast and lightweight
  - Requires Python ≤3.11

- **HuggingFace** (`translation_backend="hf"`) - for maximum quality:
  - High translation quality
  - GPU support for acceleration
  - Requires more resources and memory

#### Which OCR backend to choose?

- **PaddleOCR** (`ocr_backend="paddleocr"`) - recommended for most cases:
  - Good balance of accuracy and speed
  - Excellent Cyrillic and Latin support
  - Works offline after installation

- **docTR** (`ocr_backend="doctr"`) - for structured documents:
  - Two-stage recognition (detection + recognition)
  - Precise coordinates for each element
  - Works well with documents and screenshots

- **TrOCR** (`ocr_backend="hf_trocr"`) - for simple text:
  - Neural network model, requires GPU for speed
  - May skip text on large images

- **EasyOCR** (`ocr_backend="easyocr"`) - easy to use:
  - Easy to set up, but slower than others

- **Tesseract** (`ocr_backend="tesseract"`) - classic option:
  - Requires separate Tesseract installation
  - Works well with printed text

#### Which text placement algorithm to choose?

- **dummy** (`layout_backend="dummy"`) - current algorithm (default):
  - Adjusts font size so all text fits in bounding box (bbox)
  - Inserts line breaks ('\n') if needed
  - For auto-wrapping (when input was single line) additionally reduces font by `autowrap_multiline_font_scale` coefficient (default 0.5)
  - Suitable for most cases

- **linefit** (`layout_backend="linefit"`) - new algorithm for precise line-by-line placement:
  - Calculates base font size from each recognized line's box height
  - Remembers line coordinates and outputs translation line by line to these coordinates
  - If translation takes more lines than recognized, iteratively reduces font by `linefit_shrink_coeff` coefficient (default 0.95) until all text fits into original line count
  - If translation takes fewer lines, uses font size for actual line count
  - Provides more precise "alignment" of translation to recognized lines
  - Recommended when visual correspondence between original and translated lines is important

#### Encoding issues in Windows console

If console displays garbled characters, set UTF-8 encoding:

```bash
chcp 65001
```

Or use PowerShell instead of CMD.

### Development

#### Architecture

Application is built on modular architecture using interfaces:

- Each module implements corresponding interface from `common/interfaces.py`
- Modules can be easily replaced by implementing same interfaces
- Controller (`AppController`) orchestrates all modules

#### Adding new OCR module

1. Create class inheriting `OCRModule` from `common/interfaces.py`
2. Implement method `recognize(screenshot: Screenshot) -> OCRResult`
3. Register its factory with `register_backend` in `core/module_manager.py`

#### Adding new translation module

1. Create class inheriting `TranslationModule`
2. Implement `translate_batch`; legacy `list[str]` results are adapted to `TranslationBatchResult` automatically
3. Register its factory with `register_backend` in `core/module_manager.py`

#### Running in debug mode

Set in `core/config.py`:

```python
log_level: str = "debug"
```

Intermediate results will be saved to `.tmp/` for analysis.

### License

This project is licensed under the MIT License. See the `LICENSE` file for details.

### Contributing

Contributions are welcome! Please:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

### Contacts

If you have questions or suggestions, create an Issue in the repository.

---

**Enjoy using!**