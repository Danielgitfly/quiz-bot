import asyncio
import os
import random

import aiosqlite
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)
from dotenv import load_dotenv

from questions import QUESTIONS


load_dotenv()

DB_PATH = "quiz.db"
QUESTIONS_PER_GAME = 10

BTN_START = "Начать игру"
BTN_RESULT = "Мой результат"
BTN_HELP = "Помощь"

dp = Dispatcher(storage=MemoryStorage())

menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text=BTN_START)],
        [KeyboardButton(text=BTN_RESULT), KeyboardButton(text=BTN_HELP)],
    ],
    resize_keyboard=True,
)


class Quiz(StatesGroup):
    answering = State()

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                username TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                score INTEGER NOT NULL,
                total INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
            """
        )
        await db.commit()


async def save_user(user_id: int, name: str, username: str | None):
    # Новый пользователь добавляется, у существующего обновляется имя
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO users (user_id, name, username) VALUES (?, ?, ?)
            ON CONFLICT (user_id) DO UPDATE
            SET name = excluded.name, username = excluded.username
            """,
            (user_id, name, username),
        )
        await db.commit()


async def save_result(user_id: int, score: int, total: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO results (user_id, score, total) VALUES (?, ?, ?)",
            (user_id, score, total),
        )
        await db.commit()


async def get_results(user_id: int):
    # Сначала последние игры
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT score, total FROM results WHERE user_id = ? ORDER BY id DESC",
            (user_id,),
        )
        return await cursor.fetchall()

def create_questions():
    questions = []

    for item in random.sample(QUESTIONS, QUESTIONS_PER_GAME):
        options = random.sample(item["options"], len(item["options"]))
        questions.append(
            {
                "question": item["question"],
                "options": options,
                "answer": item["answer"],
            }
        )

    return questions


async def send_question(message: Message, data: dict):
    index = data["index"]
    question = data["questions"][index]
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=option,
                    callback_data=f"answer:{data['game_id']}:{index}:{number}",
                )
            ]
            for number, option in enumerate(question["options"])
        ]
    )

    await message.answer(
        f"Вопрос {index + 1} из {len(data['questions'])}\n\n{question['question']}",
        reply_markup=keyboard,
    )

@dp.message(CommandStart())
async def start(message: Message):
    user = message.from_user
    await save_user(user.id, user.full_name, user.username)
    await message.answer(
        f"Привет, {user.full_name}! Это викторина: "
        f"{QUESTIONS_PER_GAME} вопросов, за каждый правильный ответ 1 балл.",
        reply_markup=menu,
    )


@dp.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    if await state.get_state() is None:
        await message.answer("Сейчас нет активной игры.", reply_markup=menu)
        return

    data = await state.get_data()
    await state.clear()
    await message.answer(
        f"Игра остановлена. Баллов набрано: {data['score']}.\n"
        "Незаконченная игра не сохраняется.",
        reply_markup=menu,
    )


@dp.message(F.text == BTN_HELP)
async def show_help(message: Message):
    await message.answer(
        f"Нажмите «{BTN_START}» и выбирайте ответы кнопками под вопросами.\n"
        "За правильный ответ — 1 балл, за неправильный — 0.\n\n"
        "/start — запустить бота\n"
        "/cancel — остановить игру",
        reply_markup=menu,
    )


@dp.message(F.text == BTN_RESULT)
async def show_result(message: Message):
    results = await get_results(message.from_user.id)

    if not results:
        await message.answer("Вы ещё не закончили ни одной игры.")
        return

    last_score, last_total = results[0]
    best_score, best_total = max(results)

    await message.answer(
        f"Сыграно игр: {len(results)}\n"
        f"Последний результат: {last_score} из {last_total}\n"
        f"Лучший результат: {best_score} из {best_total}"
    )


@dp.message(F.text == BTN_START)
async def start_game(message: Message, state: FSMContext):
    if await state.get_state() is not None:
        await message.answer("Игра уже идёт. Остановить её: /cancel")
        return

    await state.set_state(Quiz.answering)
    await state.set_data(
        {
            "game_id": message.message_id,
            "questions": create_questions(),
            "index": 0,
            "score": 0,
        }
    )

    user = message.from_user
    await save_user(user.id, user.full_name, user.username)
    await send_question(message, await state.get_data())

@dp.callback_query(Quiz.answering, F.data.startswith("answer:"))
async def process_answer(callback: CallbackQuery, state: FSMContext):
    _, game_id, index, number = callback.data.split(":")
    data = await state.get_data()

    if int(game_id) != data.get("game_id") or int(index) != data.get("index"):
        await callback.answer("Этот вопрос уже закрыт.")
        return

    question = data["questions"][data["index"]]
    chosen = question["options"][int(number)]
    is_correct = chosen == question["answer"]

    data["index"] += 1
    data["score"] += int(is_correct)
    is_finished = data["index"] == len(data["questions"])

    if is_finished:
        await state.clear()
    else:
        await state.set_data(data)

    if is_correct:
        verdict = "✅ Правильно! +1 балл"
    else:
        verdict = f"❌ Неправильно. Правильный ответ: {question['answer']}"

    await callback.answer()
    await callback.message.edit_text(
        f"Вопрос {data['index']} из {len(data['questions'])}\n\n"
        f"{question['question']}\n\n"
        f"Ваш ответ: {chosen}\n{verdict}"
    )

    if not is_finished:
        await send_question(callback.message, data)
        return

    total = len(data["questions"])
    await save_result(callback.from_user.id, data["score"], total)
    await callback.message.answer(
        "Игра окончена!\n"
        f"Правильных ответов: {data['score']} из {total}\n"
        f"Баллов набрано: {data['score']}\n\n"
        f"Сыграть ещё раз: «{BTN_START}»",
        reply_markup=menu,
    )


@dp.callback_query()
async def old_button(callback: CallbackQuery):
    await callback.answer(f"Эта игра закончена. Нажмите «{BTN_START}».")


@dp.message(Quiz.answering)
async def wrong_input(message: Message):
    await message.answer("Выберите ответ кнопкой под вопросом. Остановить игру: /cancel")


@dp.message()
async def unknown_message(message: Message):
    await message.answer("Выберите действие в меню.", reply_markup=menu)


async def main():
    token = os.getenv("BOT_TOKEN")

    if not token:
        raise RuntimeError("BOT_TOKEN не найден. Проверьте файл .env.")

    await init_db()

    bot = Bot(token=token)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
