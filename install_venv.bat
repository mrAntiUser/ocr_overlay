@echo off

rem Проверка существования каталога .env
if not exist "%~dp0.env" (
    echo Создание виртуального окружения...
    python -m .env ".\.env"
)

rem активация виртуального окружения
set ACTIVATE_FILE="%~dp0.env\Scripts\activate.bat"
if not exist "%ACTIVATE_FILE%" (
    echo Ошибка: Файл активации виртуального окружения не найден: %ACTIVATE_FILE%
    exit /b 1
)
call %ACTIVATE_FILE%

echo Обновление pip...
python -m pip install --upgrade pip
echo "Установка зависимостей из requirements.txt..."
python -m pip install -r requirements.txt

rem --------------------
rem python              - запуск интерпритатора python
rem -m                  - параметр запуска, указание запустить модуль
rem
rem .env                - указан модуль для запуска, .env
rem ./.env              - параметр запуска модуля, каталог для размещения виртуального окружения
rem
rem pip                 - указан модуль для запуска, pip
rem install             - параметр запуска модуля, установить модуль(ли)
rem --upgrade pip       - параметр запуска модуля, обновить модуль pip
rem -r requirements.txt - параметр запуска модуля, прочитать список модулей из файла requirements.txt
rem --------------------
exit