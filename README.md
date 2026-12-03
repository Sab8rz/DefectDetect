# DefectDetect — Прототип системы обнаружения дефектов

Веб-приложение для обучения моделей обнаружения дефектов на изображениях.

## Возможности

- Загрузка эталонных и бракованных изображений
- Асинхронное обучение модели 
- Отображение метрик 
- Переобучение модели
- Скачивание обученной модели

## Архитектура

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│   Nginx     │────▶│  Django Web  │────▶│ PostgreSQL  │
│             │     │              │     │             │
└─────────────┘     └──────┬───────┘     └─────────────┘
                           │
                    ┌──────▼───────┐
                    │    Redis     │
                    │  (Broker)    │
                    └──────┬───────┘
                           │
              ┌────────────┼────────────┐
              │                         │
       ┌──────▼───────┐        ┌───────▼──────┐
       │ Celery Worker│        │ Celery Beat  │
       │  (Training)  │        │  (Scheduler) │
       └──────────────┘        └──────────────┘
```

## Запуск

### Запуск через Docker Compose

```bash
# Клонировать и запустить
docker-compose up -d --build

# Приложение будет доступно на http://localhost
# Django admin: http://localhost/admin/
```

### Локальный запуск (без Docker)

```bash
# Создать виртуальное окружение
python -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate   # Windows

# Установить зависимости
pip install -r requirements.txt

# Запустить Redis (нужен для Celery)
# macOS: brew install redis && redis-server
# Ubuntu: sudo apt install redis-server && redis-server

# Миграции
python manage.py migrate

# Создать суперпользователя
python manage.py createsuperuser

# Запустить сервер разработки
python manage.py runserver

# В другом терминале - Celery worker
celery -A defect_detection worker -l info
```

## Структура проекта

```
.
├── defect_detection/       # Настройки Django проекта
│   ├── settings.py
│   ├── celery.py          # Конфигурация Celery
│   ├── urls.py
│   └── wsgi.py
├── detection/             # Основное приложение
│   ├── models.py          # Модели данных
│   ├── views.py           # Представления
│   ├── tasks.py           # Celery задачи (обучение)
│   ├── forms.py           # Формы
│   ├── urls.py
│   └── admin.py
├── templates/             # HTML шаблоны
│   └── detection/
├── nginx/                 # Конфигурация Nginx
├── docker-compose.yml     # Docker оркестрация
├── Dockerfile
├── requirements.txt
└── README.md
```

## Переменные окружения

| Переменная | Описание | По умолчанию |
|-----------|----------|-------------|
| `DJANGO_SECRET_KEY` | Секретный ключ Django | dev-key |
| `DJANGO_DEBUG` | Режим отладки | True |
| `DJANGO_ALLOWED_HOSTS` | Разрешённые хосты | * |
| `CELERY_BROKER_URL` | URL Redis брокера | redis://redis:6379/0 |
| `DB_ENGINE` | Движок БД | sqlite3 |
| `DB_NAME` | Имя базы данных | db.sqlite3 |
| `DB_USER` | Пользователь БД | - |
| `DB_PASSWORD` | Пароль БД | - |
| `DB_HOST` | Хост БД | - |
| `DB_PORT` | Порт БД | - |
