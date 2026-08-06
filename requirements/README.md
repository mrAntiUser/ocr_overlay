# Группы зависимостей

`requirements.txt` устанавливает рабочий набор по умолчанию: базовый Windows
runtime и PaddleOCR. Ollama обращается к HTTP API и дополнительных Python-пакетов
не требует.

Для другого backend сначала установите базовый набор, затем нужную группу:

```powershell
python -m pip install -r requirements/base.txt
python -m pip install -r requirements/ocr-tesseract.txt
python -m pip install -r requirements/translation-google.txt
```

Полный набор доступен через `requirements/all.txt`, но включает несколько ML-стеков
и занимает значительно больше места. `requirements/ci.txt` предназначен только
для платформенно-независимых тестов и не запускает Win32 UI.

Версии прямых runtime-зависимостей зафиксированы по проверенному окружению Python
3.11. Транзитивные зависимости управляются pip. При обновлении одного из ML-стеков
следует отдельно прогнать OCR/backend smoke-test, а не только unit-тесты.
