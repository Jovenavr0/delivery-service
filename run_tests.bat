@echo off
rem Быстрый запуск всех тестов проекта (Windows).
rem Использование: run_tests.bat            — все тесты
rem                run_tests.bat -m unit    — один уровень
python -m pytest -v %*
