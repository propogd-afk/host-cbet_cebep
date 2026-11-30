"""UserBot | Ru — контроллер 2.3 с RubUP и локальным окном входа.
Python 3.11, python-telegram-bot==20.8, Telethon==1.36.0. RubUP встроен в этот файл.

python main.py          запуск существующих авторизованных сессий и панели Telegram
python main.py --check  локальная проверка конфигурации (без сети, входа и записи сессий)
python main.py --login-window   окно на ЛИЧНОМ ПК: ник, свой номер, API, PIN, при необходимости 2FA
python main.py --login          прежний альтернативный вход в приватном терминале

Хостинг без терминала: /start из подключаемого аккаунта → Регистрация → ник → номер →
API ID → API Hash → код из Telegram → 2FA (если включён). Всё вводится прямо в чат бота;
временная база хранится в data/.owner-link/<ID>/chat.session и удаляется после входа,
отмены или истечения 10 минут. Публикация сессии идёт через publish_session с проверкой
Telegram ID и бэкапом старой базы.
Альтернатива через секреты хостинга: ник → свой контакт → бот покажет реальный способ
доставки и ИМЯ одноразовой переменной. Только в закрытых секретах собственного хостинга
задай её значение, вернись в бот → Продолжить вход.
Срок локальной попытки 10 минут; Telegram может аннулировать код раньше. Если сохранение
секрета перезапускает процесс, тот же data и кнопка /start восстанавливают попытку. Затем
удали временные секреты. Никаких кодов/2FA в ботах, в коммитах, аргументах запуска или логах.
Если нужен PIN-пад: в /start нажми «PIN-пад на моём ПК» и запусти показанную команду ЛОКАЛЬНО,
не в BotHost. Python 3.11 с Tkinter и зависимости из существующего requirements.txt.
Каталог мастера по умолчанию вне Git: ~/.userbot-rubup/data (Windows: %LOCALAPPDATA%/UserBotRubUP/data).
Если задан USERBOT_DATA_DIR, мастер использует его вне Git. Одновременно работает один процесс на каталог.
Мастер сам не переносит сессию на хост. Останови оба процесса; только при закрытом файловом доступе
перенеси НОВЫЕ session_<твой ID>.session и owner_app_<твой ID>.json в постоянный data сервера.
Если одноимённые файлы уже есть — не перезаписывай, сначала попробуй «Войти · моя сессия».
Не заменяй users.json или весь data. После переноса запусти сервер и нажми «Войти» из подключаемого
аккаунта; не запускай эту же копию сессии одновременно на ПК. Без приватной загрузки используй
режим «Регистрация» через Secrets; одно лишь изменение кода в GitHub не передаёт авторизацию.

BOT_TOKEN: только секрет хостинга. TG_API_ID и TG_API_HASH: пара для собственных новых сессий.
RUBUP_ACCOUNT_IDS разрешает автоответы и отправку отчётов RubUP с перечисленных ID.
Для регистрации СВОЕЙ сессии это поле не нужно: код запрашивается только по собственной
карточке контакта из личного чата. Успешный вход не включает RubUP и не добавляет ID в список.
Несекретные ID для отправки RubUP также можно задать в _RUBUP_LOCAL_ACCOUNT_IDS.
Для старых сессий поддерживаются /app/data/users.json и session_<ID>.session. Не удаляй data.
USERBOT_DATA_DIR: постоянный каталог. По умолчанию существующий /app/data или data рядом с main.py.
ADMIN_TG_ID: числовой ID администратора. REQUIRED_CHANNEL: по умолчанию @userbotcbet; пусто — без проверки.
Доверенные системные файлы рядом с main.py: autoreply, timenick, cryptobio. Чтобы сузить
список/отключить все, задай USERBOT_SYSTEM_MODULES (через запятую/пустая строка).
Для старого data/ИМЯ.py нужен отдельный список USERBOT_TRUST_DATA_MODULES. Добавляй имя
только после проверки того файла. Из каталога пользовательских загрузок код не исполняется.
Оплата Stars по умолчанию отключена; USERBOT_ENABLE_STARS=1 включает покупку Pro.

Эта сборка не принимает коды, пароли, токены сторонних ботов или программы в чате.
Зеркала, ScreenLock, OSINT, удалённый поиск в чужих ботах и загрузка .py из чата не входят.
"""

import argparse
import asyncio
from contextlib import contextmanager
from datetime import datetime, timezone
import getpass
import importlib.util
import inspect
import json
import logging
import os
from pathlib import Path
import re
import secrets
import random as _random
import string as _string
import shutil
import sqlite3
import sys
import tempfile
import time
import warnings
from telegram.warnings import PTBUserWarning

from telegram import (
    InlineKeyboardButton as B,
    InlineKeyboardMarkup as KB,
    LabeledPrice,
    InputMediaPhoto,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from telegram.error import BadRequest, TelegramError
from telegram.ext import (
    ApplicationBuilder,
    Updater,
    ExtBot,
    CallbackQueryHandler,
    CommandHandler,
    ConversationHandler,
    MessageHandler,
    PreCheckoutQueryHandler,
    filters,
)
from telethon import TelegramClient, errors, functions, types as tg_types

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = (
    Path(
        os.environ.get("USERBOT_DATA_DIR")
        or (Path("/app/data") if Path("/app/data").is_dir() else BASE_DIR / "data")
    )
    .expanduser()
    .resolve()
)
USERS_FILE = DATA_DIR / "users.json"
# Не вписывай токен, API hash, номер или коды в этот файл. Пустой список не включает отправку.
_RUBUP_LOCAL_ACCOUNT_IDS = "8899367655,8826185553,6291260838"
LOG = logging.getLogger("userbot")
VERSION = "2.3-chat-0862cba-3"
MENU = "MENU"
ROOT_MODULES = frozenset(("autoreply", "timenick", "cryptobio"))


class PrivateFormatter(logging.Formatter):
    def format(self, record):
        text = super().format(record)
        return re.sub(
            r"(?i)(?:bot)?\d{5,16}(?::|%3a)[a-z0-9_-]{20,}",
            "[BOT_TOKEN_HIDDEN]",
            text,
        )


def configure_logging():
    handler = logging.StreamHandler()
    handler.setFormatter(PrivateFormatter("%(asctime)s | %(levelname)s | %(message)s"))
    logging.basicConfig(handlers=[handler], level=logging.INFO, force=True)
    for name in ("httpx", "httpcore", "telegram.request", "telethon"):
        logging.getLogger(name).setLevel(logging.WARNING)


def valid_id(value):
    s = str(value).strip()
    if not re.fullmatch(r"[1-9][0-9]{0,17}", s):
        raise ValueError("Нужен числовой Telegram ID, не номер телефона.")
    return int(s)


def configured_ids():
    raw = os.environ.get("RUBUP_ACCOUNT_IDS", _RUBUP_LOCAL_ACCOUNT_IDS)
    return {
        int(x.strip())
        for x in raw.split(",")
        if re.fullmatch(r"[1-9][0-9]{0,17}", x.strip())
    }


def read_dict(path, missing=None):
    try:
        with Path(path).open(encoding="utf-8-sig") as f:
            v = json.load(f)
    except FileNotFoundError:
        return dict(missing or {})
    if not isinstance(v, dict):
        raise ValueError("Некорректный формат JSON. Исходный файл не изменён.")
    return v


def save_dict(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=str(p.parent), prefix=".save-", delete=False
        ) as f:
            tmp = f.name
            json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)


@contextmanager
def process_lease():
    """One process on this data volume; OS releases the advisory lock on exit. Never unlink an in-use lock."""
    DATA_DIR.mkdir(parents=True, mode=0o700, exist_ok=True)
    fp = (DATA_DIR / ".userbot-manager.lock").open("a+b")
    try:
        if os.name == "nt":
            import msvcrt

            fp.seek(0, 2)
            if not fp.tell():
                fp.write(b"0")
                fp.flush()
            fp.seek(0)
            msvcrt.locking(fp.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fp.close()
        raise RuntimeError(
            "Этот каталог уже использует другой процесс или нет прав на блокировку. Останови панель перед входом в этот каталог."
        ) from None
    try:
        yield
    finally:
        fp.close()


def account_row(uid):
    item = read_dict(USERS_FILE).get(str(valid_id(uid)), {})
    return item if isinstance(item, dict) else {}


def api_pair(api, secret):
    a = str(api or "").strip()
    h = str(secret or "").strip()
    if (
        re.fullmatch(r"[0-9]{1,10}", a)
        and 0 < int(a) < 2**31
        and re.fullmatch(r"[0-9a-fA-F]{32}", h)
    ):
        return int(a), h
    return None


def credentials(info, *, uid=None):
    # Never combine half of one application pair with half of another.
    local = read_local_app(uid) if uid is not None else {}
    for api, h in (
        (local.get("api_id"), local.get("api_hash")),
        (info.get("api_id"), info.get("api_hash")),
        (os.environ.get("TG_API_ID"), os.environ.get("TG_API_HASH")),
    ):
        pair = api_pair(api, h)
        if pair:
            return pair
    raise ValueError(
        "Не задана действительная пара TG_API_ID и TG_API_HASH в секретах хостинга."
    )


def private_owner(update):
    u, c = update.effective_user, update.effective_chat
    return bool(u and c and not u.is_bot and c.type == "private" and c.id == u.id)


def wallet_path(uid):
    return DATA_DIR / f"sub_{valid_id(uid)}.json"


def sys_cfg_path(name, uid):
    if name not in ROOT_MODULES:
        raise ValueError("Неизвестный системный модуль.")
    return DATA_DIR / f"{name}_{valid_id(uid)}.json"


def optional_system_module(name, uid):
    # Only three fixed filenames, from operator-owned locations. No paths, URLs or chat uploads.
    uid = valid_id(uid)
    enabled = {
        x.strip()
        for x in os.environ.get(
            "USERBOT_SYSTEM_MODULES", "autoreply,timenick,cryptobio"
        ).split(",")
    }
    if name not in ROOT_MODULES or name not in enabled:
        return None
    p = BASE_DIR / (name + ".py")
    if not p.is_file() and name in {
        x.strip() for x in os.environ.get("USERBOT_TRUST_DATA_MODULES", "").split(",")
    }:
        p = DATA_DIR / (name + ".py")
    if p.is_symlink() or not p.is_file():
        return None
    key = f"_owner_extension_{uid}_{name}"
    spec = importlib.util.spec_from_file_location(key, p)
    if not spec or not spec.loader:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules[key] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(key, None)
        raise
    return module


def session_path(uid):
    return DATA_DIR / f"session_{valid_id(uid)}.session"


class SessionPool:
    def __init__(self):
        self.clients = {}
        self.reasons = {}
        self.state = {}
        self.watchers = {}
        self.locks = {}
        self.extras = {}
        self.bootstrap = None
        self.sweeper = None
        self.closing = False

    def active(self, uid):
        client = self.clients.get(int(uid))
        return bool(client and client.is_connected())

    def why(self, uid):
        return self.reasons.get(int(uid), "Сессия не подключена.")

    async def _disconnect(self, client, uid, extra=None):
        # Stop operator-provided loops before closing the MTProto connection.
        for name, mod in (extra or {}).items():
            stop = (
                getattr(mod, "stop_loop", None)
                if name == "cryptobio"
                else (
                    getattr(client, "_timenick_stop", None)
                    if name == "timenick"
                    else None
                )
            )
            if callable(stop):
                try:
                    result = stop(str(uid))
                    if inspect.isawaitable(result):
                        await asyncio.wait_for(result, timeout=8)
                except Exception as e:
                    LOG.warning("Остановка дополнения: %s", type(e).__name__)
        tasks = list(getattr(client, "_controller_extra_tasks", {}).values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        runner = getattr(client, "_rubup_engine_v2", None)
        worker = getattr(runner, "worker", None)
        if worker:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
        await disconnect_safely(client)
        for name, mod in (extra or {}).items():
            key = f"_owner_extension_{uid}_{name}"
            if sys.modules.get(key) is mod:
                sys.modules.pop(key, None)

    async def _remove(self, uid, reason):
        client = self.clients.pop(uid, None)
        watch = self.watchers.pop(uid, None)
        extra = self.extras.pop(uid, {})
        self.reasons[uid] = reason
        if watch and watch is not asyncio.current_task():
            watch.cancel()
            await asyncio.gather(watch, return_exceptions=True)
        if client:
            await self._disconnect(client, uid, extra)

    async def stop_one(self, uid):
        uid = valid_id(uid)
        async with self.locks.setdefault(uid, asyncio.Lock()):
            await self._remove(
                uid,
                "Отключено. Сессия сохранена; для подключения нажми «Войти · моя сессия».",
            )

    async def _watch(self, uid, client):
        try:
            await asyncio.shield(client.disconnected)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            LOG.warning("Сигнал отключения: %s", type(e).__name__)
        async with self.locks[uid]:
            if self.clients.get(uid) is client:
                await self._remove(uid, "Связь потеряна. Нажми «Войти · моя сессия».")

    async def ensure(self, uid, *, resume=False):
        uid = valid_id(uid)
        async with self.locks.setdefault(uid, asyncio.Lock()):
            if self.closing:
                return False
            if self.active(uid):
                return True
            if uid in self.clients:
                await self._remove(uid, "Переподключение.")
            self.state[uid] = "unavailable"
            info = account_row(uid)
            if info.get("controller_paused") and not resume:
                self.state[uid] = "paused"
                self.reasons[uid] = (
                    "Остановлено владельцем. Для запуска нажми «Войти · моя сессия»."
                )
                return False
            p = session_path(uid)
            if not p.is_file() or p.is_symlink():
                self.reasons[uid] = (
                    "Файл сессии отсутствует или недопустим. Порядок привязки — в разделе «Как подключить»."
                )
                return False
            client = None
            attached = {}
            registered = False
            try:
                api, secret = credentials(info, uid=uid)
                client = live_client(p, api, secret)
                await asyncio.wait_for(client.connect(), timeout=20)
                # is_user_authorized() can translate unrelated RPC errors into False. Only an explicit 401
                # permits replacing an expired session, never a timeout, database lock or other failure.
                try:
                    await asyncio.wait_for(
                        client(functions.updates.GetStateRequest()), timeout=16
                    )
                except errors.UnauthorizedError:
                    self.state[uid] = "unauthorized"
                    self.reasons[uid] = "Сессия не авторизована. Файл не удалён."
                    return False
                me = await asyncio.wait_for(client.get_me(), timeout=16)
                if not me or me.bot or me.id != uid:
                    self.reasons[uid] = (
                        "Владелец сессии не совпадает с ID в панели. Доступ закрыт."
                    )
                    return False
                # Only an existing local file, a successful MTProto check and an exact
                # Telegram user ID match can restore a session. Never look it up by phone.
                if info.get("authenticated") is not True:
                    register_link(uid, me)
                for name in sorted(ROOT_MODULES):
                    try:
                        if not system_entitled(uid, name):
                            continue
                        mod = optional_system_module(name, uid)
                        if not mod:
                            continue
                        attached[name] = (
                            mod  # the same instance is used for init, start and stop
                        )
                        init = getattr(mod, "init_telethon", None)
                        if callable(init):
                            awaitable = init(client)
                            if inspect.isawaitable(awaitable):
                                await asyncio.wait_for(awaitable, timeout=10)
                        elif not (
                            name == "cryptobio"
                            and callable(getattr(mod, "start_loop", None))
                            and callable(getattr(mod, "stop_loop", None))
                        ):
                            attached.pop(name, None)
                            sys.modules.pop(f"_owner_extension_{uid}_{name}", None)
                    except Exception as e:
                        # init may already have registered event handlers: do not run a partially initialized client.
                        LOG.warning(
                            "Начатая загрузка модуля отменена; отключи неправильно работающий модуль в USERBOT_SYSTEM_MODULES."
                        )
                        self.reasons[uid] = (
                            "Не удалось инициализировать доверенный системный модуль "
                            + name
                            + ". Файл сессии не удалён."
                        )
                        LOG.warning(
                            "Системный модуль %s не подключён: %s",
                            name,
                            type(e).__name__,
                        )
                        return False
                RUBUP_ATTACH(client, uid, DATA_DIR)
                if self.closing:
                    return False
                self.clients[uid] = client
                self.extras[uid] = attached
                self.watchers[uid] = asyncio.create_task(
                    self._watch(uid, client), name="account-connection"
                )
                self.reasons[uid] = "Активен"
                self.state[uid] = "active"
                registered = True
                for name in ("timenick", "cryptobio"):
                    if name in attached and syscfg(name, uid).get("enabled"):
                        try:
                            await reload_optional(uid, name, syscfg(name, uid))
                        except Exception as e:
                            LOG.warning(
                                "Модуль %s не запущен: %s", name, type(e).__name__
                            )
                return True
            except LinkProblem as e:
                self.reasons[uid] = str(e)
            except ValueError as e:
                self.reasons[uid] = (
                    "Не удалось открыть сессию: проверь настройки TG_API_ID/TG_API_HASH. Файл не удалён."
                )
                LOG.warning("Настройки сессии: %s", type(e).__name__)
            except errors.FloodWaitError as e:
                self.reasons[uid] = (
                    f"Telegram просит подождать {e.seconds} с. Не повторяй запрос раньше."
                )
            except (OSError, sqlite3.Error, errors.RPCError, asyncio.TimeoutError) as e:
                self.reasons[uid] = (
                    "Не удалось подключиться ("
                    + type(e).__name__
                    + "). Файл сессии сохранён."
                )
            finally:
                if client is not None and not registered:
                    await self._disconnect(client, uid, attached)
            return False

    async def boot(self):
        old = read_dict(USERS_FILE)
        # Previously recorded, successfully linked owners work with an empty RubUP list.
        # Compatibility only: v2.1 also allowed an operator-listed orphan session file.
        # Verify it once and restore its owner record; never resume an explicitly paused/logged-out entry.
        orphan_hints = {
            uid
            for uid in configured_ids()
            if str(uid) not in old and session_path(uid).is_file()
        }
        ids = orphan_hints | {
            int(k)
            for k, v in old.items()
            if re.fullmatch(r"[1-9][0-9]{0,17}", k)
            and isinstance(v, dict)
            and v.get("authenticated") is True
        }
        gate = asyncio.Semaphore(3)

        async def one(uid):
            async with gate:
                try:
                    await self.ensure(uid)
                except Exception as e:
                    LOG.warning(
                        "Не удалось поднять учётную запись: %s", type(e).__name__
                    )

        # Only previously linked sessions; never generate a new empty session merely by scanning users.
        await asyncio.gather(
            *(
                one(uid)
                for uid in ids
                if session_path(uid).is_file()
                and not account_row(uid).get("controller_paused")
                and not load_pair(uid)
            )
        )

    async def close(self):
        self.closing = True
        if self.sweeper:
            self.sweeper.cancel()
            await asyncio.gather(self.sweeper, return_exceptions=True)
            self.sweeper = None
        if self.bootstrap:
            if not self.bootstrap.done():
                self.bootstrap.cancel()
            await asyncio.gather(self.bootstrap, return_exceptions=True)
            self.bootstrap = None
        await asyncio.gather(*(self.stop_one(uid) for uid in list(self.clients)))


POOL = SessionPool()


def is_user_authorized(tg_id):
    try:
        return POOL.active(valid_id(tg_id))
    except ValueError:
        return False


DELIVERY_HELP = {
    "SentCodeTypeApp": "Посмотри служебный чат Telegram именно в этом аккаунте на уже авторизованном устройстве.",
    "SentCodeTypeSms": "Проверь SMS на SIM-карте этого аккаунта. Выбор SMS не подтверждает доставку оператором.",
    "SentCodeTypeSmsWord": "Telegram выбрал слово из SMS, не обязательно цифры.",
    "SentCodeTypeSmsPhrase": "Telegram выбрал фразу из SMS, не обязательно цифры.",
    "SentCodeTypeEmailCode": "Telegram выбрал код на привязанной почте.",
    "SentCodeTypeCall": "Telegram выбрал телефонный звонок.",
    "SentCodeTypeMissedCall": "Telegram выбрал проверку пропущенным звонком.",
}


class LinkProblem(Exception):
    pass


def valid_nickname(value):
    if isinstance(value, str):
        name = value.strip()
        if (
            1 <= len(name) <= 50
            and any(c.isalpha() for c in name)
            and all(c.isalnum() or c in " @._-" for c in name)
            and not re.fullmatch(r"[A-Fa-f0-9]{32}", name)
        ):
            return name
    raise LinkProblem(
        "Введи ник до 50 символов: хотя бы одна буква; можно цифры, пробел, @, точку, дефис и подчёркивание. Не вводи телефон, код или пароль."
    )


async def submit_owner_code(client, phone, channel, challenge, value):
    # Email login codes use a different TL field in Telethon 1.36; an SMS word is still a phone_code.
    if channel == "SentCodeTypeEmailCode":
        request = functions.auth.SignInRequest(
            iso_phone(phone)[1:],
            challenge,
            email_verification=tg_types.EmailVerificationCode(value),
        )
        auth = await client(request)
        if isinstance(auth, tg_types.auth.AuthorizationSignUpRequired):
            raise errors.PhoneNumberUnoccupiedError(request=request)
        if not isinstance(auth, tg_types.auth.Authorization):
            raise LinkProblem(
                "Telegram не подтвердил вход по почте. Сессия не привязана."
            )
        # The caller separately obtains get_me() from Telegram and checks its ID.
        return auth.user
    return await client.sign_in(phone=phone, code=value, phone_code_hash=challenge)


async def establish_owner_session(client, uid, phone, read_secret, say=print):
    """Exactly one challenge on this client. Only called by the local TTY command, never from a chat."""
    sent = await asyncio.wait_for(client.send_code_request(phone), timeout=45)
    if not await client.is_user_authorized():
        channel = type(getattr(sent, "type", None)).__name__
        say("Способ доставки, выбранный Telegram: " + channel)
        if channel not in DELIVERY_HELP or not getattr(sent, "phone_code_hash", None):
            raise LinkProblem(
                "Для этого способа используй инструкции официального приложения Telegram. Запрос не повторялся."
            )
        say(DELIVERY_HELP[channel])
        challenge = sent.phone_code_hash
        for attempt in range(2):
            code = read_secret(
                "Код именно текущего запроса (ввод скрыт, Enter — отмена): "
            ).strip()
            if not code:
                raise LinkProblem("Вход отменён. Предыдущая сессия не изменена.")
            try:
                await asyncio.wait_for(
                    submit_owner_code(client, phone, channel, challenge, code),
                    timeout=35,
                )
                break
            except (errors.PhoneCodeInvalidError, errors.CodeInvalidError):
                if attempt:
                    raise LinkProblem(
                        "Telegram отклонил код. Новый код автоматически не запрашивался."
                    ) from None
                say(
                    "Telegram отклонил введённое значение. Можно один раз повторить ввод для того же запроса, не запрашивая новое SMS."
                )
            except errors.SessionPasswordNeededError:
                pw = read_secret("Пароль 2FA этого аккаунта (ввод скрыт): ")
                if not pw:
                    raise LinkProblem("Вход отменён.")
                await asyncio.wait_for(client.sign_in(password=pw), timeout=35)
                break
    me = await asyncio.wait_for(client.get_me(), timeout=20)
    if not me or me.bot or me.id != uid:
        # This is a fresh temporary authorization, never an existing owner's saved session.
        try:
            await client.log_out()
        except Exception:
            pass
        raise LinkProblem(
            "ID вошедшего аккаунта не совпадает с ожидаемым. Привязка не выполнена."
        )
    return me


def register_link(uid, me, *, nickname=None):
    uid = valid_id(uid)
    if not me or getattr(me, "bot", True) or me.id != uid:
        raise LinkProblem("Не подтверждён владелец сессии. Имя и профиль не сохранены.")
    if nickname is not None:
        nickname = valid_nickname(nickname)
    users = read_dict(USERS_FILE)
    entry = users.get(str(uid), {})
    entry = entry.copy() if isinstance(entry, dict) else {}
    entry.update(authenticated=True, controller_paused=False)
    if nickname is not None:
        entry["nick"] = nickname
    elif not entry.get("nick"):
        label = read_local_app(uid).get("nick")
        entry["nick"] = (
            valid_nickname(label)
            if label is not None
            else (getattr(me, "first_name", None) or str(uid))
        )
    users[str(uid)] = entry
    p = wallet_path(uid)
    new_wallet = not p.exists()
    if new_wallet:
        save_dict(
            p,
            {
                "plan": "trial",
                "expires": time.time() + 5 * 86400,
                "chosen_sys": [],
                "chosen_mods": [],
            },
        )
    try:
        save_dict(USERS_FILE, users)
    except BaseException:
        if new_wallet:
            p.unlink(missing_ok=True)
        raise


async def private_login():
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise LinkProblem(
            "--login доступен только в приватном интерактивном терминале владельца. Не вводи данные в Telegram или в логи хостинга."
        )
    print(
        "Привязка своего аккаунта. Сервис должен быть остановлен; работай с тем же постоянным каталогом data. Секреты в чат не вводятся."
    )
    uid = valid_id(input("Твой числовой Telegram ID из /start: ").strip())
    if load_pair(uid):
        raise LinkProblem("Сначала заверши или отмени активную попытку в боте.")
    if cooldown(uid):
        raise LinkProblem(f"Дождись конца паузы: ещё {cooldown(uid)} с.")
    api, secret = require_pair_api(uid)
    target = session_path(uid)
    if target.is_symlink():
        raise LinkProblem("Символическая ссылка вместо сессии не допускается.")
    if target.exists():
        old = live_client(target, api, secret)
        try:
            await asyncio.wait_for(old.connect(), timeout=20)
            try:
                await asyncio.wait_for(
                    old(functions.updates.GetStateRequest()), timeout=20
                )
            except errors.UnauthorizedError:
                pass
            else:
                me = await asyncio.wait_for(old.get_me(), timeout=20)
                if not me or me.bot or me.id != uid:
                    raise LinkProblem(
                        "Существующая сессия принадлежит другому ID; файл не изменён."
                    )
                register_link(uid, me)
                print("Существующая сессия уже авторизована; новый код не нужен.")
                return
        finally:
            await disconnect_safely(old, strict=True)
    with tempfile.TemporaryDirectory(prefix=".private-link-", dir=DATA_DIR) as temp:
        newpath = Path(temp) / "local.session"
        client = live_client(newpath, api, secret)
        try:
            await asyncio.wait_for(client.connect(), timeout=20)
            phone = getpass.getpass(
                "Свой номер в международном формате (ввод скрыт): "
            ).strip()
            if not re.fullmatch(r"\+[1-9][0-9]{6,14}", phone):
                raise LinkProblem(
                    "Используй международный формат: плюс и цифры, без национального начального нуля."
                )
            reserve_new_request(uid)
            put_cooldown(uid, 75)
            try:
                me = await establish_owner_session(client, uid, phone, getpass.getpass)
            except errors.FloodWaitError as e:
                put_cooldown(uid, e.seconds)
                raise
        finally:
            await disconnect_safely(client, strict=True)
        publish_session(newpath, uid, me)
        purge_candidate(uid)
    print(
        "Сессия своего аккаунта подключена. Запусти панель обычной командой и открой /start."
    )


def cli_explanation(e):
    if isinstance(e, errors.FloodWaitError):
        return f"Telegram запросил паузу {e.seconds} с. Дождись её окончания."
    for cls, text in [
        (
            "PhoneCodeExpiredError",
            "Срок кода истёк. Попытка остановлена. Старый код не подходит к новой попытке.",
        ),
        (
            "PhoneNumberFloodError",
            "Telegram ограничил запросы к этому номеру. Не повторяй запросы подряд.",
        ),
        (
            "PhonePasswordFloodError",
            "Telegram временно ограничил попытки входа. Не повторяй попытку сейчас.",
        ),
        (
            "AuthRestartError",
            "Telegram прервал запрос авторизации. Нет подтверждения доставки кода.",
        ),
        (
            "PhoneNumberUnoccupiedError",
            "Для этого номера нет аккаунта Telegram. Создание аккаунта — в официальном приложении.",
        ),
        ("PhoneNumberInvalidError", "Telegram отклонил формат номера."),
        (
            "PhoneNumberBannedError",
            "Telegram ограничил этот номер; обратись в официальную поддержку.",
        ),
        ("PasswordHashInvalidError", "Пароль 2FA не принят."),
        ("ApiIdInvalidError", "Telegram отклонил пару TG_API_ID и TG_API_HASH."),
    ]:
        if type(e).__name__ == cls:
            return text
    if isinstance(e, TimeoutError):
        return "Telegram не ответил вовремя. Это не подтверждает отправку или доставку кода. Автоповтора нет."
    if type(e).__name__ in ("EmailVerifyExpiredError", "EmailHashExpiredError"):
        return "Срок подтверждения по почте истёк. Новый код автоматически не запрашивался."
    if isinstance(e, LinkProblem):
        return str(e)
    return (
        "Операция остановлена: "
        + type(e).__name__
        + ". Проверь настройки и состояние хостинга; не публикуй секреты."
    )


# Подтверждение на своём хостинге. В Telegram нет обработчика кода, пин-пада
# или пароля. Код применяется только к операции, начатой владельцем этого ID.
PAIR_TTL = 600


def pair_dir(uid):
    root = DATA_DIR / ".owner-link"
    p = root / str(valid_id(uid))
    if root.is_symlink() or p.is_symlink():
        raise LinkProblem(
            "Небезопасный каталог привязок. Обратись к владельцу сервера."
        )
    return p


def purge_candidate(uid):
    # Remove ONLY our staging files, never live sessions, coupons or RubUP's database.
    d = pair_dir(uid)
    for name in (
        "request.json",
        "candidate.session",
        "candidate.session-shm",
        "candidate.session-wal",
        "candidate.session-journal",
    ):
        (d / name).unlink(missing_ok=True)


def iso_phone(raw):
    # Telegram contact cards may omit the plus or include conventional formatting.
    s = re.sub(r"[ ()\-]", "", str(raw or "").strip())
    s = s if s.startswith("+") else "+" + s
    if not re.fullmatch(r"\+[1-9][0-9]{6,14}", s):
        raise LinkProblem("В карточке нет номера в международном формате.")
    return s


def load_pair(uid):
    d = pair_dir(uid)
    r = read_dict(d / "request.json")
    if not r:
        return None
    try:
        if "nick" in r:
            valid_nickname(r["nick"])
    except LinkProblem:
        purge_candidate(uid)
        return None
    if (
        r.get("uid") != uid
        or type(r.get("until")) is not int
        or r["until"] <= time.time()
        or not re.fullmatch(r"[A-F0-9]{8}", str(r.get("tag", "")))
        or r.get("phase") not in ("code", "password")
        or not isinstance(r.get("hash"), str)
        or not r["hash"]
        or r.get("delivery") not in DELIVERY_HELP
        or type(r.get("api_id")) is not int
        or type(r.get("tries")) is not int
        or not 0 <= r["tries"] <= 1
        or not isinstance(r.get("phone"), str)
        or not re.fullmatch(r"\+[1-9][0-9]{6,14}", r["phone"])
        or not (d / "candidate.session").is_file()
    ):
        purge_candidate(uid)
        return None
    return r


def pair_secret(r):
    prefix = "TG_LOGIN_CODE" if r["phase"] == "code" else "TG_LOGIN_2FA"
    return f"{prefix}_{r['uid']}_{r['tag']}"


class OwnerClient(TelegramClient):
    async def send_code_request(self, phone):
        # A fresh staging client only. The stock helper may recursively send a new
        # challenge after AUTH_RESTART. Do not resend on an ambiguous outcome.
        req = functions.auth.SendCodeRequest(
            iso_phone(phone)[1:], self.api_id, self.api_hash, tg_types.CodeSettings()
        )
        retry = self._request_retries
        try:
            self._request_retries = 0
            try:
                return await self(req)
            except (
                errors.PhoneMigrateError,
                errors.NetworkMigrateError,
                errors.UserMigrateError,
            ) as ex:
                # Pinned Telethon 1.36 switches DC before re-raising with retries=0.
                # The old DC explicitly did NOT serve the challenge. Route once, only to Telegram's requested DC.
                if self.session.dc_id != ex.new_dc:
                    raise
                return await self(req)
        finally:
            self._request_retries = retry


def live_client(p, api, secret):
    return OwnerClient(
        str(p),
        api,
        secret,
        device_model="Owner UserBot",
        system_version="Python",
        app_version="RubUP controller 2",
        connection_retries=1,
        request_retries=1,
        flood_sleep_threshold=0,
        raise_last_call_error=True,
    )


async def disconnect_safely(client, *, strict=False):
    if client is None:
        return
    # Telethon's syncified version can return None when the loop is not running.
    try:
        value = client.disconnect()
        if inspect.isawaitable(value):
            await value
        if strict and client.is_connected():
            raise RuntimeError("not closed")
    except Exception as e:
        LOG.warning("Закрытие клиента: %s", type(e).__name__)
        if strict:
            raise LinkProblem(
                "Не удалось подтвердить закрытие временной базы. Существующая сессия не заменена."
            ) from None


def put_cooldown(uid, seconds):
    p = pair_dir(uid) / "cooldown.json"
    prev = read_dict(p).get("until", 0)
    save_dict(p, {"until": max(int(prev), int(time.time()) + max(1, int(seconds)) + 1)})


def cooldown(uid):
    return max(
        0,
        int(read_dict(pair_dir(uid) / "cooldown.json").get("until", 0))
        - int(time.time()),
    )


def publish_session(newpath, uid, me, *, nickname=None):
    """Caller owns the volume/session lock, has disconnected the candidate and verified its ID."""
    uid = valid_id(uid)
    if not me or me.bot or me.id != uid:
        raise LinkProblem("ID аккаунта не совпал с владельцем.")
    if nickname is not None:
        nickname = valid_nickname(nickname)
    target = session_path(uid)
    newpath = Path(newpath)
    if not newpath.is_file() or newpath.is_symlink() or target.is_symlink():
        raise LinkProblem("Неподходящий файл сессии. Старая сессия не изменена.")
    for p in (target, newpath):
        if any(Path(str(p) + ext).exists() for ext in ("-journal", "-wal", "-shm")):
            raise LinkProblem(
                "У базы остался активный журнал. Автоматическая замена отменена."
            )
    backup = None
    if target.exists():
        # Keep the pre-existing database, even if Telegram reported that its authorization expired.
        with (
            tempfile.NamedTemporaryFile(
                "wb",
                dir=target.parent,
                prefix=f"session_{uid}.before-link-",
                suffix=".bak",
                delete=False,
            ) as out,
            target.open("rb") as src,
        ):
            backup = Path(out.name)
            shutil.copyfileobj(src, out)
            out.flush()
            os.fsync(out.fileno())
    os.chmod(newpath, 0o600)
    os.replace(newpath, target)
    try:
        register_link(uid, me, nickname=nickname)
    except BaseException:
        # Restore the old DB (or absence), rather than leaving it replaced when the registry write fails.
        os.replace(target, newpath)
        if backup is not None:
            os.replace(backup, target)
        raise


def pair_notice(r):
    if r["phase"] == "code":
        label = "Код текущей попытки"
        channel = r["delivery"]
        where = "Telegram выбрал " + channel + ".\n" + DELIVERY_HELP[channel]
    else:
        label = "Облачный пароль 2FA"
        where = "Код принят. Теперь Telegram требует пароль двухэтапной аутентификации."
    return (
        where
        + "\n\n"
        + label
        + " вводится только в Secrets/переменные окружения ТВОЕГО хостинга, не в Telegram и не в GitHub. Имя временного секрета:\n"
        + pair_secret(r)
        + "\n\nСохрани значение, при необходимости перезапусти сервис с тем же data и нажми «Продолжить вход». После входа удали временные секреты из настроек хостинга. "
        + "Текущий запрос можно продолжить до "
        + datetime.fromtimestamp(r["until"], timezone.utc).strftime("%H:%M:%S UTC")
        + " (Telegram может завершить его раньше)."
    )


def pair_kb(uid):
    r = load_pair(uid)
    if not r:
        return guest_menu()
    # A button on a previous attempt/phase cannot submit or cancel the current one.
    suffix = ":" + r["tag"] + ":" + r["phase"]
    return keys(
        [btn("✅ Продолжить вход", "auth:continue" + suffix)],
        [btn("✖ Отменить эту попытку", "auth:cancel" + suffix)],
        back(),
    )


def trusted_contact(update):
    m = update.effective_message
    u = update.effective_user
    c = getattr(m, "contact", None)
    if (
        not private_owner(update)
        or not c
        or c.user_id != u.id
        or getattr(m, "forward_origin", None)
        or getattr(m, "via_bot", None)
    ):
        raise LinkProblem(
            "Нужен собственный контакт из кнопки Telegram в личном чате с ботом. Введённый вручную или пересланный номер не подходит."
        )
    return iso_phone(c.phone_number)


def reserve_new_request(uid):
    """Bound the number of fresh challenges, not access to registration or existing sessions.

    Synchronous check & reservation under the exclusive data-volume lease: no awaits
    between read and atomic replace. Only timestamps and owner IDs, never phones/secrets.
    Continuing an existing attempt and recovering a session do not consume this budget.
    """
    uid = valid_id(uid)
    now = int(time.time())
    path = pair_dir(uid).parent / "request-window.json"
    if path.is_symlink():
        raise LinkProblem(
            "Небезопасный путь журнала запросов. Новый код не запрашивался."
        )
    items = read_dict(path).get("recent", [])
    if not isinstance(items, list) or any(
        not isinstance(x, list)
        or len(x) != 2
        or type(x[0]) is not int
        or type(x[1]) is not int
        for x in items
    ):
        raise LinkProblem(
            "Не удалось проверить журнал лимитов хостинга. Новый код не запрашивался."
        )
    items = sorted((stamp, owner) for stamp, owner in items if stamp > now - 1800)
    for recent, limit, window, label in (
        ([t for t, owner in items if owner == uid], 3, 1800, "для этого аккаунта"),
        ([t for t, _ in items if t > now - 600], 12, 600, "на этом хостинге"),
    ):
        if len(recent) >= limit:
            wait = max(1, recent[-limit] + window - now)
            raise LinkProblem(
                f"Пауза между новыми запросами {label}: ещё {wait} с. Новый код не запрашивался."
            )
    save_dict(path, {"recent": [*items, (now, uid)]})


def require_pair_api(uid):
    try:
        info = account_row(uid)
    except (ValueError, UnicodeError):
        raise LinkProblem(
            "Не удалось прочитать users.json. Файл не изменён; код не запрашивался."
        ) from None
    try:
        return credentials(info, uid=uid)
    except ValueError:
        raise LinkProblem(
            "Регистрация доступна, но на сервере не настроена пара TG_API_ID и TG_API_HASH для этой сессии. Код не запрашивался. Владелец задаёт эти параметры приложения с my.telegram.org в секретах хостинга и перезапускает сервис. В чат их не отправляй. Либо выбери «PIN-пад на моём ПК»: там пару можно ввести в локальном окне."
        ) from None


async def begin_pair(update, *, nickname=None):
    # The requester cannot choose another ID/phone: both come from a fresh,
    # non-forwarded self-contact in the requester's own private control chat.
    phone = trusted_contact(update)
    if nickname is not None:
        nickname = valid_nickname(nickname)
    uid = valid_id(update.effective_user.id)
    api, secret = require_pair_api(uid)
    r = load_pair(uid)
    if r:
        return pair_notice(r), True
    if await POOL.ensure(uid):
        return (
            "Твоя существующая сессия уже работает. Новый код не запрашивался.",
            False,
        )
    async with POOL.locks.setdefault(uid, asyncio.Lock()):
        if POOL.closing:
            raise LinkProblem("Сервис останавливается; запрос не выполнялся.")
        if POOL.active(uid):
            return "Твоя сессия уже работает.", False
        if session_path(uid).exists() and POOL.state.get(uid) != "unauthorized":
            raise LinkProblem(
                "Не удалось безопасно проверить имеющуюся сессию. "
                + POOL.why(uid)
                + " Новый код не запрашивался."
            )
        pending = load_pair(uid)
        if pending:
            return pair_notice(pending), True
        wait = cooldown(uid)
        if wait:
            raise LinkProblem(f"Не запрашивай новый код ещё {wait} с. Автоповтора нет.")
        reserve_new_request(uid)
        d = pair_dir(uid)
        d.mkdir(mode=0o700, parents=True, exist_ok=True)
        purge_candidate(uid)
        put_cooldown(uid, 75)
        p = d / "candidate.session"
        cl = None
        keep = False
        try:
            cl = live_client(p, api, secret)
            await asyncio.wait_for(cl.connect(), 20)
            sent = await asyncio.wait_for(cl.send_code_request(phone), 35)
            channel = type(getattr(sent, "type", None)).__name__
            LOG.info("Попытка входа: способ %s", channel)
            if channel not in DELIVERY_HELP or not getattr(
                sent, "phone_code_hash", None
            ):
                raise LinkProblem(
                    "Ответ Telegram: "
                    + channel
                    + ". Эта сборка не подтверждает такой способ входа. SMS повторно не запрашивалось; существующая сессия сохранена."
                )
            r = dict(
                uid=uid,
                tag=secrets.token_hex(4).upper(),
                phase="code",
                until=int(time.time()) + PAIR_TTL,
                phone=phone,
                hash=sent.phone_code_hash,
                delivery=channel,
                tries=0,
                api_id=api,
                old_db=file_stamp(session_path(uid)),
            )
            if nickname is not None:
                r["nick"] = nickname
            save_dict(d / "request.json", r)
            keep = True
            return pair_notice(r), True
        except errors.FloodWaitError as e:
            put_cooldown(uid, e.seconds)
            raise
        finally:
            await disconnect_safely(cl, strict=True)
            if not keep:
                purge_candidate(uid)


async def complete_pair(uid):
    uid = valid_id(uid)
    if POOL.active(uid):
        return "Сессия уже подключена.", False
    async with POOL.locks.setdefault(uid, asyncio.Lock()):
        if POOL.closing:
            raise LinkProblem(
                "Сервис останавливается. Текущая попытка сохранена до истечения срока."
            )
        if POOL.active(uid):
            return "Сессия уже подключена.", False
        r = load_pair(uid)
        if not r:
            raise LinkProblem(
                "Активной попытки нет или истёк её срок. Новый код не запрашивался. Для новой попытки нажми «Регистрация»."
            )
        d = pair_dir(uid)
        p = d / "candidate.session"
        api, secret = require_pair_api(uid)
        if api != r["api_id"]:
            raise LinkProblem(
                "API ID изменился после запроса. Отмени эту попытку перед новым входом."
            )
        if p.is_symlink():
            raise LinkProblem("Небезопасный файл привязки.")
        # Do not replace a live or externally replaced database. Verify it again after restarts.
        allowed_target = r.get("old_db")
        if file_stamp(session_path(uid)) != allowed_target:
            raise LinkProblem(
                "Существующая сессия изменилась во время входа. Файл не затронут. Отмени попытку и проверь сессию."
            )
        cl = None
        discard = False
        me = None
        try:
            cl = live_client(p, api, secret)
            await asyncio.wait_for(cl.connect(), 20)
            if not await asyncio.wait_for(cl.is_user_authorized(), 16):
                key = pair_secret(r)
                value = os.environ.get(key, "")
                if not value:
                    return pair_notice(r), True
                # Do not try the same rejected value again after a restart. The name is public,
                # the single-use tag rotates on every rejection. No code, password or its digest is saved.
                if r["phase"] == "code":
                    value = value.strip()
                    if not value or len(value) > 256:
                        raise LinkProblem(
                            "У временного секрета отсутствует допустимое значение. В чат его не присылай."
                        )
                    try:
                        await asyncio.wait_for(
                            submit_owner_code(
                                cl, r["phone"], r["delivery"], r["hash"], value
                            ),
                            35,
                        )
                    except errors.SessionPasswordNeededError:
                        r.update(phase="password", tries=0)
                        save_dict(d / "request.json", r)
                        return pair_notice(r), True
                else:
                    await asyncio.wait_for(cl.sign_in(password=value), 35)
            me = await asyncio.wait_for(cl.get_me(), 18)
            if not me or me.bot or me.id != uid:
                discard = True
                try:
                    await asyncio.wait_for(cl.log_out(), 10)
                except Exception:
                    pass
                raise LinkProblem("Telegram подтвердил другой ID. Сессия не привязана.")
        except (
            errors.PhoneCodeInvalidError,
            errors.CodeInvalidError,
            errors.PasswordHashInvalidError,
        ):
            r["tries"] += 1
            if r["tries"] >= 2:
                discard = True
                raise LinkProblem(
                    "Telegram дважды отклонил подтверждение. Попытка закрыта; существующая сессия не удалена."
                ) from None
            r["tag"] = secrets.token_hex(4).upper()
            save_dict(d / "request.json", r)
            return (
                "Telegram отклонил введённое значение. Новый код НЕ запрашивался. Удали прошлый временный секрет.\n\n"
                + pair_notice(r),
                True,
            )
        except errors.FloodWaitError as e:
            put_cooldown(uid, e.seconds)
            discard = True
            raise
        except (
            errors.PhoneCodeExpiredError,
            errors.EmailVerifyExpiredError,
            errors.EmailHashExpiredError,
            errors.PhoneNumberUnoccupiedError,
            errors.PhoneNumberBannedError,
            errors.AuthKeyUnregisteredError,
        ):
            discard = True
            raise
        finally:
            await disconnect_safely(cl, strict=True)
            if discard:
                purge_candidate(uid)
        if file_stamp(session_path(uid)) != allowed_target:
            raise LinkProblem(
                "Файл сессии изменился перед сохранением. Он не заменён; отмени попытку и проверь существующую сессию."
            )
        publish_session(p, uid, me, nickname=r.get("nick"))
        purge_candidate(uid)
    if await POOL.ensure(uid):
        return (
            "✅ Сессия привязана к твоему Telegram ID. Удали временные TG_LOGIN_* из секретов хостинга.",
            False,
        )
    return "Сессия сохранена. " + POOL.why(
        uid
    ) + " Удали временные TG_LOGIN_* из секретов хостинга.", False


def file_stamp(p):
    try:
        s = p.stat()
        return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns]
    except FileNotFoundError:
        return None


async def ask_nickname(update, context):
    if not private_owner(update):
        return ConversationHandler.END
    uid = valid_id(update.effective_user.id)
    context.user_data.pop("owner_link_label", None)
    if not await member_ok(update, context):
        return MENU
    pending = load_pair(uid)
    if pending:
        await page(update, pair_notice(pending), pair_kb(uid))
        return MENU
    if await POOL.ensure(uid):
        return await home(update, context)
    warning = ""
    try:
        require_pair_api(uid)
    except LinkProblem as ex:
        warning = "\n\n" + str(ex)
    await page(
        update,
        "Регистрация через секреты хостинга · шаг 1 из 2\n\nЭтот вариант нужен, только если пара TG_API_ID и TG_API_HASH уже задана в секретах хостинга, а код ты готов вводить там же.\n\nКак назвать этот аккаунт в панели? Пришли только ник, например «Гамбия». Он не меняет имя в Telegram. Затем появится кнопка для твоего контакта.\n\nОбычная регистрация с вводом номера, API и кода прямо в чате — кнопка «Регистрация · свой аккаунт» в главном меню. /cancel — отмена."
        + warning,
        keys([btn("‹ В главное меню", "back_main")]),
    )
    return "OWN_NICK"


async def receive_nickname(update, context):
    if not private_owner(update):
        return ConversationHandler.END
    uid = valid_id(update.effective_user.id)
    msg = update.effective_message
    if getattr(msg, "forward_origin", None) or getattr(msg, "via_bot", None):
        await page(update, "Введи свой ник самостоятельно, не пересылай сообщение.")
        return "OWN_NICK"
    try:
        nick = valid_nickname(getattr(msg, "text", None))
    except LinkProblem as ex:
        await page(update, str(ex))
        return "OWN_NICK"
    try:
        state = await ask_contact(update, context)
        if state == "OWN_CONTACT":
            context.user_data["owner_link_label"] = (uid, nick)
        return state
    except (
        LinkProblem,
        errors.RPCError,
        OSError,
        sqlite3.Error,
        ValueError,
        RuntimeError,
    ) as ex:
        context.user_data.pop("owner_link_label", None)
        await page(update, cli_explanation(ex), guest_menu())
        return MENU


async def ask_contact(update, context):
    if not private_owner(update):
        return ConversationHandler.END
    uid = valid_id(update.effective_user.id)
    if not await member_ok(update, context):
        return MENU
    r = load_pair(uid)
    if r:
        await page(update, pair_notice(r), pair_kb(uid))
        return MENU
    if await POOL.ensure(uid):
        return await home(update, context)
    require_pair_api(uid)
    if session_path(uid).exists() and POOL.state.get(uid) != "unauthorized":
        raise LinkProblem(POOL.why(uid))
    if cooldown(uid):
        raise LinkProblem(f"Перед новым запросом нужно подождать {cooldown(uid)} с.")
    kb = ReplyKeyboardMarkup(
        [[KeyboardButton("📱 Поделиться своим номером", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await update.effective_message.reply_text(
        "Подключение даёт юзерботу на твоём сервере доступ к твоему Telegram от твоего имени. Продолжай, только если это твой сервер и твой аккаунт.\n\nШаг 2 из 2. Нажми «Поделиться своим номером» из подключаемого аккаунта. Новый код будет запрошен на хостинге. Сам код и 2FA вводятся только в закрытых настройках твоего хостинга, не в боте. Для варианта с локальным PIN-падом вместо этого нажми /cancel.",
        reply_markup=kb,
    )
    return "OWN_CONTACT"


async def receive_contact(update, context):
    if not private_owner(update):
        return ConversationHandler.END
    uid = update.effective_user.id
    if not await member_ok(update, context):
        return MENU
    draft = context.user_data.get("owner_link_label")
    if not isinstance(draft, tuple) or len(draft) != 2 or draft[0] != uid:
        return await ask_nickname(update, context)
    try:
        trusted_contact(
            update
        )  # Reject foreign contacts before deleting/acknowledging a message.
    except LinkProblem as e:
        await page(update, str(e))
        return "OWN_CONTACT"
    try:
        await update.effective_message.delete()
    except TelegramError:
        pass
    await context.bot.send_message(
        chat_id=uid,
        text="Проверяю сессию этого аккаунта. Не отправляй боту код или пароль.",
        reply_markup=ReplyKeyboardRemove(),
    )
    try:
        message, pending = await begin_pair(update, nickname=draft[1])
    except (
        LinkProblem,
        errors.RPCError,
        OSError,
        sqlite3.Error,
        ValueError,
        RuntimeError,
    ) as e:
        message = cli_explanation(e)
        pending = False
    context.user_data.pop("owner_link_label", None)
    await context.bot.send_message(
        chat_id=uid,
        text=message,
        reply_markup=pair_kb(uid) if pending else keys(back()),
    )
    return MENU


async def not_contact(update, context):
    if private_owner(update):
        await page(
            update,
            "Используй кнопку Telegram «Поделиться своим номером» или /cancel. Код, пароль и номер текстом не принимаются.",
        )
    return "OWN_CONTACT"


def _rubup_inline_parts_v2(local_account_ids):
    """Приватная область имён плагина; существующие переменные исходного бота не меняются."""
    import asyncio
    from contextlib import closing, contextmanager
    from functools import partial
    import hashlib
    import logging
    import os
    from pathlib import Path
    import re
    import secrets
    import sqlite3
    import time
    import unicodedata
    from urllib.parse import parse_qsl, urlsplit

    from telethon import errors, events, functions, types

    DEFAULT_TEXT = (
        "сразу к делу, хочешь нфт? вот крути выбивай (ссылка) делаю мир богаче)"
    )
    MARKER = "(ссылка)"
    RECIPIENT = "@cbet_cebep"
    SOURCE = "rubup"
    LOG = logging.getLogger("rubup")

    def allowed(uid):
        # The controller in this repository is multi-tenant. No implicit access for other sessions.
        return str(int(uid)) in {
            s.strip()
            for s in os.environ.get("RUBUP_ACCOUNT_IDS", local_account_ids).split(",")
            if s.strip().isdigit()
        }

    def normalize_link(value):
        s = value.strip()
        if s.lower().startswith("t.me/"):
            s = "https://" + s
        error = "Нужна персональная HTTPS-ссылка на t.me/rubup с параметром start или startapp."
        try:
            if (
                not s.isascii()
                or len(s) > 1000
                or re.search(r"[\s\\\x00-\x1f\x7f#]", s)
            ):
                raise ValueError()
            u = urlsplit(s)
            if (
                u.scheme != "https"
                or u.netloc.lower() != "t.me"
                or not re.fullmatch(r"/rubup(?:/[a-z0-9_]{1,64})?/?", u.path, re.I)
            ):
                raise ValueError()
            refs = [
                v
                for k, v in parse_qsl(
                    u.query, keep_blank_values=True, max_num_fields=20
                )
                if k in ("start", "startapp")
            ]
            if (
                len(refs) != 1
                or not refs[0].strip()
                or re.search(r"[\s\x00-\x1f\x7f]", refs[0])
            ):
                raise ValueError()
        except (ValueError, UnicodeError):
            raise ValueError(error) from None
        return s

    def normalize_text(value):
        s = value.strip()
        if s.count(MARKER) != 1:
            raise ValueError("В тексте должна быть ровно одна метка (ссылка).")
        if len(s.encode("utf-16-le")) // 2 > 1000:
            raise ValueError(
                "Сократи текст до 1000 знаков; эмодзи могут занимать два знака."
            )
        return s

    SCHEMA = """BEGIN IMMEDIATE;
    CREATE TABLE IF NOT EXISTS rubup_settings (
     owner_id INTEGER PRIMARY KEY, link TEXT NOT NULL DEFAULT '', body TEXT NOT NULL,
     reply_on INTEGER NOT NULL DEFAULT 0, notify_on INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS ru_live (
     owner INTEGER PRIMARY KEY, reply_since INTEGER NOT NULL DEFAULT 0, notify_since INTEGER NOT NULL DEFAULT 0,
     pause_until INTEGER NOT NULL DEFAULT 0, destination INTEGER NOT NULL DEFAULT 0,
     hold INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '');
    CREATE TABLE IF NOT EXISTS ru_replied (
     owner INTEGER NOT NULL, peer INTEGER NOT NULL, PRIMARY KEY(owner,peer));
    CREATE TABLE IF NOT EXISTS ru_receipts (
     id INTEGER PRIMARY KEY, owner INTEGER NOT NULL, source INTEGER NOT NULL, mid INTEGER NOT NULL,
     signature TEXT NOT NULL, body TEXT NOT NULL, random_id INTEGER NOT NULL UNIQUE,
     state TEXT NOT NULL DEFAULT 'pending', due INTEGER NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0,
     UNIQUE(owner,source,mid,signature));
    CREATE INDEX IF NOT EXISTS ru_due ON ru_receipts(owner,state,due,id);
    PRAGMA user_version=2; COMMIT;"""

    @contextmanager
    def _db(directory, write=False):
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
        with closing(
            sqlite3.connect(
                str(path / "rubup_menu.sqlite3"), timeout=5, isolation_level=None
            )
        ) as db:
            db.row_factory = sqlite3.Row
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version < 2:
                db.executescript(SCHEMA)
            elif version > 2:
                raise sqlite3.DatabaseError("Неподдерживаемая версия базы RubUP")
            with db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db

    def _state(db, uid, full=False):
        cfg = db.execute(
            "SELECT link,body FROM rubup_settings WHERE owner_id=?", (uid,)
        ).fetchone()
        live = db.execute(
            "SELECT reply_since,notify_since,pause_until,destination,hold,note FROM ru_live WHERE owner=?",
            (uid,),
        ).fetchone()
        s = dict(
            link="",
            body=DEFAULT_TEXT,
            reply_since=0,
            notify_since=0,
            pause_until=0,
            destination=0,
            hold=0,
            note="",
        )
        if cfg:
            s.update(dict(cfg))
        if live:
            s.update(dict(live))
        s.update(reply_on=bool(s["reply_since"]), notify_on=bool(s["notify_since"]))
        if full:
            s["pending"] = db.execute(
                "SELECT count(*) FROM ru_receipts WHERE owner=? AND state IN ('pending','busy')",
                (uid,),
            ).fetchone()[0]
            c = db.execute(
                "SELECT body,state FROM ru_receipts WHERE owner=? ORDER BY id DESC LIMIT 1",
                (uid,),
            ).fetchone()
            s["latest"] = c["body"] if c else ""
            s["delivery"] = c["state"] if c else ""
        return s

    def _settings(directory, uid, action=None, value=None, full=True):
        uid = int(uid)
        if uid <= 0:
            raise ValueError("Некорректный ID аккаунта.")
        if (
            action in ("reply_on", "notify_on", "retry")
            and (action == "retry" or value)
            and not allowed(uid)
        ):
            raise ValueError(
                "Этот ID ещё не добавлен владельцем хостинга в RUBUP_ACCOUNT_IDS."
            )
        with _db(directory, action is not None) as db:
            if action:
                db.execute(
                    "INSERT OR IGNORE INTO rubup_settings(owner_id,body) VALUES (?,?)",
                    (uid, DEFAULT_TEXT),
                )
                db.execute("INSERT OR IGNORE INTO ru_live(owner) VALUES (?)", (uid,))
            if action == "link":
                db.execute(
                    "UPDATE rubup_settings SET link=? WHERE owner_id=?",
                    (normalize_link(value), uid),
                )
            elif action == "body":
                db.execute(
                    "UPDATE rubup_settings SET body=? WHERE owner_id=?",
                    (normalize_text(value), uid),
                )
            elif action in ("reply_on", "notify_on"):
                s = _state(db, uid)
                if value and action == "reply_on":
                    if not s["link"]:
                        raise ValueError("Сначала сохрани рефссылку этого аккаунта.")
                    normalize_link(s["link"])
                    normalize_text(s["body"])
                col = "reply_since" if action == "reply_on" else "notify_since"
                since = (s[col] or int(time.time())) if value else 0
                db.execute(
                    "UPDATE ru_live SET " + col + "=? WHERE owner=?", (since, uid)
                )
                if action == "notify_on" and not value:
                    db.execute(
                        "UPDATE ru_receipts SET state='cancelled' WHERE owner=? AND state IN ('pending','busy')",
                        (uid,),
                    )
                    db.execute("UPDATE ru_live SET hold=0 WHERE owner=?", (uid,))
            elif action == "retry":
                if not _state(db, uid)["notify_on"]:
                    raise ValueError("Сначала включи оповещения.")
                db.execute("UPDATE ru_live SET hold=0,note='' WHERE owner=?", (uid,))
                db.execute(
                    "UPDATE ru_receipts SET due=0,attempts=0 WHERE owner=? AND state='pending'",
                    (uid,),
                )
            elif action is not None:
                raise ValueError("Неизвестная настройка.")
            return _state(db, uid, full)

    async def _io(fn, *args):
        job = asyncio.get_running_loop().run_in_executor(None, partial(fn, *args))
        try:
            return await asyncio.shield(job)
        except asyncio.CancelledError:
            # A thread cannot be cancelled mid-SQL transaction. Let it close before disconnect completes.
            try:
                await asyncio.shield(job)
            except Exception:
                pass
            raise

    async def settings(directory, uid, action=None, value=None, full=True):
        return await _io(_settings, directory, uid, action, value, full)

    def _claim_reply(directory, uid, peer, when):
        with _db(directory, True) as db:
            s = _state(db, uid)
            if (
                not s["reply_since"]
                or when < s["reply_since"]
                or s["pause_until"] > time.time()
            ):
                return None
            template = normalize_text(s["body"])
            link = normalize_link(s["link"])
            prefix, suffix = template.split(MARKER)
            payload = (
                prefix + link + suffix,
                len(prefix.encode("utf-16-le")) // 2,
                len(link.encode("utf-16-le")) // 2,
            )
            # Durably reserve BEFORE the API call. Never send a second advertisement after ambiguous delivery.
            added = db.execute(
                "INSERT OR IGNORE INTO ru_replied(owner,peer) VALUES (?,?)", (uid, peer)
            ).rowcount
            return payload if added else None

    def _enqueue(directory, uid, src, mid, signature, body, when):
        with _db(directory, True) as db:
            s = _state(db, uid)
            if not s["notify_since"] or when < s["notify_since"]:
                return False
            return bool(
                db.execute(
                    """INSERT INTO ru_receipts(owner,source,mid,signature,body,random_id)
             VALUES (?,?,?,?,?,?) ON CONFLICT(owner,source,mid,signature) DO NOTHING""",
                    (uid, src, mid, signature, body, secrets.randbits(63) or 1),
                ).rowcount
            )

    def _next_report(directory, uid):
        now = int(time.time())
        with _db(directory, True) as db:
            s = _state(db, uid)
            if not s["notify_on"] or s["hold"] or s["pause_until"] > now:
                return None
            r = db.execute(
                "SELECT * FROM ru_receipts WHERE owner=? AND state IN ('pending','busy') AND due<=? ORDER BY id LIMIT 1",
                (uid, now),
            ).fetchone()
            if not r:
                return None
            db.execute(
                "UPDATE ru_receipts SET state='busy',due=?,attempts=attempts+1 WHERE id=?",
                (now + 150, r["id"]),
            )
            return dict(r)

    def _pin_and_check(directory, uid, rid, destination):
        with _db(directory, True) as db:
            s = _state(db, uid)
            r = db.execute(
                "SELECT state FROM ru_receipts WHERE id=? AND owner=?", (rid, uid)
            ).fetchone()
            if (
                not s["notify_on"]
                or not r
                or r[0] != "busy"
                or s["hold"]
                or s["pause_until"] > time.time()
            ):
                return False
            if s["destination"] and s["destination"] != destination:
                raise ValueError(
                    "ID получателя изменился. Отправка остановлена; проверь владельца username."
                )
            db.execute(
                "UPDATE ru_live SET destination=? WHERE owner=?", (destination, uid)
            )
            return True

    def _result(
        directory,
        uid,
        rid=None,
        state=None,
        due=0,
        note=None,
        hold=False,
        pause=0,
        disable_reply=False,
    ):
        with _db(directory, True) as db:
            if rid is not None:
                db.execute(
                    "UPDATE ru_receipts SET state=?,due=? WHERE owner=? AND id=? AND state='busy'",
                    (state, due, uid, rid),
                )
            if note is not None:
                db.execute("UPDATE ru_live SET note=? WHERE owner=?", (note, uid))
            if hold:
                db.execute("UPDATE ru_live SET hold=1 WHERE owner=?", (uid,))
            if pause:
                db.execute(
                    "UPDATE ru_live SET pause_until=MAX(pause_until,?) WHERE owner=?",
                    (pause, uid),
                )
            if disable_reply:
                db.execute("UPDATE ru_live SET reply_since=0 WHERE owner=?", (uid,))

    def _clean(s):
        # Do not copy control characters, bidi overrides, or large arbitrary messages to the collector.
        return " ".join(
            "".join(
                c for c in str(s or "") if not unicodedata.category(c).startswith("C")
            ).split()
        )

    def credit(text, card_title=""):
        lines = [_clean(x) for x in (text or "").splitlines()]
        if not any(
            re.fullmatch(r"[^\w]*друг\s+засчитан[^\w]*", x, re.I) for x in lines
        ):
            return None
        person = None
        progress = None
        gift = None
        for line in lines:
            m = re.fullmatch(
                r"(.{1,128}?)\s+(?:приш[её]л(?:\(а\))?|пришла)\s+по\s+твоей\s+ссылке\s+и\s+засчитан(?:а|\(а\))?[.!]?",
                line,
                re.I,
            )
            if m:
                person = m[1].strip()
            p = re.fullmatch(r"[^\w]*([1-3])\s*(?:из|/)\s*3[^\w]*", line, re.I)
            if p:
                progress = int(p[1])
        if not person:
            return None
        for t in [_clean(card_title)] + lines:
            if re.fullmatch(r"[\w][\w \-’\']{0,60}\s+#[0-9]{1,12}", t):
                gift = t
                break
        return person, progress, gift

    def _handle(entity, name):
        names = [getattr(entity, "username", None)] + [
            getattr(x, "username", None)
            for x in (getattr(entity, "usernames", None) or [])
            if getattr(x, "active", False)
        ]
        return any(
            isinstance(n, str) and n.casefold() == name.lstrip("@").casefold()
            for n in names
        )

    class Engine:
        def __init__(self, client, uid, directory):
            self.client, self.uid, self.directory = client, int(uid), directory
            self.me = None
            self.source = None
            self.destination = None
            self.wake = asyncio.Event()
            self.worker = None

        async def identity(self):
            if self.me is None:
                self.me = await self.client.get_me()
            ok = (
                isinstance(self.me, types.User)
                and not self.me.bot
                and self.me.id == self.uid
            )
            if not ok:
                await _io(
                    _result,
                    self.directory,
                    self.uid,
                    None,
                    None,
                    0,
                    "ID авторизованного аккаунта не совпадает с ID владельца меню.",
                    True,
                    0,
                    True,
                )
            return ok

        async def official(self, sender):
            if not sender.bot or not _handle(sender, SOURCE):
                return False
            if self.source is None:
                ent = await self.client.get_entity(SOURCE)
                if (
                    not isinstance(ent, types.User)
                    or not ent.bot
                    or not _handle(ent, SOURCE)
                ):
                    return False
                self.source = ent.id
            return sender.id == self.source

        async def destination_peer(self):
            if self.destination is None:
                ent = await self.client.get_entity(RECIPIENT.lstrip("@"))
                if (
                    not isinstance(ent, types.User)
                    or ent.bot
                    or ent.deleted
                    or not _handle(ent, RECIPIENT)
                ):
                    raise ValueError("Не удалось подтвердить аккаунт получателя.")
                self.destination = (ent.id, await self.client.get_input_entity(ent))
            return self.destination

        async def event(self, e, edited=False):
            if (
                not allowed(self.uid)
                or not e.is_private
                or e.out
                or not e.sender_id
                or e.chat_id != e.sender_id
                or e.sender_id in (self.uid, 777000)
            ):
                return
            msg = e.message
            if getattr(msg, "action", None) or getattr(msg, "post", False):
                return
            dt = (getattr(msg, "edit_date", None) if edited else None) or getattr(
                msg, "date", None
            )
            if not dt:
                return
            when = int(dt.timestamp())
            if edited and "засчитан" not in (e.raw_text or "").casefold():
                return
            s = await settings(self.directory, self.uid, full=False)
            if not (s["notify_on"] or (s["reply_on"] and not edited)):
                return
            sender = await e.get_sender()
            if (
                not isinstance(sender, types.User)
                or sender.id != e.sender_id
                or sender.deleted
                or sender.is_self
                or sender.support
            ):
                return
            if sender.bot:
                if getattr(msg, "fwd_from", None) or getattr(msg, "via_bot_id", None):
                    return
                if (
                    not s["notify_since"]
                    or when < s["notify_since"]
                    or not _handle(sender, SOURCE)
                ):
                    return
                web = getattr(getattr(msg, "media", None), "webpage", None)
                parsed = credit(e.raw_text, getattr(web, "title", None))
                if (
                    not parsed
                    or not await self.official(sender)
                    or not await self.identity()
                ):
                    return
                person, progress, gift = parsed
                label = (
                    ("@" + self.me.username)
                    if self.me.username
                    else ("ID " + str(self.uid))
                )
                lines = ["✅ RubUP · Друг засчитан: " + person, "Аккаунт: " + label]
                if gift:
                    lines.append("🎁 " + gift)
                if progress:
                    lines.append("Прогресс RubUP: " + str(progress) + " из 3")
                signature = hashlib.sha256(
                    (person.casefold() + "|" + str(progress or "")).encode()
                ).hexdigest()
                if await _io(
                    _enqueue,
                    self.directory,
                    self.uid,
                    sender.id,
                    msg.id,
                    signature,
                    "\n".join(lines),
                    when,
                ):
                    self.wake.set()
                return
            # No content/keyword test for human messages. Sticker, photo or «привет» works.
            if (
                edited
                or not s["reply_since"]
                or when < s["reply_since"]
                or s["pause_until"] > time.time()
                or sender.premium is not True
            ):
                return
            if not await self.identity():
                return
            peer = await e.get_input_sender()
            if (
                not isinstance(
                    peer, (types.InputPeerUser, types.InputPeerUserFromMessage)
                )
                or peer.user_id != sender.id
            ):
                return
            payload = await _io(_claim_reply, self.directory, self.uid, sender.id, when)
            if not payload:
                return
            body, offset, length = payload
            try:
                req = functions.messages.SendMessageRequest(
                    peer=peer,
                    message=body,
                    no_webpage=True,
                    entities=[types.MessageEntityUrl(offset=offset, length=length)],
                    reply_to=types.InputReplyToMessage(reply_to_msg_id=msg.id),
                    random_id=secrets.randbits(63) or 1,
                )
                await self.client(req, flood_sleep_threshold=0)
            except errors.FloodWaitError as ex:
                await self.pause(ex.seconds)
            except errors.PeerFloodError:
                await _io(
                    _result,
                    self.directory,
                    self.uid,
                    None,
                    None,
                    0,
                    "Telegram ограничил отправку. Автоответ выключен.",
                    True,
                    0,
                    True,
                )
            except (errors.RPCError, OSError, asyncio.TimeoutError, ValueError):
                await _io(
                    _result,
                    self.directory,
                    self.uid,
                    None,
                    None,
                    0,
                    "Один из автоответов не подтверждён. Повторной отправки этому собеседнику не будет.",
                )

        async def pause(self, seconds):
            until = int(time.time()) + max(1, int(seconds)) + 1
            await _io(
                _result,
                self.directory,
                self.uid,
                None,
                None,
                0,
                "Telegram запросил паузу; сообщения не отправляются до её окончания.",
                False,
                until,
            )
            return until

        async def pump_once(self):
            if not allowed(self.uid):
                return False
            r = await _io(_next_report, self.directory, self.uid)
            if not r:
                return False
            rid = r["id"]
            now = int(time.time())
            try:
                if not await self.identity():
                    return False
                dest, peer = await self.destination_peer()
                if not await _io(_pin_and_check, self.directory, self.uid, rid, dest):
                    return False
                # This queue is exclusively for verified credits addressed to the single fixed collector.
                req = functions.messages.SendMessageRequest(
                    peer=peer,
                    message=r["body"],
                    random_id=r["random_id"],
                    no_webpage=True,
                )
                await self.client(req, flood_sleep_threshold=0)
            except errors.RandomIdDuplicateError:
                # Same persisted random_id and same pinned peer: a previous attempt was accepted.
                pass
            except errors.FloodWaitError as ex:
                until = await self.pause(ex.seconds)
                await _io(_result, self.directory, self.uid, rid, "pending", until)
                return False
            except errors.PeerFloodError:
                await _io(
                    _result,
                    self.directory,
                    self.uid,
                    rid,
                    "pending",
                    0,
                    "Ограничение Telegram. Доставка приостановлена; автоответ выключен.",
                    True,
                    0,
                    True,
                )
                return False
            except (errors.ServerError, OSError, asyncio.TimeoutError):
                attempt = r["attempts"] + 1
                await _io(
                    _result,
                    self.directory,
                    self.uid,
                    rid,
                    "pending",
                    now + min(600, 30 * 2 ** min(attempt, 4)),
                    "Зачёт сохранён; Telegram пока не подтвердил доставку.",
                    attempt >= 4,
                )
                return False
            except (ValueError, errors.RPCError):
                await _io(
                    _result,
                    self.directory,
                    self.uid,
                    rid,
                    "pending",
                    0,
                    "Доставка на "
                    + RECIPIENT
                    + " приостановлена. Проверь доступность и ID получателя, затем повтори в меню.",
                    True,
                )
                return False
            await _io(
                _result,
                self.directory,
                self.uid,
                rid,
                "sent",
                0,
                "Зачёт доставлен на " + RECIPIENT + ".",
            )
            return True

        async def guard(self, e, edited=False):
            try:
                await self.event(e, edited)
            except errors.FloodWaitError as ex:
                await self.pause(ex.seconds)
            except (sqlite3.Error, OSError, errors.RPCError, ValueError) as ex:
                LOG.warning("RubUP: update skipped (%s)", type(ex).__name__)

        async def new(self, e):
            await self.guard(e)

        async def edit(self, e):
            await self.guard(e, True)

        async def run(self):
            while True:
                self.wake.clear()
                try:
                    sent = await self.pump_once()
                except (sqlite3.Error, OSError, errors.RPCError, ValueError) as ex:
                    LOG.warning("RubUP: delivery paused (%s)", type(ex).__name__)
                    sent = False
                if sent:
                    await asyncio.sleep(1)
                    continue
                try:
                    await asyncio.wait_for(self.wake.wait(), timeout=30)
                except asyncio.TimeoutError:
                    pass

    def attach_engine(client, tg_id, directory):
        uid = int(tg_id)
        if not allowed(uid) or getattr(client, "_rubup_engine_v2", None) is not None:
            return
        runner = Engine(client, uid, directory)
        client.add_event_handler(runner.new, events.NewMessage(incoming=True))
        client.add_event_handler(runner.edit, events.MessageEdited(incoming=True))
        client._rubup_engine_v2 = runner
        runner.worker = client.loop.create_task(runner.run())
        client.disconnected.add_done_callback(lambda _: runner.worker.cancel())

    import logging
    from datetime import datetime, timezone
    from telegram import (
        InlineKeyboardButton as Button,
        InlineKeyboardMarkup as Keyboard,
    )
    from telegram.error import BadRequest
    from telegram.ext import (
        CallbackQueryHandler,
        CommandHandler,
        MessageHandler,
        filters,
    )

    HOME = "rup:home"
    LINK_STATE = "RUBUP_EDIT_LINK"
    TEXT_STATE = "RUBUP_EDIT_TEXT"
    MENU_LOG = logging.getLogger(__name__)

    def _b(label, data):
        return Button(label, callback_data=data)

    def _home_kb(s):
        return Keyboard(
            [
                [
                    _b(
                        "🟢 Автоответ: вкл" if s["reply_on"] else "⚪ Автоответ: выкл",
                        "rup:v2:reply:" + ("0" if s["reply_on"] else "1"),
                    )
                ],
                [_b("🔗 Рефссылка", "rup:link"), _b("✏️ Текст ответа", "rup:text")],
                [_b("👁 Предпросмотр", "rup:preview")],
                [
                    _b(
                        "🔔 Оповещения: вкл"
                        if s["notify_on"]
                        else "🔕 Оповещения: выкл",
                        "rup:v2:notify:" + ("0" if s["notify_on"] else "1"),
                    )
                ],
                [_b("📨 Зачёты и доставка", "rup:receipts")],
                [_b("‹ Главное меню", "back_main")],
            ]
        )

    def _back_kb():
        return Keyboard([[_b("‹ К настройкам", HOME)]])

    def _example_kb(showing_credit):
        label, data = (
            ("💬 Показать автоответ", "rup:preview")
            if showing_credit
            else ("🔔 Пример зачёта", "rup:example")
        )
        return Keyboard([[_b(label, data)], [_b("‹ К настройкам", HOME)]])

    def _label(update):
        user = update.effective_user
        return ("@" + user.username) if user.username else ("ID " + str(user.id))

    def _private_authorized(update, authorized):
        chat, who = update.effective_chat, update.effective_user
        return bool(
            chat
            and who
            and chat.type == "private"
            and chat.id == who.id
            and authorized(str(who.id))
        )

    async def _page(update, text, keyboard):
        msg = update.effective_message
        if msg is None:
            return
        kwargs = dict(
            reply_markup=keyboard, parse_mode=None, disable_web_page_preview=True
        )
        # Главное меню в этом проекте может быть фотографией с подписью.
        # Не пытаемся заменить фотографию текстом: показываем новый пузырь сообщения.
        if update.callback_query and msg.text:
            try:
                await msg.edit_text(text, **kwargs)
                return
            except BadRequest as exc:
                if "message is not modified" in str(exc).lower():
                    return
        await msg.reply_text(text, **kwargs)

    async def _home(update, cfg, note=""):
        uid = update.effective_user.id
        text = (
            "🎁 RubUP · Настройки\n\n"
            f"Аккаунт: {_label(update)} · ID {uid}\n"
            f"Рефссылка: {'сохранена' if cfg['link'] else 'не задана'}\n"
            "Автоответ: любое новое входящее ЛС от человека с Premium. Без ключевых слов; один раз на собеседника.\n"
            f"Оповещения: только «Друг засчитан» от @rubup → {RECIPIENT}.\n\n"
            "Переключатели ниже управляют реальной отправкой с этого аккаунта. "
        )
        if not allowed(uid):
            text += f"\n\nДля включения добавь свой ID {uid} в RUBUP_ACCOUNT_IDS на хостинге и перезапусти бота."
        if cfg["pending"]:
            text += f"\nЗачётов в очереди: {cfg['pending']}."
        await _page(update, text + ("\n\n" + note if note else ""), _home_kb(cfg))
        return "MENU"

    async def _run(update, context, directory, authorized, data, value=None):
        if not _private_authorized(update, authorized):
            await _page(
                update,
                "Настройки доступны только владельцу авторизованного аккаунта в личном чате с ботом.",
                None,
            )
            return "MENU"
        uid = update.effective_user.id
        try:
            if data in ("rup:save_link", "rup:save_text"):
                key = "link" if data == "rup:save_link" else "body"
                try:
                    cfg = await settings(directory, uid, key, value or "")
                except ValueError as err:
                    await _page(
                        update,
                        str(err)
                        + "\n\nПришли исправленный вариант или вернись к настройкам.",
                        _back_kb(),
                    )
                    return LINK_STATE if key == "link" else TEXT_STATE
                return await _home(
                    update,
                    cfg,
                    "✓ Ссылка сохранена." if key == "link" else "✓ Текст сохранён.",
                )

            if data in ("rup:reply:0", "rup:reply:1", "rup:notify:0", "rup:notify:1"):
                return await _home(
                    update,
                    await settings(directory, uid),
                    "Это кнопка старого меню. Для реальной отправки используй новые переключатели ниже.",
                )
            if data in (
                "rup:v2:reply:0",
                "rup:v2:reply:1",
                "rup:v2:notify:0",
                "rup:v2:notify:1",
            ):
                _, _, key, setting = data.split(":")
                try:
                    cfg = await settings(
                        directory,
                        uid,
                        "reply_on" if key == "reply" else "notify_on",
                        setting == "1",
                    )
                    return await _home(update, cfg, "✓ Настройка применена.")
                except ValueError as err:
                    return await _home(update, await settings(directory, uid), str(err))

            if data == "rup:retry":
                try:
                    await settings(directory, uid, "retry", True)
                except ValueError as err:
                    return await _home(update, await settings(directory, uid), str(err))
            cfg = await settings(directory, uid)
            if data in ("rup:receipts", "rup:retry"):
                state = {
                    "pending": "ожидает",
                    "busy": "отправляется",
                    "sent": "доставлено",
                    "cancelled": "отменено",
                }.get(cfg["delivery"], "—")
                text = (
                    f"📨 Зачёты · {_label(update)}\n\n"
                    + (cfg["latest"] or "Пока нет подтверждений от RubUP.")
                    + f"\n\nДоставка последнего зачёта: {state}\nВ очереди: {cfg['pending']}"
                )
                if cfg["hold"]:
                    text += "\nДоставка приостановлена."
                if cfg["pause_until"] > datetime.now(timezone.utc).timestamp():
                    text += "\nПауза Telegram до " + datetime.fromtimestamp(
                        cfg["pause_until"], timezone.utc
                    ).strftime("%d.%m %H:%M UTC")
                if cfg["note"]:
                    text += "\n" + cfg["note"]
                if data == "rup:retry":
                    text += (
                        "\nЗапрошена повторная доставка. Пауза Telegram не снимается."
                    )
                rows = [[_b("↻ Обновить", "rup:receipts")]]
                if cfg["hold"] and cfg["pending"] and cfg["notify_on"]:
                    rows.append([_b("Повторить доставку зачётов", "rup:retry")])
                rows.append([_b("‹ К настройкам", HOME)])
                await _page(update, text, Keyboard(rows))
                return "MENU"
            if data == "rup:link":
                current = cfg["link"] or "ещё не задана"
                await _page(
                    update,
                    "🔗 Рефссылка RubUP\n\nТекущая: "
                    + current
                    + "\n\nПришли персональную ссылку из RubUP одним сообщением. Подойдут ссылки бота и мини-приложения на t.me/rubup с параметром start или startapp. Обычный адрес @rubup не подойдёт.",
                    _back_kb(),
                )
                return LINK_STATE
            if data == "rup:text":
                await _page(
                    update,
                    "✏️ Текст ответа\n\nСейчас:\n"
                    + cfg["body"]
                    + "\n\nПришли новый текст одним сообщением. Оставь одну метку (ссылка), до 1000 знаков. Кнопка назад отменяет редактирование.",
                    _back_kb(),
                )
                return TEXT_STATE
            if data == "rup:preview":
                body = cfg["body"].replace(MARKER, cfg["link"] or MARKER)
                footer = (
                    "Только предпросмотр. Ничего не отправлено."
                    if cfg["link"]
                    else "Рефссылка пока не задана. Вместо метки будет твоя ссылка."
                )
                await _page(
                    update,
                    "👁 Предпросмотр ответа\n\n" + body + "\n\n" + footer,
                    _example_kb(False),
                )
                return "MENU"
            if data == "rup:example":
                await _page(
                    update,
                    f"🔔 Пример зачёта\n\nОт: {_label(update)}\nКому: {RECIPIENT}\n\n"
                    "✅ RubUP · Друг засчитан: loonix40\n🎁 Ice Cream #282861 — 1 из 3\n\n"
                    "Образец по скриншоту, не реальное событие. Ничего не отправлено.",
                    _example_kb(True),
                )
                return "MENU"
            return await _home(update, cfg)
        except (OSError, sqlite3.Error):
            MENU_LOG.warning(
                "RubUP: не удалось прочитать или сохранить настройки", exc_info=False
            )
            await _page(
                update,
                "Не удалось открыть настройки. Проверь доступ на запись к папке данных и попробуй снова.",
                _back_kb(),
            )
            return "MENU"

    async def on_button(update, context, directory, authorized):
        # menu_router основного бота уже вызвал query.answer().
        return await _run(
            update, context, directory, authorized, update.callback_query.data
        )

    def edit_states(menu_router, directory, authorized):
        """Регистрируется один раз в каждой карте состояний ConversationHandler."""

        async def link(update, context):
            return await _run(
                update,
                context,
                directory,
                authorized,
                "rup:save_link",
                update.effective_message.text,
            )

        async def text(update, context):
            return await _run(
                update,
                context,
                directory,
                authorized,
                "rup:save_text",
                update.effective_message.text,
            )

        async def cancel(update, context):
            return await _run(update, context, directory, authorized, HOME)

        def handlers(save):
            return [
                CallbackQueryHandler(menu_router),
                CommandHandler("cancel", cancel),
                MessageHandler(filters.TEXT & ~filters.COMMAND, save),
            ]

        return {LINK_STATE: handlers(link), TEXT_STATE: handlers(text)}

    return attach_engine, on_button, edit_states


RUBUP_ATTACH, RUBUP_BUTTON, RUBUP_STATES = _rubup_inline_parts_v2(
    _RUBUP_LOCAL_ACCOUNT_IDS
)


_PRETTY_PARTS = [
    "dark",
    "light",
    "neo",
    "pro",
    "max",
    "ultra",
    "super",
    "hyper",
    "fire",
    "ice",
    "star",
    "moon",
    "sun",
    "sky",
    "void",
    "zero",
    "fast",
    "cool",
    "hot",
    "real",
    "true",
    "pure",
    "wild",
    "free",
    "night",
    "day",
    "black",
    "white",
    "red",
    "blue",
    "gold",
    "neon",
    "flash",
    "boost",
    "turbo",
    "mega",
    "epic",
    "omega",
    "alpha",
    "beta",
    "cyber",
    "ghost",
    "storm",
    "blade",
    "nova",
    "pulse",
    "sonic",
    "apex",
]


def _unp_gen(length: int, digits: bool) -> str:
    chars = _string.ascii_lowercase + (_string.digits if digits else "")
    first = _random.choice(_string.ascii_lowercase)
    rest = "".join(_random.choices(chars, k=length - 1))
    return first + rest


def _unp_gen_pretty() -> str:
    a = _random.choice(_PRETTY_PARTS)
    b = _random.choice(_PRETTY_PARTS)
    while b == a:
        b = _random.choice(_PRETTY_PARTS)
    num = str(_random.randint(0, 99)) if _random.random() > 0.5 else ""
    return f"{a}_{b}{num}"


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


def _unp_menu_kb(cfg: dict, tg_id: str = "") -> KB:
    mode = cfg.get("mode", "random")
    is_pro = _unp_is_pro(tg_id) if tg_id else False
    pretty_label = (
        "✨ Красивые (Pro)"
        if not is_pro
        else ("✨ Красивые ✅" if mode == "pretty" else "✨ Красивые")
    )
    rows = []
    if mode == "random":
        digits_label = "🔢 Цифры: ✅" if cfg.get("digits", True) else "🔢 Цифры: ❌"
        rows.append(
            [
                B("➖", callback_data="unp_len_minus"),
                B(f"📏 {cfg.get('length', 8)}", callback_data="unp_noop"),
                B("➕", callback_data="unp_len_plus"),
            ]
        )
        rows.append([B(digits_label, callback_data="unp_digits")])
    rows.append(
        [
            B("➖", callback_data="unp_count_minus"),
            B(f"📦 {cfg.get('count', 5)} шт.", callback_data="unp_noop"),
            B("➕", callback_data="unp_count_plus"),
        ]
    )
    rows.append(
        [
            B(
                "🎲 Случайные ✅" if mode == "random" else "🎲 Случайные",
                callback_data="unp_mode_random",
            ),
            B(pretty_label, callback_data="unp_mode_pretty"),
        ]
    )
    rows.append(
        [
            B("🔍 Генерировать", callback_data="unp_generate"),
            B("ℹ️ Инфо", callback_data="unp_info"),
        ]
    )
    rows.append([B("◀️ Назад в меню", callback_data="back_main")])
    return KB(rows)


def _unp_result_kb(sess: dict) -> KB:
    has_prev = sess.get("current_idx", 0) > 0
    nav = []
    if has_prev:
        nav.append(B("◀️ Вернуться", callback_data="unp_prev"))
    nav.append(B("▶️ Вперёд", callback_data="unp_next"))
    return KB(
        [
            nav,
            [
                B("⚙️ Настройки", callback_data="unp_settings"),
                B("◀️ В меню", callback_data="back_main"),
            ],
        ]
    )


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


# Старые изображения меню и профильные данные остаются в тех же файлах.
IMAGE_KEYS = ("auth", "modules", "sonya_sad", "menu")


async def illustrated(update, text, kb, key):
    if key not in IMAGE_KEYS:
        return await page(update, text, kb)
    msg = update.effective_message
    if msg is None:
        return
    ids = read_dict(DATA_DIR / "photo_ids.json")
    fid = ids.get(key)
    p = DATA_DIR / "images" / (key + ".jpg")
    if isinstance(fid, str) and fid:
        try:
            if update.callback_query and msg.photo:
                await msg.edit_media(
                    InputMediaPhoto(media=fid, caption=text, parse_mode=None),
                    reply_markup=kb,
                )
            else:
                await msg.reply_photo(
                    photo=fid, caption=text, reply_markup=kb, parse_mode=None
                )
            return
        except BadRequest as e:
            if "message is not modified" in str(e).lower():
                return
    if p.is_file() and not p.is_symlink() and p.stat().st_size <= 9 * 1024 * 1024:
        try:
            with p.open("rb") as f:
                sent = await msg.reply_photo(
                    photo=f, caption=text, reply_markup=kb, parse_mode=None
                )
            if sent.photo:
                ids[key] = sent.photo[-1].file_id
                save_dict(DATA_DIR / "photo_ids.json", ids)
            return
        except BadRequest:
            pass
    return await page(update, text, kb)


async def set_images(update, context):
    if not private_owner(update) or not admin(update.effective_user.id):
        return ConversationHandler.END
    context.user_data["image_idx"] = 0
    await page(update, "Пришли фото для экрана входа. /cancel — выход.")
    return "SET_IMAGES"


async def receive_image(update, context):
    if not private_owner(update) or not admin(update.effective_user.id):
        return ConversationHandler.END
    idx = context.user_data.get("image_idx")
    photos = update.effective_message.photo
    if type(idx) is not int or not 0 <= idx < len(IMAGE_KEYS):
        return await home(update, context)
    if not photos:
        await page(update, "Нужно фото (не документ), или /cancel.")
        return "SET_IMAGES"
    p = DATA_DIR / "photo_ids.json"
    ids = read_dict(p)
    ids[IMAGE_KEYS[idx]] = photos[-1].file_id
    save_dict(p, ids)
    idx += 1
    if idx == len(IMAGE_KEYS):
        context.user_data.pop("image_idx", None)
        await page(update, "Все четыре картинки сохранены.", keys(back()))
        return MENU
    context.user_data["image_idx"] = idx
    await page(
        update,
        "Сохранено. Следующее фото: "
        + ("вход", "модули", "Соня", "главное меню")[idx]
        + ".",
    )
    return "SET_IMAGES"


async def admin_page(update, context):
    if not private_owner(update) or not admin(update.effective_user.id):
        await page(
            update,
            "Раздел доступен только владельцу, заданному в ADMIN_TG_ID.",
            keys(back()),
        )
        return MENU
    users = read_dict(USERS_FILE)
    refs = read_dict(DATA_DIR / "referrals.json")
    promos = read_dict(DATA_DIR / "promocodes.json")
    await page(
        update,
        f"👑 Панель владельца\n\nЗаписей аккаунтов: {len(users)}\nПроверенных подключений: {sum(POOL.active(k) for k in POOL.clients)}\nАрхив партнёрских записей: {len(refs)}\nЗаписей промокодов: {len(promos)}\n\n/addpromo pro 30 3 — выдать три одноразовых промокода на 30 дней.\n/setimages — обновить четыре изображения меню.",
        keys(back()),
    )
    return MENU


async def partner_page(update):
    uid = update.effective_user.id
    mir = read_dict(DATA_DIR / "mirrors.json").get(str(uid), {})
    refs = read_dict(DATA_DIR / "referrals.json")
    total = sum(
        isinstance(v, dict) and str(v.get("partner_id", "")) == str(uid)
        for v in refs.values()
    )
    label = str(mir.get("bot_username", "—"))[:40] if isinstance(mir, dict) else "—"
    await page(
        update,
        "🪞 Партнёрская программа · архив\n\nТвоё зеркало: "
        + label
        + f"\nПриглашено: {total}\n\nЭти записи не относятся к зачётам RubUP. Зеркала не запускаются, чужие токены в чате не принимаются.",
        keys(back("‹ Другое", "u_other")),
    )


async def so2_page(update):
    uid = update.effective_user.id
    p = DATA_DIR / "so2_users.json"
    if not p.exists():
        p = DATA_DIR / "so2_accounts.json"
    row = read_dict(p).get(str(uid), {})
    row = row if isinstance(row, dict) else {}
    await page(
        update,
        "🎮 Standoff 2 · мой профиль\n\nID игрока: "
        + str(row.get("so2_id", "не указан"))[:25]
        + "\nНик: "
        + str(row.get("nick", "—"))[:64]
        + "\nGold: "
        + str(row.get("gold", "—"))[:30]
        + "\nСведения локальные, не от сервера игры.",
        keys(
            [btn("✏️ Мой ID", "so2:id"), btn("✏️ Ник", "so2:nick")],
            [B("Открыть проверку в отдельном боте", url="https://t.me/so2checker_bot")],
            back("‹ Модули", "u_modules_menu"),
        ),
    )


def promo_add(plan, days, count):
    if (
        plan not in ("pro", "trial", "basic")
        or not 1 <= days <= 365
        or not 1 <= count <= 50
    ):
        raise ValueError("Неверные параметры.")
    p = DATA_DIR / "promocodes.json"
    db = read_dict(p)
    codes = []
    while len(codes) < count:
        code = secrets.token_hex(8).upper()
        if code in db:
            continue
        codes.append(code)
        db[code] = {"plan": plan, "days": days, "max_uses": 1, "used_by": []}
    save_dict(p, db)
    return codes


def redeem_legacy(uid, code):
    p = DATA_DIR / "promocodes.json"
    db = read_dict(p)
    key = code.strip().upper()
    rec = db.get(key)
    if not isinstance(rec, dict) or re.fullmatch(r"PRO-[A-Z0-9]{4}", key):
        return "Промокод не найден или был опубликован в старом исходнике."
    plan = rec.get("plan")
    days = rec.get("days")
    limit = rec.get("max_uses")
    used = rec.get("used_by", [])
    claims = rec.get("reserved_by", [])
    who = str(valid_id(uid))
    if (
        plan not in ("pro", "trial", "basic")
        or type(days) is not int
        or not 1 <= days <= 366
        or type(limit) is not int
        or limit < 1
        or not isinstance(used, list)
        or not isinstance(claims, list)
    ):
        return "Некорректная запись промокода."
    s = sub(uid)
    done = s.get("credited_promos", [])
    k = _promo_key(key)
    if not isinstance(done, list):
        raise ValueError("Повреждён журнал подписки.")
    if who in map(str, used):
        return "Этот промокод уже был использован."
    if who not in claims:
        if len(used) + len(claims) >= limit:
            return "Лимит использований исчерпан."
        if expiry(s) > time.time() and s.get("plan") == "pro" and plan != "pro":
            return "Этот промокод не заменяет действующую подписку Про."
        claims.append(who)
        rec["reserved_by"] = claims
        save_dict(p, db)
    if k not in done:
        s["plan"] = plan
        s["expires"] = max(time.time(), expiry(s)) + days * 86400
        s["credited_promos"] = done + [k]
        save_dict(wallet_path(uid), s)
    rec["reserved_by"] = [x for x in claims if x != who]
    rec["used_by"] = used + [who]
    save_dict(p, db)
    return f"✅ Подписка {plan} продлена на {days} дн."


async def names_page(update, context, d):
    uid = update.effective_user.id
    session = context.user_data.setdefault(
        "namegen",
        {
            "cfg": {"length": 8, "digits": True, "count": 5, "mode": "random"},
            "history": [],
            "current_idx": -1,
        },
    )
    cfg = session["cfg"]
    hist = session["history"]
    if cfg["mode"] == "pretty" and not _unp_is_pro(uid):
        cfg["mode"] = "random"
        hist.clear()
        session["current_idx"] = -1
    if d == "unp_info":
        await page(
            update,
            "Генератор составляет идеи локально. Длина 5–32, количество 1–20. Красивые сочетания доступны с Про. Доступность не проверяется: отсутствие публичного профиля не гарантирует, что имя можно занять.",
            keys(back("‹ Настройки", "unp_settings")),
        )
        return
    if d in ("unp_generate", "unp_next", "unp_prev"):
        idx = session["current_idx"]
        if (
            d == "unp_generate"
            or (d == "unp_next" and idx + 1 >= len(hist))
            or not hist
        ):
            batch = await _unp_generate(uid, cfg)
            hist.append(batch)
            hist[:] = hist[-15:]
            idx = len(hist) - 1
        elif d == "unp_prev":
            idx = max(0, idx - 1)
        else:
            idx = min(len(hist) - 1, idx + 1)
        session["current_idx"] = idx
        await page(
            update,
            "Идеи для юзернейма · "
            + str(idx + 1)
            + "/"
            + str(len(hist))
            + "\n\n"
            + "\n".join("@" + x for x in hist[idx]),
            _unp_result_kb(session),
        )
        return
    if d == "unp_mode_pretty" and not _unp_is_pro(uid):
        await page(
            update,
            "Красивые сочетания доступны с Про.",
            keys(back("‹ Настройки", "unp_settings")),
        )
        return
    if d in ("unp_len_minus", "unp_len_plus"):
        cfg["length"] = min(
            32, max(5, cfg["length"] + (1 if d.endswith("plus") else -1))
        )
    if d in ("unp_count_minus", "unp_count_plus"):
        cfg["count"] = min(20, max(1, cfg["count"] + (1 if d.endswith("plus") else -1)))
    if d == "unp_digits":
        cfg["digits"] = not cfg["digits"]
    if d in ("unp_mode_pretty", "unp_mode_random"):
        cfg["mode"] = d.rsplit("_", 1)[1]
    await page(update, _unp_menu_text(cfg, uid), _unp_menu_kb(cfg, uid))


def _unp_is_pro(tg_id):
    s = sub(tg_id)
    return s.get("plan") == "pro" and expiry(s) > time.time()


def btn(label, data):
    return B(label, callback_data=data)


def keys(*rows):
    return KB(list(rows))


def back(label="‹ Главное меню", where="back_main"):
    return [btn(label, where)]


def user_menu():
    return keys(
        [btn("👤 Профиль", "u_profile"), btn("💎 Подписка", "u_sub")],
        [btn("📦 Модули", "u_modules_menu"), btn("🤖 Соня (ИИ)", "u_sonya")],
        [btn("🎁 RubUP", "rup:home")],
        [btn("🔧 Другое", "u_other")],
        [
            btn("🔄 Обновить", "u_refresh"),
            btn("ℹ️ Инфо", "u_info"),
            btn("⏸ Стоп", "u_logout"),
        ],
    )


def guest_menu():
    return keys(
        [btn("🚀 Регистрация · свой аккаунт", "g_reg")],
        [btn("🔢 PIN-пад на моём ПК", "session:desktop")],
        [btn("🔑 Войти · моя сессия", "g_login")],
        [btn("ℹ️ Как подключить", "session:help")],
    )


async def page(update, text, kb=None):
    msg = update.effective_message
    if not msg:
        return
    params = dict(reply_markup=kb, parse_mode=None, disable_web_page_preview=True)
    if update.callback_query and msg.text:
        try:
            await msg.edit_text(text, **params)
            return
        except BadRequest as e:
            if "message is not modified" in str(e).lower():
                return
    # A media message cannot be converted to a text message with editMessageText.
    await msg.reply_text(text, **params)


async def member_ok(update, context):
    channel = os.environ.get("REQUIRED_CHANNEL", "@userbotcbet").strip()
    if (
        not channel
        or str(update.effective_user.id) == os.environ.get("ADMIN_TG_ID", "").strip()
    ):
        return True
    note = "Для доступа нужна подписка на канал " + channel + "."
    try:
        who = await context.bot.get_chat_member(
            int(channel) if channel.lstrip("-").isdigit() else channel,
            update.effective_user.id,
        )
        if who.status in ("creator", "administrator", "member") or (
            who.status == "restricted" and who.is_member
        ):
            return True
    except TelegramError as e:
        LOG.warning("Проверка канала: %s", type(e).__name__)
        note = f"Настроена обязательная подписка на {channel}, но бот не смог её проверить. Владельцу: проверь адрес канала и права бота в нём."
    rows = [[btn("✅ Проверить", "check_sub")]]
    if re.fullmatch(r"@[a-zA-Z0-9_]{4,32}", channel):
        rows.insert(0, [B("📢 Открыть канал", url="https://t.me/" + channel[1:])])
    await page(
        update,
        f"Панель юзербота · {VERSION}\nID {update.effective_user.id}\n\n{note}",
        keys(*rows),
    )
    return False


async def home(update, context, start_client=False):
    if not private_owner(update):
        return ConversationHandler.END
    uid = update.effective_user.id
    if not await member_ok(update, context):
        return MENU
    info = account_row(uid)
    r = load_pair(uid) if not POOL.active(uid) else None
    if r:
        await page(update, pair_notice(r), pair_kb(uid))
        return MENU
    if (
        start_client
        and not info.get("controller_paused")
        and info.get("authenticated") is True
    ):
        await POOL.ensure(uid)
    if POOL.active(uid):
        name = str(info.get("nick") or update.effective_user.first_name or uid)[:80]
        await illustrated(
            update,
            f"🏠 Главное меню · {VERSION}\n\n{name} · ID {uid}\n🟢 Юзербот подключён. Выбери раздел:",
            user_menu(),
            "menu",
        )
    else:
        if info.get("controller_paused"):
            reason = "Остановлен владельцем, файл сессии сохранён."
        elif info.get("authenticated") is not True:
            reason = (
                "Сессия не подключена. Нажми «Регистрация · свой аккаунт» — номер, "
                "API ID, API Hash и код вводятся прямо в чате."
            )
        else:
            reason = POOL.why(uid)
        await illustrated(
            update,
            f"👤 Панель юзербота · {VERSION}\nID {uid}\n\n{reason}\nКод входа и пароль 2FA сюда не отправляй.",
            guest_menu(),
            "auth",
        )
    return MENU


async def cmd_start(update, context):
    if not private_owner(update):
        return ConversationHandler.END
    context.user_data.clear()
    return await home(update, context, True)


def sub(uid):
    return read_dict(wallet_path(uid), {"plan": None, "expires": 0})


def expiry(s):
    n = s.get("expires")
    return float(n) if isinstance(n, (int, float)) and 0 < n < 32503680000 else 0


def stars_enabled():
    return os.environ.get("USERBOT_ENABLE_STARS", "") == "1"


def plus_days(s, days):
    s["plan"] = "pro"
    s["expires"] = max(expiry(s), time.time()) + days * 86400
    return s


def admin(uid):
    return os.environ.get("ADMIN_TG_ID", "").strip() == str(valid_id(uid))


async def show_sub(update):
    uid = update.effective_user.id
    s = sub(uid)
    ts = expiry(s)
    label = (
        {"trial": "Пробная", "pro": "Про", "basic": "Базовая"}.get(
            s.get("plan"), "Не активна"
        )
        if ts > time.time()
        else "Не активна"
    )
    suffix = (
        " · до " + datetime.fromtimestamp(ts, timezone.utc).strftime("%d.%m.%Y UTC")
        if ts > time.time()
        else ""
    )
    rows = []
    if stars_enabled():
        rows.append([btn("Про · 30 дней · 100 ⭐", "sub_buy_pro")])
    rows.extend([[btn("🎟 Ввести промокод", "u_entercode")], back()])
    await page(update, "💎 Подписка\n\n" + label + suffix, keys(*rows))


def credential_charge(uid, payload, currency, total):
    return payload == f"sub_pro_{valid_id(uid)}" and currency == "XTR" and total == 100


async def checkout(update, context):
    q = update.pre_checkout_query
    uid = q.from_user.id
    ok = (
        stars_enabled()
        and POOL.active(uid)
        and credential_charge(uid, q.invoice_payload, q.currency, q.total_amount)
    )
    if ok:
        await q.answer(ok=True)
    else:
        await q.answer(
            ok=False,
            error_message="Счёт устарел или не совпадает с подпиской. Оплата не принята.",
        )


def credit_purchase(uid, receipt):
    if not credential_charge(
        uid, receipt.invoice_payload, receipt.currency, receipt.total_amount
    ):
        return False
    charge = receipt.telegram_payment_charge_id
    if not isinstance(charge, str) or not charge:
        return False
    # Persist charge and entitlement together. One data-volume lock protects this controller instance.
    s = sub(uid)
    done = s.get("credited_payments", [])
    if not isinstance(done, list):
        raise ValueError("Некорректный журнал платежей.")
    if charge in done:
        return False
    plus_days(s, 30)
    s["credited_payments"] = done + [charge]
    save_dict(wallet_path(uid), s)
    return True


async def payment(update, context):
    if not private_owner(update):
        return
    if credit_purchase(
        update.effective_user.id, update.effective_message.successful_payment
    ):
        await refresh_optional(update.effective_user.id)
        await page(
            update,
            "✅ Оплата подтверждена. Подписка Про продлена на 30 дней.",
            keys(back()),
        )


def _promo_key(code):
    import hashlib

    return hashlib.sha256(code.strip().upper().encode("utf-8")).hexdigest()


async def addpromo(update, context):
    if not private_owner(update) or not admin(update.effective_user.id):
        return
    try:
        plan, days, count = context.args
        codes = promo_add(plan.lower(), int(days), int(count))
    except (TypeError, ValueError):
        await page(
            update,
            "Формат: /addpromo pro 30 3 (план, дни, количество одноразовых кодов).",
        )
        return
    await page(update, "Созданы одноразовые промокоды:\n" + "\n".join(codes))


SYS_DEFAULTS = {
    "autoreply": {"enabled": False, "mode": "all", "style": "normal"},
    "timenick": {"enabled": False, "nickname": "", "second": 0, "tz_offset": 3},
    "cryptobio": {
        "enabled": False,
        "coins": ["TON", "SOL", "USDT"],
        "interval": 5,
        "bio_text": "",
    },
}
SYS_TITLES = {
    "autoreply": "Обычный автоответчик",
    "timenick": "Ник по времени",
    "cryptobio": "CryptoBio",
}


def system_entitled(uid, name):
    if name not in ROOT_MODULES:
        return False
    s = sub(uid)
    plan = s.get("plan")
    if expiry(s) <= time.time():
        return False
    if plan == "pro":
        return True
    chosen = s.get("chosen_sys", [])
    if plan not in ("trial", "basic") or not isinstance(chosen, list):
        return False
    return name in [n for n in chosen if n in ROOT_MODULES][:1]


def system_available(name):
    enabled = {
        x.strip()
        for x in os.environ.get(
            "USERBOT_SYSTEM_MODULES", "autoreply,timenick,cryptobio"
        ).split(",")
    }
    if name not in ROOT_MODULES or name not in enabled:
        return False
    p = BASE_DIR / (name + ".py")
    if p.is_file() and not p.is_symlink():
        return True
    p = DATA_DIR / (name + ".py")
    return (
        name
        in {
            x.strip()
            for x in os.environ.get("USERBOT_TRUST_DATA_MODULES", "").split(",")
        }
        and p.is_file()
        and not p.is_symlink()
    )


async def refresh_optional(uid):
    if not POOL.active(uid):
        return
    installed = set(POOL.extras.get(uid, {}))
    wanted = {
        n for n in ROOT_MODULES if system_entitled(uid, n) and system_available(n)
    }
    if wanted != installed:
        await POOL.stop_one(uid)
        await POOL.ensure(uid)


def syscfg(name, uid):
    result = SYS_DEFAULTS[name].copy()
    result.update(read_dict(sys_cfg_path(name, uid)))
    return result


async def reload_optional(uid, name, cfg):
    client = POOL.clients.get(uid)
    mod = POOL.extras.get(uid, {}).get(name)
    if not client or not mod:
        raise ValueError("Модуль не установлен владельцем на хостинге.")
    # One tracked long-lived task per system module. No user-provided module names or callables.
    if not hasattr(client, "_controller_extra_tasks"):
        client._controller_extra_tasks = {}
    tasks = client._controller_extra_tasks
    old = tasks.pop(name, None)
    if old:
        old.cancel()
        await asyncio.gather(old, return_exceptions=True)
    if name == "timenick":
        off = getattr(client, "_timenick_stop", None)
        on = getattr(client, "_timenick_start", None)
        args = (str(uid),)
    elif name == "cryptobio":
        off = getattr(mod, "stop_loop", None)
        on = getattr(mod, "start_loop", None)
        args = (client, str(uid))
    else:
        return
    if callable(off):
        result = off(str(uid))
        if inspect.isawaitable(result):
            await asyncio.wait_for(result, timeout=8)
    if cfg.get("enabled") and callable(on):
        result = on(*args)
        if inspect.isawaitable(result):
            task = asyncio.ensure_future(result)
            tasks[name] = task

            def finished(t):
                if not t.cancelled() and t.exception() is not None:
                    LOG.warning(
                        "Дополнение завершено: %s", type(t.exception()).__name__
                    )

            task.add_done_callback(finished)


async def module_screen(update, name=None):
    uid = update.effective_user.id
    if not name:
        rows = [
            [
                btn(
                    SYS_TITLES[n]
                    + (
                        " · подключён"
                        if n in POOL.extras.get(uid, {})
                        else " · нет файла/доступа"
                    ),
                    "mod:" + n,
                )
            ]
            for n in sorted(ROOT_MODULES)
        ]
        rows.extend(
            [
                [btn("🎁 RubUP", "rup:home"), btn("🎲 Юзернеймы", "u_unparser")],
                [btn("🎮 Standoff 2", "u_so2")],
                back(),
            ]
        )
        await illustrated(
            update,
            "📦 Модули\n\nRubUP встроен. Остальные системные модули подключает владелец из каталога проекта. Python-файлы из чата не запускаются.",
            keys(*rows),
            "modules",
        )
        return
    if name not in ROOT_MODULES:
        return
    if system_available(name) and not system_entitled(uid, name):
        s = sub(uid)
        chosen = s.get("chosen_sys", [])
        rows = []
        if (
            s.get("plan") in ("trial", "basic")
            and expiry(s) > time.time()
            and isinstance(chosen, list)
            and not any(x in ROOT_MODULES for x in chosen)
        ):
            rows.append([btn("Выбрать модуль для моей подписки", "choose:" + name)])
        rows.extend([[btn("💎 Подписка", "u_sub")], back("‹ Модули", "u_modules_menu")])
        await page(
            update,
            "Пробная подписка позволяет выбрать один системный модуль; Про открывает все установленные модули. На RubUP этот выбор не влияет.",
            keys(*rows),
        )
        return
    if name not in POOL.extras.get(uid, {}):
        await page(
            update,
            SYS_TITLES[name]
            + " не подключён. Проверь файл в каталоге проекта и USERBOT_SYSTEM_MODULES. Для старого файла в data требуется разрешение USERBOT_TRUST_DATA_MODULES. Настройки не удаляются.",
            keys(back("‹ Модули", "u_modules_menu")),
        )
        return
    cfg = syscfg(name, uid)
    on = bool(cfg["enabled"])
    rows = [
        [btn("⏹ Выключить" if on else "▶️ Включить", f"mod:{name}:set:{0 if on else 1}")]
    ]
    more = ""
    if name == "autoreply":
        more = f"Режим: {cfg['mode']} · стиль: {cfg['style']}\nНе включай два автоответчика на один чат."
        rows += [
            [
                btn("Сменить режим", f"mod:{name}:mode"),
                btn("Сменить стиль", f"mod:{name}:style"),
            ]
        ]
    elif name == "timenick":
        more = f"Имя: {str(cfg['nickname'])[:64]} · UTC{cfg['tz_offset']} · секунда {cfg['second']}"
        rows += [
            [
                btn("Имя", "mod:timenick:nickname"),
                btn("UTC", "mod:timenick:tz_offset"),
                btn("Секунда", "mod:timenick:second"),
            ]
        ]
    else:
        more = f"Текст: {str(cfg['bio_text'])[:70]}\nМонеты: {', '.join(str(x) for x in cfg['coins'])}\nИнтервал: {cfg['interval']} мин."
        rows += [
            [
                btn("Текст bio", "mod:cryptobio:bio_text"),
                btn("Интервал", "mod:cryptobio:interval"),
            ],
            [btn(x, "mod:cryptobio:coin:" + x) for x in ("TON", "SOL", "USDT")],
        ]
    rows.append(back("‹ Модули", "u_modules_menu"))
    await page(
        update,
        SYS_TITLES[name] + " · " + ("включён" if on else "выключен") + "\n" + more,
        keys(*rows),
    )


async def editor(update, context):
    if not private_owner(update) or not is_user_authorized(update.effective_user.id):
        return await home(update, context)
    uid = update.effective_user.id
    msg = update.effective_message
    text = (msg.text or "").strip()
    field = context.user_data.get("edit")
    if field == "promo":
        if len(text) > 100:
            await page(update, "Слишком длинный промокод.", keys(back()))
            return "TEXT_EDIT"
        context.user_data.pop("edit", None)
        result = redeem_legacy(uid, text)
        if result.startswith("✅"):
            await refresh_optional(uid)
        await page(update, result, keys(back()))
        return MENU
    if field in ("so2_id", "so2_nick"):
        if (field == "so2_id" and not re.fullmatch(r"[0-9]{1,20}", text)) or (
            field == "so2_nick" and not 1 <= len(text) <= 50
        ):
            await page(
                update,
                "Нужен числовой ID игры или ник до 50 символов.",
                keys(back("‹ Профиль игры", "u_so2")),
            )
            return "TEXT_EDIT"
        p = DATA_DIR / "so2_users.json"
        db = read_dict(p) if p.exists() else read_dict(DATA_DIR / "so2_accounts.json")
        row = db.get(str(uid), {})
        row = row if isinstance(row, dict) else {}
        row["so2_id" if field == "so2_id" else "nick"] = text
        db[str(uid)] = row
        save_dict(p, db)
        context.user_data.pop("edit", None)
        await so2_page(update)
        return MENU
    if field == "nickname":
        if not 1 <= len(text) <= 50:
            await page(update, "От 1 до 50 символов.", keys(back()))
            return "TEXT_EDIT"
        all_users = read_dict(USERS_FILE)
        entry = all_users.get(str(uid), {})
        entry["nick"] = text
        all_users[str(uid)] = entry
        save_dict(USERS_FILE, all_users)
        context.user_data.pop("edit", None)
        return await home(update, context)
    if (
        not isinstance(field, tuple)
        or len(field) != 2
        or field[0] not in POOL.extras.get(uid, {})
    ):
        return await home(update, context)
    n, key = field
    cfg = syscfg(n, uid)
    choices = {
        ("timenick", "second"): (0, 59),
        ("timenick", "tz_offset"): (-12, 14),
        ("cryptobio", "interval"): (1, 60),
    }
    if (n, key) in choices:
        lower, upper = choices[n, key]
        if not re.fullmatch(r"-?\d{1,3}", text) or not lower <= int(text) <= upper:
            await page(
                update,
                f"Нужно целое число от {lower} до {upper}.",
                keys(back("‹ Назад", "mod:" + n)),
            )
            return "TEXT_EDIT"
        cfg[key] = int(text)
    elif (n, key) in {("timenick", "nickname"), ("cryptobio", "bio_text")}:
        if not 1 <= len(text) <= 60:
            await page(
                update, "От 1 до 60 символов.", keys(back("‹ Назад", "mod:" + n))
            )
            return "TEXT_EDIT"
        cfg[key] = text
    else:
        return await home(update, context)
    context.user_data.pop("edit", None)
    save_dict(sys_cfg_path(n, uid), cfg)
    if cfg["enabled"]:
        await reload_optional(uid, n, cfg)
    await module_screen(update, n)
    return MENU


async def menu_router(update, context):
    q = update.callback_query
    try:
        await q.answer()
    except BadRequest as e:
        if not any(
            x in str(e).lower()
            for x in ("too old", "query id is invalid", "timeout expired")
        ):
            raise
    if not private_owner(update):
        return ConversationHandler.END
    uid = update.effective_user.id
    d = q.data
    if not isinstance(d, str):
        return await home(update, context)
    if d in ("check_sub", "back_main"):
        context.user_data.pop("edit", None)
        context.user_data.pop("owner_link_label", None)
        return await home(update, context, d == "check_sub")
    if d in ("g_admin", "back_admin", "a_users", "a_promos", "a_referrals"):
        return await admin_page(update, context)
    if d == "session:desktop":
        context.user_data.pop("owner_link_label", None)
        if not await member_ok(update, context):
            return MENU
        pending = load_pair(uid)
        if pending:
            await page(
                update,
                "На сервере уже начат вход. Заверши его или отмени до запуска отдельного мастера.\n\n"
                + pair_notice(pending),
                pair_kb(uid),
            )
            return MENU
        await page(
            update,
            f"🔢 PIN-пад на личном ПК · ID {uid}\n\nСкачай этот же main.py на свой компьютер. Нужен Python 3.11 с Tkinter. Если библиотеки не установлены, один раз выполни на ПК:\npython -m pip install Telethon==1.36.0 python-telegram-bot==20.8\n\nЗатем в папке с main.py:\npython main.py --login-window --owner-id {uid}\n\nВ окне введи ник, свой международный номер и API приложения. Мастер покажет способ доставки Telegram. Цифры — кнопками в окне, слово/фраза и 2FA — с клавиатуры. В этот чат ничего подтверждающего не отправляй. Нажатие этой кнопки само по себе код не запрашивает.\n\nСессия появится на ПК, не на BotHost. Для переноса понадобится закрытый доступ к постоянному data хостинга. Если его нет, используй «Регистрация» с секретами на самом хостинге.",
            guest_menu(),
        )
        return MENU
    if d == "session:help":
        await page(
            update,
            f"🔑 Свой аккаунт · ID {uid}\n\nУже есть сессия — нажми «Войти». Новая привязка — «Регистрация» из того аккаунта, который подключаешь. Для входа не нужен список RubUP. Для запросов Telegram нужна пара TG_API_ID и TG_API_HASH на сервере. Бот покажет куда Telegram направил код. Ввод секрета — только в панели своего сервера; терминал не обязателен. Для цифровой клавиатуры выбери «PIN-пад на моём ПК»; этот режим не запускается в Telegram или на BotHost.",
            guest_menu(),
        )
        return MENU
    if d == "g_reg":
        return await chat_start(update, context)
    if d.startswith("pin_"):
        return await chat_pinpad(update, context)
    if d.startswith("authc") or d.startswith("auth:"):
        try:
            if d in ("authc:start", "authc_continue"):
                return await chat_continue(update, context)
            if d == "authc:resend":
                return await chat_resend(update, context)
            if d == "authc:cancel":
                return await chat_cancel_action(update, context)
            active = load_pair(uid)
            if not active:
                raise LinkProblem(
                    "Активной попытки больше нет. Новый код не запрашивался."
                )
            expected = ":" + active["tag"] + ":" + active["phase"]
            if d not in ("auth:cancel" + expected, "auth:continue" + expected):
                await page(
                    update,
                    "Это кнопка другой попытки. Ничего не отправлено.\n\n"
                    + pair_notice(active),
                    pair_kb(uid),
                )
                return MENU
            if d.startswith("auth:cancel:"):
                async with POOL.locks.setdefault(uid, asyncio.Lock()):
                    purge_candidate(uid)
                await page(
                    update,
                    "Попытка отменена. Прежняя сессия не удалена. Удали временные TG_LOGIN_* из настроек хостинга.",
                    guest_menu(),
                )
                return MENU
            if not await member_ok(update, context):
                return MENU
            message, pending = await complete_pair(uid)
            await page(update, message, pair_kb(uid) if pending else keys(back()))
            return MENU
        except (
            LinkProblem,
            errors.RPCError,
            OSError,
            sqlite3.Error,
            RuntimeError,
            ValueError,
        ) as e:
            await page(
                update,
                cli_explanation(e),
                pair_kb(uid) if load_pair(uid) else guest_menu(),
            )
            return MENU
    if d in ("session:start", "u_refresh", "g_login"):
        if load_pair(uid):
            return await home(update, context)
        if not await member_ok(update, context):
            return MENU
        ok = await POOL.ensure(uid, resume=True)
        if ok:
            users = read_dict(USERS_FILE)
            r = users.get(str(uid), {})
            if isinstance(r, dict) and r.get("controller_paused"):
                r["controller_paused"] = False
                save_dict(USERS_FILE, users)
        return await home(update, context)
    if not is_user_authorized(uid):
        return await home(update, context)
    if d.startswith("rup:"):
        return await RUBUP_BUTTON(update, context, DATA_DIR, is_user_authorized)
    if d == "u_profile":
        row = account_row(uid)
        await page(
            update,
            f"👤 Профиль\nID: {uid}\nИмя в панели: {str(row.get('nick') or update.effective_user.first_name or uid)[:80]}\nСессия: проверена по Telegram ID.",
            keys([btn("✏️ Имя в панели", "profile:name")], back()),
        )
    elif d == "profile:name":
        context.user_data["edit"] = "nickname"
        await page(update, "Введи имя для панели (до 50 символов).", keys(back()))
        return "TEXT_EDIT"
    elif d in ("u_modules_menu", "u_modules", "u_sysmods"):
        await module_screen(update)
    elif d.startswith("choose:"):
        name = d.partition(":")[2]
        s = sub(uid)
        chosen = s.get("chosen_sys", [])
        if (
            system_available(name)
            and s.get("plan") in ("trial", "basic")
            and expiry(s) > time.time()
            and isinstance(chosen, list)
            and not any(x in ROOT_MODULES for x in chosen)
        ):
            s["chosen_sys"] = [name]
            save_dict(wallet_path(uid), s)
            await refresh_optional(uid)
        await module_screen(update, name)
    elif d.startswith("mod:"):
        parts = d.split(":")
        n = parts[1] if len(parts) > 1 else ""
        if n not in ROOT_MODULES:
            return await home(update, context)
        if len(parts) > 2 and not system_entitled(uid, n):
            await module_screen(update, n)
            return MENU
        if len(parts) > 2 and n in POOL.extras.get(uid, {}):
            cfg = syscfg(n, uid)
            op = parts[2]
            if op == "set" and len(parts) == 4 and parts[3] in ("0", "1"):
                if n == "timenick" and parts[3] == "1" and not cfg["nickname"]:
                    await page(
                        update, "Сначала задай имя.", keys(back("‹ Назад", "mod:" + n))
                    )
                    return MENU
                cfg["enabled"] = parts[3] == "1"
            elif n == "autoreply" and op in ("mode", "style"):
                vals = (
                    ["all", "contacts", "non_contacts"]
                    if op == "mode"
                    else ["normal", "official", "bold"]
                )
                old = cfg.get(op)
                cfg[op] = (
                    vals[(vals.index(old) + 1) % len(vals)] if old in vals else vals[0]
                )
            elif (
                n == "cryptobio"
                and op == "coin"
                and len(parts) == 4
                and parts[3] in ("TON", "SOL", "USDT")
            ):
                coins = list(cfg["coins"])
                c = parts[3]
                cfg["coins"] = (
                    [x for x in coins if x != c] if c in coins else coins + [c]
                )
            elif (n, op) in {
                ("timenick", "nickname"),
                ("timenick", "tz_offset"),
                ("timenick", "second"),
                ("cryptobio", "bio_text"),
                ("cryptobio", "interval"),
            }:
                context.user_data["edit"] = (n, op)
                await page(
                    update,
                    "Пришли новое значение одним сообщением.",
                    keys(back("‹ Назад", "mod:" + n)),
                )
                return "TEXT_EDIT"
            else:
                await module_screen(update, n)
                return MENU
            save_dict(sys_cfg_path(n, uid), cfg)
            await reload_optional(uid, n, cfg)
        await module_screen(update, n)
    elif d == "u_unparser" or d.startswith("unp_"):
        await names_page(update, context, d)
    elif d == "u_sub":
        await show_sub(update)
    elif d == "sub_buy_pro":
        if not stars_enabled():
            await show_sub(update)
            return MENU
        await context.bot.send_invoice(
            chat_id=uid,
            title="Про · UserBot",
            description="Подписка Про на 30 дней",
            payload=f"sub_pro_{uid}",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice("Про · 30 дней", 100)],
        )
    elif d == "u_entercode":
        context.user_data["edit"] = "promo"
        await page(
            update,
            "Введи промокод администратора. Это не код входа в Telegram.",
            keys(back()),
        )
        return "TEXT_EDIT"
    elif d == "u_sonya":
        await illustrated(
            update, "🤖 Соня сейчас не на связи.", keys(back()), "sonya_sad"
        )
    elif d in ("u_so2", "u_so2_enter", "so2_myprofile"):
        await so2_page(update)
    elif d in ("so2:id", "so2:nick"):
        context.user_data["edit"] = "so2_id" if d.endswith(":id") else "so2_nick"
        await page(
            update,
            "Введи свой ID игры (только цифры)."
            if d.endswith(":id")
            else "Введи свой игровой ник.",
            keys(back("‹ Назад", "u_so2")),
        )
        return "TEXT_EDIT"
    elif d in ("u_partner", "partner_stats"):
        await partner_page(update)
    elif d == "u_info":
        await page(
            update,
            f"UserBot | Ru · сборка {VERSION}\nTelethon 1.36 · RubUP встроен, настройки раздельно по ID. Данные хранятся на твоём сервере. /admin — раздел владельца.",
            keys(back()),
        )
    elif d == "u_other":
        await page(
            update,
            "🔧 Другое",
            keys(
                [btn("🪞 Партнёры · архив", "u_partner")],
                [btn("🎲 Юзернеймы", "u_unparser"), btn("🎟 Промокод", "u_entercode")],
                back(),
            ),
        )
    elif d == "u_logout":
        await page(
            update,
            "Остановить юзербот? Сессия и настройки останутся на диске.",
            keys([btn("Да, остановить", "session:pause")], back()),
        )
    elif d == "session:pause":
        users = read_dict(USERS_FILE)
        r = users.get(str(uid), {})
        r["controller_paused"] = True
        users[str(uid)] = r
        save_dict(USERS_FILE, users)
        await POOL.stop_one(uid)
        return await home(update, context)
    else:
        await page(
            update,
            "Эта кнопка из старой версии. Открой актуальное меню через /start.",
            keys(back()),
        )
    return MENU


async def sweep_pairs():
    root = DATA_DIR / ".owner-link"
    if not root.is_dir() or root.is_symlink():
        return
    for d in root.iterdir():
        if (
            not re.fullmatch(r"[1-9][0-9]{0,17}", d.name)
            or not d.is_dir()
            or d.is_symlink()
        ):
            continue
        uid = int(d.name)
        async with POOL.locks.setdefault(uid, asyncio.Lock()):
            try:
                if not load_pair(uid):
                    purge_candidate(uid)
            except (ValueError, OSError, LinkProblem) as e:
                LOG.warning("Проверка временной привязки: %s", type(e).__name__)


async def sweep_chats():
    root = DATA_DIR / ".owner-link"
    if not root.is_dir() or root.is_symlink():
        return
    for d in root.iterdir():
        if (
            not re.fullmatch(r"[1-9][0-9]{0,17}", d.name)
            or not d.is_dir()
            or d.is_symlink()
        ):
            continue
        uid = int(d.name)
        try:
            if chat_state(uid) and not chat_pending(uid):
                async with POOL.locks.setdefault(uid, asyncio.Lock()):
                    purge_chat(uid)
                LOG.info("Чат-регистрация истекла и удалена.")
        except (ValueError, OSError, LinkProblem) as e:
            LOG.warning("Проверка чат-регистрации: %s", type(e).__name__)


async def tidy_links():
    while True:
        await asyncio.sleep(60)
        try:
            await sweep_pairs()
            await sweep_chats()
            # Stop expired paid modules without altering any stored configurations.
            for uid, mods in list(POOL.extras.items()):
                if mods and any(not system_entitled(uid, n) for n in mods):
                    await refresh_optional(uid)
        except (ValueError, OSError) as e:
            LOG.warning("Очистка временных привязок: %s", type(e).__name__)


async def bootstrap_all():
    await sweep_pairs()
    await POOL.boot()


async def post_init(app):
    POOL.closing = False
    POOL.sweeper = asyncio.create_task(tidy_links(), name="owner-link-expiration")
    POOL.bootstrap = asyncio.create_task(bootstrap_all(), name="load-linked-sessions")

    def boot_result(t):
        if not t.cancelled() and t.exception() is not None:
            LOG.error(
                "Не все сессии удалось загрузить: %s", type(t.exception()).__name__
            )

    POOL.bootstrap.add_done_callback(boot_result)
    LOG.info(
        "Панель запущена. Версия: %s; регистрация не требует списка RubUP.", VERSION
    )


async def reset_request(update, context):
    if not private_owner(update):
        return ConversationHandler.END
    context.user_data.clear()
    uid = update.effective_user.id
    if POOL.active(uid):
        await page(
            update,
            "Остановить сессию без удаления файла? Повторный вход останется доступен.",
            keys([btn("Остановить", "session:pause")], back()),
        )
    elif load_pair(uid):
        await page(
            update,
            "Отменить текущую попытку? Старая сессия не удаляется.",
            pair_kb(uid),
        )
    else:
        return await home(update, context)
    return MENU


async def post_stop(app):
    await POOL.close()


async def handle_error(update, context):
    LOG.error("Обработчик завершён с ошибкой: %s", type(context.error).__name__)
    if getattr(update, "effective_message", None) is not None and private_owner(update):
        try:
            await update.effective_message.reply_text(
                "Операция не завершена. Проверь настройки и доступ на запись к data, затем /start. Секреты и полные логи не присылай."
            )
        except TelegramError:
            pass


async def cancel(update, context):
    if private_owner(update):
        uid = update.effective_user.id
        if pair_dir(uid).is_dir():
            async with POOL.locks.setdefault(uid, asyncio.Lock()):
                purge_candidate(uid)
                purge_chat(uid)
        context.user_data.pop("edit", None)
        context.user_data.pop("owner_link_label", None)
        await update.effective_message.reply_text(
            "Ввод отменён. Файл сессии не удалён.", reply_markup=ReplyKeyboardRemove()
        )
    return await home(update, context)


# ─────────────────────────────────────────────────────────────────────────────
# Регистрация прямо в чате бота: ник → номер → API ID → API Hash → код → 2FA.
# Временная база живёт только в data/.owner-link/<ID>/chat.session и удаляется
# при отмене, ошибке, истечении срока или сразу после публикации сессии.
# Публикация идёт через publish_session: бэкап старого файла, проверка Telegram
# ID и запись users.json — та же защита, что и у входа через секреты.
# ─────────────────────────────────────────────────────────────────────────────
CHAT_STAGE = "TG_CHAT_LINK"
CHAT_STEPS = ("nick", "phone", "api_id", "api_hash", "code", "2fa")
CHAT_STAGE_LABELS = {
    "nick": "ник",
    "phone": "номер",
    "api_id": "API ID",
    "api_hash": "API Hash",
    "code": "код Telegram",
    "2fa": "пароль 2FA",
}


def pair_configured(uid):
    try:
        credentials(account_row(uid), uid=uid)
        return True
    except (ValueError, LinkProblem):
        return False


def chat_dir(uid):
    d = pair_dir(uid)
    if d.is_symlink():
        raise LinkProblem("Небезопасный каталог привязок. Обратись к владельцу сервера.")
    return d


def chat_session_path(uid):
    return chat_dir(uid) / "chat.session"


def chat_request_path(uid):
    return chat_dir(uid) / "chat_request.json"


def purge_chat(uid):
    """Удаляет только временные файлы чат-входа; готовую сессию не трогает."""
    d = chat_dir(uid)
    for name in (
        "chat_request.json",
        "chat.session",
        "chat.session-journal",
        "chat.session-wal",
        "chat.session-shm",
    ):
        (d / name).unlink(missing_ok=True)


def chat_state(uid):
    p = chat_request_path(uid)
    try:
        if p.is_symlink() or not p.is_file():
            return {}
        r = read_dict(p)
    except (ValueError, UnicodeError, OSError):
        return {}
    return r if r.get("mode") == "chat" else {}


def chat_save(uid, **fields):
    d = chat_dir(uid)
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    r = chat_state(uid)
    r.update(fields)
    r.update(mode="chat", until=int(time.time()) + PAIR_TTL)
    save_dict(chat_request_path(uid), r)
    return r


def chat_pending(uid):
    r = chat_state(uid)
    if not r or type(r.get("until")) is not int or r["until"] <= time.time():
        return {}
    if r.get("stage") not in CHAT_STEPS:
        return {}
    return r


PINPAD_MAX = 8


def pinpad_kb(entered, *, resend=False, word=False):
    dots = "•" * len(entered) if entered else "— — —"
    rows = [[btn(f"🔢 Код: {dots}", "pin_noop")]]
    for pair in (("1", "2", "3"), ("4", "5", "6"), ("7", "8", "9")):
        rows.append([btn(d, "pin_" + d) for d in pair])
    rows.append([btn("⌫", "pin_back"), btn("0", "pin_0"), btn("✅ Отправить", "pin_submit")])
    if resend:
        rows.append([btn("📲 Прислать код заново", "authc:resend")])
    if word:
        rows.append([btn("⌨️ Ввести слово/фразу", "pin_word")])
    rows.append([btn("✖ Отменить регистрацию", "authc:cancel")])
    rows.append(back())
    return keys(*rows)


def chat_kb(*, resend=False):
    rows = []
    if resend:
        rows.append([btn("📲 Прислать код заново", "authc:resend")])
    rows.append([btn("✖ Отменить регистрацию", "authc:cancel")])
    rows.append(back())
    return keys(*rows)


def chat_input_kb(uid, *, resend=False):
    """Для шага ввода кода — сразу пинпад: код не уходит в чат текстом."""
    r = chat_state(uid)
    if r.get("stage") == "code" and r.get("delivery") != "SentCodeTypeEmailCode":
        return pinpad_kb(
            "",
            resend=resend,
            word=r.get("delivery") in ("SentCodeTypeSmsWord", "SentCodeTypeSmsPhrase"),
        )
    return chat_kb(resend=resend)


def chat_ask_text(uid, stage):
    number = CHAT_STEPS.index(stage) + 1 if stage in CHAT_STEPS else 0
    head = f"🔑 Регистрация в боте · шаг {number} из 4\n\n"
    if stage == "nick":
        return head + (
            "Как назвать аккаунт в панели? Пришли только ник, например «Гамбия».\n"
            "Он не меняет имя в Telegram. Буквы обязательны; можно цифры, пробел, @, точку, дефис и подчёркивание.\n\n"
            "Дальше: номер → API ID → API Hash → код из Telegram. Код и 2FA бот попросит не раньше последнего шага.\n\n"
            "⚠️ Код и пароль 2FA пройдут через процесс этого бота. Используй только свой сервер и свой аккаунт.\n"
            "/cancel — отмена."
        )
    if stage == "phone":
        return head + (
            "Пришли свой номер телефона в международном формате, например +79991234567.\n"
            "Можно и кнопкой «Поделиться своим номером» — её предложит клавиатура Telegram.\n\n"
            "Номер нужен только для запроса кода и не сохраняется в профиле.\n\n"
            "/cancel — отмена."
        )
    if stage == "api_id":
        return head + (
            "Пришли API ID приложения Telegram — только цифры.\n\n"
            "Где взять:\n"
            "1. Зайди на my.telegram.org\n"
            "2. API development tools\n"
            "3. Скопируй поле api_id (например 12345678)\n\n"
            "Без этой пары Telegram не выдаст код. Код входа и 2FA пока не вводи.\n\n"
            "/cancel — отмена."
        )
    if stage == "api_hash":
        return head + (
            "Пришли API Hash — 32 символа из того же раздела my.telegram.org.\n\n"
            "Сообщение с ним бот сразу удалит, если сможет, а значение положит только в локальный "
            "файл настроек этой сессии (data/owner_app_<ID>.json).\n\n"
            "Сразу после этого Telegram отправит код входа.\n\n"
            "/cancel — отмена."
        )
    return ""


def chat_code_prompt(r):
    channel = str(r.get("delivery") or "")
    where = DELIVERY_HELP.get(
        channel, "Посмотри служебное сообщение Telegram в этом аккаунте."
    )
    tail = "Код действует около 10 минут. /cancel — отмена."
    if channel == "SentCodeTypeEmailCode":
        return (
            "📩 Код отправлен.\n\n"
            "Telegram прислал код на привязанную почту. Для этого способа введи его "
            "сообщением в чат — это единственный вариант, который поддерживает Telegram.\n\n"
            + tail
        )
    word = channel in ("SentCodeTypeSmsWord", "SentCodeTypeSmsPhrase")
    return (
        "📩 Код отправлен.\n\n"
        "Способ доставки, выбранный Telegram: " + channel + "\n" + where + "\n\n"
        "Набери код кнопками ниже — так он не попадает в переписку и не блокируется. "
        + (
            "Если пришло слово или фраза, нажми «⌨️ Ввести слово/фразу».\n\n"
            if word
            else "⚠️ Не отправляй код текстом — Telegram блокирует такие сообщения.\n\n"
        )
        + "Если включён облачный пароль, следующим шагом бот попросит 2FA.\n\n"
        + tail
    )


def chat_ask_2fa_text():
    return (
        "🔐 Код принят. Telegram требует облачный пароль (2FA).\n\n"
        "Пришли пароль, который ты задал в Telegram: Настройки → Конфиденциальность → Облачный пароль.\n\n"
        "Пароль уходит только в Telegram; в файлы он не сохраняется, а сообщение бот удалит, если сможет.\n"
        "/cancel — отмена."
    )


def chat_finish(uid, r, me):
    if file_stamp(session_path(uid)) != r.get("old_db"):
        raise LinkProblem(
            "Существующая сессия изменилась, пока шёл вход. Новый файл не опубликован; "
            "отмени попытку и проверь сессию."
        )
    publish_session(chat_session_path(uid), uid, me, nickname=r.get("nick"))
    purge_chat(uid)


def chat_stage_prompt(uid, r):
    stage = r.get("stage")
    if stage in ("nick", "phone", "api_id", "api_hash"):
        return chat_ask_text(uid, stage)
    if stage == "code":
        return chat_code_prompt(r)
    if stage == "2fa":
        return chat_ask_2fa_text()
    return ""


async def chat_guard(update, context, runner):
    try:
        return await runner
    except (
        LinkProblem,
        errors.RPCError,
        OSError,
        sqlite3.Error,
        ValueError,
        RuntimeError,
    ) as e:
        try:
            uid = valid_id(update.effective_user.id)
            pending = chat_pending(uid)
        except (ValueError, OSError, LinkProblem):
            uid, pending = None, {}
        if pending:
            # Опечатка или сбой на шаге не рвут диалог: тот же шаг остаётся активным.
            tail = chat_stage_prompt(uid, pending)
            await page(
                update,
                "⚠️ " + cli_explanation(e) + ("\n\n" + tail if tail else ""),
                chat_kb(resend=pending.get("stage") == "code"),
            )
            return CHAT_STAGE
        await page(
            update,
            cli_explanation(e),
            keys([btn("🔁 Начать заново", "g_reg")], back()),
        )
        return MENU


async def chat_request_code(uid, *, nickname, phone, api_id, api_hash, old_db=None):
    """Свежий SendCode в staging-базе. Клиент закрывается сразу; хэш хранится до ввода кода."""
    uid = valid_id(uid)
    async with POOL.locks.setdefault(uid, asyncio.Lock()):
        if POOL.closing:
            raise LinkProblem("Сервис останавливается; запрос не выполнялся.")
        if POOL.active(uid):
            raise LinkProblem("Сессия уже подключена. Открой главное меню.")
        wait = cooldown(uid)
        if wait:
            raise LinkProblem(
                f"Telegram уже получал запрос недавно. Повтори через {wait} с. Сохранённая сессия не тронута."
            )
        reserve_new_request(uid)
        put_cooldown(uid, 75)
        p = chat_session_path(uid)
        cl = None
        keep = False
        try:
            cl = live_client(p, api_id, api_hash)
            await asyncio.wait_for(cl.connect(), 20)
            sent = await asyncio.wait_for(cl.send_code_request(phone), 35)
            channel = type(getattr(sent, "type", None)).__name__
            LOG.info("Регистрация в чате: способ доставки %s", channel)
            if channel not in DELIVERY_HELP or not getattr(
                sent, "phone_code_hash", None
            ):
                raise LinkProblem(
                    "Ответ Telegram: "
                    + channel
                    + ". Эта сборка такой способ не подтверждает. "
                    "Код не запрашивался повторно; сохранённая сессия не тронута."
                )
            chat_save(
                uid,
                stage="code",
                nick=nickname,
                phone=phone,
                phone_code_hash=sent.phone_code_hash,
                delivery=channel,
                api_id=api_id,
                old_db=old_db,
            )
            keep = True
        except errors.FloodWaitError as e:
            keep = True
            put_cooldown(uid, e.seconds)
            raise
        finally:
            await disconnect_safely(cl, strict=True)
            if not keep:
                purge_chat(uid)


async def chat_submit_code(uid, value):
    uid = valid_id(uid)
    async with POOL.locks.setdefault(uid, asyncio.Lock()):
        if POOL.closing:
            raise LinkProblem("Сервис останавливается. Попытка сохранена.")
        r = chat_pending(uid)
        if not r or r.get("stage") != "code":
            raise LinkProblem("Активной попытки с кодом нет. Начни заново — /start.")
        app = read_local_app(uid)
        pair = api_pair(app.get("api_id"), app.get("api_hash"))
        if not pair:
            raise LinkProblem("Настройки приложения потеряны. Начни заново — /start.")
        p = chat_session_path(uid)
        if p.is_symlink() or not p.is_file():
            raise LinkProblem("Временная сессия потеряна. Начни заново — /start.")
        cl = None
        discard = False
        me = None
        try:
            cl = live_client(p, pair[0], pair[1])
            await asyncio.wait_for(cl.connect(), 20)
            if not await asyncio.wait_for(cl.is_user_authorized(), 16):
                if r.get("delivery") == "SentCodeTypeEmailCode":
                    await asyncio.wait_for(
                        submit_owner_code(
                            cl, r["phone"], r["delivery"], r["phone_code_hash"], value
                        ),
                        35,
                    )
                else:
                    await asyncio.wait_for(
                        cl.sign_in(
                            phone=iso_phone(r["phone"])[1:],
                            code=value,
                            phone_code_hash=r["phone_code_hash"],
                        ),
                        35,
                    )
            me = await asyncio.wait_for(cl.get_me(), 18)
            if not me or me.bot:
                discard = True
                raise LinkProblem("Telegram не подтвердил аккаунт. Сессия не сохранена.")
            if me.id != uid:
                discard = True
                try:
                    await asyncio.wait_for(cl.log_out(), 10)
                except Exception:
                    pass
                raise LinkProblem(
                    "Вход выполнен в аккаунт другого ID. Сессия не привязана."
                )
        except errors.SessionPasswordNeededError:
            chat_save(uid, stage="2fa")
            return "2fa"
        except (errors.PhoneCodeInvalidError, errors.CodeInvalidError):
            raise LinkProblem(
                "Telegram отклонил код. Его можно ввести ещё раз или запросить новый кнопкой «Прислать код заново»."
            ) from None
        except (
            errors.PhoneCodeExpiredError,
            errors.EmailVerifyExpiredError,
            errors.EmailHashExpiredError,
        ):
            chat_save(uid, stage="code")
            raise LinkProblem(
                "Срок кода истёк. Нажми «Прислать код заново», чтобы получить новый."
            ) from None
        except errors.FloodWaitError as e:
            put_cooldown(uid, e.seconds)
            raise
        finally:
            await disconnect_safely(cl, strict=True)
            if discard:
                purge_chat(uid)
        chat_finish(uid, r, me)
        return "ok"


async def chat_submit_2fa(uid, value):
    uid = valid_id(uid)
    async with POOL.locks.setdefault(uid, asyncio.Lock()):
        if POOL.closing:
            raise LinkProblem("Сервис останавливается. Попытка сохранена.")
        r = chat_pending(uid)
        if not r or r.get("stage") != "2fa":
            raise LinkProblem("Шаг с паролем сейчас не активен. Начни заново — /start.")
        app = read_local_app(uid)
        pair = api_pair(app.get("api_id"), app.get("api_hash"))
        if not pair:
            raise LinkProblem("Настройки приложения потеряны. Начни заново — /start.")
        p = chat_session_path(uid)
        if p.is_symlink() or not p.is_file():
            raise LinkProblem("Временная сессия потеряна. Начни заново — /start.")
        cl = None
        discard = False
        me = None
        try:
            cl = live_client(p, pair[0], pair[1])
            await asyncio.wait_for(cl.connect(), 20)
            if not await asyncio.wait_for(cl.is_user_authorized(), 16):
                await asyncio.wait_for(cl.sign_in(password=value), 35)
            me = await asyncio.wait_for(cl.get_me(), 18)
            if not me or me.bot:
                discard = True
                raise LinkProblem("Telegram не подтвердил аккаунт. Сессия не сохранена.")
            if me.id != uid:
                discard = True
                try:
                    await asyncio.wait_for(cl.log_out(), 10)
                except Exception:
                    pass
                raise LinkProblem(
                    "Вход выполнен в аккаунт другого ID. Сессия не привязана."
                )
        except errors.PasswordHashInvalidError:
            raise LinkProblem(
                "Пароль 2FA не принят. Пришли пароль ещё раз или /cancel."
            ) from None
        except errors.FloodWaitError as e:
            put_cooldown(uid, e.seconds)
            raise
        finally:
            await disconnect_safely(cl, strict=True)
            if discard:
                purge_chat(uid)
        chat_finish(uid, r, me)
        return "ok"


async def chat_success(update, context):
    uid = valid_id(update.effective_user.id)
    ok = await POOL.ensure(uid, resume=True)
    if ok:
        text = (
            "✅ Сессия привязана к твоему Telegram ID, юзербот запущен.\n\n"
            "Модули и настройки — в меню ниже. Это должен быть твой сервер и твой аккаунт."
        )
    else:
        text = (
            "Сессия сохранена, но автозапуск не удался: "
            + POOL.why(uid)
            + "\nНажми «Войти · моя сессия» или /start."
        )
    await illustrated(update, text, user_menu(), "menu")
    return MENU


async def chat_start(update, context):
    async def go():
        uid = valid_id(update.effective_user.id)
        if not await member_ok(update, context):
            return MENU
        if load_pair(uid):
            raise LinkProblem(
                "На сервере уже начат вход через секреты хостинга. Заверши его кнопкой "
                "«Продолжить вход» или нажми /cancel, затем начни заново."
            )
        if await POOL.ensure(uid):
            return await home(update, context)
        pending = chat_pending(uid)
        if pending:
            stage = pending["stage"]
            if stage in ("nick", "phone", "api_id", "api_hash"):
                await page(update, chat_ask_text(uid, stage), chat_kb())
            elif stage == "code":
                await page(
                    update, chat_code_prompt(pending), chat_input_kb(uid, resend=True)
                )
            else:
                await page(update, chat_ask_2fa_text(), chat_kb())
            return CHAT_STAGE
        had_old = session_path(uid).exists() and not session_path(uid).is_symlink()
        if had_old and POOL.state.get(uid) != "unauthorized" and pair_configured(uid):
            raise LinkProblem(
                "Не удалось безопасно проверить имеющуюся сессию. "
                + POOL.why(uid)
                + " Новый запрос не выполнялся."
            )
        # Пары на сервере нет — старый файл проверить нечем; вход в чате заменит
        # его через publish_session с бэкапом и проверкой Telegram ID.
        chat_save(uid, stage="nick", old_db=file_stamp(session_path(uid)))
        notice = (
            "\n\nℹ️ Найден файл прежней сессии. После успешного входа он будет "
            "сохранён в бэкап рядом с data и заменён."
            if had_old
            else ""
        )
        await illustrated(update, chat_ask_text(uid, "nick") + notice, chat_kb(), "auth")
        return CHAT_STAGE

    return await chat_guard(update, context, go())


async def chat_continue(update, context):
    async def go():
        uid = valid_id(update.effective_user.id)
        if not await member_ok(update, context):
            return MENU
        if POOL.active(uid):
            return await home(update, context)
        r = chat_pending(uid)
        if not r:
            raise LinkProblem(
                "Время регистрации истекло или она отменена. Начни заново — /start."
            )
        stage = r["stage"]
        if stage in ("nick", "phone", "api_id", "api_hash"):
            await page(update, chat_ask_text(uid, stage), chat_kb())
        elif stage == "code":
            await page(update, chat_code_prompt(r), chat_input_kb(uid, resend=True))
        else:
            await page(update, chat_ask_2fa_text(), chat_kb())
        return CHAT_STAGE

    return await chat_guard(update, context, go())


async def chat_resend(update, context):
    async def go():
        uid = valid_id(update.effective_user.id)
        if not await member_ok(update, context):
            return MENU
        r = chat_pending(uid)
        if not r:
            raise LinkProblem("Активной регистрации нет. Начни заново — /start.")
        if r.get("stage") == "2fa":
            raise LinkProblem(
                "Сейчас нужен пароль 2FA, а не новый код. Пришли пароль текстом или /cancel."
            )
        if r.get("stage") != "code":
            raise LinkProblem("Код ещё не запрашивался. Продолжи с текущего шага.")
        app = read_local_app(uid)
        pair = api_pair(app.get("api_id"), app.get("api_hash"))
        if not pair:
            raise LinkProblem("Настройки приложения потеряны. Начни заново — /start.")
        await chat_request_code(
            uid,
            nickname=r.get("nick"),
            phone=r.get("phone"),
            api_id=pair[0],
            api_hash=pair[1],
            old_db=r.get("old_db"),
        )
        fresh = chat_pending(uid) or r
        await page(update, chat_code_prompt(fresh), chat_input_kb(uid, resend=True))
        return CHAT_STAGE

    return await chat_guard(update, context, go())


async def chat_pinpad(update, context):
    """Код набирается кнопками: callback-данные вместо текстового сообщения."""
    q = update.callback_query
    uid = valid_id(update.effective_user.id)
    data = q.data
    r = chat_pending(uid)
    if not r or r.get("stage") != "code":
        try:
            await q.answer("Шаг кода не активен — нажми /start", show_alert=True)
        except BadRequest:
            pass
        return MENU
    if r.get("delivery") == "SentCodeTypeEmailCode":
        try:
            await q.answer(
                "Для этого способа код вводится сообщением — пришли код в чат",
                show_alert=True,
            )
        except BadRequest:
            pass
        return CHAT_STAGE
    if data == "pin_noop":
        return CHAT_STAGE
    entered = str(context.user_data.get("chat_pin") or "")
    if (data == "pin_0" or (len(data) == 5 and data[:4] == "pin_" and data[4:].isdigit())):
        digit = data[4:]
        if len(entered) < PINPAD_MAX:
            entered += digit
        context.user_data["chat_pin"] = entered
        try:
            await q.edit_message_reply_markup(reply_markup=pinpad_kb(entered, resend=True))
        except BadRequest:
            pass
        return CHAT_STAGE
    if data == "pin_back":
        context.user_data["chat_pin"] = entered[:-1]
        try:
            await q.edit_message_reply_markup(
                reply_markup=pinpad_kb(entered[:-1], resend=True)
            )
        except BadRequest:
            pass
        return CHAT_STAGE
    if data == "pin_word":
        context.user_data["chat_pin"] = ""
        context.user_data["chat_word"] = True
        try:
            await q.edit_message_text(
                "⌨️ Введи слово или фразу из SMS одним сообщением. "
                "Текстом принимаются только такие значения — цифровой код "
                "набери кнопками и не отправляй в чат.\n\n/cancel — отмена.",
                reply_markup=keys([btn("✖ Отменить регистрацию", "authc:cancel")], back()),
            )
        except BadRequest:
            pass
        return CHAT_STAGE
    if data == "pin_submit":
        if not entered:
            try:
                await q.answer("Набери код кнопками 🙂", show_alert=True)
            except BadRequest:
                pass
            return CHAT_STAGE
        context.user_data["chat_pin"] = ""

        async def go():
            try:
                outcome = await chat_submit_code(uid, entered)
            except LinkProblem as e:
                # Опечатка не тратит попытку: та же попытка, чистое поле ввода.
                await page(
                    update,
                    "⚠️ " + str(e) + "\n\n" + chat_code_prompt(r),
                    pinpad_kb("", resend=True),
                )
                return CHAT_STAGE
            except errors.SessionPasswordNeededError:
                await page(update, chat_ask_2fa_text(), chat_kb())
                return CHAT_STAGE
            if outcome == "2fa":
                await page(update, chat_ask_2fa_text(), chat_kb())
                return CHAT_STAGE
            return await chat_success(update, context)

        try:
            return await chat_guard(update, context, go())
        finally:
            if chat_pending(uid).get("stage") != "code":
                context.user_data.pop("chat_pin", None)
    return CHAT_STAGE


async def chat_cancel_action(update, context):
    uid = valid_id(update.effective_user.id)
    try:
        purge_chat(uid)
    except (ValueError, OSError, LinkProblem):
        LOG.warning("Не удалось удалить временные файлы чат-входа.")
    context.user_data.pop("chat_link", None)
    await page(
        update,
        "Регистрация отменена. Временные файлы удалены; сохранённая сессия не тронута.",
        guest_menu(),
    )
    return MENU


async def chat_not_text(update, context):
    uid = valid_id(update.effective_user.id)
    r = chat_pending(uid)
    if not r:
        return await home(update, context)
    await page(
        update,
        "Сейчас бот ждёт текстовый ответ. Пришли значение сообщением или нажми /cancel.",
        chat_kb(resend=r.get("stage") == "code"),
    )
    return CHAT_STAGE


async def chat_stage_text(update, context):
    async def go():
        uid = valid_id(update.effective_user.id)
        msg = update.effective_message
        if not msg:
            return CHAT_STAGE
        r = chat_pending(uid)
        if not r:
            raise LinkProblem(
                "Регистрация истекла или отменена. Начни заново — /start."
            )
        stage = r["stage"]
        if getattr(msg, "forward_origin", None) or getattr(msg, "via_bot", None):
            raise LinkProblem("Введи значение самостоятельно, не пересылай сообщение.")
        contact = getattr(msg, "contact", None)
        if contact is not None and stage == "phone":
            if contact.user_id != uid:
                raise LinkProblem(
                    "Нужен твой собственный контакт от этого аккаунта — кнопка "
                    "«Поделиться своим номером» в этом чате. Чужой контакт не подходит."
                )
            phone = iso_phone(contact.phone_number)
            chat_save(uid, stage="api_id", phone=phone)
            await page(update, chat_ask_text(uid, "api_id"), chat_kb())
            return CHAT_STAGE
        if contact is not None:
            raise LinkProblem("Контакт сейчас не нужен — пришли текстом то, что просит бот.")
        raw = (msg.text or "").strip()
        if not raw:
            raise LinkProblem("Пришли ответ текстом.")
        if stage == "nick":
            nick = valid_nickname(raw)
            chat_save(uid, stage="phone", nick=nick)
            await page(update, chat_ask_text(uid, "phone"), chat_kb())
            return CHAT_STAGE
        if stage == "phone":
            phone = iso_phone(raw)
            chat_save(uid, stage="api_id", phone=phone)
            await page(update, chat_ask_text(uid, "api_id"), chat_kb())
            return CHAT_STAGE
        if stage == "api_id":
            if not re.fullmatch(r"[0-9]{1,10}", raw) or not 0 < int(raw) < 2 ** 31:
                raise LinkProblem(
                    "API ID — только цифры (до 10 знаков), например 12345678. "
                    "Скопируй поле api_id на my.telegram.org."
                )
            chat_save(uid, stage="api_hash", api_id=int(raw))
            await page(update, chat_ask_text(uid, "api_hash"), chat_kb())
            return CHAT_STAGE
        if stage == "api_hash":
            pair = api_pair(r.get("api_id"), raw)
            if not pair:
                raise LinkProblem(
                    "API Hash — ровно 32 символа 0-9a-f. Скопируй поле api_hash "
                    "из того же раздела my.telegram.org."
                )
            try:
                await msg.delete()
            except TelegramError:
                LOG.info("Сообщение с API Hash не удалено: нет прав в этом чате.")
            save_dict(
                local_app_path(uid),
                {"schema": 1, "owner_id": uid, "api_id": pair[0], "api_hash": pair[1]},
            )
            await chat_request_code(
                uid,
                nickname=r.get("nick"),
                phone=r.get("phone"),
                api_id=pair[0],
                api_hash=pair[1],
                old_db=r.get("old_db"),
            )
            fresh = chat_pending(uid) or r
            await page(update, chat_code_prompt(fresh), chat_input_kb(uid, resend=True))
            return CHAT_STAGE
        if stage == "code":
            # Текст принимается только для кодов на почту или для слова/фразы из
            # SMS (явный режим из пинпада). Цифровой код из SMS/служебного чата
            # текстом присылать нельзя — Telegram блокирует такие сообщения.
            word_mode = bool(context.user_data.get("chat_word"))
            if r.get("delivery") == "SentCodeTypeEmailCode" or word_mode:
                if raw.isdigit() and word_mode:
                    raise LinkProblem(
                        "Цифровой код вводится кнопками: так Telegram не заблокирует "
                        "сообщение. Кнопкой «⌨️ Ввести слово/фразу» присылают только "
                        "слово или фразу из SMS."
                    )
            else:
                raise LinkProblem(
                    "Код вводится кнопками ниже: так он не попадает в переписку "
                    "и Telegram его не заблокирует. Если пришло слово или фраза, "
                    "нажми «⌨️ Ввести слово/фразу»."
                )
            context.user_data.pop("chat_word", None)
            if len(raw) > 256:
                raise LinkProblem(
                    "Слишком длинное значение для кода. Пришли только код из письма."
                )
            try:
                await msg.delete()
            except TelegramError:
                pass
            outcome = await chat_submit_code(uid, raw)
            if outcome == "2fa":
                await page(update, chat_ask_2fa_text(), chat_kb())
                return CHAT_STAGE
            return await chat_success(update, context)
        if stage == "2fa":
            try:
                await msg.delete()
            except TelegramError:
                pass
            await chat_submit_2fa(uid, raw)
            return await chat_success(update, context)
        raise LinkProblem("Неожиданный шаг регистрации. Начни заново — /start.")

    return await chat_guard(update, context, go())


class PollingUpdater(Updater):
    # python-telegram-bot 20.8 assigns this attribute but omits its slot.
    # Python 3.13 no longer provides a __dict__ via typing.AsyncContextManager.
    # A local subclass works with the pinned release; no change to the installed library.
    __slots__ = ("_Updater__polling_cleanup_cb",)


def build_app(token, *, bot=None):
    updater = PollingUpdater(
        bot if bot is not None else ExtBot(token=token), asyncio.Queue()
    )
    app = (
        ApplicationBuilder()
        .updater(updater)
        .concurrent_updates(False)
        .post_init(post_init)
        .post_stop(post_stop)
        .post_shutdown(post_stop)
        .build()
    )
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="If 'per_message=False', 'CallbackQueryHandler' will not be tracked.*",
            category=PTBUserWarning,
        )
        conv = ConversationHandler(
            entry_points=[
                CommandHandler("start", cmd_start),
                CommandHandler("reset_me", reset_request),
                CommandHandler("setimages", set_images),
                CommandHandler("admin", admin_page),
                # Recover buttons after a host restart; menu_router checks the caller and the current operation.
                CallbackQueryHandler(menu_router),
            ],
            states={
                MENU: [CallbackQueryHandler(menu_router)],
                "OWN_NICK": [
                    CallbackQueryHandler(menu_router),
                    MessageHandler(
                        filters.ChatType.PRIVATE & ~filters.COMMAND, receive_nickname
                    ),
                ],
                "OWN_CONTACT": [
                    CallbackQueryHandler(menu_router),
                    MessageHandler(
                        filters.ChatType.PRIVATE & filters.CONTACT, receive_contact
                    ),
                    MessageHandler(
                        filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
                        not_contact,
                    ),
                ],
                CHAT_STAGE: [
                    CallbackQueryHandler(menu_router),
                    CommandHandler("start", cmd_start),
                    MessageHandler(
                        filters.ChatType.PRIVATE & (filters.CONTACT | filters.TEXT)
                        & ~filters.COMMAND,
                        chat_stage_text,
                    ),
                    MessageHandler(filters.ChatType.PRIVATE, chat_not_text),
                ],
                "SET_IMAGES": [
                    CallbackQueryHandler(menu_router),
                    MessageHandler(
                        filters.ChatType.PRIVATE
                        & (filters.PHOTO | filters.TEXT)
                        & ~filters.COMMAND,
                        receive_image,
                    ),
                ],
                "TEXT_EDIT": [
                    CallbackQueryHandler(menu_router),
                    MessageHandler(
                        filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
                        editor,
                    ),
                ],
                **RUBUP_STATES(menu_router, DATA_DIR, is_user_authorized),
            },
            fallbacks=[
                CommandHandler("cancel", cancel),
                CallbackQueryHandler(menu_router),
            ],
            allow_reentry=True,
            per_message=False,
            per_chat=True,
            per_user=True,
        )
    app.add_handler(PreCheckoutQueryHandler(checkout), group=-1)
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, payment), group=-1)
    app.add_handler(CommandHandler("addpromo", addpromo), group=-1)
    app.add_handler(conv)
    app.add_error_handler(handle_error)
    return app


# Локальный мастер не поднимает сервер, не публикует веб-формы и не читает сообщения Bot API.
# Эти методы вызываются только интерактивным окном на личном компьютере.
def local_data_home():
    if override := os.environ.get("USERBOT_DATA_DIR", "").strip():
        return Path(override).expanduser().resolve()
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "UserBotRubUP" / "data"
    return Path.home() / ".userbot-rubup" / "data"


def local_app_path(uid):
    return DATA_DIR / f"owner_app_{valid_id(uid)}.json"


def read_local_app(uid):
    p = local_app_path(uid)
    if p.is_symlink():
        raise LinkProblem("Недопустимая ссылка вместо файла настроек приложения.")
    try:
        size = p.stat().st_size
        if not p.is_file() or not 0 < size <= 8192:
            raise LinkProblem("Локальный файл настроек приложения повреждён.")
    except FileNotFoundError:
        return {}
    try:
        record = read_dict(p)
    except (ValueError, UnicodeError):
        raise LinkProblem(
            "Локальный файл настроек приложения не читается. Он не был изменён."
        ) from None
    if (
        type(record.get("schema")) is not int
        or record.get("schema") != 1
        or type(record.get("owner_id")) is not int
        or record.get("owner_id") != valid_id(uid)
        or not api_pair(record.get("api_id"), record.get("api_hash"))
    ):
        raise LinkProblem(
            "Файл настроек приложения повреждён или относится к другому ID. Проверь имя и источник файла."
        )
    if "nick" in record:
        valid_nickname(record["nick"])
    return record


def local_pair_input(uid, api_text, hash_text):
    if not str(api_text).strip() and not str(hash_text).strip():
        try:
            info = account_row(uid)
        except (ValueError, UnicodeError):
            raise LinkProblem(
                "Не удалось прочитать локальный users.json. Файл не изменён."
            ) from None
        try:
            return credentials(info, uid=uid)
        except ValueError:
            raise LinkProblem(
                "На этом ПК нет готовой пары. Введи оба значения со страницы my.telegram.org/apps: App api_id и App api_hash."
            ) from None
    pair = api_pair(api_text, hash_text)
    if pair is None:
        raise LinkProblem(
            "Введи полную пару ОДНОГО приложения: числовой API ID и API Hash из 32 шестнадцатеричных символов. Либо оставь оба поля пустыми, если пара уже задана на этом ПК."
        )
    return pair


class DesktopPair:
    """One foreground authorization, one owner, one local file. No bot or network control interface."""

    def __init__(self):
        self.stage = "setup"
        self.uid = None
        self.nick = None
        self.phone = ""
        self.api = None
        self.secret = ""
        self.channel = ""
        self.challenge = ""
        self.code_len = None
        self.cl = None
        self.tmp = None
        self.candidate = None
        self.old_stamp = None
        self.me = None
        self.fresh_auth = False
        self.submitted = False
        self.tries = 0
        self.deadline = 0
        self.committed = False

    def _owner_ok(self, me):
        if not me or getattr(me, "bot", True) or me.id != self.uid:
            raise LinkProblem(
                "Telegram подтвердил другой ID. Ничего не привязано. Возьми ID из /start именно подключаемого аккаунта."
            )
        known = getattr(me, "phone", None)
        if known and iso_phone(known) != self.phone:
            raise LinkProblem(
                "Номер своего аккаунта не совпал с подтверждённым Telegram. Ничего не привязано."
            )

    async def start(self, uid, nickname, phone, api_text, hash_text):
        if self.stage != "setup":
            raise LinkProblem("Этот вход уже начат. Новый код не запрашивался.")
        self.uid = valid_id(uid)
        self.nick = valid_nickname(nickname)
        self.phone = iso_phone(phone)
        self.api, self.secret = local_pair_input(self.uid, api_text, hash_text)
        if load_pair(self.uid):
            raise LinkProblem(
                "В этом каталоге уже есть незавершённый вход из бота. Сначала заверши его или нажми /cancel в боте."
            )
        target = session_path(self.uid)
        if target.is_symlink():
            raise LinkProblem(
                "Вместо сессии найдена символическая ссылка. Привязка остановлена."
            )
        self.stage = "checking"
        if target.exists():
            if not target.is_file():
                raise LinkProblem("Путь сессии занят не файлом.")
            # Probe an existing account using its recorded app pair, if available. A fresh
            # value typed into the wizard must not silently replace a working pair.
            info = account_row(self.uid)
            try:
                probe_pair = credentials(info, uid=self.uid)
            except ValueError:
                probe_pair = (self.api, self.secret)
            old = live_client(target, *probe_pair)
            try:
                await asyncio.wait_for(old.connect(), 20)
                try:
                    await asyncio.wait_for(old(functions.updates.GetStateRequest()), 16)
                except errors.UnauthorizedError:
                    pass
                else:
                    me = await asyncio.wait_for(old.get_me(), 16)
                    self._owner_ok(me)
                    self.me = me
                    self.api, self.secret = probe_pair
            finally:
                await disconnect_safely(old, strict=True)
        self.old_stamp = file_stamp(target)
        if self.me is not None:
            self.stage = "confirm"
            return "Эта сессия уже авторизована и принадлежит тебе. Новый код не запрашивался."
        delay = cooldown(self.uid)
        if delay:
            raise LinkProblem(
                f"Перед новым запросом подожди {delay} с. Ничего не отправлено."
            )
        # Fail before issuing a challenge if existing registry files are unreadable.
        account_row(self.uid)
        read_local_app(self.uid)
        self.tmp = tempfile.TemporaryDirectory(prefix=".owner-desktop-", dir=DATA_DIR)
        self.candidate = Path(self.tmp.name) / "current.session"
        self.cl = live_client(self.candidate, self.api, self.secret)
        await asyncio.wait_for(self.cl.connect(), 20)
        reserve_new_request(self.uid)
        put_cooldown(self.uid, 75)
        try:
            sent = await asyncio.wait_for(self.cl.send_code_request(self.phone), 40)
        except errors.FloodWaitError as ex:
            put_cooldown(self.uid, ex.seconds)
            raise
        self.channel = type(getattr(sent, "type", None)).__name__
        n = getattr(getattr(sent, "type", None), "length", None)
        self.code_len = n if type(n) is int and 1 <= n <= 64 else None
        self.challenge = getattr(sent, "phone_code_hash", None)
        if self.channel not in DELIVERY_HELP or not self.challenge:
            raise LinkProblem(
                f"Telegram выбрал {self.channel}. Мастер не поддерживает этот способ; новый запрос автоматически не выполнялся."
            )
        self.deadline = time.monotonic() + PAIR_TTL
        self.stage = "code"
        return DELIVERY_HELP[self.channel]

    async def verify(self, value):
        if self.stage not in ("code", "password") or self.cl is None:
            raise LinkProblem("Нет активной попытки входа.")
        if time.monotonic() >= self.deadline:
            raise LinkProblem(
                "Окно подтверждения истекло. Старый код использовать нельзя."
            )
        phase = self.stage
        if phase == "code":
            value = value.strip()
        if not value or len(value) > (256 if phase == "code" else 1024):
            return "Введи значение для текущего шага. Оно не должно быть пустым."
        self.submitted = True
        try:
            if phase == "code":
                await asyncio.wait_for(
                    submit_owner_code(
                        self.cl, self.phone, self.channel, self.challenge, value
                    ),
                    35,
                )
            else:
                await asyncio.wait_for(self.cl.sign_in(password=value), 35)
        except errors.SessionPasswordNeededError:
            if phase != "code":
                raise
            self.challenge = ""
            self.stage = "password"
            self.tries = 0
            return "Код принят. Telegram требует облачный пароль этого аккаунта."
        except (
            errors.PhoneCodeInvalidError,
            errors.CodeInvalidError,
            errors.PasswordHashInvalidError,
        ):
            self.tries += 1
            if self.tries >= 2:
                raise LinkProblem(
                    "Telegram дважды отклонил подтверждение. Попытка закрыта. Старая сессия осталась на месте."
                ) from None
            return (
                "Код отклонён. Введи код этой же попытки ещё раз; новый код не запрашивался."
                if phase == "code"
                else "Пароль 2FA не принят. Можно повторить ввод один раз."
            )
        except errors.FloodWaitError as ex:
            put_cooldown(self.uid, ex.seconds)
            raise
        self.fresh_auth = True
        self.challenge = ""
        self.me = await asyncio.wait_for(self.cl.get_me(), 18)
        self._owner_ok(self.me)
        self.stage = "confirm"
        return (
            "Telegram подтвердил аккаунт. Проверь ID и нажми «Сохранить подключение»."
        )

    async def finish(self):
        if self.stage != "confirm" or self.me is None:
            raise LinkProblem("Нет подтверждённого входа для сохранения.")
        self._owner_ok(self.me)
        if file_stamp(session_path(self.uid)) != self.old_stamp:
            raise LinkProblem(
                "Старая сессия изменилась во время входа. Она не перезаписана."
            )
        if self.cl is not None:
            await disconnect_safely(self.cl, strict=True)
            self.cl = None
        if file_stamp(session_path(self.uid)) != self.old_stamp:
            raise LinkProblem(
                "Сессия в data изменилась перед сохранением. Она не перезаписана."
            )
        fresh = self.candidate is not None
        if fresh and (not self.candidate.is_file() or self.candidate.is_symlink()):
            raise LinkProblem("Временная сессия не готова к сохранению.")
        # Save a private, per-owner app pair so a PC or a privately mounted data volume
        # does not need a second manual API configuration. Never export session strings.
        path = local_app_path(self.uid)
        previous = read_local_app(self.uid)
        row = {
            "schema": 1,
            "owner_id": self.uid,
            "nick": self.nick,
            "api_id": self.api,
            "api_hash": self.secret,
        }
        save_dict(path, row)
        try:
            if fresh:
                publish_session(self.candidate, self.uid, self.me, nickname=self.nick)
            else:
                register_link(self.uid, self.me, nickname=self.nick)
        except BaseException:
            if not fresh or self.candidate.exists():
                if previous:
                    save_dict(path, previous)
                else:
                    path.unlink(missing_ok=True)
            else:
                # File promotion succeeded; keep its matching app pair even if users.json failed.
                self.committed = True
            raise
        self.committed = True
        self.stage = "done"
        self.secret = ""
        self.phone = ""
        self.challenge = ""
        self.fresh_auth = False
        if self.tmp is not None:
            self.tmp.cleanup()
            self.tmp = None

    async def close(self):
        # Only ever revoke our NEW, temporary login on cancellation, never an existing session.
        cl = self.cl
        self.cl = None
        try:
            if (
                (self.submitted or self.fresh_auth)
                and not self.committed
                and self.candidate is not None
                and self.candidate.is_file()
            ):
                try:
                    if cl is None or not cl.is_connected():
                        await disconnect_safely(cl)
                        cl = live_client(self.candidate, self.api, self.secret)
                        await asyncio.wait_for(cl.connect(), 7)
                    if self.fresh_auth or await asyncio.wait_for(cl.get_me(), 5):
                        if await asyncio.wait_for(cl.log_out(), 8) is False:
                            LOG.warning(
                                "Не подтверждён отзыв временного входа. Проверь устройства в Telegram."
                            )
                except Exception as ex:
                    LOG.warning(
                        "Отмена временного входа: %s; при необходимости проверь устройства в Telegram.",
                        type(ex).__name__,
                    )
        finally:
            try:
                await disconnect_safely(cl)
            finally:
                if self.tmp is not None:
                    self.tmp.cleanup()
                    self.tmp = None
                self.secret = ""
                self.phone = ""
                self.challenge = ""
                self.me = None
                self.submitted = False
                self.fresh_auth = False
                if self.stage != "done":
                    self.stage = "closed"


class LocalLoginWindow:
    """Native desktop input only. Tk and Telethon share a single asyncio thread."""

    def __init__(self, root, tk, ttk, owner_id=None):
        self.root, self.tk, self.ttk = root, tk, ttk
        self.flow = DesktopPair()
        self.job = None
        self.exit_requested = False
        self.uid_text = str(owner_id or "")
        self.nick = ""
        self.phone = "+220"
        self.fields = {}
        self.pad = {}
        self.page_id = ""
        self.primary = None
        self.notes = None
        self.bg = "#f6f8fb"
        self.ink = "#172e3d"
        self.dim = "#415e70"
        self.accent = "#12695f"
        self.font = "TkDefaultFont"
        from tkinter import font as tkfont

        self.family = tkfont.nametofont("TkDefaultFont", root=root).actual("family")
        root.title("UserBot · Подключение своего аккаунта")
        root.configure(bg=self.bg)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w = min(570, max(400, sw - 34))
        h = min(690, max(460, sh - 80))
        root.geometry(f"{w}x{h}")
        root.minsize(min(w, 410), min(h, 450))
        root.protocol("WM_DELETE_WINDOW", self.close_window)
        root.bind("<Return>", self._enter)
        root.bind("<Escape>", lambda _: self.close_window())
        root.report_callback_exception = lambda cls, val, tb: self.feedback(
            "Окно не выполнило действие: " + cls.__name__ + "."
        )
        style = ttk.Style(root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("Owner.TButton", font=(self.family, 11), padding=(11, 7))
        style.configure(
            "Next.Owner.TButton",
            foreground="white",
            background=self.accent,
            font=(self.family, 11, "bold"),
            padding=(12, 8),
        )
        style.map(
            "Next.Owner.TButton",
            background=[("active", "#0b524c"), ("pressed", "#08433e")],
        )
        style.configure("Pad.Owner.TButton", font=(self.family, 14), padding=(8, 6))
        style.configure("Owner.TEntry", padding=7)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(2, weight=1)
        hdr = tk.Frame(root, bg="#142d39")
        hdr.grid(row=0, column=0, sticky="ew")
        hdr.columnconfigure(0, weight=1)
        tk.Label(
            hdr,
            text="UserBot  /  Личное подключение",
            font=(self.family, 15, "bold"),
            fg="white",
            bg="#142d39",
            anchor="w",
            padx=22,
            pady=14,
        ).grid(row=0, column=0, sticky="ew")
        tk.Label(
            hdr,
            text="v" + VERSION,
            font=(self.family, 10),
            fg="#afdcd0",
            bg="#142d39",
            padx=14,
        ).grid(row=0, column=1)
        self.bars = tk.Frame(root, bg=self.bg)
        self.bars.grid(row=1, column=0, sticky="ew", padx=22, pady=(14, 0))
        self.segs = []
        for k in range(4):
            self.bars.columnconfigure(k, weight=1, uniform="a")
            bar = tk.Frame(self.bars, height=4, bg="#d6e1e5")
            bar.grid(row=0, column=k, sticky="ew", padx=(0, 4))
            self.segs.append(bar)
        viewport = tk.Frame(root, bg=self.bg)
        viewport.grid(row=2, column=0, sticky="nsew", padx=(22, 12), pady=(6, 0))
        viewport.columnconfigure(0, weight=1)
        viewport.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(viewport, highlightthickness=0, bg=self.bg, bd=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(viewport, orient="vertical", command=self.canvas.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.canvas.configure(yscrollcommand=scroll.set)
        self.body = tk.Frame(self.canvas, bg=self.bg)
        self.body_id = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind(
            "<Configure>",
            lambda _: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas.bind("<Configure>", self._width)
        self.footer = tk.Frame(root, bg=self.bg)
        self.footer.grid(row=3, column=0, sticky="ew", padx=22, pady=(6, 14))
        self.wrap = []
        self.account_page()

    def _enter(self, _event=None):
        if _event is not None and isinstance(_event.widget, self.ttk.Button):
            return "break"
        if self.primary is not None and not self.busy():
            self.primary.invoke()
        return "break"

    def _width(self, event):
        self.canvas.itemconfigure(self.body_id, width=max(200, event.width - 3))
        for w in self.wrap:
            if w.winfo_exists():
                w.configure(wraplength=max(185, event.width - 14))

    def busy(self):
        return self.job is not None and not self.job.done()

    def close_window(self):
        self.exit_requested = True
        if self.busy():
            self.job.cancel()

    def feedback(self, text):
        if self.notes is not None and not self.exit_requested:
            self.notes.configure(text=text)
            self.root.update_idletasks()
            self.canvas.yview_moveto(1.0)

    def label(self, text, size=11, color=None, bold=False, space=(3, 3)):
        w = self.tk.Label(
            self.body,
            text=text,
            font=(self.family, size, "bold" if bold else "normal"),
            fg=color or self.ink,
            bg=self.bg,
            justify="left",
            anchor="w",
            wraplength=max(230, self.canvas.winfo_width() - 16),
        )
        self.wrap.append(w)
        w.pack(fill="x", pady=space)
        return w

    def scene(self, id, step, title, hint=""):
        for field in self.fields.values():
            try:
                field.delete(0, "end")
            except self.tk.TclError:
                pass
        self.fields = {}
        self.pad = {}
        self.page_id = id
        self.primary = None
        self.notes = None
        self.wrap = []
        for parent in (self.body, self.footer):
            for c in parent.winfo_children():
                c.destroy()
        for k, bar in enumerate(self.segs):
            bar.configure(bg=self.accent if k < step else "#d6e1e5")
        self.canvas.yview_moveto(0)
        self.label(f"ЛОКАЛЬНОЕ ОКНО    /    {step} ИЗ 4", 9, self.accent, True, (7, 3))
        self.label(title, 20, bold=True, space=(0, 6))
        if hint:
            self.label(hint, color=self.dim, space=(0, 8))

    def entry(self, key, label, value="", masked=False):
        self.label(label, 10, bold=True, space=(7, 2))
        e = self.ttk.Entry(
            self.body,
            font=(self.family, 13),
            show="•" if masked else "",
            style="Owner.TEntry",
            exportselection=False,
        )
        e.pack(fill="x", padx=(1, 4), pady=(0, 3))
        e.insert(0, value)
        self.fields[key] = e
        if masked:
            for seq in ("<<Copy>>", "<<Cut>>"):
                e.bind(seq, lambda _: "break")
        return e

    def actions(self, text=None, action=None, back_action=None, close_text="Закрыть"):
        self.notes = self.label("", 10, "#963821", space=(5, 4))
        if back_action:
            self.ttk.Button(
                self.footer, text="‹ Назад", command=back_action, style="Owner.TButton"
            ).pack(side="left")
        self.ttk.Button(
            self.footer,
            text=close_text,
            command=self.close_window,
            style="Owner.TButton",
        ).pack(side="left", padx=(5 if back_action else 0, 0))
        if text:
            self.primary = self.ttk.Button(
                self.footer, text=text, command=action, style="Next.Owner.TButton"
            )
            self.primary.pack(side="right")

    def account_page(self):
        self.scene(
            "account",
            1,
            "Как назвать аккаунт?",
            "Это мастер твоего юзербота на этом компьютере. Сессия позволит твоему приложению действовать от имени аккаунта. Подключай только свой аккаунт.",
        )
        first = self.entry(
            "nick", "Ник для панели · не меняет имя в Telegram", self.nick
        )
        self.entry("uid", "Числовой ID подключаемого аккаунта", self.uid_text)
        self.label(
            "Переключись именно на свой +220 и открой /start в панели. Скопируй строку ID, не номер телефона. Сверим его с ответом Telegram до сохранения.",
            10,
            self.dim,
        )
        self.actions("Далее →", self.read_account)
        first.focus_set()

    def read_account(self):
        try:
            nick = valid_nickname(self.fields["nick"].get())
            uid = valid_id(self.fields["uid"].get())
        except LinkProblem as ex:
            self.feedback(str(ex))
            return
        except ValueError:
            self.feedback("В поле ID нужны только цифры из /start этого аккаунта.")
            return
        self.nick = nick
        self.uid_text = str(uid)
        self.phone_page()

    def phone_page(self):
        self.scene(
            "phone",
            2,
            "Свой номер телефона",
            "Введи полный международный номер существующего аккаунта. Здесь нет списка разрешённых стран.",
        )
        e = self.entry("phone", "Номер с кодом страны", self.phone)
        self.label(
            "Например, для Гамбии оставь +220 и допиши свой номер. Другой аккаунт — замени код страны. Пока Telegram ничего не запрашивал.",
            10,
            self.dim,
        )
        self.actions("Далее →", self.read_phone, self.account_page)
        e.focus_set()
        e.icursor("end")

    def read_phone(self):
        try:
            self.phone = iso_phone(self.fields["phone"].get())
        except LinkProblem:
            self.feedback("Нужен полный номер: плюс, код страны и цифры номера.")
            return
        self.api_page()

    def api_page(self):
        self.scene(
            "api",
            3,
            "Твоё приложение Telegram",
            "В браузере открой https://my.telegram.org/apps → API development tools. Используй пару от своего приложения; для каждого номера отдельное приложение не требуется.",
        )
        e = self.entry("api", "App api_id · число")
        self.entry("hash", "App api_hash · 32 символа", masked=True)
        try:
            require_pair_api(int(self.uid_text))
            ready = True
        except (LinkProblem, ValueError, OSError):
            ready = False
        self.label(
            (
                "Пара уже настроена на этом ПК. Оставь оба поля пустыми, чтобы использовать её."
                if ready
                else "Пара на этом ПК не найдена. Заполни оба поля здесь, не в боте и не в GitHub."
            )
            + " Запрос выполняется только по твоему нажатию.",
            10,
            self.dim,
        )
        self.actions("Запросить код", self.start_code, self.phone_page)
        e.focus_set()

    def start_code(self):
        try:
            api, h = local_pair_input(
                int(self.uid_text), self.fields["api"].get(), self.fields["hash"].get()
            )
        except (LinkProblem, ValueError) as ex:
            self.feedback(cli_explanation(ex))
            return
        self.launch(
            lambda: self.flow.start(self.uid_text, self.nick, self.phone, str(api), h),
            3,
            "Связываюсь с Telegram…",
        )

    def secret_page(self, notice):
        code = self.flow.stage == "code"
        words = code and self.flow.channel in (
            "SentCodeTypeSmsWord",
            "SentCodeTypeSmsPhrase",
        )
        title = (
            ("Слово или фраза из SMS" if words else "Код из Telegram")
            if code
            else "Двухэтапная проверка"
        )
        self.scene("code" if code else "password", 4, title, notice)
        e = self.entry(
            "value",
            ("Текст из SMS целиком" if words else "Код текущей попытки")
            if code
            else "Облачный пароль 2FA",
            masked=True,
        )
        if code and not words:
            length = f" · цифр: {self.flow.code_len}" if self.flow.code_len else ""
            self.label(
                "Способ: "
                + self.flow.channel
                + length
                + ". Нажимай цифры или используй клавиатуру. Ввод уйдёт напрямую Telegram только после нажатия «Проверить».",
                10,
                self.dim,
            )
            pad = self.tk.Frame(self.body, bg=self.bg)
            pad.pack(fill="x", padx=(0, 2), pady=(3, 0))
            for col in range(3):
                pad.columnconfigure(col, weight=1, uniform="pad")
            for i, ch in enumerate(
                ("1", "2", "3", "4", "5", "6", "7", "8", "9", "C", "0", "⌫")
            ):
                b = self.ttk.Button(
                    pad,
                    text=ch,
                    style="Pad.Owner.TButton",
                    width=4,
                    command=lambda v=ch: self.press(v),
                )
                b.grid(row=i // 3, column=i % 3, sticky="ew", padx=2, pady=2)
                self.pad[ch] = b
        elif words:
            self.label(
                "Способ: "
                + self.flow.channel
                + ". Используй обычную клавиатуру. Введи именно слово или всю фразу, а не только цифры.",
                10,
                self.dim,
            )
        else:
            self.label(
                "Пароль не записывается в файлы и не отправляется в Telegram-бот. Введи его с клавиатуры.",
                10,
                self.dim,
            )
        self.actions("Проверить", self.submit_value, close_text="Отменить вход")
        e.focus_set()

    def press(self, ch):
        if self.page_id != "code" or self.busy():
            return
        e = self.fields["value"]
        n = len(e.get())
        if ch == "C":
            e.delete(0, "end")
        elif ch == "⌫" and n:
            e.delete(n - 1, "end")
        elif ch in tuple("0123456789") and n < 256:
            e.insert("end", ch)

    def submit_value(self):
        value = self.fields["value"].get()
        if not value:
            self.feedback("Сначала введи значение.")
            return
        self.launch(lambda: self.flow.verify(value), 4, "Проверяю подтверждение…")

    def confirm_page(self, notice):
        self.scene("confirm", 4, "Аккаунт подтверждён", notice)
        self.label(self.nick, 16, bold=True)
        self.label("Telegram ID: " + self.uid_text, color=self.dim)
        shown = self.flow.phone
        if shown:
            prefix = "+220" if shown.startswith("+220") else "+"
            self.label(f"Номер в мастере: {prefix} •••• {shown[-3:]}", color=self.dim)
        self.label(
            "Сессия будет сохранена в закрытом каталоге на этом компьютере. Сейчас сообщения от твоего имени не отправляются. Автоответы RubUP включаются отдельно в меню аккаунта.",
            11,
            space=(12, 4),
        )
        self.actions(
            "Сохранить подключение",
            lambda: self.launch(self.flow.finish, 4, "Сохраняю сессию…"),
            close_text="Отменить",
        )

    def done_page(self):
        self.scene(
            "done", 4, "Сессия сохранена", f"{self.nick} · Telegram ID {self.uid_text}"
        )
        self.label("Личный каталог данных", 10, bold=True)
        w = self.ttk.Entry(self.body, style="Owner.TEntry")
        w.insert(0, str(DATA_DIR))
        w.configure(state="readonly")
        w.pack(fill="x", padx=(0, 3))
        self.label(
            f"Для своего BotHost понадобятся только два НОВЫХ файла:\nsession_{self.uid_text}.session\nowner_app_{self.uid_text}.json",
            11,
            space=(12, 5),
        )
        self.label(
            "Если у тебя есть закрытый файловый доступ: останови сервис, помести только эти файлы в его постоянный каталог data, запусти и из этого же аккаунта нажми «Войти · моя сессия». Не перезаписывай одноимённые файлы, не копируй весь data и не запускай одну и ту же сессию на ПК и сервере одновременно.",
            10,
            self.dim,
        )
        self.label(
            "Оба файла секретные. Никогда не отправляй их в чат, GitHub или поддержку. Если нет приватной загрузки, используй регистрацию через переменные хостинга либо запускай панель на своём ПК с этим каталогом данных.",
            10,
            self.dim,
        )
        self.actions(close_text="Готово")

    def error_page(self, message):
        self.scene("error", 4, "Вход не завершён", message)
        self.label(
            "Не удаляй имеющиеся сессии. Если прервал вход после подтверждения, можешь проверить раздел «Настройки → Устройства» в Telegram. Ошибка не подтверждает доставку SMS.",
            10,
            self.dim,
        )
        self.actions("К началу", self.restart)

    def restart(self):
        self.flow = DesktopPair()
        self.phone = "+220"
        self.account_page()

    def launch(self, work, step, notice):
        if self.busy() or self.exit_requested:
            return
        self.scene(
            "busy",
            step,
            notice,
            "Дождись ответа. Код не запрашивается повторно по таймеру.",
        )
        self.actions(close_text="Отменить")

        async def job():
            try:
                result = await work()
                if self.exit_requested:
                    return
                if self.flow.stage in ("code", "password"):
                    self.secret_page(result or "")
                elif self.flow.stage == "confirm":
                    self.confirm_page(result or "")
                elif self.flow.stage == "done":
                    self.phone = ""
                    self.done_page()
            except asyncio.CancelledError:
                raise
            except Exception as ex:
                await self.flow.close()
                if not self.exit_requested:
                    self.error_page(cli_explanation(ex))

        self.job = asyncio.create_task(job(), name="local-interactive-sign-in")

    async def run(self):
        try:
            while not self.exit_requested:
                self.root.update()
                if not self.exit_requested:
                    await asyncio.sleep(0.025)
        finally:
            if self.job is not None:
                if not self.job.done():
                    self.job.cancel()
                await asyncio.gather(self.job, return_exceptions=True)
            await self.flow.close()


async def run_desktop_window(owner_id=None):
    # Tk is deliberately optional for headless BotHost. No socket is ever opened for UI input.
    try:
        import tkinter as tk
        from tkinter import ttk
    except ImportError:
        raise LinkProblem(
            "Для --login-window нужен Python с Tkinter на личном ПК (на Linux обычно пакет python3-tk). На BotHost запускай без этого параметра."
        ) from None
    try:
        root = tk.Tk()
    except tk.TclError:
        raise LinkProblem(
            "Не удалось открыть локальное окно. Запусти python main.py --login-window на своём ПК с графическим экраном, а не в логах BotHost."
        ) from None
    global DATA_DIR, USERS_FILE
    previous = DATA_DIR, USERS_FILE
    try:
        directory = local_data_home().expanduser().resolve()
        if any((p / ".git").exists() for p in (directory, *directory.parents)):
            raise LinkProblem(
                "Этот путь находится в Git-репозитории. Для локального входа выбери приватный USERBOT_DATA_DIR вне Git или убери эту переменную."
            )
        DATA_DIR = directory
        USERS_FILE = directory / "users.json"
        with process_lease():
            ui = LocalLoginWindow(root, tk, ttk, owner_id)
            await ui.run()
    finally:
        DATA_DIR, USERS_FILE = previous
        try:
            root.destroy()
        except tk.TclError:
            pass


def main():
    parser = argparse.ArgumentParser(
        description="UserBot | Ru — RubUP. Безопасный контроллер собственных сессий."
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true")
    modes.add_argument("--login", action="store_true")
    modes.add_argument(
        "--login-window",
        action="store_true",
        help="личное окно входа с PIN-падом (не для BotHost)",
    )
    parser.add_argument(
        "--owner-id",
        metavar="ID",
        help="публичный числовой ID из /start, только для --login-window",
    )
    args = parser.parse_args()
    if args.owner_id is not None:
        if not args.login_window:
            parser.error("--owner-id используется только с --login-window.")
        try:
            args.owner_id = valid_id(args.owner_id)
        except ValueError:
            parser.error("--owner-id: нужен числовой ID из /start, не телефон.")
    configure_logging()
    os.umask(0o077)
    if args.check:
        import telegram
        import telethon

        users = read_dict(USERS_FILE)
        if not any(
            b.callback_data == "rup:home"
            for row in user_menu().inline_keyboard
            for b in row
        ):
            raise SystemExit("Не подключено меню RubUP")
        # Building dispatch tables is local: no Bot API request and no MTProto connection.
        with asyncio.Runner() as runner:
            runner.get_loop()
            probe = build_app("0:offline")
            if not {
                "MENU",
                "OWN_NICK",
                "OWN_CONTACT",
                CHAT_STAGE,
                "RUBUP_EDIT_LINK",
                "RUBUP_EDIT_TEXT",
            }.issubset(probe.handlers[0][0].states):
                raise SystemExit("Не все обработчики зарегистрированы.")

            async def close_probe():
                for transport in probe.bot._request:
                    await transport.shutdown()

            runner.run(close_probe())
        print(
            f"Записей users.json: {len(users)}. Отсутствие файла допустимо при первом запуске."
        )
        print(
            f"Файл загружен; PTB {telegram.__version__}, Telethon {telethon.__version__}. Источник сессий: {DATA_DIR}."
        )
        print(
            "BOT_TOKEN: "
            + (
                "задан (не проверялся в сети)"
                if os.environ.get("BOT_TOKEN")
                else "не задан"
            )
        )
        print(
            f"Версия {VERSION}. Регистрация своей сессии не требует RUBUP_ACCOUNT_IDS. ID для отправки RubUP: {len(configured_ids())}."
        )
        print("Проверка без сети завершена. Бот не запускался, сессии не открывались.")
        return
    if args.login_window:
        try:
            asyncio.run(run_desktop_window(args.owner_id))
        except (KeyboardInterrupt, EOFError):
            raise SystemExit("Локальный вход отменён.") from None
        except (
            errors.RPCError,
            OSError,
            sqlite3.Error,
            RuntimeError,
            ValueError,
            LinkProblem,
        ) as ex:
            if isinstance(ex, RuntimeError) and "каталог" in str(ex):
                raise SystemExit(
                    "Этот каталог занят. Не запускай мастер и панель одновременно на одном data."
                ) from None
            raise SystemExit(cli_explanation(ex)) from None
        return
    if args.login:
        if not sys.stdin.isatty() or not sys.stderr.isatty():
            raise SystemExit(
                "Нужен приватный интерактивный терминал владельца. Через логи или Telegram вход не выполняется."
            )
        try:
            with process_lease():
                asyncio.run(private_login())
        except (KeyboardInterrupt, EOFError):
            raise SystemExit("Вход отменён.") from None
        except (
            errors.RPCError,
            OSError,
            sqlite3.Error,
            RuntimeError,
            ValueError,
            LinkProblem,
        ) as e:
            raise SystemExit(cli_explanation(e)) from None
        return
    token = os.environ.get("BOT_TOKEN", "").strip()
    if not re.fullmatch(r"[0-9]{5,16}:[A-Za-z0-9_-]{20,100}", token):
        raise SystemExit(
            "Задай новый BOT_TOKEN в секретах хостинга. Не вставляй токен в main.py."
        )
    try:
        with process_lease(), asyncio.Runner() as runner:
            # Give PTB one current loop. Quiesce all managed clients before Runner closes it.
            runner.get_loop()
            build_app(token).run_polling(
                drop_pending_updates=False,
                allowed_updates=["message", "callback_query", "pre_checkout_query"],
                bootstrap_retries=0,
                close_loop=False,
            )
    except KeyboardInterrupt:
        pass
    except (TelegramError, RuntimeError, OSError) as e:
        if isinstance(e, RuntimeError) and "каталог" in str(e):
            raise SystemExit(
                "Каталог data занят или недоступен. Запускай только один экземпляр панели."
            ) from None
        raise SystemExit(
            "Панель не запущена: "
            + type(e).__name__
            + ". Проверь BOT_TOKEN, права к data и количество экземпляров. Токен в лог не выводится."
        ) from None


if __name__ == "__main__":
    main()
