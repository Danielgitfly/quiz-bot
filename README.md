# TG-бот «Викторина»

Бот задаёт 10 случайных вопросов с 4 вариантами ответа. За каждый правильный ответ — 1 балл.
Пользователи и результаты хранятся в SQLite, переход между вопросами сделан на FSM.

Стек: Aiogram 3, FSM, SQLite (aiosqlite).

## Запуск

Нужен Python 3.10 или новее.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Впишите в `.env` токен от [@BotFather](https://t.me/BotFather) и запустите бота:

```bash
python main.py
```

## Управление

- `/start` — запустить бота
- «Начать игру» — новая игра
- «Мой результат» — число игр, последний и лучший результат
- «Помощь» — правила
- `/cancel` — остановить игру

Вопросы лежат в `questions.py`.
