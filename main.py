import os
import re
import json
import logging
import random
import asyncio
import importlib.util
import sys
import shutil
import zipfile
import io
from datetime import datetime, timezone, timedelta
import aiohttp

from telethon import TelegramClient
from telethon.errors import (
    SessionPasswordNeededError,
    PhoneCodeInvalidError,
    PhoneCodeExpiredError,
    PhoneNumberInvalidError,
    FloodWaitError,
)
from telethon.tl.functions.account import UpdateProfileRequest
from telethon.tl.functions.messages import GetBotCallbackAnswerRequest

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    InputMediaPhoto,
)
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    PreCheckoutQueryHandler,
    ContextTypes,
    ConversationHandler,
    filters,
)
from telegram.constants import ParseMode

BOT_TOKEN = os.environ.get("BOT_TOKEN", "ТВОЙ_ТОКЕН_БОТА")
ADMIN_PASSWORD = "uretracoin"
ADMIN_TG_ID = "1837883882"
CHANNEL_ID = "@userbotcbet"
CHANNEL_URL = "https://t.me/userbotcbet"
MAX_MIRRORS = 10
CHANNEL_USERNAME = "userbotcbet"

BASE_DIR = "/app"
DATA_DIR = os.path.join(BASE_DIR, "data")
MODULES_DIR = os.path.join(DATA_DIR, "modules")
IMAGES_DIR = os.path.join(BASE_DIR, "images")
LOG_FILE = os.path.join(BASE_DIR, "bot.log")

USERS_FILE = os.path.join(DATA_DIR, "users.json")
SUBS_FILE = os.path.join(DATA_DIR, "subscriptions.json")
PROMO_FILE = os.path.join(DATA_DIR, "promocodes.json")

IMAGES_DATA_DIR = os.path.join(DATA_DIR, "images")
PHOTO_AUTH = os.path.join(IMAGES_DATA_DIR, "auth.jpg")
PHOTO_MODULES = os.path.join(IMAGES_DATA_DIR, "modules.jpg")
PHOTO_SONYA_SAD = os.path.join(IMAGES_DATA_DIR, "sonya_sad.jpg")
PHOTO_MENU = os.path.join(IMAGES_DATA_DIR, "menu.jpg")

PHOTO_IDS_FILE = os.path.join(DATA_DIR, "photo_ids.json")
MIRRORS_FILE = os.path.join(DATA_DIR, "mirrors.json")
SO2_FILE = os.path.join(DATA_DIR, "so2_users.json")
REFERRALS_FILE = os.path.join(DATA_DIR, "referrals.json")
STOCK_MODULES_DIR = os.path.join(DATA_DIR, "stock_modules")

logging.basicConfig(
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    level=logging.INFO,
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)

_file_lock = asyncio.Lock()

USER_BOTS: dict = {}
LOADED_MODULES: dict = {}
MIRROR_APPS: dict = {}
UNPARSER_SESSIONS: dict = {}
OSINT_SESSIONS: dict = {}


def _normalize_phone(raw: str) -> str:
    cleaned = re.sub(r"[()\-\s]", "", (raw or "").strip())
    if not cleaned.startswith("+") and cleaned.isdigit():
        cleaned = "+" + cleaned
    return cleaned


def _is_valid_phone(phone: str) -> bool:
    return bool(re.fullmatch(r"\+[1-9][0-9]{6,14}", phone))


async def _disconnect_auth_client(context: ContextTypes.DEFAULT_TYPE):
    client = context.user_data.pop("client", None)
    context.user_data.pop("phone_code_hash", None)
    context.user_data.pop("pin_entered", None)
    if client is not None:
        try:
            if client.is_connected():
                await client.disconnect()
        except Exception:
            pass


def load_json(path: str) -> dict:
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Ошибка чтения {path}: {e}")
    return {}


def save_json(path: str, data: dict):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.error(f"Ошибка записи {path}: {e}")


def init_system():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(MODULES_DIR, exist_ok=True)
    os.makedirs(IMAGES_DIR, exist_ok=True)
    os.makedirs(IMAGES_DATA_DIR, exist_ok=True)
    if not os.path.exists(USERS_FILE):
        save_json(USERS_FILE, {})
    if not os.path.exists(SUBS_FILE):
        save_json(SUBS_FILE, {})
    if not os.path.exists(PROMO_FILE):
        save_json(PROMO_FILE, {
            "PRO-1KEP": {"plan": "pro", "days": 30, "max_uses": 1, "used_by": []},
            "PRO-2UE9": {"plan": "pro", "days": 30, "max_uses": 1, "used_by": []},
            "PRO-58WV": {"plan": "pro", "days": 30, "max_uses": 1, "used_by": []},
            "PRO-9A2X": {"plan": "pro", "days": 30, "max_uses": 1, "used_by": []},
            "PRO-9G4Z": {"plan": "pro", "days": 30, "max_uses": 1, "used_by": []},
            "PRO-D8Z8": {"plan": "pro", "days": 30, "max_uses": 1, "used_by": []},
            "PRO-EBCO": {"plan": "pro", "days": 30, "max_uses": 1, "used_by": []},
            "PRO-EHND": {"plan": "pro", "days": 30, "max_uses": 1, "used_by": []},
            "PRO-F8SK": {"plan": "pro", "days": 30, "max_uses": 1, "used_by": []},
            "PRO-G4MX": {"plan": "pro", "days": 30, "max_uses": 1, "used_by": []},
            "PRO-H2HN": {"plan": "pro", "days": 30, "max_uses": 1, "used_by": []},
            "PRO-HH81": {"plan": "pro", "days": 30, "max_uses": 1, "used_by": []},
            "PRO-I3SH": {"plan": "pro", "days": 30, "max_uses": 1, "used_by": []},
            "PRO-I9QR": {"plan": "pro", "days": 30, "max_uses": 1, "used_by": []},
            "PRO-KC6G": {"plan": "pro", "days": 30, "max_uses": 1, "used_by": []},
            "PRO-L007": {"plan": "pro", "days": 30, "max_uses": 10, "used_by": []},
            "PRO-LAZW": {"plan": "pro", "days": 30, "max_uses": 10, "used_by": []},
            "PRO-TT0O": {"plan": "pro", "days": 30, "max_uses": 10, "used_by": []},
            "PRO-WAME": {"plan": "pro", "days": 30, "max_uses": 10, "used_by": []},
            "PRO-X4ND": {"plan": "pro", "days": 30, "max_uses": 10, "used_by": []},
        })
    if not os.path.exists(PHOTO_IDS_FILE):
        save_json(PHOTO_IDS_FILE, {})
    if not os.path.exists(MIRRORS_FILE):
        save_json(MIRRORS_FILE, {})
    if not os.path.exists(SO2_FILE):
        old_file = os.path.join(DATA_DIR, "so2_accounts.json")
        if os.path.exists(old_file):
            shutil.copy(old_file, SO2_FILE)
        else:
            save_json(SO2_FILE, {})
    if not os.path.exists(REFERRALS_FILE):
        save_json(REFERRALS_FILE, {})
    os.makedirs(STOCK_MODULES_DIR, exist_ok=True)


def is_user_authorized(tg_id: str) -> bool:
    users = load_json(USERS_FILE)
    session_file = os.path.join(DATA_DIR, f"session_{tg_id}.session")
    return (
        tg_id in users
        and users[tg_id].get("authenticated", False)
        and os.path.exists(session_file)
    )


def _load_sys_module(name: str, client, tg_id: str):
    src = os.path.join(DATA_DIR, f"{name}.py")
    if not os.path.exists(src):
        src = os.path.join(BASE_DIR, f"{name}.py")
    if not os.path.exists(src):
        logger.warning(f"Системный модуль {name}.py не найден")
        return
    try:
        mod_key = f"{name}_{tg_id}"
        spec = importlib.util.spec_from_file_location(mod_key, src)
        module = importlib.util.module_from_spec(spec)
        sys.modules[mod_key] = module
        spec.loader.exec_module(module)
        if hasattr(module, "init_telethon"):
            module.init_telethon(client)
        logger.info(f"Системный модуль {name} загружен для {tg_id}")
    except Exception as e:
        logger.error(f"Ошибка загрузки {name} для {tg_id}: {e}")


def load_user_modules(client: TelegramClient, tg_id: str):
    user_dir = os.path.join(MODULES_DIR, f"user_{tg_id}")
    LOADED_MODULES.setdefault(tg_id, [])
    _load_sys_module("autoreply", client, tg_id)
    _load_sys_module("timenick", client, tg_id)
    _load_sys_module("cryptobio", client, tg_id)
    if not os.path.exists(user_dir):
        return
    for file in os.listdir(user_dir):
        if not file.endswith(".py"):
            continue
        mod_name = file[:-3]
        module_path = os.path.join(user_dir, file)
        try:
            spec = importlib.util.spec_from_file_location(mod_name, module_path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[mod_name] = module
            spec.loader.exec_module(module)
            if hasattr(module, "init_telethon"):
                module.init_telethon(client)
            if mod_name not in LOADED_MODULES[tg_id]:
                LOADED_MODULES[tg_id].append(mod_name)
            logger.info(f"Модуль {file} загружен для {tg_id}")
        except Exception as e:
            logger.error(f"Ошибка загрузки модуля {file} для {tg_id}: {e}")


async def start_user_bot(tg_id: str, api_id: int, api_hash: str) -> bool:
    if tg_id in USER_BOTS:
        try:
            await USER_BOTS[tg_id].disconnect()
        except Exception:
            pass
    session_path = os.path.join(DATA_DIR, f"session_{tg_id}")
    client = TelegramClient(session_path, api_id, api_hash)
    await client.connect()
    if await client.is_user_authorized():
        USER_BOTS[tg_id] = client
        load_user_modules(client, tg_id)
        logger.info(f"Юзербот для {tg_id} запущен, модули загружены.")
        asyncio.create_task(_run_client(tg_id, client))
        return True
    else:
        try:
            await client.disconnect()
        except Exception:
            pass
        logger.warning(f"Сессия {tg_id} найдена, но авторизация не пройдена.")
        return False


async def _run_client(tg_id: str, client):
    try:
        logger.info(f"Запуск event loop для юзербота {tg_id}")
        await client.run_until_disconnected()
    except Exception as e:
        logger.warning(f"Юзербот {tg_id} отключился: {e}")
    finally:
        if tg_id in USER_BOTS and USER_BOTS[tg_id] is client:
            del USER_BOTS[tg_id]
            logger.info(f"Юзербот {tg_id} удалён из кэша")


async def auto_run_existing_bots():
    users = load_json(USERS_FILE)
    for tg_id, info in users.items():
        session_file = os.path.join(DATA_DIR, f"session_{tg_id}.session")
        if not info.get("authenticated") or not os.path.exists(session_file):
            continue
        if not info.get("api_id") or not info.get("api_hash"):
            continue
        try:
            logger.info(f"Автозапуск юзербота {tg_id}")
            await start_user_bot(tg_id, int(info["api_id"]), info["api_hash"])
        except Exception as e:
            logger.error(f"Не удалось поднять юзербота {tg_id}: {e}")


_PRETTY_PARTS = [
    "dark", "light", "neo", "pro", "max", "ultra", "super", "hyper",
    "fire", "ice", "star", "moon", "sun", "sky", "void", "zero",
    "fast", "cool", "hot", "real", "true", "pure", "wild", "free",
    "night", "day", "black", "white", "red", "blue", "gold", "neon",
    "flash", "boost", "turbo", "mega", "epic", "omega", "alpha", "beta",
    "cyber", "ghost", "storm", "blade", "nova", "pulse", "sonic", "apex",
]


def _unp_gen(length: int, digits: bool) -> str:
    chars = "abcdefghijklmnopqrstuvwxyz" + ("0123456789" if digits else "")
    first = random.choice("abcdefghijklmnopqrstuvwxyz")
    rest = "".join(random.choices(chars, k=length - 1))
    return first + rest


def _unp_gen_pretty() -> str:
    a = random.choice(_PRETTY_PARTS)
    b = random.choice(_PRETTY_PARTS)
    while b == a:
        b = random.choice(_PRETTY_PARTS)
    num = str(random.randint(0, 99)) if random.random() > 0.5 else ""
    return f"{a}_{b}{num}"


def _unp_is_pro(tg_id: str) -> bool:
    sub = load_sub(tg_id)
    return sub_active(tg_id) and sub.get("plan") == "pro"


def _unp_menu_text(cfg: dict, tg_id: str = "") -> str:
    mode = cfg.get("mode", "random")
    mode_txt = "✨ Красивые" if mode == "pretty" else "🎲 Случайные"
    if mode == "pretty":
        settings = f"📦 Количество: {cfg.get('count', 5)} штук"
    else:
        settings = (
            f"📏 Длина: {cfg.get('length', 8)} символов\n"
            f"🔢 Цифры: {'✅ Да' if cfg.get('digits', True) else '❌ Нет'}\n"
            f"📦 Количество: {cfg.get('count', 5)} штук"
        )
    return (
        "🔍 Парсер юзернеймов\n\n"
        f"{settings}\n"
        f"🎨 Режим: {mode_txt}\n\n"
        "ℹ️ Проверь доступность: поищи юзернейм в Telegram\n\n"
        "📢 @userbotcbet"
    )


def _unp_menu_kb(cfg: dict, tg_id: str = "") -> InlineKeyboardMarkup:
    mode = cfg.get("mode", "random")
    is_pro = _unp_is_pro(tg_id) if tg_id else False
    pretty_label = "✨ Красивые (Pro)" if not is_pro else ("✨ Красивые ✅" if mode == "pretty" else "✨ Красивые")
    rows = []
    if mode == "random":
        digits_label = "🔢 Цифры: ✅" if cfg.get("digits", True) else "🔢 Цифры: ❌"
        rows.append([
            InlineKeyboardButton("➖", callback_data="unp_len_minus"),
            InlineKeyboardButton(f"📏 {cfg.get('length', 8)}", callback_data="unp_noop"),
            InlineKeyboardButton("➕", callback_data="unp_len_plus"),
        ])
        rows.append([InlineKeyboardButton(digits_label, callback_data="unp_digits")])
    rows.append([
        InlineKeyboardButton("➖", callback_data="unp_count_minus"),
        InlineKeyboardButton(f"📦 {cfg.get('count', 5)} шт.", callback_data="unp_noop"),
        InlineKeyboardButton("➕", callback_data="unp_count_plus"),
    ])
    rows.append([
        InlineKeyboardButton("🎲 Случайные ✅" if mode == "random" else "🎲 Случайные", callback_data="unp_mode_random"),
        InlineKeyboardButton(pretty_label, callback_data="unp_mode_pretty"),
    ])
    rows.append([
        InlineKeyboardButton("🔍 Генерировать", callback_data="unp_generate"),
        InlineKeyboardButton("ℹ️ Инфо", callback_data="unp_info"),
    ])
    rows.append([InlineKeyboardButton("◀️ Назад в меню", callback_data="back_main")])
    return InlineKeyboardMarkup(rows)


def _unp_result_kb(sess: dict) -> InlineKeyboardMarkup:
    has_prev = sess.get("current_idx", 0) > 0
    nav = []
    if has_prev:
        nav.append(InlineKeyboardButton("◀️ Вернуться", callback_data="unp_prev"))
    nav.append(InlineKeyboardButton("▶️ Вперёд", callback_data="unp_next"))
    return InlineKeyboardMarkup([
        nav,
        [
            InlineKeyboardButton("⚙️ Настройки", callback_data="unp_settings"),
            InlineKeyboardButton("◀️ В меню", callback_data="back_main"),
        ],
    ])


def _unp_format(batch: list, idx: int, total: int) -> str:
    if not batch:
        return "😔 Юзернеймов нет. Попробуй ещё раз."
    lines = [f"✅ Юзернеймы (батч {idx + 1}/{total}):\n"]
    for un in batch:
        name = un.lstrip("@")
        lines.append(f"  `@{name}`")
    lines.append("\n📢 @userbotcbet")
    return "\n".join(lines)


async def _unp_generate(tg_id: str, cfg: dict) -> list:
    length = max(5, min(32, cfg.get("length", 8)))
    digits = cfg.get("digits", True)
    count = cfg.get("count", 5)
    mode = cfg.get("mode", "random")
    results = []
    for _ in range(count):
        if mode == "pretty":
            results.append(_unp_gen_pretty())
        else:
            results.append(_unp_gen(length, digits))
    return results


async def check_subscription(bot, tg_id) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=f"@{CHANNEL_USERNAME}", user_id=int(tg_id))
        return member.status not in ("left", "kicked", "banned")
    except Exception:
        return False


def get_sub_check_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 Подписаться на канал", url=CHANNEL_URL)],
        [InlineKeyboardButton("✅ Проверить подписку", callback_data="check_sub")],
    ])


def get_sub_required_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 Подписаться на канал", url=f"https://t.me/{CHANNEL_USERNAME}")],
        [InlineKeyboardButton("✅ Я подписался", callback_data="check_sub")],
    ])


def get_guest_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🚀 Регистрация", callback_data="g_reg")],
        [InlineKeyboardButton("🔑 Войти (уже есть аккаунт)", callback_data="g_login")],
        [InlineKeyboardButton("👑 Админ-Панель", callback_data="g_admin")],
    ])


def get_user_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("👤 Профиль", callback_data="u_profile"),
            InlineKeyboardButton("💎 Подписка", callback_data="u_sub"),
        ],
        [
            InlineKeyboardButton("📦 Модули", callback_data="u_modules_menu"),
            InlineKeyboardButton("🤖 Соня (ИИ)", callback_data="u_sonya"),
        ],
        [InlineKeyboardButton("🔧 Другое", callback_data="u_other")],
        [
            InlineKeyboardButton("🔄 Обновить", callback_data="u_refresh"),
            InlineKeyboardButton("ℹ️ Инфо", callback_data="u_info"),
            InlineKeyboardButton("❌ Выйти", callback_data="u_logout"),
        ],
    ])


def get_modules_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🧩 Мои модули", callback_data="u_modules"),
            InlineKeyboardButton("🔧 Системные модули", callback_data="u_sysmods"),
        ],
        [
            InlineKeyboardButton("🎮 Standoff 2", callback_data="u_so2"),
            InlineKeyboardButton("🔒 ScreenLock", callback_data="u_screenlock"),
        ],
        [
            InlineKeyboardButton("🔍 Юзернеймы", callback_data="u_unparser"),
            InlineKeyboardButton("🕵️ OSINT", callback_data="u_osint"),
        ],
        [InlineKeyboardButton("◀️ Назад", callback_data="back_main")],
    ])


def get_other_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🪞 Партнёрская программа", callback_data="u_partner")],
        [InlineKeyboardButton("🎟 Ввести промокод", callback_data="u_entercode")],
        [InlineKeyboardButton("◀️ Назад", callback_data="back_main")],
    ])


def get_cancel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("◀️ Назад", callback_data="back_main")]
    ])


def get_pinpad_kb(entered: str = "") -> InlineKeyboardMarkup:
    display = "🔢 " + ("•" * len(entered) if entered else "_ _ _ _ _")
    rows = [[InlineKeyboardButton(display, callback_data="pin_noop")]]
    for row in [["1", "2", "3"], ["4", "5", "6"], ["7", "8", "9"]]:
        rows.append([InlineKeyboardButton(d, callback_data=f"pin_digit_{d}") for d in row])
    rows.append([
        InlineKeyboardButton("⌫ Стереть", callback_data="pin_back"),
        InlineKeyboardButton("0", callback_data="pin_digit_0"),
        InlineKeyboardButton("✅ Отправить", callback_data="pin_submit"),
    ])
    return InlineKeyboardMarkup(rows)


def _get_photo_key(photo_path: str) -> str:
    return os.path.basename(photo_path).replace(".jpg", "")


async def send_photo(msg, photo_path: str, caption: str, reply_markup):
    photo_ids = load_json(PHOTO_IDS_FILE)
    key = _get_photo_key(photo_path)
    file_id = photo_ids.get(key)
    if file_id:
        try:
            await msg.edit_media(
                media=InputMediaPhoto(media=file_id, caption=caption),
                reply_markup=reply_markup,
            )
            return
        except Exception:
            pass
    if file_id:
        try:
            await msg.reply_photo(photo=file_id, caption=caption, reply_markup=reply_markup)
            return
        except Exception as e:
            logger.warning(f"file_id устарел для {key}: {e}")
    if os.path.exists(photo_path):
        try:
            with open(photo_path, "rb") as photo:
                sent = await msg.reply_photo(photo=photo, caption=caption, reply_markup=reply_markup)
                photo_ids[key] = sent.photo[-1].file_id
                save_json(PHOTO_IDS_FILE, photo_ids)
                return
        except Exception as e:
            logger.error(f"Ошибка отправки файла {photo_path}: {e}")
    try:
        await msg.edit_text(caption, reply_markup=reply_markup)
    except Exception:
        await msg.reply_text(caption, reply_markup=reply_markup)


async def send_plain(msg, text: str, reply_markup):
    try:
        await msg.edit_text(text, reply_markup=reply_markup)
    except Exception:
        await msg.reply_text(text, reply_markup=reply_markup)


SUB_PLANS = {
    "trial": {"name": "Пробная", "emoji": "🆓", "days": 5, "price": 0, "mod_slots": 1, "sys_slots": 1, "all_mods": False, "all_sys": False},
    "pro": {"name": "Про", "emoji": "👑", "days": 30, "price": 100, "mod_slots": 999, "sys_slots": 999, "all_mods": True, "all_sys": True},
}


def _sub_path(tg_id: str) -> str:
    return os.path.join(DATA_DIR, f"sub_{tg_id}.json")


def load_sub(tg_id: str) -> dict:
    path = _sub_path(tg_id)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"plan": None, "expires": None, "chosen_sys": [], "chosen_mods": []}


def save_sub(tg_id: str, sub: dict):
    save_json(_sub_path(tg_id), sub)


def sub_active(tg_id: str) -> bool:
    sub = load_sub(tg_id)
    if not sub.get("plan") or not sub.get("expires"):
        return False
    return datetime.now(timezone.utc).timestamp() < sub["expires"]


def get_plan(tg_id: str) -> dict:
    sub = load_sub(tg_id)
    if not sub_active(tg_id):
        return SUB_PLANS["trial"]
    return SUB_PLANS.get(sub.get("plan", "trial"), SUB_PLANS["trial"])


def can_use_sys_mod(tg_id: str, mod_name: str) -> bool:
    plan = get_plan(tg_id)
    if plan["all_sys"]:
        return True
    sub = load_sub(tg_id)
    chosen = sub.get("chosen_sys", [])
    plan_key = sub.get("plan", "trial")
    if not chosen and plan_key in ("basic", "trial", "pro"):
        return True
    return mod_name in chosen


def _sub_status_text(tg_id: str) -> str:
    sub = load_sub(tg_id)
    plan = get_plan(tg_id)
    if not sub_active(tg_id):
        return f"{plan['emoji']} Подписка не активна"
    exp = datetime.fromtimestamp(sub["expires"], tz=timezone.utc)
    days = (exp - datetime.now(timezone.utc)).days
    return f"{plan['emoji']} {plan['name']} — ещё {days} дн."


async def _show_sub_menu(msg, tg_id: str):
    sub = load_sub(tg_id)
    plan = get_plan(tg_id)
    active = sub_active(tg_id)
    if active and sub.get("expires"):
        exp = datetime.fromtimestamp(sub["expires"], tz=timezone.utc)
        days = (exp - datetime.now(timezone.utc)).days
        exp_str = f"до {exp.strftime('%d.%m.%Y')} ({days} дн.)"
    else:
        exp_str = "не активна"
    text = (
        "💎 Подписка\n\n"
        f"Статус: {plan['emoji']} {plan['name']} — {exp_str}\n\n"
        "Планы:\n"
        "🆓 Пробная (5 дн.) — выдаётся при регистрации\n"
        "👑 Про (30 дн.) — 100 ⭐ | Всё разблокировано"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("👑 Купить Про — 100 ⭐", callback_data="sub_buy_pro")],
        [InlineKeyboardButton("◀️ Назад", callback_data="back_main")],
    ])
    await msg.reply_text(text, reply_markup=kb)


def load_so2_users() -> dict:
    return load_json(SO2_FILE) if os.path.exists(SO2_FILE) else {}


def save_so2_users(data: dict):
    save_json(SO2_FILE, data)


def get_so2_user(tg_id: str) -> dict:
    return load_so2_users().get(tg_id, {})


def save_so2_user(tg_id: str, data: dict):
    users = load_so2_users()
    users[tg_id] = data
    save_so2_users(users)


def so2_main_kb(registered: bool) -> InlineKeyboardMarkup:
    if registered:
        return InlineKeyboardMarkup([
            [InlineKeyboardButton("👤 Мой профиль", callback_data="so2_myprofile")],
            [InlineKeyboardButton("🔍 Найти игрока", callback_data="so2_search")],
            [InlineKeyboardButton("✏️ Изменить данные", callback_data="so2_edit")],
            [InlineKeyboardButton("ℹ️ Инфо", callback_data="so2_info")],
            [InlineKeyboardButton("◀️ Назад", callback_data="u_modules_menu")],
        ])
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📝 Зарегистрироваться", callback_data="so2_register")],
        [InlineKeyboardButton("🔍 Найти игрока", callback_data="so2_search")],
        [InlineKeyboardButton("ℹ️ Инфо", callback_data="so2_info")],
        [InlineKeyboardButton("◀️ Назад", callback_data="u_modules_menu")],
    ])


def _so2_clean(text: str) -> str:
    lines = text.split("\n")
    clean = []
    for line in lines:
        if "Astandy" in line or "astandy" in line:
            continue
        if "подпишись" in line.lower():
            continue
        if "t.me/astandy" in line:
            continue
        if "Проект от" in line:
            continue
        clean.append(line)
    while clean and not clean[-1].strip():
        clean.pop()
    return "\n".join(clean)


async def so2_fetch(tg_id: str, so2_id: str):
    client = USER_BOTS.get(tg_id)
    if not client:
        return None
    try:
        await client.send_message("so2checker_bot", "/start")
        await asyncio.sleep(2)
        msgs = await client.get_messages("so2checker_bot", limit=1)
        if not msgs:
            return None
        msg = msgs[0]
        if msg.reply_markup:
            first_btn = None
            for row in msg.reply_markup.rows:
                for btn in row.buttons:
                    first_btn = btn
                    break
                if first_btn:
                    break
            if first_btn and hasattr(first_btn, "data"):
                try:
                    await client(GetBotCallbackAnswerRequest(peer="so2checker_bot", msg_id=msg.id, data=first_btn.data))
                except Exception as e:
                    logger.warning(f"SO2 button click error: {e}")
        await asyncio.sleep(2)
        await client.send_message("so2checker_bot", so2_id)
        await asyncio.sleep(5)
        msgs2 = await client.get_messages("so2checker_bot", limit=5)
        for m in msgs2:
            if not m.out and m.text and len(m.text) > 50:
                return _so2_clean(m.text)
        return None
    except Exception as e:
        logger.error(f"SO2 fetch error: {e}")
        return None


OSINT_FIELDS = [
    ("investigator", "👤 Имя следователя (ты)", False),
    ("target_name", "🎯 Имя/псевдоним жертвы", False),
    ("target_phone", "📱 Номер телефона жертвы", True),
    ("target_tg", "💬 Telegram жертвы (@username)", True),
    ("target_vk", "🔵 VK жертвы (ссылка или @id)", True),
    ("target_inst", "📸 Instagram жертвы (@username)", True),
    ("target_tiktok", "🎵 TikTok жертвы (@username)", True),
    ("target_email", "📧 Email жертвы", True),
    ("target_addr", "🏠 Адрес жертвы", True),
    ("target_tz", "🌍 Часовой пояс жертвы", True),
    ("target_ip", "🌐 IP адрес жертвы", True),
    ("target_links", "🔗 Доп. ссылки/аккаунты", True),
    ("notes", "📝 Заметки и доп. информация", True),
]


def _osint_step_text(step: int, data: dict) -> str:
    _, desc, skippable = OSINT_FIELDS[step]
    skip_txt = " (или /skip чтобы пропустить)" if skippable else ""
    progress = f"[{step + 1}/{len(OSINT_FIELDS)}]"
    return f"🕵️ OSINT Органайзер {progress}\n\nВведи {desc}{skip_txt}:"


def _osint_skip_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⏭ Пропустить", callback_data="osint_skip")],
        [InlineKeyboardButton("❌ Отменить", callback_data="back_main")],
    ])


def _osint_required_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("❌ Отменить", callback_data="back_main")]
    ])


def _osint_build_tree(data: dict) -> str:
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    inv = data.get("investigator", "Неизвестно")
    name = data.get("target_name", "Неизвестно")
    lines = [
        "🕵️ OSINT РАССЛЕДОВАНИЕ",
        "━━━━━━━━━━━━━━━━━━━━━━",
        f"📋 Следователь: {inv}",
        f"📅 Дата: {now}",
        "━━━━━━━━━━━━━━━━━━━━━━",
        "",
        f"🎯 ОБЪЕКТ: {name}",
        "│",
    ]
    fields_map = {
        "target_phone": ("📱", "Телефон"),
        "target_tg": ("💬", "Telegram"),
        "target_vk": ("🔵", "VK"),
        "target_inst": ("📸", "Instagram"),
        "target_tiktok": ("🎵", "TikTok"),
        "target_email": ("📧", "Email"),
        "target_addr": ("🏠", "Адрес"),
        "target_tz": ("🌍", "Часовой пояс"),
        "target_ip": ("🌐", "IP"),
        "target_links": ("🔗", "Доп. ссылки"),
        "notes": ("📝", "Заметки"),
    }
    items = [(k, emoji, label) for k, (emoji, label) in fields_map.items() if data.get(k)]
    for i, (key, emoji, label) in enumerate(items):
        branch = "└──" if i == len(items) - 1 else "├──"
        lines.append(f"{branch} {emoji} {label}: {data[key]}")
    if not items:
        lines.append("└── ⚠️ Нет данных")
    lines += ["", "━━━━━━━━━━━━━━━━━━━━━━", "📢 @userbotcbet | 🤖 @cbet_controller_bot"]
    return "\n".join(lines)


def _timenick_cfg_path(tg_id: str) -> str:
    return os.path.join(DATA_DIR, f"timenick_{tg_id}.json")


def _load_timenick_cfg(tg_id: str) -> dict:
    path = _timenick_cfg_path(tg_id)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"enabled": False, "nickname": "", "second": 0}


def _save_timenick_cfg(tg_id: str, cfg: dict):
    save_json(_timenick_cfg_path(tg_id), cfg)


def _autoreply_cfg_path(tg_id: str) -> str:
    return os.path.join(DATA_DIR, f"autoreply_{tg_id}.json")


def _load_autoreply_cfg(tg_id: str) -> dict:
    path = _autoreply_cfg_path(tg_id)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"enabled": False, "mode": "all", "style": "normal"}


def _save_autoreply_cfg(tg_id: str, cfg: dict):
    save_json(_autoreply_cfg_path(tg_id), cfg)


def _cryptobio_cfg_path(tg_id: str) -> str:
    return os.path.join(DATA_DIR, f"cryptobio_{tg_id}.json")


def _load_cryptobio_cfg(tg_id: str) -> dict:
    path = _cryptobio_cfg_path(tg_id)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"enabled": False, "bio_text": "", "coins": ["TON", "SOL", "USDT"], "interval": 5}


def _save_cryptobio_cfg(tg_id: str, cfg: dict):
    save_json(_cryptobio_cfg_path(tg_id), cfg)


CRYPTOBIO_COINS = ["TON", "SOL", "USDT"]


def _cryptobio_kb(tg_id: str) -> InlineKeyboardMarkup:
    cfg = _load_cryptobio_cfg(tg_id)
    enabled = cfg.get("enabled", False)
    coins = cfg.get("coins", ["TON", "SOL", "USDT"])
    interval = cfg.get("interval", 5)
    e = "🟢" if enabled else "🔴"

    coin_row = [
        InlineKeyboardButton(f"{'✅ ' if c in coins else ''}{c}", callback_data=f"cbio_coin_{c}")
        for c in CRYPTOBIO_COINS
    ]

    return InlineKeyboardMarkup([
        [InlineKeyboardButton(
            f"{e} CryptoBio — {'включён' if enabled else 'выключен'}",
            callback_data="cbio_toggle",
        )],
        [InlineKeyboardButton("✏️ Изменить текст описания", callback_data="cbio_settext")],
        coin_row,
        [
            InlineKeyboardButton("➖", callback_data="cbio_int_minus"),
            InlineKeyboardButton(f"⏱ {interval} мин.", callback_data="cbio_noop"),
            InlineKeyboardButton("➕", callback_data="cbio_int_plus"),
        ],
        [InlineKeyboardButton("🔄 Обновить сейчас", callback_data="cbio_now")],
        [InlineKeyboardButton("◀️ Назад", callback_data="u_sysmods")],
    ])


def _cryptobio_text(tg_id: str) -> str:
    cfg = _load_cryptobio_cfg(tg_id)
    enabled = cfg.get("enabled", False)
    bio = cfg.get("bio_text", "") or "(пусто)"
    coins = cfg.get("coins", [])
    interval = cfg.get("interval", 5)
    e = "🟢" if enabled else "🔴"
    coins_str = ", ".join(coins) if coins else "не выбраны"
    return (
        f"💰 CryptoBio\n\n"
        f"Статус: {e} {'Включён' if enabled else 'Выключен'}\n"
        f"Текст: {bio}\n"
        f"Монеты: {coins_str}\n"
        f"Интервал: {interval} мин.\n\n"
        f"Telegram ограничивает bio до 70 символов.\n"
        f"📢 @userbotcbet"
    )


async def _show_sysmods(msg, tg_id: str, section: str = "main"):
    if section == "autoreply":
        if not can_use_sys_mod(tg_id, "autoreply"):
            await msg.reply_text(
                "🔒 Автоответчик недоступен на вашей подписке.\n\nАктивируй подписку в разделе 💎 Подписка.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="u_sysmods")]]),
            )
            return
        cfg = _load_autoreply_cfg(tg_id)
        enabled = cfg.get("enabled", False)
        mode = cfg.get("mode", "all")
        style = cfg.get("style", "normal")
        e = "🟢" if enabled else "🔴"
        mode_labels = {"all": "Все", "contacts": "Контакты", "non_contacts": "Не контакты"}
        style_labels = {"official": "Официальный", "normal": "Обычный", "bold": "Дерзкий"}
        mode_row = [InlineKeyboardButton(f"{'✅ ' if mode == m else ''}{l}", callback_data=f"sysmod_mode_{m}") for m, l in mode_labels.items()]
        style_row = [InlineKeyboardButton(f"{'✅ ' if style == s else ''}{l}", callback_data=f"sysmod_style_{s}") for s, l in style_labels.items()]
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton(f"{e} Автоответчик — {'включён' if enabled else 'выключен'}", callback_data="sysmod_autoreply_toggle")],
            mode_row,
            style_row,
            [InlineKeyboardButton("◀️ Назад", callback_data="u_sysmods")],
        ])
        await msg.reply_text(
            f"🤖 Автоответчик\n\nСтатус: {e} {'Включён' if enabled else 'Выключен'}\n"
            f"Режим: {mode_labels.get(mode, mode)}\nСтиль: {style_labels.get(style, style)}\n\n"
            "Отвечает на входящие личные сообщения пока ты недоступен.",
            reply_markup=kb,
        )

    elif section == "timenick":
        if not can_use_sys_mod(tg_id, "timenick"):
            await msg.reply_text(
                "🔒 Ник по времени недоступен на вашей подписке.\n\nАктивируй подписку в разделе 💎 Подписка.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="u_sysmods")]]),
            )
            return
        cfg = _load_timenick_cfg(tg_id)
        enabled = cfg.get("enabled", False)
        nick = cfg.get("nickname", "")
        second = cfg.get("second", 0)
        e = "🟢" if enabled else "🔴"
        tz_offset = cfg.get("tz_offset", 3)
        tz_now = datetime.now(timezone(timedelta(hours=tz_offset))).strftime("%H:%M")
        preview = f"{nick} | {tz_now}" if nick else "не задан"
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton(f"{e} Ник по времени — {'включён' if enabled else 'выключен'}", callback_data="sysmod_timenick_toggle")],
            [InlineKeyboardButton("✏️ Изменить никнейм", callback_data="sysmod_timenick_setnick")],
            [InlineKeyboardButton(f"⏱ Секунда обновления: {second}с", callback_data="sysmod_timenick_setsec")],
            [InlineKeyboardButton(f"🌍 Часовой пояс: UTC+{tz_offset}", callback_data="sysmod_timenick_settz")],
            [InlineKeyboardButton("◀️ Назад", callback_data="u_sysmods")],
        ])
        await msg.reply_text(
            f"🕐 Ник по времени\n\nСтатус: {e} {'Включён' if enabled else 'Выключен'}\n"
            f"Никнейм: {nick if nick else 'не задан'}\nСекунда обновления: {second}с\n"
            f"Часовой пояс: UTC+{tz_offset} (сейчас {tz_now})\nПревью: {preview}\n\n"
            "Каждую минуту в заданную секунду обновляет имя профиля.\nФормат: nickname | HH:MM",
            reply_markup=kb,
        )

    else:
        ar_cfg = _load_autoreply_cfg(tg_id)
        tn_cfg = _load_timenick_cfg(tg_id)
        cb_cfg = _load_cryptobio_cfg(tg_id)
        ar_e = "🟢" if ar_cfg.get("enabled") else "🔴"
        tn_e = "🟢" if tn_cfg.get("enabled") else "🔴"
        cb_e = "🟢" if cb_cfg.get("enabled") else "🔴"
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton(f"{ar_e} Автоответчик", callback_data="u_sysmods_autoreply")],
            [InlineKeyboardButton(f"{tn_e} Ник по времени", callback_data="u_sysmods_timenick")],
            [InlineKeyboardButton(f"{cb_e} CryptoBio", callback_data="u_sysmods_cryptobio")],
            [InlineKeyboardButton("◀️ Назад", callback_data="u_modules_menu")],
        ])
        await msg.reply_text(
            f"🔧 Системные модули\n\n"
            f"{ar_e} Автоответчик — {'включён' if ar_cfg.get('enabled') else 'выключен'}\n"
            f"{tn_e} Ник по времени — {'включён' if tn_cfg.get('enabled') else 'выключен'}\n"
            f"{cb_e} CryptoBio — {'включён' if cb_cfg.get('enabled') else 'выключен'}\n\n"
            "Выбери модуль для настройки:",
            reply_markup=kb,
        )


SCREENLOCK_PASSWORD = "uretra2026"


def _screenlock_generate_code(token: str) -> str:
    return (
        "import os, subprocess, psutil, platform\n"
        "from datetime import datetime\n"
        "from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup\n"
        "from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters\n"
        "import pyautogui\n\n"
        f'TOKEN = "{token}"\n'
        'SAVEDIR = os.path.join(os.path.expanduser("~"), "ScreenLock")\n'
        "os.makedirs(SAVEDIR, exist_ok=True)\n\n"
        "def main_kb():\n"
        "    return InlineKeyboardMarkup([\n"
        '        [InlineKeyboardButton("📊 Статус системы", callback_data="sl_status")],\n'
        '        [InlineKeyboardButton("🖥️ Скриншот", callback_data="sl_screenshot")],\n'
        '        [InlineKeyboardButton("📁 Файлы", callback_data="sl_files")],\n'
        '        [InlineKeyboardButton("⌨️ CMD команда", callback_data="sl_cmd_help")],\n'
        '        [InlineKeyboardButton("📤 Запустить .exe", callback_data="sl_run_help")],\n'
        "    ])\n\n"
        "async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):\n"
        '    await update.message.reply_text("🔒 ScreenLock\\n\\nПК онлайн и готов к управлению.", reply_markup=main_kb())\n\n'
        "app = ApplicationBuilder().token(TOKEN).build()\n"
        'app.add_handler(CommandHandler("start", start))\n'
        "app.run_polling()\n"
    )


def _screenlock_readme() -> str:
    return (
        "ScreenLock Agent by @userbotcbet\n"
        "1. Установи Python 3.10+\n"
        "2. Запусти start.bat\n"
        "3. Напиши боту /start\n"
    )


async def screenlock_token_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    step = context.user_data.get("sl_step")
    text = update.message.text.strip()
    if step == "wait_password":
        if text != SCREENLOCK_PASSWORD:
            await update.message.reply_text(
                "❌ Неверный пароль.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔄 Попробовать снова", callback_data="u_screenlock")],
                    [InlineKeyboardButton("◀️ Назад", callback_data="back_main")],
                ]),
            )
            context.user_data["sl_step"] = None
            return "MENU"
        context.user_data["sl_step"] = None
        await update.message.reply_text(
            "🔒 ScreenLock\n\nСоздай агента для управления ПК.\n\n📢 @userbotcbet",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("➕ Создать агента", callback_data="sl_create")],
                [InlineKeyboardButton("◀️ Назад", callback_data="u_modules_menu")],
            ]),
        )
        return "SCREENLOCK"
    if step == "wait_token":
        if ":" not in text or len(text) < 30:
            await update.message.reply_text(
                "❌ Неверный формат токена.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Отмена", callback_data="sl_menu")]]),
            )
            return "SCREENLOCK"
        context.user_data["sl_token"] = text
        context.user_data["sl_step"] = "wait_format"
        await update.message.reply_text(
            "🔒 ScreenLock — Шаг 2/2: Выбери формат",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🖥️ .exe (Windows)", callback_data="sl_format_exe")],
                [InlineKeyboardButton("◀️ Отмена", callback_data="sl_menu")],
            ]),
        )
        return "SCREENLOCK"
    return "SCREENLOCK"


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = str(update.effective_user.id)
    await _disconnect_auth_client(context)
    context.user_data.clear()
    logger.info(f"/start от юзера {tg_id}")
    if tg_id != ADMIN_TG_ID:
        is_subbed = await check_subscription(context.bot, int(tg_id))
        if not is_subbed:
            await update.message.reply_text(
                f"👋 Добро пожаловать в UserBot | Ru!\n\nДля использования бота необходимо подписаться на канал @{CHANNEL_USERNAME}.",
                reply_markup=get_sub_required_kb(),
            )
            return "MENU"
    async with _file_lock:
        is_auth = is_user_authorized(tg_id)
        users = load_json(USERS_FILE)
    if is_auth:
        u_info = users[tg_id]
        if not u_info.get("api_id") or not u_info.get("api_hash"):
            async with _file_lock:
                users_w = load_json(USERS_FILE)
                if tg_id in users_w:
                    users_w[tg_id]["authenticated"] = False
                    save_json(USERS_FILE, users_w)
            await send_photo(update.message, PHOTO_AUTH, "⚠️ Данные API повреждены — войди заново.", get_guest_kb())
            return "MENU"
        if tg_id not in USER_BOTS:
            asyncio.create_task(start_user_bot(tg_id, int(u_info["api_id"]), u_info["api_hash"]))
        nick = u_info.get("nick", "Пользователь")
        status = "🟢 активен" if tg_id in USER_BOTS else "🔴 запускается..."
        await send_photo(update.message, PHOTO_MENU, f"🏠 Главное меню\n\nДобро пожаловать, {nick}!\nЮзербот: {status}", get_user_kb())
    else:
        await send_photo(
            update.message,
            PHOTO_AUTH,
            "👾 UserBot | Ru\n\nПодключи свой Telegram-аккаунт (номер, API ID/Hash, код и 2FA при наличии).",
            get_guest_kb(),
        )
    return "MENU"


def load_mirrors() -> dict:
    return load_json(MIRRORS_FILE)


def save_mirrors(data: dict):
    save_json(MIRRORS_FILE, data)


def load_referrals() -> dict:
    return load_json(REFERRALS_FILE)


def save_referrals(data: dict):
    save_json(REFERRALS_FILE, data)


def get_mirror_stats(partner_id: str) -> dict:
    refs = load_referrals()
    partner_refs = [r for r in refs.values() if r.get("partner_id") == partner_id]
    return {"total": len(partner_refs), "bonus_days": len(partner_refs)}


def add_referral(new_user_id: str, partner_id: str):
    refs = load_referrals()
    if new_user_id in refs:
        return
    refs[new_user_id] = {"partner_id": partner_id, "date": datetime.now().strftime("%d.%m.%Y %H:%M")}
    save_referrals(refs)
    sub = load_sub(partner_id)
    now_ts = datetime.now(timezone.utc).timestamp()
    base = max(sub.get("expires", now_ts), now_ts)
    sub["expires"] = base + 86400
    if not sub.get("plan"):
        sub["plan"] = "trial"
    save_sub(partner_id, sub)


async def start_mirror_bot(partner_id: str, token: str, partner_nick: str):
    if partner_id in MIRROR_APPS:
        try:
            await MIRROR_APPS[partner_id].stop()
            await MIRROR_APPS[partner_id].shutdown()
        except Exception:
            pass
    try:
        mirror_app = ApplicationBuilder().token(token).build()

        async def mirror_start(update, context):
            user_id = str(update.effective_user.id)
            await _disconnect_auth_client(context)
            context.user_data.clear()
            users = load_json(USERS_FILE)
            if user_id not in users:
                add_referral(user_id, partner_id)
            if user_id != ADMIN_TG_ID and not await check_subscription(context.bot, int(user_id)):
                await update.message.reply_text(
                    f"👋 Бот партнёра — {partner_nick}\n\nПодпишись на @{CHANNEL_USERNAME} и нажми /start.",
                    reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("📢 Подписаться", url=CHANNEL_URL)]]),
                )
                return
            is_auth = is_user_authorized(user_id)
            users_data = load_json(USERS_FILE)
            if is_auth:
                u_info = users_data[user_id]
                if user_id not in USER_BOTS and u_info.get("api_id") and u_info.get("api_hash"):
                    asyncio.create_task(start_user_bot(user_id, int(u_info["api_id"]), u_info["api_hash"]))
                nick = u_info.get("nick", "Пользователь")
                await update.message.reply_text(f"🏠 Главное меню\n\nДобро пожаловать, {nick}!", reply_markup=get_user_kb())
            else:
                await update.message.reply_text(f"👾 UserBot | Ru\n\nБот партнёра: {partner_nick}", reply_markup=get_guest_kb())

        conv = ConversationHandler(
            entry_points=[CommandHandler("start", mirror_start)],
            states={
                "MENU": [CallbackQueryHandler(menu_router)],
                "REG_NICK": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, reg_nick)],
                "LOGIN_PHONE": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, login_phone)],
                "LOGIN_API_ID": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, login_api_id)],
                "LOGIN_API_HASH": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, login_api_hash)],
                "LOGIN_PHONE_EXISTING": [CallbackQueryHandler(menu_router, pattern="^back_main$"), MessageHandler(filters.TEXT & ~filters.COMMAND, login_phone_existing)],
                "WAIT_CODE": [
                    CallbackQueryHandler(pinpad_click_handler, pattern="^pin_"),
                    CallbackQueryHandler(menu_router, pattern="^back_main$"),
                    MessageHandler(filters.TEXT & ~filters.COMMAND, wait_code_text),
                ],
                "WAIT_2FA": [CallbackQueryHandler(menu_router, pattern="^back_main$"), MessageHandler(filters.TEXT & ~filters.COMMAND, wait_2fa)],
                "WAIT_TIMENICK": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, wait_timenick)],
                "MODULE_INSTALL": [CallbackQueryHandler(menu_router), MessageHandler((filters.Document.ALL | filters.TEXT) & ~filters.COMMAND, module_download_handler)],
                "SONYA_CHAT": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, sonya_chat)],
                "WAIT_PROMO_ACTIVATE": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, promo_activate)],
                "ADMIN_LOGIN": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, admin_login)],
                "ADMIN_MENU": [CallbackQueryHandler(admin_router)],
                "SET_IMAGES": [CommandHandler("start", mirror_start), MessageHandler(filters.PHOTO, setimages_handler)],
            },
            fallbacks=[CommandHandler("start", mirror_start), CallbackQueryHandler(menu_router)],
            per_message=False,
            per_chat=True,
            per_user=True,
            allow_reentry=True,
            conversation_timeout=600,
        )
        mirror_app.add_handler(conv)
        await mirror_app.initialize()
        await mirror_app.start()
        await mirror_app.updater.start_polling(drop_pending_updates=True)
        MIRROR_APPS[partner_id] = mirror_app
        return True
    except Exception as e:
        logger.error(f"Ошибка запуска зеркала для {partner_id}: {e}")
        return False


async def stop_mirror_bot(partner_id: str):
    if partner_id in MIRROR_APPS:
        try:
            await MIRROR_APPS[partner_id].updater.stop()
            await MIRROR_APPS[partner_id].stop()
            await MIRROR_APPS[partner_id].shutdown()
            del MIRROR_APPS[partner_id]
        except Exception as e:
            logger.error(f"Ошибка остановки зеркала {partner_id}: {e}")


async def auto_run_mirrors():
    mirrors = load_mirrors()
    for partner_id, info in mirrors.items():
        if info.get("active") and info.get("token"):
            await start_mirror_bot(partner_id, info["token"], info.get("nick", "Партнёр"))


async def _send_code_request_safely(tg_id: str, phone: str, api_id: int, api_hash: str, context: ContextTypes.DEFAULT_TYPE):
    await _disconnect_auth_client(context)
    session_path = os.path.join(DATA_DIR, f"session_{tg_id}")
    client = TelegramClient(session_path, api_id, api_hash)
    await client.connect()
    if await client.is_user_authorized():
        return client, None
    sent_code = await client.send_code_request(phone)
    context.user_data["client"] = client
    context.user_data["phone_code_hash"] = sent_code.phone_code_hash
    context.user_data["pin_entered"] = ""
    return client, sent_code


async def menu_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    tg_id = str(query.from_user.id)
    data = query.data
    logger.info(f"menu_router: юзер {tg_id} нажал '{data}'")
    await query.answer()

    async with _file_lock:
        is_auth = is_user_authorized(tg_id)
        users = load_json(USERS_FILE)

    if data == "check_sub":
        is_subbed = await check_subscription(context.bot, int(tg_id))
        if is_subbed:
            if is_auth and tg_id in users:
                u_info = users[tg_id]
                if tg_id not in USER_BOTS and u_info.get("api_id") and u_info.get("api_hash"):
                    asyncio.create_task(start_user_bot(tg_id, int(u_info["api_id"]), u_info["api_hash"]))
                nick = u_info.get("nick", "Пользователь")
                status = "🟢 активен" if tg_id in USER_BOTS else "🔴 запускается..."
                await send_photo(query.message, PHOTO_MENU, f"🏠 Главное меню\n\nДобро пожаловать, {nick}!\nЮзербот: {status}", get_user_kb())
            else:
                await send_photo(query.message, PHOTO_AUTH, "✅ Подписка подтверждена!\n\nВыбери действие:", get_guest_kb())
        else:
            await query.answer("❌ Ты ещё не подписан на канал!", show_alert=True)
        return "MENU"

    if data == "back_main":
        await _disconnect_auth_client(context)
        context.user_data.clear()
        if is_auth and tg_id in users:
            nick = users[tg_id].get("nick", "Пользователь")
            status = "🟢 активен" if tg_id in USER_BOTS else "🔴 запускается..."
            await send_photo(query.message, PHOTO_MENU, f"🏠 Главное меню\n\nДобро пожаловать, {nick}!\nЮзербот: {status}", get_user_kb())
        else:
            await send_photo(query.message, PHOTO_AUTH, "👾 UserBot | Ru\n\nВойди или зарегистрируйся.", get_guest_kb())
        return "MENU"

    if data == "g_reg":
        if is_auth:
            await send_plain(query.message, "⚠️ Сессия уже создана!", get_user_kb())
            return "MENU"
        if tg_id != ADMIN_TG_ID and not await check_subscription(context.bot, int(tg_id)):
            await send_photo(
                query.message,
                PHOTO_AUTH,
                "📢 Для регистрации подпишись на канал и нажми «Проверить подписку».",
                get_sub_check_kb(),
            )
            return "MENU"
        await _disconnect_auth_client(context)
        context.user_data["login_mode"] = "register"
        await send_photo(
            query.message,
            PHOTO_AUTH,
            "🔐 Авторизация — Шаг 1/4: Никнейм\n\nВведи никнейм для профиля:",
            get_cancel_kb(),
        )
        return "REG_NICK"

    if data == "g_login":
        await _disconnect_auth_client(context)
        context.user_data["login_mode"] = "existing"
        await send_photo(
            query.message,
            PHOTO_AUTH,
            "🔑 Вход в аккаунт — Шаг 1/4: Номер телефона\n\nВведи номер телефона в международном формате (например, +79001234567):",
            get_cancel_kb(),
        )
        return "LOGIN_PHONE_EXISTING"

    if data == "g_admin":
        await send_plain(query.message, "👑 Введите пароль администратора:", get_cancel_kb())
        return "ADMIN_LOGIN"

    if not is_auth:
        await send_photo(query.message, PHOTO_AUTH, "👾 UserBot | Ru\n\nСессия не найдена. Войди или зарегистрируйся.", get_guest_kb())
        return "MENU"

    if data == "u_modules_menu":
        await send_photo(query.message, PHOTO_MODULES, "📦 Модули\n\nВыбери раздел:", get_modules_kb())
        return "MENU"

    if data == "u_other":
        await send_plain(query.message, "🔧 Другое\n\nВыбери раздел:", get_other_kb())
        return "MENU"

    if data == "u_so2":
        context.user_data["so2_await_pass"] = True
        await send_plain(
            query.message,
            "🎮 Standoff 2\n\n🔒 Введи пароль для доступа к разделу:",
            InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="u_modules_menu")]]),
        )
        return "SO2"

    if data == "u_so2_enter":
        profile = get_so2_user(tg_id)
        registered = bool(profile.get("so2_id"))
        if registered:
            text = f"🎮 Standoff 2\n\n👤 Ник: {profile.get('nick', '—')}\n🆔 ID: {profile.get('so2_id', '—')}\n💰 Gold: {profile.get('gold', 'не указан')}"
        else:
            text = "🎮 Standoff 2\n\nПрофиль не зарегистрирован."
        await send_plain(query.message, text, so2_main_kb(registered))
        return "SO2"

    if data == "so2_info":
        await send_plain(
            query.message,
            "Standoff 2 — модуль\n\nПоиск игрока по SO2 ID и просмотр профиля.",
            InlineKeyboardMarkup([[InlineKeyboardButton("Назад", callback_data="u_so2")]]),
        )
        return "SO2"

    if data == "so2_register" or data == "so2_edit":
        context.user_data["so2_step"] = "nick"
        context.user_data["so2_data"] = {}
        await send_plain(
            query.message,
            "📝 Введи никнейм в Standoff 2:",
            InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Отмена", callback_data="u_so2")]]),
        )
        return "SO2"

    if data == "so2_search":
        context.user_data["so2_step"] = "search"
        await send_plain(
            query.message,
            "🔍 Введи Standoff 2 ID игрока:",
            InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Отмена", callback_data="u_so2")]]),
        )
        return "SO2"

    if data == "so2_myprofile":
        profile = get_so2_user(tg_id)
        so2_id = profile.get("so2_id")
        if not so2_id:
            await query.answer("Сначала зарегистрируйся!", show_alert=True)
            return "SO2"
        if tg_id not in USER_BOTS:
            await send_plain(
                query.message,
                "⚠️ Юзербот не запущен.",
                InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="u_so2")]]),
            )
            return "SO2"
        msg = await query.message.reply_text("⏳ Загружаю профиль...")
        result = await so2_fetch(tg_id, so2_id)
        back_kb = InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="u_so2")]])
        if result:
            await msg.edit_text(f"🎮 Мой профиль Standoff 2\n\n{result}", reply_markup=back_kb)
        else:
            await msg.edit_text("❌ Не удалось получить данные.", reply_markup=back_kb)
        return "SO2"

    if data == "u_osint":
        OSINT_SESSIONS[tg_id] = {"step": 0, "data": {}}
        _, _, skippable = OSINT_FIELDS[0]
        kb = _osint_skip_kb() if skippable else _osint_required_kb()
        await send_plain(query.message, _osint_step_text(0, {}), kb)
        return "OSINT"

    if data == "osint_skip":
        if tg_id not in OSINT_SESSIONS:
            return "MENU"
        sess = OSINT_SESSIONS[tg_id]
        step = sess["step"]
        _, _, skippable = OSINT_FIELDS[step]
        if not skippable:
            await query.answer("Это поле обязательное!", show_alert=True)
            return "OSINT"
        step += 1
        if step >= len(OSINT_FIELDS):
            tree = _osint_build_tree(sess["data"])
            kb = InlineKeyboardMarkup([
                [InlineKeyboardButton("🔄 Новое расследование", callback_data="u_osint")],
                [InlineKeyboardButton("◀️ В меню", callback_data="back_main")],
            ])
            await send_plain(query.message, tree, kb)
            del OSINT_SESSIONS[tg_id]
            return "MENU"
        sess["step"] = step
        _, _, skippable_next = OSINT_FIELDS[step]
        kb = _osint_skip_kb() if skippable_next else _osint_required_kb()
        await send_plain(query.message, _osint_step_text(step, sess["data"]), kb)
        return "OSINT"

    if data == "u_unparser":
        if tg_id not in UNPARSER_SESSIONS:
            UNPARSER_SESSIONS[tg_id] = {"cfg": {"length": 8, "digits": True, "count": 5, "mode": "random"}, "history": [], "current_idx": -1, "running": False}
        cfg = UNPARSER_SESSIONS[tg_id]["cfg"]
        await query.message.reply_text(_unp_menu_text(cfg, tg_id), reply_markup=_unp_menu_kb(cfg, tg_id), disable_web_page_preview=True)
        return "UNPARSER"

    if data == "unp_noop":
        return "UNPARSER"

    if data == "unp_settings":
        if tg_id not in UNPARSER_SESSIONS:
            UNPARSER_SESSIONS[tg_id] = {"cfg": {"length": 8, "digits": True, "count": 5, "mode": "random"}, "history": [], "current_idx": -1, "running": False}
        cfg = UNPARSER_SESSIONS[tg_id]["cfg"]
        await send_plain(query.message, _unp_menu_text(cfg, tg_id), _unp_menu_kb(cfg, tg_id))
        return "UNPARSER"

    if data == "unp_info":
        await send_plain(
            query.message,
            "ℹ️ Парсер юзернеймов\n\nГенерирует случайные и красивые юзернеймы для Telegram.",
            InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="unp_settings")]]),
        )
        return "UNPARSER"

    if data in ("unp_len_minus", "unp_len_plus", "unp_digits", "unp_count_minus", "unp_count_plus", "unp_mode_random", "unp_mode_pretty"):
        if tg_id not in UNPARSER_SESSIONS:
            UNPARSER_SESSIONS[tg_id] = {"cfg": {"length": 8, "digits": True, "count": 5, "mode": "random"}, "history": [], "current_idx": -1, "running": False}
        cfg = UNPARSER_SESSIONS[tg_id]["cfg"]
        if data == "unp_len_minus":
            cfg["length"] = max(5, cfg.get("length", 8) - 1)
        elif data == "unp_len_plus":
            cfg["length"] = min(32, cfg.get("length", 8) + 1)
        elif data == "unp_digits":
            cfg["digits"] = not cfg.get("digits", True)
        elif data == "unp_count_minus":
            cfg["count"] = max(1, cfg.get("count", 5) - 1)
        elif data == "unp_count_plus":
            cfg["count"] = min(20, cfg.get("count", 5) + 1)
        elif data == "unp_mode_random":
            cfg["mode"] = "random"
        elif data == "unp_mode_pretty":
            if not _unp_is_pro(tg_id):
                await query.answer("👑 Только для Pro подписки!", show_alert=True)
                return "UNPARSER"
            cfg["mode"] = "pretty"
        await send_plain(query.message, _unp_menu_text(cfg, tg_id), _unp_menu_kb(cfg, tg_id))
        return "UNPARSER"

    if data == "unp_generate":
        if tg_id not in UNPARSER_SESSIONS:
            UNPARSER_SESSIONS[tg_id] = {"cfg": {"length": 8, "digits": True, "count": 5, "mode": "random"}, "history": [], "current_idx": -1, "running": False}
        sess = UNPARSER_SESSIONS[tg_id]
        if sess.get("running"):
            await query.answer("⏳ Уже генерирую...", show_alert=True)
            return "UNPARSER"
        sess["running"] = True
        batch = await _unp_generate(tg_id, sess["cfg"])
        sess["running"] = False
        sess["history"].append(batch)
        sess["current_idx"] = len(sess["history"]) - 1
        await query.message.reply_text(_unp_format(batch, sess["current_idx"], len(sess["history"])), reply_markup=_unp_result_kb(sess), disable_web_page_preview=True)
        return "UNPARSER"

    if data == "unp_next":
        if tg_id not in UNPARSER_SESSIONS:
            return "UNPARSER"
        sess = UNPARSER_SESSIONS[tg_id]
        if sess["current_idx"] < len(sess["history"]) - 1:
            sess["current_idx"] += 1
            batch = sess["history"][sess["current_idx"]]
        else:
            batch = await _unp_generate(tg_id, sess["cfg"])
            sess["history"].append(batch)
            sess["current_idx"] = len(sess["history"]) - 1
        await query.message.reply_text(_unp_format(batch, sess["current_idx"], len(sess["history"])), reply_markup=_unp_result_kb(sess), disable_web_page_preview=True)
        return "UNPARSER"

    if data == "unp_prev":
        if tg_id not in UNPARSER_SESSIONS:
            return "UNPARSER"
        sess = UNPARSER_SESSIONS[tg_id]
        if sess["current_idx"] > 0:
            sess["current_idx"] -= 1
            batch = sess["history"][sess["current_idx"]]
            await query.message.reply_text(_unp_format(batch, sess["current_idx"], len(sess["history"])), reply_markup=_unp_result_kb(sess), disable_web_page_preview=True)
        return "UNPARSER"

    if data == "u_partner":
        mirrors = load_mirrors()
        stats = get_mirror_stats(tg_id)
        has_mirror = tg_id in mirrors and mirrors[tg_id].get("active")
        token_hint = mirrors[tg_id].get("token", "")[:10] + "..." if has_mirror else "не подключён"
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔴 Отключить зеркало" if has_mirror else "➕ Подключить свой бот", callback_data="partner_toggle")],
            [InlineKeyboardButton("📊 Статистика рефералов", callback_data="partner_stats")],
            [InlineKeyboardButton("◀️ Назад", callback_data="u_other")],
        ])
        await send_plain(
            query.message,
            f"🪞 Партнёрская программа\n\nСтатус: {'🟢 Активно' if has_mirror else '🔴 Не подключено'}\nТокен: {token_hint}\nРефералов: {stats['total']}\nБонусных дней: {stats['bonus_days']}",
            kb,
        )
        return "MENU"

    if data == "partner_stats":
        refs = load_referrals()
        my_refs = [(uid, info) for uid, info in refs.items() if info.get("partner_id") == tg_id]
        users_all = load_json(USERS_FILE)
        lines = [f"  • {users_all.get(uid, {}).get('nick', uid)} — {info.get('date', '?')}" for uid, info in my_refs[-10:]]
        txt = f"📊 Ваши рефералы\n\nВсего: {len(my_refs)}\n\n" + ("\n".join(lines) if lines else "Рефералов пока нет.")
        await send_plain(query.message, txt, InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="u_partner")]]))
        return "MENU"

    if data == "partner_toggle":
        mirrors = load_mirrors()
        if tg_id in mirrors and mirrors[tg_id].get("active"):
            await stop_mirror_bot(tg_id)
            mirrors[tg_id]["active"] = False
            save_mirrors(mirrors)
            await send_plain(query.message, "🔴 Зеркало отключено.", get_user_kb())
            return "MENU"
        await send_plain(
            query.message,
            "➕ Отправь токен бота от @BotFather:",
            InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="u_partner")]]),
        )
        return "WAIT_MIRROR_TOKEN"

    if data == "u_info":
        await send_plain(
            query.message,
            "ℹ️ UserBot | Ru — Справка\n\n/start — главное меню\n/reset_me — сбросить сессию",
            InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="back_main")]]),
        )
        return "MENU"

    if data == "u_refresh":
        async with _file_lock:
            users_r = load_json(USERS_FILE)
        u_info = users_r.get(tg_id, {})
        nick = u_info.get("nick", "Пользователь")
        if tg_id not in USER_BOTS and u_info.get("api_id") and u_info.get("api_hash"):
            asyncio.create_task(start_user_bot(tg_id, int(u_info["api_id"]), u_info["api_hash"]))
        status = "🟢 активен" if tg_id in USER_BOTS else "🔴 запускается..."
        await send_photo(query.message, PHOTO_MENU, f"🔄 Обновлено!\n\n{nick}\nЮзербот: {status}", get_user_kb())
        return "MENU"

    if data == "u_logout":
        await _disconnect_auth_client(context)
        if tg_id in USER_BOTS:
            try:
                await USER_BOTS[tg_id].disconnect()
                del USER_BOTS[tg_id]
            except Exception:
                pass
        if tg_id in LOADED_MODULES:
            del LOADED_MODULES[tg_id]
        async with _file_lock:
            users_w = load_json(USERS_FILE)
            if tg_id in users_w:
                users_w[tg_id]["authenticated"] = False
                save_json(USERS_FILE, users_w)
        session_file = os.path.join(DATA_DIR, f"session_{tg_id}.session")
        if os.path.exists(session_file):
            try:
                os.remove(session_file)
            except Exception:
                pass
        await send_photo(query.message, PHOTO_AUTH, "❌ Сессия сброшена.", get_guest_kb())
        return "MENU"

    if data == "u_profile":
        u = users.get(tg_id, {})
        mods = LOADED_MODULES.get(tg_id, [])
        status = "🟢 Запущен" if tg_id in USER_BOTS else "🔴 Остановлен"
        plan = get_plan(tg_id)
        limit = plan["mod_slots"] if plan["mod_slots"] < 999 else "∞"
        await send_plain(
            query.message,
            f"👤 Ваш профиль\n\n🆔 ID: {tg_id}\n🏷 Ник: {u.get('nick', '—')}\n📱 Телефон: {u.get('phone', '—')}\n📊 Статус: {status}\n💎 Подписка: {_sub_status_text(tg_id)}\n🧩 Модули: {len(mods)}/{limit}",
            get_cancel_kb(),
        )
        return "MENU"

    if data == "u_sub":
        await _show_sub_menu(query.message, tg_id)
        return "MENU"

    if data == "u_entercode":
        await send_plain(query.message, "🎟 Введи промокод:", get_cancel_kb())
        return "WAIT_PROMO_ACTIVATE"

    if data == "sub_buy_pro":
        await context.bot.send_invoice(
            chat_id=query.message.chat_id,
            title="Про подписка — UserBot | Ru",
            description="30 дней. Все модули и системные функции разблокированы.",
            payload=f"sub_pro_{tg_id}",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice("Про подписка", 100)],
        )
        return "MENU"

    if data == "u_sonya":
        await send_photo(query.message, PHOTO_SONYA_SAD, "🤖 Соня — ИИ-ассистент\n\n😴 Сейчас Соня отдыхает...", get_cancel_kb())
        return "SONYA_CHAT"

    if data == "u_modules":
        m_file = os.path.join(DATA_DIR, f"user_modules_{tg_id}.json")
        async with _file_lock:
            m_data = load_json(m_file)
        mods_list = m_data.get("modules", [])
        used = len(mods_list)
        mods_text = "\n".join(f"  • {m['name']}.py — {m.get('date', '?')}" for m in mods_list) if mods_list else "  модули не установлены"
        kb_rows = [[InlineKeyboardButton(f"🗑 {m['name']}.py", callback_data=f"mod_delete_{m['name']}")] for m in mods_list]
        kb_rows.append([InlineKeyboardButton("🛒 Магазин модулей", callback_data="mod_shop")])
        kb_rows.append([InlineKeyboardButton("➕ Установить своё .py", callback_data="mod_install")])
        kb_rows.append([InlineKeyboardButton("◀️ Назад", callback_data="u_modules_menu")])
        await send_photo(query.message, PHOTO_MODULES, f"🧩 Модули\n\nЗанято: {used}/5\n\n{mods_text}", InlineKeyboardMarkup(kb_rows))
        return "MENU"

    if data.startswith("mod_delete_"):
        mod_name = data[len("mod_delete_"):]
        m_file = os.path.join(DATA_DIR, f"user_modules_{tg_id}.json")
        async with _file_lock:
            m_data = load_json(m_file)
            m_data["modules"] = [m for m in m_data.get("modules", []) if m["name"] != mod_name]
            save_json(m_file, m_data)
        mod_path = os.path.join(MODULES_DIR, f"user_{tg_id}", f"{mod_name}.py")
        if os.path.exists(mod_path):
            try:
                os.remove(mod_path)
            except Exception:
                pass
        if tg_id in LOADED_MODULES and mod_name in LOADED_MODULES[tg_id]:
            LOADED_MODULES[tg_id].remove(mod_name)
        await send_plain(query.message, f"🗑 Модуль {mod_name}.py удалён.", get_user_kb())
        return "MENU"

    if data == "mod_install":
        await send_plain(query.message, "🔗 Отправь прямую ссылку на .py файл или прикрепи документ:", get_cancel_kb())
        return "MODULE_INSTALL"

    if data == "u_sysmods":
        await _show_sysmods(query.message, tg_id, "main")
        return "MENU"

    if data == "u_sysmods_autoreply":
        await _show_sysmods(query.message, tg_id, "autoreply")
        return "MENU"

    if data == "u_sysmods_timenick":
        await _show_sysmods(query.message, tg_id, "timenick")
        return "MENU"

    if data == "sysmod_autoreply_toggle":
        cfg = _load_autoreply_cfg(tg_id)
        cfg["enabled"] = not cfg.get("enabled", False)
        _save_autoreply_cfg(tg_id, cfg)
        await _show_sysmods(query.message, tg_id, "autoreply")
        return "MENU"

    if data.startswith("sysmod_mode_"):
        cfg = _load_autoreply_cfg(tg_id)
        cfg["mode"] = data[len("sysmod_mode_"):]
        _save_autoreply_cfg(tg_id, cfg)
        await _show_sysmods(query.message, tg_id, "autoreply")
        return "MENU"

    if data.startswith("sysmod_style_"):
        cfg = _load_autoreply_cfg(tg_id)
        cfg["style"] = data[len("sysmod_style_"):]
        _save_autoreply_cfg(tg_id, cfg)
        await _show_sysmods(query.message, tg_id, "autoreply")
        return "MENU"

    if data == "sysmod_timenick_toggle":
        cfg = _load_timenick_cfg(tg_id)
        enabled = not cfg.get("enabled", False)
        cfg["enabled"] = enabled
        _save_timenick_cfg(tg_id, cfg)
        client = USER_BOTS.get(tg_id)
        if client:
            if enabled and cfg.get("nickname") and hasattr(client, "_timenick_start"):
                asyncio.create_task(client._timenick_start(tg_id))
            elif hasattr(client, "_timenick_stop"):
                client._timenick_stop(tg_id)
        await _show_sysmods(query.message, tg_id, "timenick")
        return "MENU"

    if data == "sysmod_timenick_setnick":
        await send_plain(query.message, "✏️ Введи никнейм (без времени):", InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="u_sysmods_timenick")]]))
        context.user_data["await_timenick"] = "nick"
        return "WAIT_TIMENICK"

    if data == "sysmod_timenick_setsec":
        await send_plain(query.message, "⏱ Введи секунду обновления (0-59):", InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="u_sysmods_timenick")]]))
        context.user_data["await_timenick"] = "second"
        return "WAIT_TIMENICK"

    if data == "sysmod_timenick_settz":
        cfg = _load_timenick_cfg(tg_id)
        cur = cfg.get("tz_offset", 3)
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("UTC+2", callback_data="sysmod_tz_2"), InlineKeyboardButton("UTC+3 (МСК)", callback_data="sysmod_tz_3"), InlineKeyboardButton("UTC+4", callback_data="sysmod_tz_4")],
            [InlineKeyboardButton("UTC+5", callback_data="sysmod_tz_5"), InlineKeyboardButton("UTC+6", callback_data="sysmod_tz_6"), InlineKeyboardButton("UTC+7", callback_data="sysmod_tz_7")],
            [InlineKeyboardButton("✏️ Ввести вручную", callback_data="sysmod_timenick_settz_manual")],
            [InlineKeyboardButton("◀️ Назад", callback_data="u_sysmods_timenick")],
        ])
        await send_plain(query.message, f"🌍 Часовой пояс: UTC+{cur}", kb)
        return "MENU"

    if data.startswith("sysmod_tz_"):
        offset = int(data[len("sysmod_tz_"):])
        cfg = _load_timenick_cfg(tg_id)
        cfg["tz_offset"] = offset
        _save_timenick_cfg(tg_id, cfg)
        await _show_sysmods(query.message, tg_id, "timenick")
        return "MENU"

    if data == "sysmod_timenick_settz_manual":
        await send_plain(query.message, "🌍 Введи смещение от UTC (-12..14):", InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="u_sysmods_timenick")]]))
        context.user_data["await_timenick"] = "tz"
        return "WAIT_TIMENICK"

    if data == "mod_shop":
        stock = [f[:-3] for f in sorted(os.listdir(STOCK_MODULES_DIR)) if f.endswith(".py")] if os.path.exists(STOCK_MODULES_DIR) else []
        if not stock:
            await send_plain(query.message, "🛒 Магазин пока пуст.", get_cancel_kb())
            return "MENU"
        kb_rows = [[InlineKeyboardButton(f"📥 {mod}", callback_data=f"mod_get_{mod}")] for mod in stock]
        kb_rows.append([InlineKeyboardButton("◀️ Назад", callback_data="u_modules")])
        await send_plain(query.message, "🛒 Магазин модулей:", InlineKeyboardMarkup(kb_rows))
        return "MENU"

    if data.startswith("mod_get_"):
        mod_name = data[len("mod_get_"):]
        src_path = os.path.join(STOCK_MODULES_DIR, f"{mod_name}.py")
        if not os.path.exists(src_path):
            await send_plain(query.message, "❌ Модуль не найден.", get_cancel_kb())
            return "MENU"
        user_dir = os.path.join(MODULES_DIR, f"user_{tg_id}")
        os.makedirs(user_dir, exist_ok=True)
        shutil.copy2(src_path, os.path.join(user_dir, f"{mod_name}.py"))
        m_file = os.path.join(DATA_DIR, f"user_modules_{tg_id}.json")
        async with _file_lock:
            m_data = load_json(m_file)
            m_data.setdefault("modules", [])
            if not any(m["name"] == mod_name for m in m_data["modules"]):
                m_data["modules"].append({"name": mod_name, "date": datetime.now().strftime("%d.%m.%Y"), "source": "shop"})
            save_json(m_file, m_data)
        await send_plain(query.message, f"✅ Модуль {mod_name}.py установлен.", get_user_kb())
        return "MENU"

    if data == "u_screenlock":
        context.user_data["sl_step"] = "wait_password"
        await send_plain(query.message, "🔒 Введи пароль для доступа к ScreenLock:", InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="u_modules_menu")]]))
        return "SCREENLOCK"

    if data == "sl_menu":
        await send_plain(query.message, "🔒 ScreenLock", InlineKeyboardMarkup([[InlineKeyboardButton("➕ Создать агента", callback_data="sl_create")], [InlineKeyboardButton("◀️ Назад", callback_data="u_modules_menu")]]))
        return "SCREENLOCK"

    if data == "sl_create":
        context.user_data["sl_step"] = "wait_token"
        await send_plain(query.message, "🔒 Шаг 1/2: Введи токен бота:", InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Отмена", callback_data="sl_menu")]]))
        return "SCREENLOCK"

    if data == "sl_format_exe":
        token = context.user_data.get("sl_token", "")
        if not token:
            await query.answer("❌ Токен не найден.", show_alert=True)
            return "SCREENLOCK"
        context.user_data["sl_step"] = None
        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("ScreenLock_agent/bot.py", _screenlock_generate_code(token))
            zf.writestr("ScreenLock_agent/README.txt", _screenlock_readme())
        zip_buf.seek(0)
        await query.message.reply_document(document=zip_buf, filename="ScreenLock_agent.zip", caption="✅ Архив готов.")
        return "SCREENLOCK"

    if data in ("u_sysmods_cryptobio",) or data.startswith("cbio_"):
        return await cryptobio_router(update, context)

    return "MENU"


async def reg_nick(update: Update, context: ContextTypes.DEFAULT_TYPE):
    nick = (update.message.text or "").strip()
    if len(nick) < 2 or len(nick) > 32:
        await send_plain(update.message, "⚠️ Никнейм должен быть от 2 до 32 символов. Повтори ввод:", get_cancel_kb())
        return "REG_NICK"
    async with _file_lock:
        users = load_json(USERS_FILE)
    taken = any(v.get("nick", "").lower() == nick.lower() for v in users.values())
    if taken:
        await send_plain(update.message, f"⚠️ Никнейм {nick} уже занят. Введи другой:", get_cancel_kb())
        return "REG_NICK"
    context.user_data["reg_nick"] = nick
    await send_photo(
        update.message,
        PHOTO_AUTH,
        "📱 Шаг 2/4: Номер телефона\n\nВведи номер в международном формате, например +79001234567:",
        get_cancel_kb(),
    )
    return "LOGIN_PHONE"


async def login_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    phone = _normalize_phone(update.message.text or "")
    if not _is_valid_phone(phone):
        await send_plain(update.message, "⚠️ Неверный формат номера. Пример: +79001234567\n\nПовтори ввод:", get_cancel_kb())
        return "LOGIN_PHONE"
    async with _file_lock:
        users = load_json(USERS_FILE)
    taken = any(v.get("phone", "") == phone and v.get("authenticated", False) for v in users.values())
    if taken:
        await send_plain(update.message, f"⚠️ Номер {phone} уже привязан. Используй кнопку «Войти».", get_cancel_kb())
        return "LOGIN_PHONE"
    context.user_data["phone"] = phone
    await send_photo(
        update.message,
        PHOTO_AUTH,
        "🔑 Шаг 3/4: API ID\n\nВведи числовой api_id с my.telegram.org:",
        get_cancel_kb(),
    )
    return "LOGIN_API_ID"


async def login_phone_existing(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = str(update.effective_user.id)
    phone = _normalize_phone(update.message.text or "")
    if not _is_valid_phone(phone):
        await send_plain(update.message, "⚠️ Неверный формат номера. Пример: +79001234567\n\nПовтори ввод:", get_cancel_kb())
        return "LOGIN_PHONE_EXISTING"

    async with _file_lock:
        users = load_json(USERS_FILE)

    found_id, found_user = None, None
    for uid, udata in users.items():
        if udata.get("phone") == phone:
            found_id, found_user = uid, udata
            break

    context.user_data["phone"] = phone
    context.user_data["login_existing_id"] = found_id or tg_id
    context.user_data["reg_nick"] = (found_user or {}).get("nick") or (update.effective_user.first_name or f"User_{tg_id[:4]}")

    if found_user and found_user.get("api_id") and found_user.get("api_hash"):
        api_id = int(found_user["api_id"])
        api_hash = str(found_user["api_hash"]).strip()
        context.user_data["api_id"] = api_id
        context.user_data["api_hash"] = api_hash
        target_uid = found_id or tg_id
        session_file = os.path.join(DATA_DIR, f"session_{target_uid}.session")
        if os.path.exists(session_file):
            await send_plain(update.message, "⏳ Проверяем сохранённую сессию...", None)
            ok = await start_user_bot(target_uid, api_id, api_hash)
            if ok:
                async with _file_lock:
                    users_w = load_json(USERS_FILE)
                    users_w.setdefault(target_uid, {})
                    users_w[target_uid].update({
                        "nick": context.user_data["reg_nick"],
                        "phone": phone,
                        "api_id": api_id,
                        "api_hash": api_hash,
                        "authenticated": True,
                    })
                    save_json(USERS_FILE, users_w)
                await send_photo(update.message, PHOTO_MENU, f"🎉 Вход выполнен!\n\nЮзербот для {context.user_data['reg_nick']} активен.", get_user_kb())
                return "MENU"

    await send_photo(
        update.message,
        PHOTO_AUTH,
        "🔑 Шаг 2/4: API ID\n\nВведи числовой api_id с my.telegram.org:",
        get_cancel_kb(),
    )
    return "LOGIN_API_ID"


async def login_api_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    val = (update.message.text or "").strip()
    if not val.isdigit() or int(val) <= 0:
        await send_plain(update.message, "⚠️ API ID должен быть положительным числом. Повтори ввод:", get_cancel_kb())
        return "LOGIN_API_ID"
    context.user_data["api_id"] = int(val)
    await send_photo(
        update.message,
        PHOTO_AUTH,
        "🔑 Шаг 4/4: API Hash\n\nВведи api_hash (32 символа с my.telegram.org):",
        get_cancel_kb(),
    )
    return "LOGIN_API_HASH"


async def login_api_hash(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = str(update.effective_user.id)
    api_hash = (update.message.text or "").strip()
    if not re.fullmatch(r"[0-9a-fA-F]{32}", api_hash):
        await send_plain(update.message, "⚠️ Некорректный api_hash (нужно 32 hex-символа). Повтори ввод:", get_cancel_kb())
        return "LOGIN_API_HASH"

    phone = context.user_data.get("phone")
    api_id = context.user_data.get("api_id")
    if not phone or not api_id:
        await send_photo(update.message, PHOTO_AUTH, "⚠️ Данные шагов потеряны. Начни с /start.", get_guest_kb())
        return "MENU"

    context.user_data["api_hash"] = api_hash
    await send_plain(update.message, "⏳ Подключаемся к Telegram и запрашиваем код...", None)

    target_uid = context.user_data.get("login_existing_id") or tg_id
    try:
        client, sent_code = await _send_code_request_safely(target_uid, phone, api_id, api_hash, context)
        if sent_code is None:
            return await _finish_auth(update, context, tg_id, client)

        delivery = type(getattr(sent_code, "type", None)).__name__
        await send_photo(
            update.message,
            PHOTO_AUTH,
            f"📩 Код отправлен ({delivery})!\n\nВведи код подтверждения сообщением или через пин-пад ниже:",
            get_pinpad_kb(""),
        )
        return "WAIT_CODE"
    except FloodWaitError as e:
        await _disconnect_auth_client(context)
        await send_photo(update.message, PHOTO_AUTH, f"⏳ Telegram просит подождать {e.seconds} сек.", get_guest_kb())
        return "MENU"
    except PhoneNumberInvalidError:
        await _disconnect_auth_client(context)
        await send_photo(update.message, PHOTO_AUTH, "❌ Telegram отклонил номер телефона.", get_guest_kb())
        return "MENU"
    except Exception as e:
        logger.error(f"send_code error для {tg_id}: {e}")
        await _disconnect_auth_client(context)
        await send_photo(update.message, PHOTO_AUTH, f"❌ Ошибка при отправке кода: {e}", get_guest_kb())
        return "MENU"


async def pinpad_click_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    tg_id = str(query.from_user.id)
    data = query.data
    await query.answer()
    entered = context.user_data.get("pin_entered", "")
    if data == "pin_noop":
        return "WAIT_CODE"
    if data.startswith("pin_digit_"):
        digit = data.split("_")[-1]
        if len(entered) < 10:
            entered += digit
        context.user_data["pin_entered"] = entered
        try:
            await query.edit_message_reply_markup(reply_markup=get_pinpad_kb(entered))
        except Exception:
            pass
        return "WAIT_CODE"
    if data == "pin_back":
        entered = entered[:-1]
        context.user_data["pin_entered"] = entered
        try:
            await query.edit_message_reply_markup(reply_markup=get_pinpad_kb(entered))
        except Exception:
            pass
        return "WAIT_CODE"
    if data == "pin_submit":
        if not entered:
            await query.answer("⚠️ Введи код!", show_alert=True)
            return "WAIT_CODE"
        return await _do_sign_in(update, context, tg_id, entered)
    return "WAIT_CODE"


async def wait_code_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = str(update.effective_user.id)
    code = re.sub(r"[^0-9A-Za-z]", "", (update.message.text or "").strip())
    if not code:
        await send_plain(update.message, "⚠️ Введи код подтверждения из сообщения Telegram:", get_pinpad_kb(context.user_data.get("pin_entered", "")))
        return "WAIT_CODE"
    context.user_data["pin_entered"] = code
    return await _do_sign_in(update, context, tg_id, code)


async def _cleanup_failed_session(tg_id: str, context: ContextTypes.DEFAULT_TYPE):
    await _disconnect_auth_client(context)
    target_uid = context.user_data.get("login_existing_id") or tg_id
    for ext in (".session", ".session-journal", ".session-wal", ".session-shm"):
        p = os.path.join(DATA_DIR, f"session_{target_uid}{ext}")
        if os.path.exists(p):
            try:
                os.remove(p)
            except Exception:
                pass
    if target_uid in USER_BOTS:
        del USER_BOTS[target_uid]


async def _finish_auth(update, context, tg_id: str, client: TelegramClient):
    target_uid = context.user_data.get("login_existing_id") or tg_id
    phone = context.user_data.get("phone")
    nick = context.user_data.get("reg_nick") or f"User_{tg_id[:4]}"
    api_id = int(context.user_data["api_id"])
    api_hash = str(context.user_data["api_hash"])

    async with _file_lock:
        users = load_json(USERS_FILE)
        prev_row = users.get(target_uid, {}) if isinstance(users.get(target_uid), dict) else {}
        users[target_uid] = {
            **prev_row,
            "nick": nick,
            "phone": phone,
            "api_id": api_id,
            "api_hash": api_hash,
            "authenticated": True,
            "created_at": prev_row.get("created_at") or datetime.now().strftime("%d.%m.%Y %H:%M"),
        }
        save_json(USERS_FILE, users)

    USER_BOTS[target_uid] = client
    load_user_modules(client, target_uid)
    asyncio.create_task(_run_client(target_uid, client))

    context.user_data.pop("client", None)
    context.user_data.pop("phone_code_hash", None)
    context.user_data.pop("pin_entered", None)

    msg = update.callback_query.message if update.callback_query else update.message
    sub = load_sub(target_uid)
    is_new = not sub.get("plan")
    if is_new:
        expires = (datetime.now(timezone.utc) + timedelta(days=5)).timestamp()
        sub.update({"plan": "trial", "expires": expires, "chosen_sys": [], "chosen_mods": []})
        save_sub(target_uid, sub)

    await send_photo(
        msg,
        PHOTO_MENU,
        f"🎉 Готово, {nick}!\n\nАккаунт подключён, сессия Telethon активна.",
        get_user_kb(),
    )
    return "MENU"


async def _do_sign_in(update, context, tg_id: str, code: str):
    client = context.user_data.get("client")
    phone_code_hash = context.user_data.get("phone_code_hash")
    phone = context.user_data.get("phone")
    msg = update.callback_query.message if update.callback_query else update.message

    if not client or not phone_code_hash or not phone:
        await send_photo(msg, PHOTO_AUTH, "⚠️ Попытка входа устарела. Начни заново с /start.", get_guest_kb())
        return "MENU"

    try:
        await client.sign_in(phone=phone, code=code, phone_code_hash=phone_code_hash)
        return await _finish_auth(update, context, tg_id, client)
    except SessionPasswordNeededError:
        context.user_data["awaiting_2fa"] = True
        await send_photo(
            msg,
            PHOTO_AUTH,
            "🔐 Требуется пароль 2FA\n\nВведи облачный пароль двухфакторной аутентификации:",
            get_cancel_kb(),
        )
        return "WAIT_2FA"
    except PhoneCodeInvalidError:
        context.user_data["pin_entered"] = ""
        await send_photo(
            msg,
            PHOTO_AUTH,
            "❌ Неверный код. Введи код ещё раз сообщением или через пин-пад:",
            get_pinpad_kb(""),
        )
        return "WAIT_CODE"
    except PhoneCodeExpiredError:
        await _cleanup_failed_session(tg_id, context)
        await send_photo(msg, PHOTO_AUTH, "❌ Срок действия кода истёк. Начни вход заново.", get_guest_kb())
        return "MENU"
    except Exception as e:
        logger.error(f"sign_in error для {tg_id}: {e}")
        await _cleanup_failed_session(tg_id, context)
        await send_photo(msg, PHOTO_AUTH, f"❌ Ошибка входа: {e}", get_guest_kb())
        return "MENU"


async def wait_2fa(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = str(update.effective_user.id)
    password = (update.message.text or "").strip()
    client = context.user_data.get("client")
    if not client:
        await send_photo(update.message, PHOTO_AUTH, "⚠️ Сессия входа не найдена. Начни с /start.", get_guest_kb())
        return "MENU"
    try:
        await client.sign_in(password=password)
        return await _finish_auth(update, context, tg_id, client)
    except Exception as e:
        logger.error(f"2FA error для {tg_id}: {e}")
        await send_plain(update.message, f"❌ Неверный пароль 2FA ({e}). Попробуй ещё раз:", get_cancel_kb())
        return "WAIT_2FA"


async def module_download_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = str(update.effective_user.id)
    code_text = ""
    mod_name = f"module_{random.randint(1000, 9999)}"
    if update.message.document:
        doc = update.message.document
        if not doc.file_name.endswith(".py"):
            await send_plain(update.message, "❌ Принимаются только .py файлы.", get_cancel_kb())
            return "MODULE_INSTALL"
        mod_name = doc.file_name[:-3]
        tg_file = await context.bot.get_file(doc.file_id)
        raw = await tg_file.download_as_bytearray()
        code_text = raw.decode("utf-8", errors="ignore")
    elif update.message.text:
        url = update.message.text.strip()
        if url.startswith("http") and url.endswith(".py"):
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                        if resp.status == 200:
                            code_text = await resp.text()
                            mod_name = url.split("/")[-1][:-3]
                        else:
                            await send_plain(update.message, f"❌ Ошибка загрузки: HTTP {resp.status}", get_cancel_kb())
                            return "MODULE_INSTALL"
            except Exception as e:
                await send_plain(update.message, f"❌ Не удалось скачать файл: {e}", get_cancel_kb())
                return "MODULE_INSTALL"
        else:
            await send_plain(update.message, "❌ Отправь прямую ссылку на .py файл или прикрепи документ.", get_cancel_kb())
            return "MODULE_INSTALL"
    if not code_text:
        await send_plain(update.message, "❌ Файл пуст.", get_user_kb())
        return "MENU"
    user_dir = os.path.join(MODULES_DIR, f"user_{tg_id}")
    os.makedirs(user_dir, exist_ok=True)
    with open(os.path.join(user_dir, f"{mod_name}.py"), "w", encoding="utf-8") as f:
        f.write(code_text)
    m_file = os.path.join(DATA_DIR, f"user_modules_{tg_id}.json")
    async with _file_lock:
        m_data = load_json(m_file)
        m_data.setdefault("modules", [])
        m_data["modules"].append({"name": mod_name, "date": datetime.now().strftime("%d.%m.%Y"), "source": "custom"})
        save_json(m_file, m_data)
    if tg_id in USER_BOTS:
        async with _file_lock:
            users = load_json(USERS_FILE)
        u_info = users.get(tg_id, {})
        if u_info.get("api_id") and u_info.get("api_hash"):
            await start_user_bot(tg_id, int(u_info["api_id"]), u_info["api_hash"])
    await send_plain(update.message, f"✅ Модуль {mod_name}.py установлен.", get_user_kb())
    return "MENU"


async def so2_text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = str(update.effective_user.id)
    text = (update.message.text or "").strip()
    back_kb = InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="u_so2")]])

    if context.user_data.get("so2_await_pass"):
        context.user_data.pop("so2_await_pass", None)
        if text != ADMIN_PASSWORD:
            await send_plain(update.message, "❌ Неверный пароль.", InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="u_modules_menu")]]))
            return "MENU"
        profile = get_so2_user(tg_id)
        registered = bool(profile.get("so2_id"))
        await send_plain(update.message, "🎮 Standoff 2", so2_main_kb(registered))
        return "SO2"

    step = context.user_data.get("so2_step")
    if step == "search":
        context.user_data.pop("so2_step", None)
        msg = await update.message.reply_text(f"⏳ Ищу игрока {text}...")
        result = await so2_fetch(tg_id, text)
        await msg.edit_text(result or "❌ Игрок не найден.", reply_markup=back_kb)
        return "SO2"
    if step == "nick":
        context.user_data["so2_data"]["nick"] = text
        context.user_data["so2_step"] = "id"
        await send_plain(update.message, "📝 Введи Standoff 2 ID:", InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Отмена", callback_data="u_so2")]]))
        return "SO2"
    if step == "id":
        context.user_data["so2_data"]["so2_id"] = text
        data = context.user_data.pop("so2_data", {})
        context.user_data.pop("so2_step", None)
        save_so2_user(tg_id, data)
        await send_plain(update.message, "✅ Профиль сохранён!", back_kb)
        return "SO2"
    return "SO2"


async def osint_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = str(update.effective_user.id)
    text = (update.message.text or "").strip()
    if tg_id not in OSINT_SESSIONS:
        return "MENU"
    sess = OSINT_SESSIONS[tg_id]
    step = sess["step"]
    if text.lower() == "/skip":
        _, _, skippable = OSINT_FIELDS[step]
        if not skippable:
            await send_plain(update.message, "⚠️ Это поле обязательное.", _osint_required_kb())
            return "OSINT"
        step += 1
    else:
        sess["data"][OSINT_FIELDS[step][0]] = text
        step += 1
    if step >= len(OSINT_FIELDS):
        tree = _osint_build_tree(sess["data"])
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔄 Новое расследование", callback_data="u_osint")],
            [InlineKeyboardButton("◀️ В меню", callback_data="back_main")],
        ])
        await send_plain(update.message, tree, kb)
        del OSINT_SESSIONS[tg_id]
        return "MENU"
    sess["step"] = step
    _, _, skippable = OSINT_FIELDS[step]
    await send_plain(update.message, _osint_step_text(step, sess["data"]), _osint_skip_kb() if skippable else _osint_required_kb())
    return "OSINT"


async def unparser_password_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = str(update.effective_user.id)
    if tg_id not in UNPARSER_SESSIONS:
        UNPARSER_SESSIONS[tg_id] = {"cfg": {"length": 8, "digits": True, "count": 5, "mode": "random"}, "history": [], "current_idx": -1, "running": False}
    cfg = UNPARSER_SESSIONS[tg_id]["cfg"]
    await send_plain(update.message, _unp_menu_text(cfg, tg_id), _unp_menu_kb(cfg, tg_id))
    return "UNPARSER"


async def wait_mirror_token(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = str(update.effective_user.id)
    token = (update.message.text or "").strip()
    if ":" not in token or len(token) < 30:
        await send_plain(update.message, "❌ Неверный формат токена.", InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="u_partner")]]))
        return "WAIT_MIRROR_TOKEN"
    async with aiohttp.ClientSession() as sess:
        async with sess.get(f"https://api.telegram.org/bot{token}/getMe") as resp:
            data = await resp.json()
            if not data.get("ok"):
                await send_plain(update.message, "❌ Неверный токен бота.", InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="u_partner")]]))
                return "WAIT_MIRROR_TOKEN"
            bot_name = data["result"].get("username", "unknown")
    users_all = load_json(USERS_FILE)
    partner_nick = users_all.get(tg_id, {}).get("nick", tg_id)
    mirrors = load_mirrors()
    mirrors[tg_id] = {"token": token, "bot_username": bot_name, "nick": partner_nick, "active": True, "created": datetime.now().strftime("%d.%m.%Y %H:%M")}
    save_mirrors(mirrors)
    await start_mirror_bot(tg_id, token, partner_nick)
    await send_plain(update.message, f"✅ Зеркало @{bot_name} подключено!", get_user_kb())
    return "MENU"


async def wait_timenick(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = str(update.effective_user.id)
    text = (update.message.text or "").strip()
    field = context.user_data.get("await_timenick")
    cfg = _load_timenick_cfg(tg_id)
    if field == "nick" and text:
        cfg["nickname"] = text
        _save_timenick_cfg(tg_id, cfg)
    elif field == "second" and text.isdigit() and 0 <= int(text) <= 59:
        cfg["second"] = int(text)
        _save_timenick_cfg(tg_id, cfg)
    elif field == "tz" and text.lstrip("-").isdigit() and -12 <= int(text) <= 14:
        cfg["tz_offset"] = int(text)
        _save_timenick_cfg(tg_id, cfg)
    context.user_data.pop("await_timenick", None)
    await _show_sysmods(update.message, tg_id, "timenick")
    return "MENU"


async def sonya_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await send_photo(update.message, PHOTO_SONYA_SAD, "🤖 Соня сейчас отдыхает.", get_cancel_kb())
    return "SONYA_CHAT"


async def cmd_set_images(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["setimages_step"] = 0
    context.user_data["setimages_keys"] = ["auth", "modules", "sonya_sad", "menu"]
    context.user_data["setimages_names"] = ["auth.jpg", "modules.jpg", "sonya_sad.jpg", "menu.jpg"]
    await send_plain(update.message, "🖼 Отправь первое фото (auth.jpg):", None)
    return "SET_IMAGES"


async def setimages_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message.photo:
        await send_plain(update.message, "❌ Отправь фото.", None)
        return "SET_IMAGES"
    step = context.user_data.get("setimages_step", 0)
    keys = context.user_data.get("setimages_keys", [])
    names = context.user_data.get("setimages_names", [])
    photo_ids = load_json(PHOTO_IDS_FILE)
    photo_ids[keys[step]] = update.message.photo[-1].file_id
    save_json(PHOTO_IDS_FILE, photo_ids)
    step += 1
    context.user_data["setimages_step"] = step
    if step < len(keys):
        await send_plain(update.message, f"✅ Сохранено. Отправь {names[step]}:", None)
        return "SET_IMAGES"
    await send_plain(update.message, "🎉 Все фото сохранены!", get_user_kb())
    return "MENU"


async def promo_activate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = str(update.effective_user.id)
    code = (update.message.text or "").strip().upper()
    async with _file_lock:
        promos = load_json(PROMO_FILE)
    if code not in promos:
        await send_plain(update.message, "❌ Промокод не найден.", get_cancel_kb())
        return "WAIT_PROMO_ACTIVATE"
    promo = promos[code]
    if tg_id in promo.get("used_by", []) or len(promo.get("used_by", [])) >= promo.get("max_uses", 1):
        await send_plain(update.message, "⚠️ Промокод недоступен или исчерпан.", get_user_kb())
        return "MENU"
    plan_key = promo.get("plan", "pro")
    days = promo.get("days", 30)
    sub = load_sub(tg_id)
    now_ts = datetime.now(timezone.utc).timestamp()
    sub["plan"] = plan_key
    sub["expires"] = max(sub.get("expires", now_ts), now_ts) + days * 86400
    save_sub(tg_id, sub)
    async with _file_lock:
        promos[code]["used_by"].append(tg_id)
        save_json(PROMO_FILE, promos)
    await send_plain(update.message, f"✅ Промокод активирован на {days} дн.!", get_user_kb())
    return "MENU"


async def admin_login(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if (update.message.text or "").strip() != ADMIN_PASSWORD:
        await send_plain(update.message, "❌ Доступ отклонён.", get_guest_kb())
        return "MENU"
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("👥 Пользователи", callback_data="a_users"), InlineKeyboardButton("🎫 Промокоды", callback_data="a_promos")],
        [InlineKeyboardButton("🪞 Рефералы", callback_data="a_referrals")],
        [InlineKeyboardButton("🚪 Выйти из админки", callback_data="back_main")],
    ])
    await send_plain(update.message, "👑 Панель администратора", kb)
    return "ADMIN_MENU"


async def admin_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data
    await query.answer()
    back_admin_kb = InlineKeyboardMarkup([[InlineKeyboardButton("◀️ Назад", callback_data="back_admin")]])
    if data == "back_admin":
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("👥 Пользователи", callback_data="a_users"), InlineKeyboardButton("🎫 Промокоды", callback_data="a_promos")],
            [InlineKeyboardButton("🪞 Рефералы", callback_data="a_referrals")],
            [InlineKeyboardButton("🚪 Выйти из админки", callback_data="back_main")],
        ])
        await send_plain(query.message, "👑 Панель администратора", kb)
        return "ADMIN_MENU"
    if data == "a_users":
        users = load_json(USERS_FILE)
        lines = [f"{'🟢' if uid in USER_BOTS else '🔴'} {v.get('nick', '—')} | {v.get('phone', '—')}" for uid, v in users.items()]
        await send_plain(query.message, "👥 Пользователи:\n\n" + ("\n".join(lines) if lines else "Пусто"), back_admin_kb)
        return "ADMIN_MENU"
    if data == "a_promos":
        promos = load_json(PROMO_FILE)
        lines = [f"• {k} — {v.get('days', '?')} дн. | {len(v.get('used_by', []))}/{v.get('max_uses', '∞')}" for k, v in promos.items()]
        await send_plain(query.message, "🎫 Промокоды:\n\n" + "\n".join(lines), back_admin_kb)
        return "ADMIN_MENU"
    if data == "a_referrals":
        mirrors = load_mirrors()
        lines = [f"{'🟢' if pid in MIRROR_APPS else '🔴'} @{info.get('bot_username', pid)} ({info.get('nick', pid)})" for pid, info in mirrors.items()]
        await send_plain(query.message, "🪞 Зеркала:\n\n" + ("\n".join(lines) if lines else "Нет зеркал"), back_admin_kb)
        return "ADMIN_MENU"
    return "ADMIN_MENU"


async def cmd_reset_me(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = str(update.effective_user.id)
    await _disconnect_auth_client(context)
    async with _file_lock:
        users = load_json(USERS_FILE)
        if tg_id in users:
            del users[tg_id]
            save_json(USERS_FILE, users)
    for ext in (".session", ".session-journal", ".session-wal", ".session-shm"):
        p = os.path.join(DATA_DIR, f"session_{tg_id}{ext}")
        if os.path.exists(p):
            try:
                os.remove(p)
            except Exception:
                pass
    if tg_id in USER_BOTS:
        try:
            await USER_BOTS[tg_id].disconnect()
            del USER_BOTS[tg_id]
        except Exception:
            pass
    context.user_data.clear()
    await send_photo(update.message, PHOTO_AUTH, "🗑 Аккаунт сброшен.", get_guest_kb())
    return "MENU"


async def cmd_addpromo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args or []
    if len(args) < 3:
        await update.message.reply_text("Использование: /addpromo <план> <дней> <количество>")
        return "MENU"
    plan_key = args[0].lower()
    if plan_key not in SUB_PLANS:
        await update.message.reply_text("❌ Неизвестный план.")
        return "MENU"
    days, count = int(args[1]), int(args[2])
    async with _file_lock:
        promos = load_json(PROMO_FILE)
        new_codes = []
        for _ in range(count * 10):
            if len(new_codes) >= count:
                break
            code = "".join(random.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", k=8))
            if code not in promos:
                promos[code] = {"plan": plan_key, "days": days, "max_uses": 1, "used_by": []}
                new_codes.append(code)
        save_json(PROMO_FILE, promos)
    await update.message.reply_text("✅ Создано:\n" + "\n".join(f"`{c}`" for c in new_codes), parse_mode=ParseMode.MARKDOWN)
    return "MENU"


async def pre_checkout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.pre_checkout_query.answer(ok=True)


async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = str(update.effective_user.id)
    payload = update.message.successful_payment.payload
    if not payload.startswith("sub_pro_"):
        return
    plan = SUB_PLANS["pro"]
    sub = load_sub(tg_id)
    now_ts = datetime.now(timezone.utc).timestamp()
    sub["plan"] = "pro"
    sub["expires"] = max(sub.get("expires", now_ts), now_ts) + plan["days"] * 86400
    save_sub(tg_id, sub)
    await update.message.reply_text("✅ Оплата прошла! Про подписка активирована на 30 дней.", reply_markup=get_user_kb())


async def cryptobio_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    tg_id = str(query.from_user.id)
    data = query.data
    cfg = _load_cryptobio_cfg(tg_id)

    if data == "u_sysmods_cryptobio":
        await query.message.reply_text(_cryptobio_text(tg_id), reply_markup=_cryptobio_kb(tg_id))
        return "MENU"
    if data == "cbio_toggle":
        cfg["enabled"] = not cfg.get("enabled", False)
        _save_cryptobio_cfg(tg_id, cfg)
        await send_plain(query.message, _cryptobio_text(tg_id), _cryptobio_kb(tg_id))
        return "MENU"
    if data == "cbio_noop":
        return "MENU"
    if data.startswith("cbio_coin_"):
        coin = data[len("cbio_coin_"):]
        coins = cfg.get("coins", [])
        if coin in coins:
            coins.remove(coin)
        else:
            coins.append(coin)
        cfg["coins"] = coins
        _save_cryptobio_cfg(tg_id, cfg)
        await send_plain(query.message, _cryptobio_text(tg_id), _cryptobio_kb(tg_id))
        return "MENU"
    if data == "cbio_int_minus":
        cfg["interval"] = max(1, cfg.get("interval", 5) - 1)
        _save_cryptobio_cfg(tg_id, cfg)
        await send_plain(query.message, _cryptobio_text(tg_id), _cryptobio_kb(tg_id))
        return "MENU"
    if data == "cbio_int_plus":
        cfg["interval"] = min(60, cfg.get("interval", 5) + 1)
        _save_cryptobio_cfg(tg_id, cfg)
        await send_plain(query.message, _cryptobio_text(tg_id), _cryptobio_kb(tg_id))
        return "MENU"
    if data == "cbio_settext":
        context.user_data["await_cryptobio"] = "text"
        await query.message.reply_text("✏️ Введи текст описания (до 70 символов):")
        return "WAIT_CRYPTOBIO"
    if data == "cbio_now":
        client = USER_BOTS.get(tg_id)
        if not client:
            await query.answer("⚠️ Юзербот не запущен!", show_alert=True)
            return "MENU"
        bio_text = (cfg.get("bio_text", "") or "CryptoBio")[:70]
        await client(UpdateProfileRequest(about=bio_text))
        await query.answer("✅ Обновлено!", show_alert=True)
        return "MENU"
    return "MENU"


async def wait_cryptobio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_id = str(update.effective_user.id)
    text = (update.message.text or "").strip()
    cfg = _load_cryptobio_cfg(tg_id)
    cfg["bio_text"] = text[:70]
    _save_cryptobio_cfg(tg_id, cfg)
    context.user_data.pop("await_cryptobio", None)
    await update.message.reply_text(_cryptobio_text(tg_id), reply_markup=_cryptobio_kb(tg_id))
    return "MENU"


def main():
    init_system()

    async def post_init(application):
        await auto_run_existing_bots()
        await auto_run_mirrors()

    app = ApplicationBuilder().token(BOT_TOKEN).post_init(post_init).build()

    conv = ConversationHandler(
        entry_points=[
            CommandHandler("start", cmd_start),
            CommandHandler("setimages", cmd_set_images),
            CommandHandler("reset_me", cmd_reset_me),
            CommandHandler("addpromo", cmd_addpromo),
        ],
        states={
            "MENU": [CallbackQueryHandler(menu_router)],
            "REG_NICK": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, reg_nick)],
            "LOGIN_PHONE": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, login_phone)],
            "LOGIN_API_ID": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, login_api_id)],
            "LOGIN_API_HASH": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, login_api_hash)],
            "LOGIN_PHONE_EXISTING": [CallbackQueryHandler(menu_router, pattern="^back_main$"), MessageHandler(filters.TEXT & ~filters.COMMAND, login_phone_existing)],
            "WAIT_CODE": [
                CallbackQueryHandler(pinpad_click_handler, pattern="^pin_"),
                CallbackQueryHandler(menu_router, pattern="^back_main$"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, wait_code_text),
            ],
            "WAIT_2FA": [CallbackQueryHandler(menu_router, pattern="^back_main$"), MessageHandler(filters.TEXT & ~filters.COMMAND, wait_2fa)],
            "MODULE_INSTALL": [CallbackQueryHandler(menu_router), MessageHandler((filters.Document.ALL | filters.TEXT) & ~filters.COMMAND, module_download_handler)],
            "SO2": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, so2_text_handler)],
            "OSINT": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, osint_input_handler)],
            "UNPARSER": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, unparser_password_handler)],
            "WAIT_MIRROR_TOKEN": [CallbackQueryHandler(menu_router, pattern="^back_main$|^u_partner$"), MessageHandler(filters.TEXT & ~filters.COMMAND, wait_mirror_token)],
            "WAIT_TIMENICK": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, wait_timenick)],
            "SONYA_CHAT": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, sonya_chat)],
            "WAIT_PROMO_ACTIVATE": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, promo_activate)],
            "SCREENLOCK": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, screenlock_token_handler)],
            "WAIT_CRYPTOBIO": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, wait_cryptobio)],
            "ADMIN_LOGIN": [CallbackQueryHandler(menu_router), MessageHandler(filters.TEXT & ~filters.COMMAND, admin_login)],
            "ADMIN_MENU": [CallbackQueryHandler(admin_router)],
            "SET_IMAGES": [
                CommandHandler("start", cmd_start),
                MessageHandler(filters.PHOTO, setimages_handler),
                MessageHandler(filters.TEXT & ~filters.COMMAND, lambda u, c: u.message.reply_text("❌ Отправь фото, не текст.") or "SET_IMAGES"),
            ],
        },
        fallbacks=[
            CommandHandler("start", cmd_start),
            CommandHandler("reset_me", cmd_reset_me),
            CommandHandler("addpromo", cmd_addpromo),
            CallbackQueryHandler(menu_router),
        ],
        per_message=False,
        per_chat=True,
        per_user=True,
        allow_reentry=True,
        conversation_timeout=600,
    )

    async def global_error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
        logger.error(f"Необработанное исключение: {context.error}", exc_info=context.error)
        if isinstance(update, Update) and update.effective_message:
            try:
                await update.effective_message.reply_text("⚠️ Произошла ошибка. Попробуй /start", reply_markup=get_guest_kb())
            except Exception:
                pass

    app.add_error_handler(global_error_handler)
    app.add_handler(conv)
    app.add_handler(PreCheckoutQueryHandler(pre_checkout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))
    logger.info("✅ UserBot Manager запущен!")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
