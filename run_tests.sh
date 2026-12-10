#!/usr/bin/env bash
# Быстрый запуск всех тестов проекта (Linux / macOS).
# Использование: ./run_tests.sh          — все тесты
#                ./run_tests.sh -m unit  — один уровень
set -e
python -m pytest -v "$@"
