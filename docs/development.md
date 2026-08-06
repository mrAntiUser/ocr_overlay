# Разработка и проверка

## Поддерживаемое окружение

Основное проверенное окружение проекта — Windows 10/11 и Python 3.11 x64.
Используемый синтаксис типов требует Python 3.10+, однако полный набор ML-зависимостей
и Argos проверяется именно на Python 3.11.

Версии прямых зависимостей зафиксированы в каталоге `requirements/`. Установка по
умолчанию соответствует PaddleOCR + Ollama:

```powershell
python -m venv .env
.env\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Для разработки дополнительно установите:

```powershell
python -m pip install -r requirements/dev.txt
```

## CUDA, Torch и Paddle

Файл `requirements/ocr-paddle.txt` фиксирует CPU-пакет `paddlepaddle`. Для CUDA
следует выбрать совместимую сборку Paddle по официальной матрице вашей версии
драйвера/CUDA, удалить CPU-вариант и только затем включать `use_gpu_ocr`.

Аналогично, `torch==2.9.1` в optional-группах задаёт проверенную версию API, но
конкретную CPU/CUDA-сборку следует устанавливать согласно официальному selector
PyTorch. CUDA-сборки Torch и Paddle имеют независимые требования; наличие одного
рабочего GPU backend не гарантирует совместимость второго.

После изменения ML-стека проверьте импорт и один реальный вызов выбранного backend.
Unit-тесты намеренно не загружают модели и не проверяют CUDA.

## Команды качества

Полная локальная проверка:

```powershell
./scripts/check.ps1
```

Отдельные команды:

```powershell
python -m unittest discover -s tests -v
python -m compileall common core modules tests main.py
python -m ruff check common core modules tests main.py
python -m mypy common/pipeline.py common/translation.py core/config_schema.py
```

Форматирование выполняется отдельно, чтобы оно не смешивалось с функциональными
изменениями:

```powershell
./scripts/format.ps1
```

CI использует минимальный `requirements/ci.txt` на Linux и проверяет только логику,
не зависящую от Win32, реальных OCR-моделей и сетевых сервисов. Интерактивные
проверки overlay, выбора области и DPI остаются ручным Windows smoke-test.

## Чистое окружение

Для проверки установки создайте новое временное venv вне `.env`, установите нужную
группу зависимостей и выполните `scripts/check.ps1`. Не используйте полный
`requirements/all.txt`, если не требуется одновременно тестировать все backend:
он устанавливает несколько тяжёлых и частично дублирующихся ML-стеков.
