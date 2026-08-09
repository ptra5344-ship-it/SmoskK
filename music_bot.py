#!/usr/bin/env python3
"""
Telegram Music Search Bot — powered by the Free To Use public API
(https://api.freetouse.com/v3 — no API key required)

Features:
  🔎 Search tracks by name
  🎵 Show Title + Artist
  🖼️ Show Cover art
  ▶️ Play / Download MP3
  📥 Send as Telegram Audio
  ❤️ Favorites
  📜 History
  🔥 Trending
  🗄️ SQLite database
  👑 Admin panel (stats, broadcast, ban/unban)
  🇰🇭 Khmer / 🇬🇧 English toggle
"""

import logging
import os
import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone

import httpx
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.constants import ChatAction, ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# ───────────────────────── CONFIG ─────────────────────────

BOT_TOKEN = os.environ.get("BOT_TOKEN", "8622680181:AAGUr9-norbz3WQmZe84Hf5xypytCZxOfuY")
ADMIN_IDS = {int(x) for x in os.environ.get("ADMIN_IDS", "7053893082").split(",") if x.strip().isdigit()}
LOG_CHANNEL_ID = os.environ.get("LOG_CHANNEL_ID", "-1004295713283").strip() or None

API_BASE = "https://api.freetouse.com/v3"
DB_PATH = os.environ.get("DB_PATH", "music_bot.db")

RESULTS_PER_PAGE = 6
SPAM_WINDOW_SECONDS = 10
SPAM_MAX_ACTIONS = 6

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("music_bot")

# ───────────────────────── TEXT (KM / EN) ─────────────────────────

TXT = {
    "km": {
        "welcome": (
            "👋 សូមស្វាគមន៍មកកាន់ *Music Bot*!\n\n"
            "🔎 វាយឈ្មោះបទ ឬសិល្បករចង់ស្វែងរកផ្ទាល់ ឬវាយ /search <ឈ្មោះបទ>\n"
            "🔥 /trending — បទពេញនិយម\n"
            "❤️ /favorites — បទដែលអ្នកចូលចិត្ត\n"
            "📜 /history — ប្រវត្តិស្តាប់\n"
            "🌐 /language — ប្ដូរភាសា"
        ),
        "banned": "🚫 គណនីរបស់អ្នកត្រូវបានហាមឃាត់មិនអោយប្រើប្រាស់ bot នេះទេ។",
        "spam": "⏳ សូមរង់ចាំបន្តិចមុននឹងធ្វើសកម្មភាពបន្ត (កុំធ្វើសកម្មភាពញឹកញាប់ពេក)។",
        "search_prompt": "🔎 សូមវាយឈ្មោះបទដែលចង់ស្វែងរក។\nឧទាហរណ៍៖ `/search apnea`",
        "no_results": "❌ រកមិនឃើញបទចម្រៀងដែលត្រូវនឹងការស្វែងរកទេ សូមសាកល្បងម្ដងទៀត។",
        "searching": "🔎 កំពុងស្វែងរក...",
        "fetching": "📥 កំពុងទាញយកបទចម្រៀង...",
        "no_audio": "⚠️ រកមិនឃើញឯកសារសំឡេងសម្រាប់បទនេះទេ។",
        "error": "⚠️ មានបញ្ហាកើតឡើង សូមព្យាយាមម្ដងទៀត។",
        "added_fav": "❤️ បានបញ្ចូលទៅក្នុងបញ្ជីចូលចិត្តរួចរាល់!",
        "removed_fav": "💔 បានដកចេញពីបញ្ជីចូលចិត្ត។",
        "empty_fav": "😶 អ្នកមិនទាន់មានបទដែលចូលចិត្តទេ។ ស្វែងរកបទហើយចុច ❤️ ដើម្បីបញ្ចូល!",
        "empty_hist": "😶 មិនទាន់មានប្រវត្តិស្តាប់ទេ។",
        "fav_title": "❤️ *បញ្ជីចូលចិត្តរបស់អ្នក*",
        "hist_title": "📜 *ប្រវត្តិស្តាប់ថ្មីៗ*",
        "trend_title": "🔥 *បទពេញនិយម*",
        "lang_prompt": "🌐 សូមជ្រើសរើសភាសា / Choose a language:",
        "lang_set": "🌐 ភាសាត្រូវបានប្ដូរទៅជាភាសាខ្មែរ។",
        "admin_only": "⛔ ពាក្យបញ្ជានេះសម្រាប់តែអ្នកគ្រប់គ្រង (admin) ប៉ុណ្ណោះ។",
        "admin_panel": "👑 *Admin Panel*\n\n📊 ចំនួនអ្នកប្រើប្រាស់សរុប: `{users}` នាក់",
        "broadcast_prompt": "📢 សូមផ្ញើសារ (អត្ថបទ រូបភាព ឬវីដេអូ) ដែលអ្នកចង់ Broadcast ទៅកាន់អ្នកប្រើប្រាស់ទាំងអស់។\nវាយ /cancel ដើម្បីបោះបង់។",
        "broadcast_none": "គ្មានសកម្មភាព Broadcast កំពុងដំណើរការទេ។",
        "broadcast_done": "✅ បានផ្ញើទៅកាន់ {ok} នាក់ (បរាជ័យ {fail} នាក់)។",
        "broadcast_cancelled": "❎ បានបោះបង់ការ Broadcast។",
        "ban_usage": "ប្រើ: /ban <user_id>",
        "unban_usage": "ប្រើ: /unban <user_id>",
        "ban_done": "🚫 បានហាមឃាត់អ្នកប្រើប្រាស់ `{uid}`",
        "unban_done": "✅ បានដកហាមឃាត់អ្នកប្រើប្រាស់ `{uid}`",
        "cant_ban_admin": "⛔ មិនអាចហាមឃាត់ admin បានទេ។",
    },
    "en": {
        "welcome": (
            "👋 Welcome to *Music Bot*!\n\n"
            "🔎 Just type a song or artist name, or use /search <name>\n"
            "🔥 /trending — trending tracks\n"
            "❤️ /favorites — your favorites\n"
            "📜 /history — your listening history\n"
            "🌐 /language — change language"
        ),
        "banned": "🚫 Your account has been banned from using this bot.",
        "spam": "⏳ Please slow down a bit before doing that again.",
        "search_prompt": "🔎 Type the song name you want to search.\nExample: `/search apnea`",
        "no_results": "❌ No tracks found for that search. Try again.",
        "searching": "🔎 Searching...",
        "fetching": "📥 Fetching the track...",
        "no_audio": "⚠️ Couldn't find an audio file for this track.",
        "error": "⚠️ Something went wrong. Please try again.",
        "added_fav": "❤️ Added to your favorites!",
        "removed_fav": "💔 Removed from your favorites.",
        "empty_fav": "😶 You have no favorites yet. Search a track and tap ❤️ to add one!",
        "empty_hist": "😶 No listening history yet.",
        "fav_title": "❤️ *Your favorites*",
        "hist_title": "📜 *Recent history*",
        "trend_title": "🔥 *Trending tracks*",
        "lang_prompt": "🌐 Choose a language / សូមជ្រើសរើសភាសា:",
        "lang_set": "🌐 Language set to English.",
        "admin_only": "⛔ This command is admin-only.",
        "admin_panel": "👑 *Admin Panel*\n\n📊 Total users: `{users}`",
        "broadcast_prompt": "📢 Send the message (text/photo/video) you want to broadcast to all users.\nType /cancel to abort.",
        "broadcast_none": "No broadcast is currently in progress.",
        "broadcast_done": "✅ Sent to {ok} users (failed for {fail}).",
        "broadcast_cancelled": "❎ Broadcast cancelled.",
        "ban_usage": "Usage: /ban <user_id>",
        "unban_usage": "Usage: /unban <user_id>",
        "ban_done": "🚫 Banned user `{uid}`",
        "unban_done": "✅ Unbanned user `{uid}`",
        "cant_ban_admin": "⛔ You can't ban an admin.",
    },
}


def t(lang: str, key: str, **kwargs) -> str:
    s = TXT.get(lang, TXT["en"]).get(key, key)
    return s.format(**kwargs) if kwargs else s


# ───────────────────────── DATABASE ─────────────────────────

def db_connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def db_init():
    with closing(db_connect()) as conn, conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                lang TEXT DEFAULT 'km',
                banned INTEGER DEFAULT 0,
                joined_at TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS favorites (
                user_id INTEGER,
                track_id TEXT,
                title TEXT,
                artist TEXT,
                added_at TEXT,
                PRIMARY KEY (user_id, track_id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                track_id TEXT,
                title TEXT,
                artist TEXT,
                played_at TEXT
            )
        """)


def db_upsert_user(user_id: int, username: str):
    with closing(db_connect()) as conn, conn:
        row = conn.execute("SELECT user_id, lang FROM users WHERE user_id=?", (user_id,)).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO users (user_id, username, lang, banned, joined_at) VALUES (?,?,?,0,?)",
                (user_id, username, "km", datetime.now(timezone.utc).isoformat()),
            )
            return "km"
        else:
            conn.execute("UPDATE users SET username=? WHERE user_id=?", (username, user_id))
            return row["lang"] or "km"


def db_get_lang(user_id: int) -> str:
    with closing(db_connect()) as conn:
        row = conn.execute("SELECT lang FROM users WHERE user_id=?", (user_id,)).fetchone()
        return row["lang"] if row and row["lang"] else "km"


def db_set_lang(user_id: int, lang: str):
    with closing(db_connect()) as conn, conn:
        conn.execute("UPDATE users SET lang=? WHERE user_id=?", (lang, user_id))


def db_is_banned(user_id: int) -> bool:
    with closing(db_connect()) as conn:
        row = conn.execute("SELECT banned FROM users WHERE user_id=?", (user_id,)).fetchone()
        return bool(row and row["banned"])


def db_set_banned(user_id: int, banned: bool):
    with closing(db_connect()) as conn, conn:
        conn.execute("UPDATE users SET banned=? WHERE user_id=?", (1 if banned else 0, user_id))


def db_all_user_ids():
    with closing(db_connect()) as conn:
        return [r["user_id"] for r in conn.execute("SELECT user_id FROM users").fetchall()]


def db_user_count():
    with closing(db_connect()) as conn:
        return conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]


def db_add_favorite(user_id: int, track_id: str, title: str, artist: str):
    with closing(db_connect()) as conn, conn:
        conn.execute(
            "INSERT OR IGNORE INTO favorites (user_id, track_id, title, artist, added_at) VALUES (?,?,?,?,?)",
            (user_id, track_id, title, artist, datetime.now(timezone.utc).isoformat()),
        )


def db_remove_favorite(user_id: int, track_id: str):
    with closing(db_connect()) as conn, conn:
        conn.execute("DELETE FROM favorites WHERE user_id=? AND track_id=?", (user_id, track_id))


def db_is_favorite(user_id: int, track_id: str) -> bool:
    with closing(db_connect()) as conn:
        row = conn.execute(
            "SELECT 1 FROM favorites WHERE user_id=? AND track_id=?", (user_id, track_id)
        ).fetchone()
        return row is not None


def db_list_favorites(user_id: int, limit=20):
    with closing(db_connect()) as conn:
        return conn.execute(
            "SELECT * FROM favorites WHERE user_id=? ORDER BY added_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()


def db_add_history(user_id: int, track_id: str, title: str, artist: str):
    with closing(db_connect()) as conn, conn:
        conn.execute(
            "INSERT INTO history (user_id, track_id, title, artist, played_at) VALUES (?,?,?,?,?)",
            (user_id, track_id, track_id, title, artist, datetime.now(timezone.utc).isoformat()),
        ) if False else conn.execute(
            "INSERT INTO history (user_id, track_id, title, artist, played_at) VALUES (?,?,?,?,?)",
            (user_id, track_id, title, artist, datetime.now(timezone.utc).isoformat()),
        )


def db_list_history(user_id: int, limit=15):
    with closing(db_connect()) as conn:
        return conn.execute(
            "SELECT * FROM history WHERE user_id=? ORDER BY played_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()


# ───────────────────────── ANTI-SPAM ─────────────────────────

_spam_tracker: dict[int, list[float]] = {}


def is_spamming(user_id: int) -> bool:
    now = time.time()
    hits = _spam_tracker.setdefault(user_id, [])
    hits[:] = [h for h in hits if now - h < SPAM_WINDOW_SECONDS]
    hits.append(now)
    return len(hits) > SPAM_MAX_ACTIONS


# ───────────────────────── FREE TO USE API ─────────────────────────

_http = httpx.AsyncClient(timeout=20.0, base_url=API_BASE)

_URL_RE = re.compile(r"https?://\S+")


def _find_audio_url(obj) -> str | None:
    best = None
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            for k, v in cur.items():
                key = str(k).lower()
                if isinstance(v, str) and _URL_RE.match(v):
                    if any(w in key for w in ("mp3", "audio", "download", "stream", "file", "url")):
                        if v.lower().endswith((".mp3", ".wav", ".m4a", ".ogg")):
                            return v
                        if best is None and any(w in key for w in ("mp3", "audio", "download", "stream")):
                            best = v
                stack.append(v)
        elif isinstance(cur, list):
            stack.extend(cur)
    return best


def _artist_names(track: dict) -> str:
    artists = track.get("artists") or []
    names = []
    for a in artists:
        try:
            names.append(a[1]["name"])
        except Exception:
            pass
    return ", ".join(names) if names else "Unknown Artist"


def _thumb_url(track: dict) -> str | None:
    th = track.get("thumbnails") or {}
    return th.get("md") or th.get("sm")


async def api_search(query: str, limit=30, order="views", sort="desc"):
    r = await _http.get("/music/tracks/search", params={
        "query": query, "limit": limit, "order": order, "sort": sort,
    })
    r.raise_for_status()
    return r.json().get("data", [])


async def api_trending(limit=20):
    r = await _http.get("/music/tracks/all", params={
        "limit": limit, "order": "plays", "sort": "desc",
    })
    r.raise_for_status()
    return r.json().get("data", [])


async def api_get_track(track_id: str):
    r = await _http.get(f"/music/tracks/{track_id}")
    r.raise_for_status()
    return r.json().get("data")


# ───────────────────────── UI HELPERS ─────────────────────────

def results_keyboard(tracks: list, query: str, page: int, lang: str) -> InlineKeyboardMarkup:
    start = page * RESULTS_PER_PAGE
    chunk = tracks[start:start + RESULTS_PER_PAGE]
    rows = []
    for tr in chunk:
        title = tr.get("title", "?")
        artist = _artist_names(tr)
        label = f"🎵 {title} — {artist}"
        if len(label) > 60:
            label = label[:57] + "..."
        rows.append([InlineKeyboardButton(label, callback_data=f"trk:{tr['id']}")])
    nav = []
    if start > 0:
        nav.append(InlineKeyboardButton("⬅️", callback_data=f"pg:{query}:{page-1}"))
    if start + RESULTS_PER_PAGE < len(tracks):
        nav.append(InlineKeyboardButton("➡️", callback_data=f"pg:{query}:{page+1}"))
    if nav:
        rows.append(nav)
    return InlineKeyboardMarkup(rows)


def track_keyboard(track_id: str, user_id: int, lang: str) -> InlineKeyboardMarkup:
    fav = db_is_favorite(user_id, track_id)
    fav_btn = InlineKeyboardButton(
        "💔 Unfavorite" if fav else "❤️ Favorite",
        callback_data=f"unfav:{track_id}" if fav else f"fav:{track_id}",
    )
    return InlineKeyboardMarkup([[fav_btn]])


_search_cache: dict[str, list] = {}


def _cache_key(chat_id: int, query: str) -> str:
    return f"{chat_id}:{query.lower()}"


# ───────────────────────── GUARDS ─────────────────────────

async def guarded(update: Update) -> tuple[bool, str]:
    user = update.effective_user
    lang = db_upsert_user(user.id, user.username or user.first_name or "")
    if db_is_banned(user.id):
        if update.message:
            await update.message.reply_text(t(lang, "banned"))
        return False, lang
    if is_spamming(user.id):
        if update.message:
            await update.message.reply_text(t(lang, "spam"))
        return False, lang
    return True, lang


# ───────────────────────── COMMAND HANDLERS ─────────────────────────

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ok, lang = await guarded(update)
    if not ok:
        return
    await update.message.reply_text(t(lang, "welcome"), parse_mode=ParseMode.MARKDOWN)


async def cmd_language(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ok, lang = await guarded(update)
    if not ok:
        return
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("🇰🇭 ខ្មែរ", callback_data="lang:km"),
        InlineKeyboardButton("🇬🇧 English", callback_data="lang:en"),
    ]])
    await update.message.reply_text(t(lang, "lang_prompt"), reply_markup=kb)


async def do_search(update: Update, lang: str, query: str, chat_id: int, edit_msg=None):
    tracks = await api_search(query)
    _search_cache[_cache_key(chat_id, query)] = tracks
    if not tracks:
        text = t(lang, "no_results")
        if edit_msg:
            await edit_msg.edit_text(text)
        else:
            await update.message.reply_text(text)
        return
    kb = results_keyboard(tracks, query, 0, lang)
    text = f"🔎 *{query}* — {len(tracks)} results"
    if edit_msg:
        await edit_msg.edit_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)
    else:
        await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)


async def cmd_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ok, lang = await guarded(update)
    if not ok:
        return
    query = " ".join(context.args).strip()
    if not query:
        await update.message.reply_text(t(lang, "search_prompt"), parse_mode=ParseMode.MARKDOWN)
        return
    msg = await update.message.reply_text(t(lang, "searching"))
    try:
        await do_search(update, lang, query, update.effective_chat.id, edit_msg=msg)
    except Exception:
        log.exception("search failed")
        await msg.edit_text(t(lang, "error"))


async def text_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ok, lang = await guarded(update)
    if not ok:
        return
    query = (update.message.text or "").strip()
    if not query:
        return
    msg = await update.message.reply_text(t(lang, "searching"))
    try:
        await do_search(update, lang, query, update.effective_chat.id, edit_msg=msg)
    except Exception:
        log.exception("search failed")
        await msg.edit_text(t(lang, "error"))


async def cmd_trending(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ok, lang = await guarded(update)
    if not ok:
        return
    msg = await update.message.reply_text(t(lang, "searching"))
    try:
        tracks = await api_trending()
        if not tracks:
            await msg.edit_text(t(lang, "no_results"))
            return
        _search_cache[_cache_key(update.effective_chat.id, "__trending__")] = tracks
        kb = results_keyboard(tracks, "__trending__", 0, lang)
        await msg.edit_text(t(lang, "trend_title"), parse_mode=ParseMode.MARKDOWN, reply_markup=kb)
    except Exception:
        log.exception("trending failed")
        await msg.edit_text(t(lang, "error"))


async def cmd_favorites(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ok, lang = await guarded(update)
    if not ok:
        return
    rows = db_list_favorites(update.effective_user.id)
    if not rows:
        await update.message.reply_text(t(lang, "empty_fav"))
        return
    lines = [t(lang, "fav_title"), ""]
    kb_rows = []
    for r in rows:
        lines.append(f"🎵 {r['title']} — {r['artist']}")
        kb_rows.append([InlineKeyboardButton(f"▶️ {r['title'][:40]}", callback_data=f"trk:{r['track_id']}")])
    await update.message.reply_text(
        "\n".join(lines), parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(kb_rows)
    )


async def cmd_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ok, lang = await guarded(update)
    if not ok:
        return
    rows = db_list_history(update.effective_user.id)
    if not rows:
        await update.message.reply_text(t(lang, "empty_hist"))
        return
    lines = [t(lang, "hist_title"), ""]
    kb_rows = []
    for r in rows:
        lines.append(f"🎵 {r['title']} — {r['artist']}")
        kb_rows.append([InlineKeyboardButton(f"▶️ {r['title'][:40]}", callback_data=f"trk:{r['track_id']}")])
    await update.message.reply_text(
        "\n".join(lines), parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(kb_rows)
    )


# ───────── ADMIN COMMANDS ─────────

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    lang = db_get_lang(user_id)
    if not is_admin(user_id):
        await update.message.reply_text(t(lang, "admin_only"))
        return
    count = db_user_count()
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 Broadcast", callback_data="adm:broadcast")],
    ])
    await update.message.reply_text(
        t(lang, "admin_panel", users=count), parse_mode=ParseMode.MARKDOWN, reply_markup=kb
    )


async def cmd_ban(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    lang = db_get_lang(user_id)
    if not is_admin(user_id):
        return
    if not context.args:
        await update.message.reply_text(t(lang, "ban_usage"))
        return
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text(t(lang, "ban_usage"))
        return
    if is_admin(target_id):
        await update.message.reply_text(t(lang, "cant_ban_admin"))
        return
    db_set_banned(target_id, True)
    await update.message.reply_text(t(lang, "ban_done", uid=target_id), parse_mode=ParseMode.MARKDOWN)


async def cmd_unban(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    lang = db_get_lang(user_id)
    if not is_admin(user_id):
        return
    if not context.args:
        await update.message.reply_text(t(lang, "unban_usage"))
        return
    try:
        target_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text(t(lang, "unban_usage"))
        return
    db_set_banned(target_id, False)
    await update.message.reply_text(t(lang, "unban_done", uid=target_id), parse_mode=ParseMode.MARKDOWN)


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    lang = db_get_lang(user_id)
    context.user_data.pop("broadcasting", None)
    await update.message.reply_text(t(lang, "broadcast_cancelled"))


# ───────── CALLBACK QUERY & MESSAGE HANDLERS ─────────

async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    user = query.from_user
    lang = db_get_lang(user.id)

    if data.startswith("lang:"):
        new_lang = data.split(":")[1]
        db_set_lang(user.id, new_lang)
        await query.edit_message_text(t(new_lang, "lang_set"))

    elif data.startswith("pg:"):
        _, q_str, page_str = data.split(":", 2)
        page = int(page_str)
        tracks = _search_cache.get(_cache_key(query.message.chat_id, q_str))
        if not tracks:
            await query.edit_message_text(t(lang, "no_results"))
            return
        kb = results_keyboard(tracks, q_str, page, lang)
        await query.edit_message_reply_markup(reply_markup=kb)

    elif data.startswith("trk:"):
        track_id = data.split(":", 1)[1]
        await query.message.reply_chat_action(ChatAction.UPLOAD_DOCUMENT)
        status_msg = await query.message.reply_text(t(lang, "fetching"))
        try:
            track = await api_get_track(track_id)
            if not track:
                await status_msg.edit_text(t(lang, "no_audio"))
                return
            audio_url = _find_audio_url(track)
            if not audio_url:
                await status_msg.edit_text(t(lang, "no_audio"))
                return
            title = track.get("title", "Unknown Title")
            artist = _artist_names(track)
            thumb = _thumb_url(track)

            db_add_history(user.id, track_id, title, artist)

            kb = track_keyboard(track_id, user.id, lang)
            caption = f"🎵 *{title}*\n👤 {artist}"

            if thumb:
                try:
                    if LOG_CHANNEL_ID:
                        await context.bot.send_photo(chat_id=LOG_CHANNEL_ID, photo=thumb, caption=f"Played: {title} - {artist}")
                    await query.message.reply_photo(photo=thumb, caption=caption, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)
                except Exception:
                    await query.message.reply_audio(audio=audio_url, caption=caption, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)
                else:
                    await query.message.reply_audio(audio=audio_url, parse_mode=ParseMode.MARKDOWN)
            else:
                await query.message.reply_audio(audio=audio_url, caption=caption, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

            await status_msg.delete()
        except Exception:
            log.exception("fetch track failed")
            await status_msg.edit_text(t(lang, "error"))

    elif data.startswith("fav:") or data.startswith("unfav:"):
        action, track_id = data.split(":", 1)
        track = await api_get_track(track_id)
        title = track.get("title", "Unknown") if track else "Unknown"
        artist = _artist_names(track) if track else "Unknown"

        if action == "fav":
            db_add_favorite(user.id, track_id, title, artist)
            await query.answer(t(lang, "added_fav"), show_alert=False)
        else:
            db_remove_favorite(user.id, track_id)
            await query.answer(t(lang, "removed_fav"), show_alert=False)

        try:
            kb = track_keyboard(track_id, user.id, lang)
            await query.edit_message_reply_markup(reply_markup=kb)
        except Exception:
            pass

    elif data == "adm:broadcast":
        if not is_admin(user.id):
            return
        context.user_data["broadcasting"] = True
        await query.message.reply_text(t(lang, "broadcast_prompt"))


async def broadcast_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not is_admin(user_id) or not context.user_data.get("broadcasting"):
        await text_search(update, context)
        return

    lang = db_get_lang(user_id)
    context.user_data.pop("broadcasting", None)
    user_ids = db_all_user_ids()
    ok_count = 0
    fail_count = 0

    for uid in user_ids:
        try:
            await update.message.copy(chat_id=uid)
            ok_count += 1
        except Exception:
            fail_count += 1

    await update.message.reply_text(t(lang, "broadcast_done", ok=ok_count, fail=fail_count))


# ───────────────────────── MAIN ─────────────────────────

def main():
    db_init()
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("search", cmd_search))
    app.add_handler(CommandHandler("trending", cmd_trending))
    app.add_handler(CommandHandler("favorites", cmd_favorites))
    app.add_handler(CommandHandler("history", cmd_history))
    app.add_handler(CommandHandler("language", cmd_language))
    app.add_handler(CommandHandler("admin", cmd_admin))
    app.add_handler(CommandHandler("ban", cmd_ban))
    app.add_handler(CommandHandler("unban", cmd_unban))
    app.add_handler(CommandHandler("cancel", cmd_cancel))

    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(filters.PHOTO | filters.VIDEO | filters.TEXT & ~filters.COMMAND, broadcast_message_handler))

    log.info("Bot is starting...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
