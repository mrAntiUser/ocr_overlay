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

- 🔍 **Множественные движки OCR**: PaddleOCR, Tesseract, EasyOCR, HuggingFace TrOCR
- 🌐 **Перевод текста**: Argos Translate (офлайн) и HuggingFace Transformers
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
# Движок OCR: "paddleocr", "tesseract", "easyocr", "hf_trocr"
ocr_backend: str = "paddleocr"

# Язык для PaddleOCR: "en", "ru", "en,ru" (несколько языков)
paddleocr_lang: str = "ru"

# Модель HuggingFace TrOCR (если ocr_backend="hf_trocr")
hf_ocr_model: str = "microsoft/trocr-base-printed"
```

### Перевод

```python
# Движок перевода: "argos" (офлайн) или "hf" (HuggingFace)
translation_backend: str = "argos"

# Языки перевода
source_lang: str | None = "en"  # None = автоопределение
target_lang: str = "ru"

# Модель HuggingFace (если translation_backend="hf")
hf_translation_model: str = "facebook/m2m100_1.2B"

# Путь к локальной модели Argos (опционально, для офлайн-работы)
argos_model_path: str | None = "./.argos/translate-en_ru-1_9.argosmodel"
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
- `paddleocr_*.png/json` - результаты OCR (если поддерживается)
- `translation_*.txt` - тексты до и после перевода
- `result_*.png` - финальный результат рендеринга

> **Подробное описание всех параметров** см. в комментариях к классу `AppConfig` в файле `core/config.py`.

## 📁 Структура проекта

```
ocr_overlay/
├── core/                    # Основные модули приложения
│   ├── app_controller.py    # Контроллер, оркестрирующий все модули
│   ├── config.py            # Конфигурация приложения
│   ├── hotkeys.py           # Управление горячими клавишами
│   ├── logger.py            # Система логирования
│   ├── module_manager.py    # Фабрика создания модулей
│   └── window_manager.py   # Работа с окнами Windows
│
├── modules/                 # Модули обработки
│   ├── ocr/                 # Движки OCR
│   │   ├── paddleocr_ocr.py
│   │   ├── tesseract_ocr.py
│   │   ├── easyocr_ocr.py
│   │   └── hf_trocr.py
│   │
│   ├── translation/         # Движки перевода
│   │   ├── argos.py
│   │   └── hf_translator.py
│   │
│   ├── text_grouping/       # Группировка текста
│   │   └── spatial.py
│   │
│   ├── layout/              # Расчёт размещения текста
│   │   └── dummy.py
│   │
│   ├── render/              # Отрисовка результата
│   │   └── basic.py
│   │
│   ├── screenshot/         # Захват экрана
│   │   ├── composite.py
│   │   └── region_selector.py
│   │
│   └── output/             # Вывод результата
│       ├── overlay_window.py
│       └── file_output.py
│
├── common/                  # Общие интерфейсы и модели
│   ├── interfaces.py       # Абстрактные интерфейсы модулей
│   └── models.py           # Модели данных
│
├── outputs/                 # Сохранённые результаты (если output_backend="file")
├── .tmp/                    # Отладочные файлы (если log_level="debug")
│
├── main.py                  # Точка входа приложения
├── requirements.txt         # Зависимости Python
├── run.bat                  # Скрипт запуска (Windows)
├── create_venv.bat          # Создание виртуального окружения
├── install_venv.bat         # Установка зависимостей
└── README.md                # Этот файл
```

## ❓ FAQ

### Как изменить горячую клавишу?

Откройте `core/config.py` и измените параметр `hotkey`:
```python
hotkey: str = "ctrl+alt+shift+F8"  # Ваша комбинация
```

### Почему перевод не работает?

1. **Argos Translate**: требует Python ≤3.11. Если используете Python 3.12+, переключитесь на `translation_backend="hf"`.
2. **Модели не загружены**: при первом запуске модели загружаются автоматически. Убедитесь, что есть интернет-соединение.
3. **Неправильные языки**: проверьте, что `source_lang` и `target_lang` поддерживаются выбранным бэкендом.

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
3. Для OCR используйте `ocr_backend="paddleocr"` или `"tesseract"` (работают офлайн)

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
