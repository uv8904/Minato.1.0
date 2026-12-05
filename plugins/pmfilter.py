from utils import get_size, is_subscribed, is_req_subscribed, group_setting_buttons, get_poster, temp, get_settings, save_group_settings, imdb, is_check_admin, extract_request_content, log_error, clean_filename, generate_season_variations, start_buttons, blue, green, red
from dreamxbotz.util.file_labels import file_button_label, normalize_file_name, episode_tag
from dreamxbotz.util.bot_controls import (
    effective_fsub_channels,
    send_all_allowed,
)
from time import perf_counter
from dreamxbotz.util.message_cleanup import delete_later
from dreamxbotz.util.ai_spell import correct_title as groq_correct_title
from dreamxbotz.util.title_suggest import auto_pick as db_auto_pick_title, suggest as db_title_suggest
from dreamxbotz.util.title_notify import (
    PENDING_TEXT,
    notify_keyboard,
    notify_rows,
    register_notify_request,
    remember_search,
)
from dreamxbotz.util.file_properties import get_name, get_hash
from urllib.parse import quote_plus
import logging
from database.ia_filterdb import invalidate_search_cache, Media, Media2, get_file_details, get_search_results, get_bad_files
from database.config_db import mdb
from database.premium_content_db import premium_content_store
from info import PREMIUM_CONTENT_ENABLED
from pyrogram.errors import FloodWait, UserIsBlocked, MessageNotModified, PeerIdInvalid, ChatAdminRequired, UserNotParticipant
from pyrogram import Client, filters, enums
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, InputMediaPhoto, WebAppInfo
from info import (
    ADMINS, AUTH_REQ_CHANNELS, BIN_CHANNEL, CUSTOM_FILE_CAPTION, DELETE_TIME, EMOJI_MODE,
    GRP_LNK, IS_VERIFY, LANGUAGES, LOG_CHANNEL, MAX_B_TN, MSG_ALRT, MULTIPLE_DB,
    NO_RESULTS_MSG, OWNER_LNK, OWNER_UPI_ID, START_PICS, QR_CODE, QUALITIES, REACTIONS,
    REQST_CHANNEL, SEASONS, STAR_PREMIUM_PLANS, SUBSCRIPTION, SUPPORT_CHAT_ID,
    UPDATE_CHNL_LNK, URL, is_valid_http_url,
)
from Script import script
from pyrogram.errors.exceptions.bad_request_400 import MediaEmpty, PhotoInvalidDimensions, WebpageMediaEmpty
from database.refer import referdb
from database.users_chats_db import db
import asyncio
import html
import re
import math
import random
import pytz
from datetime import datetime, timedelta
lock = asyncio.Lock()

logger = logging.getLogger(__name__)
# PM routing diagnostics were added to this module, but ERROR suppressed every
# info/warning line (including DB fallback warnings). Keep them visible in
# Koyeb/Heroku logs so another silent-routing regression is diagnosable.
logger.setLevel(logging.INFO)



TIMEZONE = "Asia/Kolkata"
BUTTON = {}
BUTTONS = {}
FRESH = {}
BUTTONS0 = {}
BUTTONS1 = {}
BUTTONS2 = {}
SPELL_CHECK = {}
# "chat_id-message_id" -> list of file-DB "did you mean" titles shown as
# buttons (callback_data is 64-byte capped, so only an index travels).
SUGG = {}
# The search keyboard's sort choice is kept per result message so paging and
# filters continue to show the same ordering.
SORTS = {}
RESULT_META = {}

SORT_LABELS = {
    "newest": "Latest",
    "smallest": "Smallest",
    "largest": "Largest",
}

AUDIO_SUB_FILTERS = {
    "dual": ("🌐 Dual/Multi Audio", ("dual audio", "multi audio")),
    "hindub": ("🇮🇳 Hindi Dub", ("hindi dubbed", "hindi dub", "hin dub")),
    "esub": ("📝 English Subs", ("esub", "e sub", "english sub", "eng sub")),
    "hsub": ("📝 Hindi Subs", ("hsub", "h sub", "hindi sub", "hin sub")),
}


@Client.on_message(filters.group & filters.text & filters.incoming)
async def give_filter(client, message):
    if message.from_user is None:
        # Anonymous admins and linked-channel posts have no from_user. They
        # are not searches — and must not crash the handler (the old code hit
        # AttributeError on message.from_user.id before filtering anything).
        return
    if EMOJI_MODE:
        for emoji in (random.choice(REACTIONS), "⚡️"):
            try:
                await message.react(emoji=emoji, big=True)
                break
            except Exception:
                # Reactions are decoration; unsupported/disabled reactions
                # must not swallow the actual group search.
                continue
    await mdb.update_top_messages(message.from_user.id, message.text)
    if message.chat.id != SUPPORT_CHAT_ID:
        settings = await get_settings(message.chat.id)
        try:
            if settings['auto_ffilter']:
                if re.search(r'https?://\S+|www\.\S+|t\.me/\S+', message.text):
                    if await is_check_admin(client, message.chat.id, message.from_user.id):
                        return
                    return await message.delete()
                await auto_filter(client, message)
        except KeyError:
            pass
    else:
        search = message.text
        _, _, total_results = await get_search_results(chat_id=message.chat.id, query=search.lower(), offset=0, filter=True)
        if total_results == 0:
            return
        await message.reply_text(
            f"<b>Hᴇʏ {message.from_user.mention},\n\n"
            f"ʏᴏᴜʀ ʀᴇǫᴜᴇꜱᴛ ɪꜱ ᴀʟʀᴇᴀᴅʏ ᴀᴠᴀɪʟᴀʙʟᴇ ✅\n\n"
            f"📂 ꜰɪʟᴇꜱ ꜰᴏᴜɴᴅ : {str(total_results)}\n"
            f"🔍 ꜱᴇᴀʀᴄʜ :</b> <code>{search}</code>\n\n"
            f"<b>‼️ ᴛʜɪs ɪs ᴀ <u>sᴜᴘᴘᴏʀᴛ ɢʀᴏᴜᴘ</u> sᴏ ᴛʜᴀᴛ ʏᴏᴜ ᴄᴀɴ'ᴛ ɢᴇᴛ ғɪʟᴇs ғʀᴏᴍ ʜᴇʀᴇ...\n\n"
            f"📝 ꜱᴇᴀʀᴄʜ ʜᴇʀᴇ : 👇</b>",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔍 ᴊᴏɪɴ ᴀɴᴅ ꜱᴇᴀʀᴄʜ ʜᴇʀᴇ 🔎", url=GRP_LNK)]])
        )


@Client.on_message(filters.private & filters.text & filters.incoming & ~filters.regex(r"^/"))
async def pm_text(bot, message):
    bot_id = bot.me.id
    content = message.text
    user = message.from_user.first_name if message.from_user else "Unknown"
    user_id = message.from_user.id if message.from_user else 0
    if EMOJI_MODE:
        try:
            await message.react(emoji=random.choice(REACTIONS), big=True)
        except Exception:
            try:
                await message.react(emoji="⚡️", big=True)
            except Exception:
                pass
    if content.startswith(("#")):
        return
    if len(content) >= 100:
        return await message.reply_text("Please send a shorter title (under 100 characters).")
    try:
        await bot.send_chat_action(message.chat.id, enums.ChatAction.TYPING)
    except Exception:
        pass
    try:
        await mdb.update_top_messages(user_id, content)
    except Exception as e:
        logger.warning(f"pm_text: update_top_messages failed for {user_id}: {e}")
    # --- Check PM search status with safe fallback ---
    try:
        pm_search = await db.pm_search_status(bot_id)
    except Exception as e:
        logger.warning(f"pm_text: pm_search_status failed: {e}, fallback to True")
        pm_search = True
    # Log for debugging normal vs admin
    logger.info("PM search from user %s; enabled=%s", user_id, pm_search)
    if pm_search:
        try:
            await auto_filter(bot, message)
        except Exception as e:
            logger.error("PM search failed for user %s (%s)", user_id, type(e).__name__)
            try:
                await message.reply_text("<b>Something went wrong.</b> Please try again.", parse_mode=enums.ParseMode.HTML)
            except Exception:
                logger.warning("Could not send PM search error")
    else:
        try:
            grp_link = GRP_LNK if GRP_LNK and GRP_LNK.startswith("http") else "https://t.me/movie_requestss_group"
            await message.reply_text(
                text=(
                    f"<b>🙋 ʜᴇʏ {user} 😍 ,\n\n"
                    "𝒀𝒐𝒖 𝒄𝒂𝒏 𝒔𝒆𝒂𝒓𝒄𝒉 𝒇𝒐𝒓 𝒎𝒐𝒗𝒊𝒆𝒔 𝒐𝒏𝒍𝒚 𝒐𝒏 𝒐𝒖𝒓 𝑴𝒐𝒗𝒊𝒆 𝑮𝒓𝒐𝒖𝒑. 𝒀𝒐𝒖 𝒂𝒓𝒆 𝒏𝒐𝒕 𝒂𝒍𝒍𝒐𝒘𝒆𝒅 𝒕𝒐 𝒔𝒆𝒂𝒓𝒄𝒉 𝒇𝒐𝒓 𝒎𝒐𝒗𝒊𝒆𝒔 𝒐𝒏 𝑫𝒊𝒓𝒆𝒄𝒕 𝑩𝒐𝒕. 𝑷𝒍𝒆𝒂𝒔𝒆 𝒋𝒐𝒊𝒏 𝒐𝒖𝒓 𝒎𝒐𝒗𝒊𝒆 𝒈𝒓𝒐𝒖𝒑 𝒃𝒚 𝒄𝒍𝒊𝒄𝒌𝒊𝒏𝒈 𝒐𝒏 𝒕𝒉𝒆  𝑹𝑬𝑸𝑼𝑬𝑺𝑻 𝑯𝑬𝑹𝑬 𝒃𝒖𝒕𝒕𝒐𝒏 𝒈𝒊𝒗𝒆𝒏 𝒃𝒆𝒍𝒐𝒘 𝒂𝒏𝒅 𝒔𝒆𝒂𝒓𝒄𝒉 𝒚𝒐𝒖𝒓 𝒇𝒂𝒗𝒐𝒓𝒊𝒕𝒆 𝒎𝒐𝒗𝒊𝒆 𝒕𝒉𝒆𝒓𝒆 👇\n\n"
                    "<blockquote>"
                    "आप केवल हमारे 𝑴𝒐𝒗𝒊𝒆 𝑮𝒓𝒐𝒖𝒑 पर ही 𝑴𝒐𝒗𝒊𝒆 𝑺𝒆𝒂𝒓𝒄𝒉 कर सकते हो । "
                    "आपको 𝑫𝒊𝒓𝒆𝒄𝒕 𝑩𝒐𝒕 पर 𝑴𝒐𝒗𝒊𝒆 𝑺𝒆𝒂𝒓𝒄𝒉 करने की 𝑷𝒆𝒓𝒎𝒊𝒔𝒔𝒊𝒐𝒏 नहीं है कृपया नीचे दिए गए 𝑹𝑬𝑸𝑼𝑬𝑺𝑻 𝑯𝑬𝑹𝑬 वाले 𝑩𝒖𝒕𝒕𝒐𝒏 पर क्लिक करके हमारे 𝑴𝒐𝒗𝒊𝒆 𝑮𝒓𝒐𝒖𝒑 को 𝑱𝒐𝒊𝒏 करें और वहां पर अपनी मनपसंद 𝑴𝒐𝒗𝒊𝒆 𝑺𝒆𝒂𝒓𝒄𝒉 सर्च करें ।"
                    "</blockquote></b>"
                ), reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("📝 ʀᴇǫᴜᴇsᴛ ʜᴇʀᴇ ", url=grp_link)]]))
        except Exception as e:
            logger.warning(f"pm_text: reply PM disabled message failed: {e}")



@Client.on_callback_query(filters.regex(r"^reffff"))
async def refercall(bot, query):
    points = await referdb.get_refer_points(query.from_user.id)
    btn = [[
        InlineKeyboardButton(
            'invite link', url=f'https://telegram.me/share/url?url=https://t.me/{bot.me.username}?start=reff_{query.from_user.id}&text=Hello%21%20Experience%20a%20bot%20that%20offers%20a%20vast%20library%20of%20unlimited%20movies%20and%20series.%20%F0%9F%98%83'),
        InlineKeyboardButton(
            f'⏳ {points}', callback_data='ref_point'),
        InlineKeyboardButton('🏠 Home', callback_data='start')
    ]]
    reply_markup = InlineKeyboardMarkup(btn)
    await _edit_start_panel(
        query.message,
        text=f'Your referral link:\n\nhttps://t.me/{bot.me.username}?start=reff_{query.from_user.id}\n\nShare it with friends to earn referral points.',
        reply_markup=reply_markup,
    )
    await query.answer()


def search_file_label(file):
    """Inline-button label of one result file: ``{size} • {SxxExx/Exx} • {name}``.

    Thin wrapper over :mod:`dreamxbotz.util.file_labels` kept under the name
    this module has exposed since the buttons-only search page.
    """
    return file_button_label(getattr(file, 'file_name', None), get_size(file.file_size))


# ===== Premium Exclusive Helpers (Early Access) =====
async def is_premium_locked_query(query: str):
    """Return locked premium doc if query matches exclusive content, else None."""
    if not PREMIUM_CONTENT_ENABLED:
        return None
    if not query or not query.strip():
        return None
    try:
        return await premium_content_store.find_locked_for_query(query)
    except Exception as e:
        logger.debug(f"premium check failed: {e}")
        return None

async def show_premium_lock(client, message, locked_doc, progress_msg=None):
    """Show lock screen for normal users when they search premium-exclusive title."""
    title = locked_doc.get("display_title") or locked_doc.get("keyword") or "This content"
    keyword = locked_doc.get("keyword") or locked_doc.get("_id") or title
    # increment hit count (fire and forget)
    try:
        await premium_content_store.increment_hit(keyword)
    except Exception:
        pass
    caption = script.PREMIUM_LOCK_TXT.format(title=html.escape(title))
    # Buttons: TWO unlock options (free shortlink-verify + buy premium), then
    # trial/fampay, notify-when-public and close.
    buttons = [
        [green("🆓 ꜰʀᴇᴇ — ᴠᴇʀɪꜰʏ & ᴜɴʟᴏᴄᴋ", callback_data=f"pcunlock#{keyword[:50]}")],
        [green("💎 ʙᴜʏ ᴘʀᴇᴍɪᴜᴍ — ɪɴsᴛᴀɴᴛ ᴀᴄᴄᴇss", callback_data="premium_info")],
        [blue("⚡ ꜰᴀᴍᴘᴀʏ — ᴀᴜᴛᴏ ᴀᴘᴘʀᴏᴠᴀʟ", callback_data="fampay_info"), blue("🎁 ꜰʀᴇᴇ ᴛʀɪᴀʟ", callback_data="give_trial")],
        [blue("🔔 ɴᴏᴛɪꜰʏ ᴡʜᴇɴ ᴘᴜʙʟɪᴄ", callback_data=f"premium_notify#{keyword[:30]}"), red("🚫 ᴄʟᴏsᴇ", callback_data="close_data")],
    ]
    # Add trending hint
    try:
        if progress_msg:
            await progress_msg.delete()
    except Exception:
        pass
    try:
        # try to send with poster if available via get_poster
        poster = None
        try:
            imdb_data = await get_poster(title, file=None)
            if imdb_data and imdb_data.get('poster'):
                poster = imdb_data.get('poster')
        except Exception:
            poster = None
        if poster:
            try:
                k = await message.reply_photo(photo=poster, caption=caption, reply_markup=InlineKeyboardMarkup(buttons), parse_mode=enums.ParseMode.HTML)
                delete_later(300, k, message)
                return k
            except Exception:
                pass
        k = await message.reply_text(text=caption, reply_markup=InlineKeyboardMarkup(buttons), parse_mode=enums.ParseMode.HTML, disable_web_page_preview=True)
        delete_later(300, k, message)
        return k
    except Exception as e:
        logger.warning(f"premium lock send failed: {e}")
        try:
            k = await message.reply_text(caption, parse_mode=enums.ParseMode.HTML, disable_web_page_preview=True)
            return k
        except Exception:
            return None

async def is_user_premium(user_id: int) -> bool:
    try:
        return await db.has_premium_access(user_id)
    except Exception:
        return False


async def is_user_unlocked(user_id: int, locked_doc) -> bool:
    """True when the user already passed the free shortlink-verify for this title."""
    if not locked_doc:
        return False
    try:
        keyword = locked_doc.get("keyword") or locked_doc.get("_id") or ""
        return await premium_content_store.is_verified_user(keyword, user_id)
    except Exception:
        return False


async def can_access_locked(user_id: int, locked_doc) -> bool:
    """Premium, admin, or shortlink-verified users pass the gate."""
    if not locked_doc:
        return True
    if user_id in ADMINS:
        return True
    if await is_user_premium(user_id):
        return True
    return await is_user_unlocked(user_id, locked_doc)


async def build_search_buttons(key, files, offset, next_offset, total_results, req_user_id, settings, sort_by="newest", with_catalog=False):
    """Keyboard for one page of auto-filter results.

    The top rows keep the PM/send shortcuts, existing quality/language/season
    filters, and the newer audio/subtitle, sort and help actions easy to find.
    Every file gets its own ``{size} • {SxxExx/Exx} • {filename}`` button; file
    links are never added to the result caption.
    """
    btn = []
    for file in files:
        fname = normalize_file_name(getattr(file, 'file_name', None)) or "File"
        btn.append([
            InlineKeyboardButton(
                text=file_button_label(fname, get_size(file.file_size)),
                callback_data=f'file#{file.file_id}'
            )
        ])

    btn.insert(0, [
        blue('Quality', callback_data=f"qualities#{key}"),
        blue('Language', callback_data=f"languages#{key}"),
        blue('Season', callback_data=f"seasons#{key}")
    ])

    # Both shortcuts stay on the top row for everybody: non-premium users get
    # the premium purchase prompt when they tap "Sᴇɴᴅ Aʟʟ".
    btn.insert(0, [
        green("⚡ Check Bot PM ⚡", url=f"https://t.me/{temp.U_NAME}"),
        green("Sᴇɴᴅ Aʟʟ", callback_data=f"confirmfiles#{key}")
    ])

    sort_label = SORT_LABELS.get(sort_by, SORT_LABELS["newest"])
    btn.insert(2, [
        blue("🎧 Audio/Subs", callback_data=f"audiosubs#{key}"),
        blue(f"↕ Sort: {sort_label}", callback_data=f"sort#{key}"),
        blue("📄 Details", callback_data=f"searchdetails#{key}")
    ])

    try:
        limit = 10 if settings.get('max_btn', True) else int(MAX_B_TN)
    except Exception:
        limit = 10

    total = int(total_results)
    total_pages = math.ceil(total / limit) if total > 0 else 1
    curr_page = math.ceil(int(offset) / limit) + 1
    RESULT_META[key] = {
        "total": total,
        "page": curr_page,
        "pages": total_pages,
        "showing": len(files),
        "sort_by": sort_by if sort_by in SORT_LABELS else "newest",
    }

    if total_pages > 1:
        if int(offset) <= 0:
            prev_offset = None
        elif int(offset) <= limit:
            prev_offset = 0
        else:
            prev_offset = int(offset) - limit

        try:
            n_off = int(next_offset) if next_offset != "" else 0
        except Exception:
            n_off = 0

        req_id = req_user_id if req_user_id else 0

        back_btn = blue("« BACK", callback_data=f"next_{req_id}_{key}_{prev_offset}") if prev_offset is not None else blue("« BACK", callback_data="pages_first")
        page_btn = blue(f"🗓 {curr_page}/{total_pages}", callback_data="pages")
        next_btn = blue("NEXT »", callback_data=f"next_{req_id}_{key}_{n_off}") if n_off > 0 else blue("NEXT »", callback_data="pages_last")

        btn.append([back_btn, page_btn, next_btn])

    if with_catalog and len(f"menu:q:{key}".encode("utf-8")) <= 64:
        btn.append([blue("🎬 Browse title cards", callback_data=f"menu:q:{key}"),
                    blue("🔍 New search", callback_data="menu:search")])
    return btn


async def show_search_buttons(query, btn):
    """Apply a freshly built result keyboard to the (edited) result message.

    Results are buttons-only now, so a page / filter change only swaps the
    keyboard - the caption with its links is never rewritten.
    """
    try:
        await query.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(btn))
    except MessageNotModified:
        pass


async def _can_manage_search_controls(query):
    """Keep result filters scoped to the user whose request created the result."""
    reply = getattr(query.message, "reply_to_message", None)
    owner = getattr(getattr(reply, "from_user", None), "id", None)
    if owner not in (None, 0, query.from_user.id):
        await query.answer(
            script.ALRT_TXT.format(query.from_user.first_name), show_alert=True
        )
        return False
    return True


def _active_search_query(key):
    """Return the current filters for a result message, or its original query."""
    active = BUTTONS.get(key)
    return active if active is not None else FRESH.get(key)


def _append_search_terms(query, terms):
    """Add one or more searchable tags while retaining OR-style query variants."""
    bases = query if isinstance(query, (list, tuple)) else [query]
    return list(dict.fromkeys(
        f"{base.strip()} {term}".strip()
        for base in bases if str(base or "").strip()
        for term in terms
    ))


async def _display_search_query(query, key, search):
    """Run a filter/sort query and replace only the result keyboard."""
    if not search:
        return await query.answer(
            script.OLD_ALRT_TXT.format(query.from_user.first_name), show_alert=True
        )
    sort_by = SORTS.get(key, "newest")
    files, next_offset, total = await get_search_results(
        query.message.chat.id, search, offset=0, filter=True, sort_by=sort_by
    )
    if not files:
        return await query.answer("🚫 ɴᴏ ꜰɪʟᴇꜱ ᴡᴇʀᴇ ꜰᴏᴜɴᴅ 🚫", show_alert=True)

    BUTTONS[key] = search
    temp.GETALL[key] = files
    settings = await get_settings(query.message.chat.id)
    btn = await build_search_buttons(
        key=key,
        files=files,
        offset=0,
        next_offset=next_offset,
        total_results=total,
        req_user_id=query.from_user.id,
        settings=settings,
        sort_by=sort_by,
        with_catalog=getattr(query.message.chat, "type", None) == enums.ChatType.PRIVATE,
    )
    await show_search_buttons(query, btn)
    await query.answer()


@Client.on_callback_query(filters.regex(r"^next"))
async def next_page(bot, query):
    ident, req, key, offset = query.data.split("_")
    if int(req) not in [query.from_user.id, 0]:
        return await query.answer(script.ALRT_TXT.format(query.from_user.first_name), show_alert=True)
    try:
        offset = int(offset)
    except:
        offset = 0
    if BUTTONS.get(key) != None:
        search = BUTTONS.get(key)
    else:
        search = FRESH.get(key)
    if not search:
        await query.answer(script.OLD_ALRT_TXT.format(query.from_user.first_name), show_alert=True)
        return
    sort_by = SORTS.get(key, "newest")
    files, n_offset, total = await get_search_results(
        query.message.chat.id, search, offset=offset, filter=True, sort_by=sort_by
    )
    try:
        n_offset = int(n_offset)
    except:
        n_offset = 0

    if not files:
        return
    temp.GETALL[key] = files
    temp.SHORT[query.from_user.id] = query.message.chat.id
    settings = await get_settings(query.message.chat.id)

    btn = await build_search_buttons(
        key=key,
        files=files,
        offset=offset,
        next_offset=n_offset,
        total_results=total,
        req_user_id=int(req),
        settings=settings,
        sort_by=sort_by,
        with_catalog=getattr(query.message.chat, "type", None) == enums.ChatType.PRIVATE,
    )

    await show_search_buttons(query, btn)
    await query.answer()


@Client.on_callback_query(filters.regex(r"^spol"))
async def advantage_spoll_choker(bot, query):
    _, id, user = query.data.split('#')
    if int(user) != 0 and query.from_user.id != int(user):
        return await query.answer(script.ALRT_TXT.format(query.from_user.first_name), show_alert=True)
    movies = await get_poster(id, id=True)
    movie = movies.get('title')
    movie = re.sub(r"[:-]", " ", movie)
    movie = re.sub(r"\s+", " ", movie).strip()
    await query.answer(script.TOP_ALRT_MSG)
    files, offset, total_results = await get_search_results(query.message.chat.id, movie, offset=0, filter=True)
    if files:
        k = (movie, files, offset, total_results)
        await auto_filter(bot, query, k)
    else:
        reqstr1 = query.from_user.id if query.from_user else 0
        reqstr = await bot.get_users(reqstr1)
        if NO_RESULTS_MSG:
            try:
                await bot.send_message(chat_id=BIN_CHANNEL, text=script.NORSLTS.format(reqstr.id, reqstr.mention, movie))
            except Exception as e:
                print(f"Error In Spol - {e}   Make Sure Bot Admin BIN CHANNEL")
        notify_key = f"{query.message.chat.id}-{query.message.id}"
        remember_search(notify_key, movie)
        btn = notify_keyboard(notify_key, query.from_user.id if query.from_user else 0, movie)
        k = await query.message.edit(script.MVE_NT_FND, reply_markup=btn)
        delete_later(120, k)

@Client.on_callback_query(filters.regex(r"^sdb#"))
async def spell_db_cb_handler(bot, query):
    """Coloured "did you mean" button - searches the file DB with the
    suggested (correct) title and shows the result directly."""
    try:
        _, key, index_s, user = query.data.split("#")
    except ValueError:
        return await query.answer()
    if int(user) != 0 and query.from_user.id != int(user):
        return await query.answer(script.ALRT_TXT.format(query.from_user.first_name), show_alert=True)
    try:
        index = int(index_s)
    except ValueError:
        index = 0
    titles = SUGG.get(key) or []
    if not titles or not 0 <= index < len(titles):
        await query.answer(script.OLD_ALRT_TXT.format(query.from_user.first_name), show_alert=True)
        return
    title = titles[index]
    await query.answer("🔍 sᴀʀᴄʜɴɢ...")
    files, offset, total_results = await get_search_results(query.message.chat.id, title, offset=0, filter=True)
    if not files:
        reqstr1 = query.from_user.id if query.from_user else 0
        try:
            reqstr = await bot.get_users(reqstr1)
        except Exception:
            reqstr = None
        if NO_RESULTS_MSG and reqstr:
            try:
                await bot.send_message(chat_id=BIN_CHANNEL, text=script.NORSLTS.format(reqstr.id, reqstr.mention, title))
            except Exception as e:
                print(f"Error In Sdb - {e}   Make Sure Bot Admin BIN CHANNEL")
        notify_key = f"{query.message.chat.id}-{query.message.id}"
        remember_search(notify_key, title)
        btn = notify_keyboard(notify_key, query.from_user.id if query.from_user else 0, title)
        k = await query.message.edit(script.MVE_NT_FND, reply_markup=btn)
        delete_later(120, k)
        return
    # The user's original message must still exist (auto_filter replies to it).
    if not getattr(query.message, "reply_to_message", None):
        try:
            await query.message.delete()
        except Exception:
            pass
        await query.answer(script.OLD_ALRT_TXT.format(query.from_user.first_name), show_alert=True)
        return
    k = (title, files, offset, total_results)
    await auto_filter(bot, query, k)


# Qualities
@Client.on_callback_query(filters.regex(r"^qualities#"))
async def qualities_cb_handler(client: Client, query: CallbackQuery):
    try:
        if int(query.from_user.id) not in [query.message.reply_to_message.from_user.id, 0]:
            return await query.answer(
                f"⚠️ ʜᴇʟʟᴏ {query.from_user.first_name},\n"
                f"ᴛʜɪꜱ ɪꜱ ɴᴏᴛ ʏᴏᴜʀ ᴍᴏᴠɪᴇ ʀᴇǫᴜᴇꜱᴛ,\nʀᴇǫᴜᴇꜱᴛ ʏᴏᴜʀ'ꜱ...",
                show_alert=True,
            )
    except:
        pass

    _, key = query.data.split("#")
    search = FRESH.get(key)
    search = search.replace(' ', '_')

    btn = []
    for i in range(0, len(QUALITIES), 2):
        q1 = QUALITIES[i]
        row = [blue(q1, callback_data=f"fq#{q1.lower()}#{key}")]
        if i + 1 < len(QUALITIES):
            q2 = QUALITIES[i + 1]
            row.append(blue(q2, callback_data=f"fq#{q2.lower()}#{key}"))
        btn.append(row)

    btn.insert(0, [
        blue("⇊ ꜱᴇʟᴇᴄᴛ ǫᴜᴀʟɪᴛʏ ⇊", callback_data="ident")
    ])
    btn.append([
        red("↭ ʙᴀᴄᴋ ᴛᴏ ꜰɪʟᴇs ↭",
            callback_data=f"fq#homepage#{key}")
    ])

    await query.edit_message_reply_markup(InlineKeyboardMarkup(btn))


@Client.on_callback_query(filters.regex(r"^fq#"))
async def filter_qualities_cb_handler(client: Client, query: CallbackQuery):
    _, qual, key = query.data.split("#")
    search = FRESH.get(key)
    search = search.replace("_", " ")
    baal = qual in search
    if baal:
        search = search.replace(qual, "")
    else:
        search = search
    req = query.from_user.id
    chat_id = query.message.chat.id
    message = query.message
    try:
        if int(query.from_user.id) not in [query.message.reply_to_message.from_user.id, 0]:
            return await query.answer(f"⚠️ ʜᴇʟʟᴏ {query.from_user.first_name},\nᴛʜɪꜱ ɪꜱ ɴᴏᴛ ʏᴏᴜʀ ᴍᴏᴠɪᴇ ʀᴇǫᴜᴇꜱᴛ,\nʀᴇǫᴜᴇꜱᴛ ʏᴏᴜʀ'ꜱ...", show_alert=True,)
    except:
        pass
    if qual != "homepage":
        search = f"{search} {qual}"
    BUTTONS[key] = search
    files, offset, total_results = await get_search_results(
        chat_id, search, offset=0, filter=True, sort_by=SORTS.get(key, "newest")
    )
    if not files:
        await query.answer("🚫 ɴᴏ ꜰɪʟᴇꜱ ᴡᴇʀᴇ ꜰᴏᴜɴᴅ 🚫", show_alert=1)
        return
    temp.GETALL[key] = files
    settings = await get_settings(message.chat.id)

    btn = await build_search_buttons(
        key=key,
        files=files,
        offset=0,
        next_offset=offset,
        total_results=total_results,
        req_user_id=req,
        settings=settings,
        sort_by=SORTS.get(key, "newest"),
        with_catalog=getattr(query.message.chat, "type", None) == enums.ChatType.PRIVATE,
    )

    await show_search_buttons(query, btn)
    await query.answer()

# languages


@Client.on_callback_query(filters.regex(r"^languages#"))
async def languages_cb_handler(client: Client, query: CallbackQuery):
    try:
        if int(query.from_user.id) not in [query.message.reply_to_message.from_user.id, 0]:
            return await query.answer(
                f"⚠️ ʜᴇʟʟᴏ {query.from_user.first_name},\n"
                f"ᴛʜɪꜱ ɪꜱ ɴᴏᴛ ʏᴏᴜʀ ᴍᴏᴠɪᴇ ʀᴇǫᴜᴇꜱᴛ,\nʀᴇǫᴜᴇꜱᴛ ʏᴏᴜʀ'ꜱ...",
                show_alert=True,
            )
    except:
        pass

    _, key = query.data.split("#")
    search = FRESH.get(key)
    search = search.replace(' ', '_')

    items = list(LANGUAGES.items())
    btn = []

    for i in range(0, len(items), 2):
        name1, code1 = items[i]
        row = [blue(name1, callback_data=f"fl#{code1}#{key}")]
        if i + 1 < len(items):
            name2, code2 = items[i + 1]
            row.append(blue(name2, callback_data=f"fl#{code2}#{key}"))
        btn.append(row)

    btn.insert(0, [blue("⇊ ꜱᴇʟᴇᴄᴛ ʟᴀɴɢᴜᴀɢᴇ ⇊", callback_data="ident")])
    btn.append([red("↭ ʙᴀᴄᴋ ᴛᴏ ꜰɪʟᴇs ↭", callback_data=f"fl#homepage#{key}")])

    await query.edit_message_reply_markup(InlineKeyboardMarkup(btn))


@Client.on_callback_query(filters.regex(r"^fl#"))
async def filter_languages_cb_handler(client: Client, query: CallbackQuery):
    _, lang, key = query.data.split("#")
    search = FRESH.get(key)
    search = search.replace("_", " ")
    baal = lang in search
    if baal:
        search = search.replace(lang, "")
    else:
        search = search
    req = query.from_user.id
    chat_id = query.message.chat.id
    message = query.message
    try:
        if int(query.from_user.id) not in [query.message.reply_to_message.from_user.id, 0]:
            return await query.answer(f"⚠️ ʜᴇʟʟᴏ {query.from_user.first_name},\nᴛʜɪꜱ ɪꜱ ɴᴏᴛ ʏᴏᴜʀ ᴍᴏᴠɪᴇ ʀᴇǫᴜᴇꜱᴛ,\nʀᴇǫᴜᴇꜱᴛ ʏᴏᴜʀ'ꜱ...", show_alert=True,)
    except:
        pass
    if lang != "homepage":
        search = f"{search} {lang}"
    BUTTONS[key] = search
    files, offset, total_results = await get_search_results(
        chat_id, search, offset=0, filter=True, sort_by=SORTS.get(key, "newest")
    )
    if not files:
        await query.answer("🚫 ɴᴏ ꜰɪʟᴇꜱ ᴡᴇʀᴇ ꜰᴏᴜɴᴅ 🚫", show_alert=1)
        return
    temp.GETALL[key] = files
    settings = await get_settings(message.chat.id)

    btn = await build_search_buttons(
        key=key,
        files=files,
        offset=0,
        next_offset=offset,
        total_results=total_results,
        req_user_id=req,
        settings=settings,
        sort_by=SORTS.get(key, "newest"),
        with_catalog=getattr(query.message.chat, "type", None) == enums.ChatType.PRIVATE,
    )

    await show_search_buttons(query, btn)
    await query.answer()


@Client.on_callback_query(filters.regex(r"^seasons#"))
async def seasons_cb_handler(client: Client, query: CallbackQuery):
    try:
            return await query.answer(f"⚠️ ʜᴇʟʟᴏ {query.from_user.first_name},\nᴛʜɪꜱ ɪꜱ ɴᴏᴛ ʏᴏᴜʀ ᴍᴏᴠɪᴇ ʀᴇǫᴜᴇꜱᴛ,\nʀᴇǫᴜᴇꜱᴛ ʏᴏᴜʀ'ꜱ…", show_alert=True)
    except Exception:
        pass
    _, key = query.data.split("#")
    search = FRESH.get(key).replace(" ", "_")
    req = query.from_user.id
    offset = 0
    btn: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(SEASONS) - 1, 2):
        btn.append([
            blue(
                f"Sᴇᴀꜱᴏɴ {SEASONS[i][1:]}", callback_data=f"fs#{SEASONS[i].lower()}#{key}"),
            blue(
                f"Sᴇᴀꜱᴏɴ {SEASONS[i+1][1:]}", callback_data=f"fs#{SEASONS[i+1].lower()}#{key}")
        ])

    btn.insert(
        0,
        [blue("⇊ ꜱᴇʟᴇᴄᴛ ꜱᴇᴀꜱᴏɴ ⇊", callback_data="ident")],
    )
    btn.append([red("↭ ʙᴀᴄᴋ ᴛᴏ ꜰɪʟᴇs ↭",
               callback_data=f"next_{req}_{key}_{offset}")])
    await query.edit_message_reply_markup(InlineKeyboardMarkup(btn))
    await query.answer()


@Client.on_callback_query(filters.regex(r"^fs#"))
async def filter_seasons_cb_handler(client: Client, query: CallbackQuery):
    _, season_tag, key = query.data.split("#")
    search = FRESH.get(key).replace("_", " ")
    season_tag = season_tag.lower()
    if season_tag == "homepage":
        search_final = search
        query_input = search_final
    else:
        season_number = int(season_tag[1:])
        query_input = generate_season_variations(search, season_number)
        search_final = query_input[0] if query_input else search

    BUTTONS[key] = search_final
    try:
        if int(query.from_user.id) not in [query.message.reply_to_message.from_user.id, 0]:
            return await query.answer("⚠️ Not your request", show_alert=True)
    except Exception:
        pass

    chat_id = query.message.chat.id
    req = query.from_user.id
    files, n_offset, total_results = await get_search_results(
        chat_id, query_input, offset=0, filter=True, sort_by=SORTS.get(key, "newest")
    )
    if not files:
        return await query.answer("🚫 ɴᴏ ꜰɪʟᴇꜱ ꜰᴏᴜɴᴅ 🚫", show_alert=True)

    temp.GETALL[key] = files
    settings = await get_settings(chat_id)

    btn = await build_search_buttons(
        key=key,
        files=files,
        offset=0,
        next_offset=n_offset,
        total_results=total_results,
        req_user_id=req,
        settings=settings,
        sort_by=SORTS.get(key, "newest"),
        with_catalog=getattr(query.message.chat, "type", None) == enums.ChatType.PRIVATE,
    )

    await show_search_buttons(query, btn)
    await query.answer()


@Client.on_callback_query(filters.regex(r"^audiosubs#"))
async def audiosubs_cb_handler(client: Client, query: CallbackQuery):
    """Show practical filename-based audio and subtitle search presets."""
    if not await _can_manage_search_controls(query):
        return
    _, key = query.data.split("#", 1)
    if not FRESH.get(key):
        return await query.answer(
            script.OLD_ALRT_TXT.format(query.from_user.first_name), show_alert=True
        )

    btn = []
    for option_id, (label, _terms) in AUDIO_SUB_FILTERS.items():
        btn.append([blue(label, callback_data=f"faudio#{option_id}#{key}")])
    btn.append([blue("📂 All audio/subtitle types", callback_data=f"faudio#all#{key}")])
    btn.append([red("↶ Back to results", callback_data=f"next_{query.from_user.id}_{key}_0")])
    await query.edit_message_reply_markup(InlineKeyboardMarkup(btn))
    await query.answer("Choose an audio or subtitle option")


@Client.on_callback_query(filters.regex(r"^faudio#"))
async def filter_audiosubs_cb_handler(client: Client, query: CallbackQuery):
    """Filter filenames by common dual-audio, dub and subtitle tags."""
    if not await _can_manage_search_controls(query):
        return
    try:
        _, option_id, key = query.data.split("#", 2)
    except ValueError:
        return await query.answer()

    original_search = FRESH.get(key)
    if not original_search:
        return await query.answer(
            script.OLD_ALRT_TXT.format(query.from_user.first_name), show_alert=True
        )
    if option_id == "all":
        search = original_search
    else:
        preset = AUDIO_SUB_FILTERS.get(option_id)
        if not preset:
            return await query.answer("Unknown audio/subtitle filter", show_alert=True)
        search = _append_search_terms(original_search, preset[1])
    await _display_search_query(query, key, search)


@Client.on_callback_query(filters.regex(r"^sort#"))
async def sort_cb_handler(client: Client, query: CallbackQuery):
    """Offer global latest/smallest/largest ordering for the current search."""
    if not await _can_manage_search_controls(query):
        return
    _, key = query.data.split("#", 1)
    if not FRESH.get(key):
        return await query.answer(
            script.OLD_ALRT_TXT.format(query.from_user.first_name), show_alert=True
        )

    current = SORTS.get(key, "newest")
    choices = [
        ("newest", "🆕 Latest"),
        ("smallest", "📦 Smallest first"),
        ("largest", "📦 Largest first"),
    ]
    btn = [[blue(("✓ " if mode == current else "") + label,
                 callback_data=f"sortby#{mode}#{key}")]
           for mode, label in choices]
    btn.append([red("↶ Back to results", callback_data=f"next_{query.from_user.id}_{key}_0")])
    await query.edit_message_reply_markup(InlineKeyboardMarkup(btn))
    await query.answer("Choose how to sort the results")


@Client.on_callback_query(filters.regex(r"^sortby#"))
async def sort_results_cb_handler(client: Client, query: CallbackQuery):
    if not await _can_manage_search_controls(query):
        return
    try:
        _, sort_by, key = query.data.split("#", 2)
    except ValueError:
        return await query.answer()
    if sort_by not in SORT_LABELS:
        return await query.answer("Unknown sort option", show_alert=True)
    search = _active_search_query(key)
    if not search:
        return await query.answer(
            script.OLD_ALRT_TXT.format(query.from_user.first_name), show_alert=True
        )
    SORTS[key] = sort_by
    await _display_search_query(query, key, search)


@Client.on_callback_query(filters.regex(r"^searchdetails#"))
async def search_details_cb_handler(client: Client, query: CallbackQuery):
    """Show a compact summary of the current page and explain file actions."""
    if not await _can_manage_search_controls(query):
        return
    _, key = query.data.split("#", 1)
    files = temp.GETALL.get(key) or []
    meta = RESULT_META.get(key) or {}
    if not files or not meta:
        return await query.answer("Search details have expired. Please search again.", show_alert=True)

    page_bytes = sum(int(getattr(file, "file_size", 0) or 0) for file in files)
    quality_pattern = re.compile(r"\b(?:360p|480p|540p|720p|1080p|1440p|2160p|4k)\b", re.IGNORECASE)
    qualities = sorted({
        match.group(0).upper()
        for file in files
        for match in quality_pattern.finditer(getattr(file, "file_name", "") or "")
    })
    episodes = {
        tag for file in files
        if (tag := episode_tag(getattr(file, "file_name", "") or "")) and "E" in tag
    }
    sort_label = SORT_LABELS.get(meta.get("sort_by"), "Latest")
    details = [
        f"📂 {meta.get('total', len(files))} result(s) · page {meta.get('page', 1)}/{meta.get('pages', 1)} ({len(files)} shown)",
        f"💾 This page: {get_size(page_bytes)} · {sort_label}",
    ]
    if qualities:
        details.append(f"🎞 Quality: {', '.join(qualities[:4])}")
    if episodes:
        details.append(f"📺 Episodes on this page: {len(episodes)}")
    details.append("Tap a file button to open it in Bot PM.")
    await query.answer("\n".join(details), show_alert=True)


@Client.on_callback_query(filters.regex(r"^notify#"))
async def notify_me_cb(client: Client, query: CallbackQuery):
    """Green "Notify me when uploaded" button on the no-results screen.

    Registered before the catch-all cb_handler below so this callback is not
    swallowed by it. The title itself lives in PENDING_TEXT (callback_data is
    capped at 64 bytes); after a restart it falls back to the message the bot
    replied to.
    """
    try:
        _, notify_key, _searcher = query.data.split('#')
    except ValueError:
        return await query.answer()

    search = PENDING_TEXT.get(notify_key)
    if not search:
        reply_to = getattr(query.message, "reply_to_message", None)
        search = getattr(reply_to, "text", None) or ""
    search = (search or "").strip()
    if not search:
        return await query.answer("⚠️ ᴄᴏᴜʟᴅɴ'ᴛ ʀᴇᴀᴅ ʏᴏᴜʀ sᴇᴀʀᴄʜ, ᴘʟᴇᴀsᴇ sᴇᴀʀᴄʜ ᴀɢᴀɪɴ.", show_alert=True)

    saved, reason = await register_notify_request(
        user_id=query.from_user.id,
        search_text=search,
        chat_id=query.message.chat.id,
        message_id=query.message.id,
        name=query.from_user.first_name or "",
    )
    if saved:
        # A tap that came from /comingsoon also raises that movie's "🔥 N
        # waiting" badge on the Stream Mode pages.  Best effort: a counter
        # hiccup must never turn a successful alert into an error.
        if notify_key.startswith("cs-"):
            try:
                from dreamxbotz.util.coming_soon import upcoming_movie_id_for
                from database.upcoming_db import UpcomingMoviesStore

                movie_id = upcoming_movie_id_for(notify_key)
                if movie_id:
                    await UpcomingMoviesStore().add_notify(movie_id)
            except Exception as exc:
                logger.debug("Could not count a coming-soon notify: %s", exc)
        return await query.answer(f"✅ ᴅᴏɴᴇ! ɪ'ʟʟ ᴘᴍ ʏᴏᴜ ᴀs sᴏᴏɴ ᴀs\n'{search}' ɪs ᴜᴘʟᴏᴀᴅᴇᴅ.", show_alert=True)
    if reason == "duplicate":
        return await query.answer("ℹ️ ʏᴏᴜ'ʀᴇ ᴀʟʀᴇᴀᴅʏ ᴏɴ ᴛʜᴇ ʟɪsᴛ ꜰᴏʀ ᴛʜɪs ᴛɪᴛʟᴇ.", show_alert=True)
    if reason == "disabled":
        return await query.answer("⚠️ ɴᴏᴛɪꜰʏ-ᴍᴇ ɪs ᴛᴜʀɴᴇᴅ ᴏꜰꜰ ʙʏ ᴛʜᴇ ʙᴏᴛ ᴏᴡɴᴇʀ.", show_alert=True)
    return await query.answer("⚠️ ᴄᴏᴜʟᴅɴ'ᴛ sᴀᴠᴇ ʏᴏᴜʀ ʀᴇǫᴜᴇsᴛ, ᴛʀʏ ᴀɢᴀɪɴ.", show_alert=True)


async def send_all_premium_offer(query: CallbackQuery):
    """Premium upsell for non-premium users who tapped "Sᴇɴᴅ Aʟʟ".

    An alert alone cannot be tapped, so the same chat also gets a short message
    with the plan list and a "Buy Premium" button.
    """
    try:
        await query.message.reply_text(
            text=f"{script.SEND_ALL_PREMIUM_TEXT}\n\n{script.PREMIUM_TEXT}",
            reply_markup=InlineKeyboardMarkup([[
                green("⚜️ ʙᴜʏ ᴘʀᴇᴍɪᴜᴍ ⚜️", url=f"https://t.me/{temp.U_NAME}?start=premium")
            ]]),
            parse_mode=enums.ParseMode.HTML,
            disable_web_page_preview=True,
            quote=True,
        )
    except Exception as e:
        # A missing reply target / deleted result message must not break the alert.
        logger.warning("send all premium offer failed: %s", e)


async def send_all_confirmation_prompt(query, key):
    """Ask users to confirm the premium bulk-send action before deep-linking."""
    await query.answer()
    try:
        await query.message.reply_text(
            text=(
                "<b>⚠️ Send all files on this page to your private chat?\n"
                "This may send several files.</b>"
            ),
            reply_markup=InlineKeyboardMarkup([
                [green("✅ Confirm Send All", callback_data=f"sendfiles#{key}#{query.from_user.id}")],
                [red("Cancel", callback_data=f"cancelsendall#{query.from_user.id}")],
            ]),
            parse_mode=enums.ParseMode.HTML,
            quote=True,
        )
    except Exception as e:
        logger.warning("send all confirmation prompt failed: %s", e)


_REQST_INVITE = {"url": "", "ts": 0.0}


async def _request_channel_invite(client):
    """One cached request-channel invite per hour — not one per button press.

    The old code created a fresh invite link at the top of EVERY callback
    query (pagination, close, settings...), burning an API call per click and
    littering the request channel with links.
    """
    now = perf_counter()
    if _REQST_INVITE["url"] and now - _REQST_INVITE["ts"] < 3600:
        return _REQST_INVITE["url"]
    try:
        link = await client.create_chat_invite_link(int(REQST_CHANNEL))
        _REQST_INVITE.update(url=link.invite_link, ts=now)
    except Exception:
        logger.debug("Could not create request-channel invite", exc_info=True)
    return _REQST_INVITE["url"] or UPDATE_CHNL_LNK


async def _edit_start_panel(message, text, reply_markup):
    """Edit a media caption or the text-only fallback, without changing media."""
    if getattr(message, "photo", None):
        return await message.edit_caption(caption=text, reply_markup=reply_markup, parse_mode=enums.ParseMode.HTML)
    return await message.edit_text(text=text, reply_markup=reply_markup, parse_mode=enums.ParseMode.HTML,
                                   disable_web_page_preview=True)


@Client.on_callback_query()
async def cb_handler(client: Client, query: CallbackQuery):
    DreamxData = query.data
    if query.data and query.data.startswith("menu:"):
        from dreamxbotz.util.wanda_menu import handle_menu
        return await handle_menu(client, query)
    if query.data == "close_data":
        try:
            user = query.message.reply_to_message.from_user.id
        except:
            user = query.from_user.id
        if int(user) != 0 and query.from_user.id != int(user):
            return await query.answer(script.NT_ALRT_TXT, show_alert=True)
        await query.answer("ᴛʜᴀɴᴋs ꜰᴏʀ ᴄʟᴏsᴇ 🙈")
        await query.message.delete()
        try:
            await query.message.reply_to_message.delete()
        except:
            pass

    elif query.data == "pages":
        await query.answer("ᴛʜɪs ɪs ᴘᴀɢᴇs ʙᴜᴛᴛᴏɴ 😅")

    elif query.data == "pages_first":
        await query.answer("ʏᴏᴜ ᴀʀᴇ ᴏɴ ᴛʜᴇ ꜰɪʀꜱᴛ ᴘᴀɢᴇ !", show_alert=True)

    elif query.data == "pages_last":
        await query.answer("ʏᴏᴜ ᴀʀᴇ ᴏɴ ᴛʜᴇ ʟᴀꜱᴛ ᴘᴀɢᴇ !", show_alert=True)

    elif query.data == "delallcancel":
        userid = query.from_user.id
        chat_type = query.message.chat.type
        if chat_type == enums.ChatType.PRIVATE:
            await query.message.reply_to_message.delete()
            await query.message.delete()
        elif chat_type in [enums.ChatType.GROUP, enums.ChatType.SUPERGROUP]:
            grp_id = query.message.chat.id
            st = await client.get_chat_member(grp_id, userid)
            if (st.status == enums.ChatMemberStatus.OWNER) or (str(userid) in ADMINS):
                await query.message.delete()
                try:
                    await query.message.reply_to_message.delete()
                except:
                    pass
            else:
                await query.answer("Tʜᴀᴛ's ɴᴏᴛ ғᴏʀ ʏᴏᴜ!!", show_alert=True)

    if query.data.startswith("file"):
        ident, file_id = query.data.split("#")
        user = query.message.reply_to_message.from_user.id if query.message.reply_to_message else query.from_user.id
        if int(user) != 0 and query.from_user.id != int(user):
            return await query.answer(script.ALRT_TXT.format(query.from_user.first_name), show_alert=True)
        await query.answer(url=f"https://t.me/{temp.U_NAME}?start=file_{query.message.chat.id}_{file_id}")

    elif query.data.startswith("confirmfiles#"):
        _, key = query.data.split("#", 1)
        # Premium gate is a runtime switch: /sendall off in the bot makes this
        # button work for everyone without touching the repo.
        if not await send_all_allowed(query.from_user.id):
            await query.answer(script.SEND_ALL_PREMIUM_ALERT, show_alert=True)
            await send_all_premium_offer(query)
            return
        await send_all_confirmation_prompt(query, key)

    elif query.data.startswith("cancelsendall#"):
        try:
            _, owner_id = query.data.split("#", 1)
            if int(owner_id) != query.from_user.id:
                return await query.answer(script.ALRT_TXT.format(query.from_user.first_name), show_alert=True)
            await query.message.delete()
            await query.answer("Send All cancelled")
        except Exception:
            await query.answer("This confirmation has expired", show_alert=True)

    elif query.data.startswith("sendfiles"):
        clicked = query.from_user.id
        parts = query.data.split("#")
        key = parts[1] if len(parts) > 1 else ""
        # Confirm prompts are personal: another group member cannot approve a
        # bulk send on somebody else's behalf. Keep legacy ``sendfiles#key``
        # links valid for compatibility with already-posted result keyboards.
        if len(parts) > 2 and parts[2].isdigit() and int(parts[2]) != clicked:
            return await query.answer(script.ALRT_TXT.format(query.from_user.first_name), show_alert=True)
        if not await send_all_allowed(clicked):
            await query.answer(script.SEND_ALL_PREMIUM_ALERT, show_alert=True)
            await send_all_premium_offer(query)
            return
        try:
            await query.answer(url=f"https://telegram.me/{temp.U_NAME}?start=allfiles_{query.message.chat.id}_{key}")
            return
        except UserIsBlocked:
            await query.answer('Uɴʙʟᴏᴄᴋ ᴛʜᴇ ʙᴏᴛ ᴍᴀʜɴ !', show_alert=True)
        except PeerIdInvalid:
            await query.answer(url=f"https://telegram.me/{temp.U_NAME}?start=allfiles_{query.message.chat.id}_{key}")
        except Exception as e:
            logger.exception(e)
            await query.answer(url=f"https://telegram.me/{temp.U_NAME}?start=allfiles_{query.message.chat.id}_{key}")

    elif query.data.startswith("del"):
        ident, file_id = query.data.split("#")
        files_ = await get_file_details(file_id)
        if not files_:
            return await query.answer('Nᴏ sᴜᴄʜ ғɪʟᴇ ᴇxɪsᴛ.')
        files = files_[0]
        title = files.file_name
        size = get_size(files.file_size)
        f_caption = files.caption
        settings = await get_settings(query.message.chat.id)
        if CUSTOM_FILE_CAPTION:
            try:
                f_caption = CUSTOM_FILE_CAPTION.format(file_name='' if title is None else title,
                                                       file_size='' if size is None else size,
                                                       file_caption='' if f_caption is None else f_caption)
            except Exception as e:
                logger.exception(e)
            f_caption = f_caption
        if f_caption is None:
            f_caption = f"{files.file_name}"
        await query.answer(url=f"https://telegram.me/{temp.U_NAME}?start=file_{query.message.chat.id}_{files.file_id}")

    elif query.data.startswith("autofilter_delete"):
        await Media.collection.drop()
        invalidate_search_cache()
        if MULTIPLE_DB:    
            await Media2.collection.drop()
            invalidate_search_cache()
        await query.answer("Eᴠᴇʀʏᴛʜɪɴɢ's Gᴏɴᴇ")
        await query.message.edit('ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟʟʏ ᴅᴇʟᴇᴛᴇᴅ ᴀʟʟ ɪɴᴅᴇxᴇᴅ ꜰɪʟᴇꜱ ✅')

    elif query.data.startswith("checksub"):
        try:
            ident, kk, file_id = query.data.split("#")
            btn = []
            chat = file_id.split("_")[0]
            settings = await get_settings(chat)
            # /fsub in the bot can override the repo/env list at runtime.
            fsub_channels = await effective_fsub_channels(settings=settings)
            btn += await is_subscribed(client, query.from_user.id, fsub_channels)
            btn += await is_req_subscribed(client, query.from_user.id, AUTH_REQ_CHANNELS)
            if btn:
                btn.append([green("♻️ ᴛʀʏ ᴀɢᴀɪɴ ♻️", callback_data=f"checksub#{kk}#{file_id}")])
                try:
                    await query.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(btn))
                except MessageNotModified:
                    pass
                await query.answer(
                    f"👋 Hello {query.from_user.first_name},\n\n"
                    "🛑 Yᴏᴜ ʜᴀᴠᴇ ɴᴏᴛ ᴊᴏɪɴᴇᴅ ᴀʟʟ ʀᴇǫᴜɪʀᴇᴅ ᴜᴘᴅᴀᴛᴇ Cʜᴀɴɴᴇʟs.\n"
                    "👉 Pʟᴇᴀsᴇ ᴊᴏɪɴ ᴇᴀᴄʜ ᴏɴᴇ ᴀɴᴅ ᴛʀʏ ᴀɢᴀɪɴ.\n",
                    show_alert=True
                )
                return
            await query.answer(url=f"https://t.me/{temp.U_NAME}?start={kk}_{file_id}")
            await query.message.delete()
        except Exception as e:
            await log_error(client, f"❌ Error in checksub callback:\n\n{repr(e)}")
            logger.error(f"❌ Error in checksub callback:\n\n{repr(e)}")


    elif query.data.startswith("killfilesdq"):
        ident, keyword = query.data.split("#")
        await query.message.edit_text(f"<b>Fetching Files for your query {keyword} on DB... Please wait...</b>")
        files, total = await get_bad_files(keyword)
        await query.message.edit_text("<b>ꜰɪʟᴇ ᴅᴇʟᴇᴛɪᴏɴ ᴘʀᴏᴄᴇꜱꜱ ᴡɪʟʟ ꜱᴛᴀʀᴛ ɪɴ 5 ꜱᴇᴄᴏɴᴅꜱ !</b>")
        await asyncio.sleep(5)
        deleted = 0
        async with lock:
            try:
                for file in files:
                    file_ids = file.file_id
                    file_name = file.file_name
                    result = await Media.collection.delete_one({
                        '_id': file_ids,
                    })
                    invalidate_search_cache()
                    if not result.deleted_count and MULTIPLE_DB:
                        result = await Media2.collection.delete_one({
                            '_id': file_ids,
                        })
                        invalidate_search_cache()
                    if result.deleted_count:
                        logger.info(
                            f'ꜰɪʟᴇ ꜰᴏᴜɴᴅ ꜰᴏʀ ʏᴏᴜʀ ǫᴜᴇʀʏ {keyword}! ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟʟʏ ᴅᴇʟᴇᴛᴇᴅ {file_name} ꜰʀᴏᴍ ᴅᴀᴛᴀʙᴀꜱᴇ.')
                    deleted += 1
                    if deleted % 20 == 0:
                        await query.message.edit_text(f"<b>ᴘʀᴏᴄᴇꜱꜱ ꜱᴛᴀʀᴛᴇᴅ ꜰᴏʀ ᴅᴇʟᴇᴛɪɴɢ ꜰɪʟᴇꜱ ꜰʀᴏᴍ ᴅʙ. ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟʟʏ ᴅᴇʟᴇᴛᴇᴅ {str(deleted)} ꜰɪʟᴇꜱ ꜰʀᴏᴍ ᴅʙ ꜰᴏʀ ʏᴏᴜʀ ǫᴜᴇʀʏ {keyword} !\n\nᴘʟᴇᴀꜱᴇ ᴡᴀɪᴛ...</b>")
            except Exception as e:
                print(f"Error In killfiledq -{e}")
                await query.message.edit_text(f'Error: {e}')
            else:
                await query.message.edit_text(f"<b>ᴘʀᴏᴄᴇꜱꜱ ᴄᴏᴍᴘʟᴇᴛᴇᴅ ꜰᴏʀ ꜰɪʟᴇ ᴅᴇʟᴇᴛᴀᴛɪᴏɴ !\n\nꜱᴜᴄᴄᴇꜱꜱꜰᴜʟʟʏ ᴅᴇʟᴇᴛᴇᴅ {str(deleted)} ꜰɪʟᴇꜱ ꜰʀᴏᴍ ᴅʙ ꜰᴏʀ ʏᴏᴜʀ ǫᴜᴇʀʏ {keyword}.</b>")

    elif query.data.startswith("opnsetgrp"):
        ident, grp_id = query.data.split("#")
        userid = query.from_user.id if query.from_user else None
        st = await client.get_chat_member(grp_id, userid)
        if (
                st.status != enums.ChatMemberStatus.ADMINISTRATOR
                and st.status != enums.ChatMemberStatus.OWNER
                and str(userid) not in ADMINS
        ):
            await query.answer("ʏᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ ʀɪɢʜᴛꜱ ᴛᴏ ᴅᴏ ᴛʜɪꜱ !", show_alert=True)
            return
        title = query.message.chat.title
        settings = await get_settings(grp_id)
        if settings is not None:
            buttons = [
                [
                    InlineKeyboardButton('ʀᴇꜱᴜʟᴛ ᴘᴀɢᴇ',
                                         callback_data=f'setgs#button#{settings.get("button")}#{str(grp_id)}'),
                    InlineKeyboardButton('ʙᴜᴛᴛᴏɴ' if settings.get("button") else 'ᴛᴇxᴛ',
                                         callback_data=f'setgs#button#{settings.get("button")}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton('ꜰɪʟᴇ ꜱᴇᴄᴜʀᴇ',
                                         callback_data=f'setgs#file_secure#{settings["file_secure"]}#{str(grp_id)}'),
                    InlineKeyboardButton('✔ Oɴ' if settings["file_secure"] else '✘ Oғғ',
                                         callback_data=f'setgs#file_secure#{settings["file_secure"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton(
                        'ɪᴍᴅʙ ᴘᴏꜱᴛᴇʀ', callback_data=f'setgs#imdb#{settings["imdb"]}#{str(grp_id)}'),
                    InlineKeyboardButton('✔ Oɴ' if settings["imdb"] else '✘ Oғғ',
                                         callback_data=f'setgs#imdb#{settings["imdb"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton(
                        'ᴡᴇʟᴄᴏᴍᴇ ᴍꜱɢ', callback_data=f'setgs#welcome#{settings["welcome"]}#{str(grp_id)}'),
                    InlineKeyboardButton('✔ Oɴ' if settings["welcome"] else '✘ Oғғ',
                                         callback_data=f'setgs#welcome#{settings["welcome"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton('ᴀᴜᴛᴏ ᴅᴇʟᴇᴛᴇ',
                                         callback_data=f'setgs#auto_delete#{settings["auto_delete"]}#{str(grp_id)}'),
                    InlineKeyboardButton('✔ Oɴ' if settings["auto_delete"] else '✘ Oғғ',
                                         callback_data=f'setgs#auto_delete#{settings["auto_delete"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton('ᴍᴀx ʙᴜᴛᴛᴏɴꜱ',
                                         callback_data=f'setgs#max_btn#{settings["max_btn"]}#{str(grp_id)}'),
                    InlineKeyboardButton('10' if settings["max_btn"] else f'{MAX_B_TN}',
                                         callback_data=f'setgs#max_btn#{settings["max_btn"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton('ꜱᴘᴇʟʟ ᴄʜᴇᴄᴋ',
                                         callback_data=f'setgs#spell_check#{settings["spell_check"]}#{str(grp_id)}'),
                    InlineKeyboardButton('✔ Oɴ' if settings["spell_check"] else '✘ Oғғ',
                                         callback_data=f'setgs#spell_check#{settings["spell_check"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton(
                        'Vᴇʀɪғʏ', callback_data=f'setgs#is_verify#{settings.get("is_verify", IS_VERIFY)}#{grp_id}'),
                    InlineKeyboardButton('✔ Oɴ' if settings.get("is_verify", IS_VERIFY) else '✘ Oғғ',
                                         callback_data=f'setgs#is_verify#{settings.get("is_verify", IS_VERIFY)}#{grp_id}'),
                ],
                [
                    red("❌ Remove ❌ ", callback_data=f"removegrp#{grp_id}")
                ],
                [
                    red('⇋ ᴄʟᴏꜱᴇ ꜱᴇᴛᴛɪɴɢꜱ ᴍᴇɴᴜ ⇋',
                        callback_data='close_data'
                        )
                ]
            ]
            reply_markup = InlineKeyboardMarkup(buttons)
            await query.message.edit_text(
                text=f"<b>ᴄʜᴀɴɢᴇ ʏᴏᴜʀ ꜱᴇᴛᴛɪɴɢꜱ ꜰᴏʀ {title} ᴀꜱ ʏᴏᴜ ᴡɪꜱʜ ⚙</b>",
                disable_web_page_preview=True,
                parse_mode=enums.ParseMode.HTML
            )
            await query.message.edit_reply_markup(reply_markup)

    elif query.data.startswith("opnsetpm"):
        ident, grp_id = query.data.split("#")
        userid = query.from_user.id if query.from_user else None
        st = await client.get_chat_member(grp_id, userid)
        if (
                st.status != enums.ChatMemberStatus.ADMINISTRATOR
                and st.status != enums.ChatMemberStatus.OWNER
                and str(userid) not in ADMINS
        ):
            await query.answer("Yᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ sᴜғғɪᴄɪᴀɴᴛ ʀɪɢʜᴛs ᴛᴏ ᴅᴏ ᴛʜɪs !", show_alert=True)
            return
        title = query.message.chat.title
        settings = await get_settings(grp_id)
        btn2 = [[
            InlineKeyboardButton(
                "ᴄʜᴇᴄᴋ ᴍʏ ᴅᴍ 🗳️", url=f"telegram.me/{temp.U_NAME}")
        ]]
        reply_markup = InlineKeyboardMarkup(btn2)
        await query.message.edit_text(f"<b>ʏᴏᴜʀ sᴇᴛᴛɪɴɢs ᴍᴇɴᴜ ғᴏʀ {title} ʜᴀs ʙᴇᴇɴ sᴇɴᴛ ᴛᴏ ʏᴏᴜ ʙʏ ᴅᴍ.</b>")
        await query.message.edit_reply_markup(reply_markup)
        if settings is not None:
            buttons = [
                [
                    InlineKeyboardButton('ʀᴇꜱᴜʟᴛ ᴘᴀɢᴇ',
                                         callback_data=f'setgs#button#{settings.get("button")}#{str(grp_id)}'),
                    InlineKeyboardButton('ʙᴜᴛᴛᴏɴ' if settings.get("button") else 'ᴛᴇxᴛ',
                                         callback_data=f'setgs#button#{settings.get("button")}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton('ꜰɪʟᴇ ꜱᴇᴄᴜʀᴇ',
                                         callback_data=f'setgs#file_secure#{settings["file_secure"]}#{str(grp_id)}'),
                    InlineKeyboardButton('✔ Oɴ' if settings["file_secure"] else '✘ Oғғ',
                                         callback_data=f'setgs#file_secure#{settings["file_secure"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton(
                        'ɪᴍᴅʙ ᴘᴏꜱᴛᴇʀ', callback_data=f'setgs#imdb#{settings["imdb"]}#{str(grp_id)}'),
                    InlineKeyboardButton('✔ Oɴ' if settings["imdb"] else '✘ Oғғ',
                                         callback_data=f'setgs#imdb#{settings["imdb"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton(
                        'ᴡᴇʟᴄᴏᴍᴇ ᴍꜱɢ', callback_data=f'setgs#welcome#{settings["welcome"]}#{str(grp_id)}'),
                    InlineKeyboardButton('✔ Oɴ' if settings["welcome"] else '✘ Oғғ',
                                         callback_data=f'setgs#welcome#{settings["welcome"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton('ᴀᴜᴛᴏ ᴅᴇʟᴇᴛᴇ',
                                         callback_data=f'setgs#auto_delete#{settings["auto_delete"]}#{str(grp_id)}'),
                    InlineKeyboardButton('✔ Oɴ' if settings["auto_delete"] else '✘ Oғғ',
                                         callback_data=f'setgs#auto_delete#{settings["auto_delete"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton('ᴍᴀx ʙᴜᴛᴛᴏɴꜱ',
                                         callback_data=f'setgs#max_btn#{settings["max_btn"]}#{str(grp_id)}'),
                    InlineKeyboardButton('10' if settings["max_btn"] else f'{MAX_B_TN}',
                                         callback_data=f'setgs#max_btn#{settings["max_btn"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton('ꜱᴘᴇʟʟ ᴄʜᴇᴄᴋ',
                                         callback_data=f'setgs#spell_check#{settings["spell_check"]}#{str(grp_id)}'),
                    InlineKeyboardButton('✔ Oɴ' if settings["spell_check"] else '✘ Oғғ',
                                         callback_data=f'setgs#spell_check#{settings["spell_check"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton(
                        'Vᴇʀɪғʏ', callback_data=f'setgs#is_verify#{settings.get("is_verify", IS_VERIFY)}#{grp_id}'),
                    InlineKeyboardButton('✔ Oɴ' if settings.get("is_verify", IS_VERIFY) else '✘ Oғғ',
                                         callback_data=f'setgs#is_verify#{settings.get("is_verify", IS_VERIFY)}#{grp_id}'),
                ],
                [
                    red("❌ Remove ❌ ", callback_data=f"removegrp#{grp_id}")
                ],
                [
                    red('⇋ ᴄʟᴏꜱᴇ ꜱᴇᴛᴛɪɴɢꜱ ᴍᴇɴᴜ ⇋',
                        callback_data='close_data'
                        )
                ]
            ]
            reply_markup = InlineKeyboardMarkup(buttons)
            await client.send_message(
                chat_id=userid,
                text=f"<b>ᴄʜᴀɴɢᴇ ʏᴏᴜʀ ꜱᴇᴛᴛɪɴɢꜱ ꜰᴏʀ {title} ᴀꜱ ʏᴏᴜ ᴡɪꜱʜ ⚙</b>",
                reply_markup=reply_markup,
                disable_web_page_preview=True,
                parse_mode=enums.ParseMode.HTML,
                reply_to_message_id=query.message.id
            )

    elif query.data.startswith("show_option"):
        ident, from_user = query.data.split("#")
        btn = [[
            InlineKeyboardButton("⚠️ ᴜɴᴀᴠᴀɪʟᴀʙʟᴇ ⚠️",
                                 callback_data=f"unavailable#{from_user}"),
            InlineKeyboardButton(
                "🟢 ᴜᴘʟᴏᴀᴅᴇᴅ 🟢", callback_data=f"uploaded#{from_user}")
        ], [
            InlineKeyboardButton("♻️ ᴀʟʀᴇᴀᴅʏ ᴀᴠᴀɪʟᴀʙʟᴇ ♻️",
                                 callback_data=f"already_available#{from_user}")
        ], [
            InlineKeyboardButton("📌 Not Released 📌",
                                 callback_data=f"Not_Released#{from_user}"),
            InlineKeyboardButton("♨️Type Correct Spelling♨️",
                                 callback_data=f"Type_Correct_Spelling#{from_user}")
        ], [
            InlineKeyboardButton("⚜️ Not Available In The Hindi ⚜️",
                                 callback_data=f"Not_Available_In_The_Hindi#{from_user}")
        ]]
        btn2 = [[
            InlineKeyboardButton("ᴠɪᴇᴡ ꜱᴛᴀᴛᴜꜱ", url=f"{query.message.link}")
        ]]
        if query.from_user.id in ADMINS:
            user = await client.get_users(from_user)
            reply_markup = InlineKeyboardMarkup(btn)
            await query.message.edit_reply_markup(reply_markup)
            await query.answer("Hᴇʀᴇ ᴀʀᴇ ᴛʜᴇ ᴏᴘᴛɪᴏɴs !")
        else:
            await query.answer("Yᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ sᴜғғɪᴄɪᴀɴᴛ ʀɪɢʜᴛs ᴛᴏ ᴅᴏ ᴛʜɪs !", show_alert=True)

    elif query.data.startswith("unavailable"):
        ident, from_user = query.data.split("#")
        btn = [
            [InlineKeyboardButton("⚠️ ᴜɴᴀᴠᴀɪʟᴀʙʟᴇ ⚠️",
                                  callback_data=f"unalert#{from_user}")]
        ]
        btn2 = [
            [InlineKeyboardButton('ᴊᴏɪɴ ᴄʜᴀɴɴᴇʟ', url=await _request_channel_invite(client)),
             InlineKeyboardButton("ᴠɪᴇᴡ ꜱᴛᴀᴛᴜꜱ", url=f"{query.message.link}")]
        ]
        if query.from_user.id in ADMINS:
            user = await client.get_users(from_user)
            reply_markup = InlineKeyboardMarkup(btn)
            content = query.message.text
            await query.message.edit_text(f"<b><strike>{content}</strike></b>")
            await query.message.edit_reply_markup(reply_markup)
            await query.answer("Sᴇᴛ ᴛᴏ Uɴᴀᴠᴀɪʟᴀʙʟᴇ !")
            content = extract_request_content(query.message.text)
            try:
                await client.send_message(
                    chat_id=int(from_user),
                    text=f"<b>Hᴇʏ {user.mention},</b>\n\n<u>{content}</u> Hᴀs Bᴇᴇɴ Mᴀʀᴋᴇᴅ Aᴅ ᴜɴᴀᴠᴀɪʟᴀʙʟᴇ...💔\n\n#Uɴᴀᴠᴀɪʟᴀʙʟᴇ ⚠️",
                    reply_markup=InlineKeyboardMarkup(btn2)
                )
            except UserIsBlocked:
                await client.send_message(
                    chat_id=int(SUPPORT_CHAT_ID),
                    text=f"<b>Hᴇʏ {user.mention},</b>\n\n<u>{content}</u> Hᴀs Bᴇᴇɴ Mᴀʀᴋᴇᴅ Aᴅ ᴜɴᴀᴠᴀɪʟᴀʙʟᴇ...💔\n\n#Uɴᴀᴠᴀɪʟᴀʙʟᴇ ⚠️\n\n<small>Bʟᴏᴄᴋᴇᴅ? Uɴʙʟᴏᴄᴋ ᴛʜᴇ ʙᴏᴛ ᴛᴏ ʀᴇᴄᴇɪᴠᴇ ᴍᴇꜱꜱᴀɢᴇꜱ.</small></b>",
                    reply_markup=InlineKeyboardMarkup(btn2)
                )

    elif query.data.startswith("Not_Released"):
        ident, from_user = query.data.split("#")
        btn = [[InlineKeyboardButton(
            "📌 Not Released 📌", callback_data=f"nralert#{from_user}")]]
        btn2 = [[
            InlineKeyboardButton('ᴊᴏɪɴ ᴄʜᴀɴɴᴇʟ', url=await _request_channel_invite(client)),
            InlineKeyboardButton("ᴠɪᴇᴡ ꜱᴛᴀᴛᴜꜱ", url=f"{query.message.link}")
        ]]
        if query.from_user.id in ADMINS:
            user = await client.get_users(from_user)
            reply_markup = InlineKeyboardMarkup(btn)
            content = query.message.text
            await query.message.edit_text(f"<b><strike>{content}</strike></b>")
            await query.message.edit_reply_markup(reply_markup)
            await query.answer("Sᴇᴛ ᴛᴏ Nᴏᴛ Rᴇʟᴇᴀꜱᴇᴅ !")
            content = extract_request_content(query.message.text)
            try:
                await client.send_message(
                    chat_id=int(from_user),
                    text=(
                        f"<b>Hᴇʏ {user.mention}\n\n"
                        f"<code>{content}</code>, ʏᴏᴜʀ ʀᴇǫᴜᴇꜱᴛ ʜᴀꜱ ɴᴏᴛ ʙᴇᴇɴ ʀᴇʟᴇᴀꜱᴇᴅ ʏᴇᴛ\n\n"
                        f"#CᴏᴍɪɴɢSᴏᴏɴ...🕊️✌️</b>"
                    ),
                    reply_markup=InlineKeyboardMarkup(btn2)
                )
            except UserIsBlocked:
                await client.send_message(
                    chat_id=int(SUPPORT_CHAT_ID),
                    text=(
                        f"<u>Hᴇʏ {user.mention}</u>\n\n"
                        f"<b><code>{content}</code>, ʏᴏᴜʀ ʀᴇǫᴜᴇꜱᴛ ʜᴀꜱ ɴᴏᴛ ʙᴇᴇɴ ʀᴇʟᴇᴀꜱᴇᴅ ʏᴇᴛ\n\n"
                        f"#CᴏᴍɪɴɢSᴏᴏɴ...🕊️✌️\n\n"
                        f"<small>Bʟᴏᴄᴋᴇᴅ? Uɴʙʟᴏᴄᴋ ᴛʜᴇ ʙᴏᴛ ᴛᴏ ʀᴇᴄᴇɪᴠᴇ ᴍᴇꜱꜱᴀɢᴇꜱ.</small></b>"
                    ),
                    reply_markup=InlineKeyboardMarkup(btn2)
                )
        else:
            await query.answer("Yᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ sᴜғғɪᴄɪᴀɴᴛ ʀɪɢʜᴛs ᴛᴏ ᴅᴏ ᴛʜɪs !", show_alert=True)

    elif query.data.startswith("Type_Correct_Spelling"):
        ident, from_user = query.data.split("#")
        btn = [[
            InlineKeyboardButton("♨️ Type Correct Spelling ♨️",
                                 callback_data=f"wsalert#{from_user}")
        ]]
        btn2 = [[
            InlineKeyboardButton('ᴊᴏɪɴ ᴄʜᴀɴɴᴇʟ', url=await _request_channel_invite(client)),
            InlineKeyboardButton("ᴠɪᴇᴡ ꜱᴛᴀᴛᴜꜱ", url=f"{query.message.link}")
        ]]
        if query.from_user.id in ADMINS:
            user = await client.get_users(from_user)
            reply_markup = InlineKeyboardMarkup(btn)
            content = query.message.text
            await query.message.edit_text(f"<b><strike>{content}</strike></b>")
            await query.message.edit_reply_markup(reply_markup)
            await query.answer("Sᴇᴛ ᴛᴏ Cᴏʀʀᴇᴄᴛ Sᴘᴇʟʟɪɴɢ !")
            content = extract_request_content(query.message.text)
            try:
                await client.send_message(
                    chat_id=int(from_user),
                    text=(
                        f"<b>Hᴇʏ {user.mention}\n\n"
                        f"Wᴇ Dᴇᴄʟɪɴᴇᴅ Yᴏᴜʀ Rᴇǫᴜᴇsᴛ <code>{content}</code>, Bᴇᴄᴀᴜsᴇ Yᴏᴜʀ Sᴘᴇʟʟɪɴɢ Wᴀs Wʀᴏɴɢ 😢\n\n"
                        f"#Wʀᴏɴɢ_Sᴘᴇʟʟɪɴɢ 😑</b>"
                    ),
                    reply_markup=InlineKeyboardMarkup(btn2)
                )
            except UserIsBlocked:
                await client.send_message(
                    chat_id=int(SUPPORT_CHAT_ID),
                    text=(
                        f"<u>Hᴇʏ {user.mention}</u>\n\n"
                        f"<b><code>{content}</code>, Bᴇᴄᴀᴜsᴇ Yᴏᴜʀ Sᴘᴇʟʟɪɴɢ Wᴀs Wʀᴏɴɢ 😢\n\n"
                        f"#Wʀᴏɴɢ_Sᴘᴇʟʟɪɴɢ 😑\n\n"
                        f"<small>Bʟᴏᴄᴋᴇᴅ? Uɴʙʟᴏᴄᴋ ᴛʜᴇ ʙᴏᴛ ᴛᴏ ʀᴇᴄᴇɪᴠᴇ ᴍᴇꜱꜱᴀɢᴇꜱ.</small></b>"
                    ),
                    reply_markup=InlineKeyboardMarkup(btn2)
                )
        else:
            await query.answer("Yᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ sᴜғғɪᴄɪᴀɴᴛ ʀɪɢʜᴛs ᴛᴏ ᴅᴏ ᴛʜɪs !", show_alert=True)

    elif query.data.startswith("Not_Available_In_The_Hindi"):
        ident, from_user = query.data.split("#")
        btn = [[
            InlineKeyboardButton(
                "⚜️ Not Available In The Hindi ⚜️", callback_data=f"hnalert#{from_user}")
        ]]
        btn2 = [[
            InlineKeyboardButton('ᴊᴏɪɴ ᴄʜᴀɴɴᴇʟ', url=await _request_channel_invite(client)),
            InlineKeyboardButton("ᴠɪᴇᴡ ꜱᴛᴀᴛᴜꜱ", url=f"{query.message.link}")
        ]]
        if query.from_user.id in ADMINS:
            user = await client.get_users(from_user)
            reply_markup = InlineKeyboardMarkup(btn)
            content = query.message.text
            await query.message.edit_text(f"<b><strike>{content}</strike></b>")
            await query.message.edit_reply_markup(reply_markup)
            await query.answer("Sᴇᴛ ᴛᴏ Nᴏᴛ Aᴠᴀɪʟᴀʙʟᴇ Iɴ Hɪɴᴅɪ !")
            content = extract_request_content(query.message.text)
            try:
                await client.send_message(
                    chat_id=int(from_user),
                    text=(
                        f"<b>Hᴇʏ {user.mention}\n\n"
                        f"Yᴏᴜʀ Rᴇǫᴜᴇsᴛ <code>{content}</code> ɪs Nᴏᴛ Aᴠᴀɪʟᴀʙʟᴇ ɪɴ Hɪɴᴅɪ ʀɪɢʜᴛ ɴᴏᴡ. Sᴏ ᴏᴜʀ ᴍᴏᴅᴇʀᴀᴛᴏʀs ᴄᴀɴ'ᴛ ᴜᴘʟᴏᴀᴅ ɪᴛ\n\n"
                        f"#Hɪɴᴅɪ_ɴᴏᴛ_ᴀᴠᴀɪʟᴀʙʟᴇ ❌</b>"
                    ),
                    reply_markup=InlineKeyboardMarkup(btn2)
                )
            except UserIsBlocked:
                await client.send_message(
                    chat_id=int(SUPPORT_CHAT_ID),
                    text=(
                        f"<u>Hᴇʏ {user.mention}</u>\n\n"
                        f"<b><code>{content}</code> ɪs Nᴏᴛ Aᴠᴀɪʟᴀʙʟᴇ ɪɴ Hɪɴᴅɪ ʀɪɢʜᴛ ɴᴏᴡ. Sᴏ ᴏᴜʀ ᴍᴏᴅᴇʀᴀᴛᴏʀs ᴄᴀɴ'ᴛ ᴜᴘʟᴏᴀᴅ ɪᴛ\n\n"
                        f"#Hɪɴᴅɪ_ɴᴏᴛ_ᴀᴠᴀɪʟᴀʙʟᴇ ❌\n\n"
                        f"<small>Bʟᴏᴄᴋᴇᴅ? Uɴʙʟᴏᴄᴋ ᴛʜᴇ ʙᴏᴛ ᴛᴏ ʀᴇᴄᴇɪᴠᴇ ᴍᴇꜱꜱᴀɢᴇꜱ.</small></b>"
                    ),
                    reply_markup=InlineKeyboardMarkup(btn2)
                )
        else:
            await query.answer("Yᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ sᴜғғɪᴄɪᴀɴᴛ ʀɪɢʜᴛs ᴛᴏ ᴅᴏ ᴛʜɪs !", show_alert=True)

    elif query.data.startswith("uploaded"):
        ident, from_user = query.data.split("#")
        btn = [[
            InlineKeyboardButton(
                "🟢 ᴜᴘʟᴏᴀᴅᴇᴅ 🟢", callback_data=f"upalert#{from_user}")
        ]]
        btn2 = [[
            InlineKeyboardButton('ᴊᴏɪɴ ᴄʜᴀɴɴᴇʟ', url=await _request_channel_invite(client)),
            InlineKeyboardButton("ᴠɪᴇᴡ ꜱᴛᴀᴛᴜꜱ", url=f"{query.message.link}")
        ], [
            InlineKeyboardButton("🔍 ꜱᴇᴀʀᴄʜ ʜᴇʀᴇ 🔎", url=GRP_LNK)
        ]]
        if query.from_user.id in ADMINS:
            user = await client.get_users(from_user)
            reply_markup = InlineKeyboardMarkup(btn)
            content = query.message.text
            await query.message.edit_text(f"<b><strike>{content}</strike></b>")
            await query.message.edit_reply_markup(reply_markup)
            await query.answer("Sᴇᴛ ᴛᴏ Uᴘʟᴏᴀᴅᴇᴅ !")
            content = extract_request_content(query.message.text)
            try:
                await client.send_message(
                    chat_id=int(from_user),
                    text=(
                        f"<b>Hᴇʏ {user.mention},\n\n"
                        f"<u>{content}</u> Yᴏᴜʀ ʀᴇǫᴜᴇꜱᴛ ʜᴀꜱ ʙᴇᴇɴ ᴜᴘʟᴏᴀᴅᴇᴅ ʙʏ ᴏᴜʀ ᴍᴏᴅᴇʀᴀᴛᴏʀs.\n"
                        f"Kɪɴᴅʟʏ sᴇᴀʀᴄʜ ɪɴ ᴏᴜʀ Gʀᴏᴜᴘ.</b>\n\n"
                        f"#Uᴘʟᴏᴀᴅᴇᴅ✅"
                    ),
                    reply_markup=InlineKeyboardMarkup(btn2)
                )
            except UserIsBlocked:
                await client.send_message(
                    chat_id=int(SUPPORT_CHAT_ID),
                    text=(
                        f"<u>{content}</u>\n\n"
                        f"<b>Hᴇʏ {user.mention}, Yᴏᴜʀ ʀᴇǫᴜᴇꜱᴛ ʜᴀꜱ ʙᴇᴇɴ ᴜᴘʟᴏᴀᴅᴇᴅ ʙʏ ᴏᴜʀ ᴍᴏᴅᴇʀᴀᴛᴏʀs."
                        f"Kɪɴᴅʟʏ sᴇᴀʀᴄʜ ɪɴ ᴏᴜʀ Gʀᴏᴜᴘ.</b>\n\n"
                        f"#Uᴘʟᴏᴀᴅᴇᴅ✅\n\n"
                        f"<small>Bʟᴏᴄᴋᴇᴅ? Uɴʙʟᴏᴄᴋ ᴛʜᴇ ʙᴏᴛ ᴛᴏ ʀᴇᴄᴇɪᴠᴇ ᴍᴇꜱꜱᴀɢᴇꜱ.</small>"
                    ),
                    reply_markup=InlineKeyboardMarkup(btn2)
                )
        else:
            await query.answer("Yᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ sᴜғғɪᴄɪᴀɴᴛ ʀɪɢᴛs ᴛᴏ ᴅᴏ ᴛʜɪs !", show_alert=True)

    elif query.data.startswith("already_available"):
        ident, from_user = query.data.split("#")
        btn = [[
            InlineKeyboardButton("♻️ ᴀʟʀᴇᴀᴅʏ ᴀᴠᴀɪʟᴀʙʟᴇ ♻️",
                                 callback_data=f"alalert#{from_user}")
        ]]
        btn2 = [[
            InlineKeyboardButton('ᴊᴏɪɴ ᴄʜᴀɴɴᴇʟ', url=await _request_channel_invite(client)),
            InlineKeyboardButton("ᴠɪᴇᴡ ꜱᴛᴀᴛᴜꜱ", url=f"{query.message.link}")
        ], [
            InlineKeyboardButton("🔍 ꜱᴇᴀʀᴄʜ ʜᴇʀᴇ 🔎", url=GRP_LNK)
        ]]
        if query.from_user.id in ADMINS:
            user = await client.get_users(from_user)
            reply_markup = InlineKeyboardMarkup(btn)
            content = query.message.text
            await query.message.edit_text(f"<b><strike>{content}</strike></b>")
            await query.message.edit_reply_markup(reply_markup)
            await query.answer("Sᴇᴛ ᴛᴏ Aʟʀᴇᴀᴅʏ Aᴠᴀɪʟᴀʙʟᴇ !")
            content = extract_request_content(query.message.text)
            try:
                await client.send_message(
                    chat_id=int(from_user),
                    text=(
                        f"<b>Hᴇʏ {user.mention},\n\n"
                        f"<u>{content}</u> Yᴏᴜʀ ʀᴇǫᴜᴇꜱᴛ ɪꜱ ᴀʟʀᴇᴀᴅʏ ᴀᴠᴀɪʟᴀʙʟᴇ ɪɴ ᴏᴜʀ ʙᴏᴛ'ꜱ ᴅᴀᴛᴀʙᴀꜱᴇ.\n"
                        f"Kɪɴᴅʟʏ sᴇᴀʀᴄʜ ɪɴ ᴏᴜʀ Gʀᴏᴜᴘ.</b>\n\n"
                        f"#Aᴠᴀɪʟᴀʙʟᴇ 💗"
                    ),
                    reply_markup=InlineKeyboardMarkup(btn2)
                )
            except UserIsBlocked:
                await client.send_message(
                    chat_id=int(SUPPORT_CHAT_ID),
                    text=(
                        f"<b>Hᴇʏ {user.mention},\n\n"
                        f"<u>{content}</u> Yᴏᴜʀ ʀᴇǫᴜᴇꜱᴛ ɪꜱ ᴀʟʀᴇᴀᴅʏ ᴀᴠᴀɪʟᴀʙʟᴇ ɪɴ ᴏᴜʀ ʙᴏᴛ'ꜱ ᴅᴀᴛᴀʙᴀꜱᴇ.\n"
                        f"Kɪɴᴅʟʏ sᴇᴀʀᴄʜ ɪɴ ᴏᴜʀ Gʀᴏᴜᴘ.</b>\n\n"
                        f"#Aᴠᴀɪʟᴀʙʟᴇ 💗\n"
                        f"<small>Bʟᴏᴄᴋᴇᴅ? Uɴʙʟᴏᴄᴋ ᴛʜᴇ ʙᴏᴛ ᴛᴏ ʀᴇᴄᴇɪᴠᴇ ᴍᴇꜱꜱᴀɢᴇꜱ.</small></i>"
                    ),
                    reply_markup=InlineKeyboardMarkup(btn2)
                )
        else:
            await query.answer("Yᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ sᴜғғɪᴄɪᴀɴᴛ ʀɪɢᴛs ᴛᴏ ᴅᴏ ᴛʜɪs !", show_alert=True)

    elif query.data.startswith("alalert"):
        ident, from_user = query.data.split("#")
        if int(query.from_user.id) == int(from_user):
            user = await client.get_users(from_user)
            await query.answer(
                f"Hᴇʏ {user.first_name}, Yᴏᴜʀ ʀᴇǫᴜᴇꜱᴛ ɪꜱ Aʟʀᴇᴀᴅʏ Aᴠᴀɪʟᴀʙʟᴇ ✅",
                show_alert=True
            )
        else:
            await query.answer("Yᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ sᴜғғɪᴄɪᴇɴᴛ ʀɪɢʜᴛs ᴛᴏ ᴅᴏ ᴛʜɪs ❌", show_alert=True)

    elif query.data.startswith("upalert"):
        ident, from_user = query.data.split("#")
        if int(query.from_user.id) == int(from_user):
            user = await client.get_users(from_user)
            await query.answer(
                f"Hᴇʏ {user.first_name}, Yᴏᴜʀ ʀᴇǫᴜᴇꜱᴛ ɪꜱ Uᴘʟᴏᴀᴅᴇᴅ 🔼",
                show_alert=True
            )
        else:
            await query.answer("Yᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ sᴜғғɪᴄɪᴇɴᴛ ʀɪɢʜᴛs ᴛᴏ ᴅᴏ ᴛʜɪs ❌", show_alert=True)

    elif query.data.startswith("unalert"):
        ident, from_user = query.data.split("#")
        if int(query.from_user.id) == int(from_user):
            user = await client.get_users(from_user)
            await query.answer(
                f"Hᴇʏ {user.first_name}, Yᴏᴜʀ ʀᴇǫᴜᴇꜱᴛ ɪꜱ Uɴᴀᴠᴀɪʟᴀʙʟᴇ ⚠️",
                show_alert=True
            )
        else:
            await query.answer("Yᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ sᴜғғɪᴄɪᴇɴᴛ ʀɪɢʜᴛs ᴛᴏ ᴅᴏ ᴛʜɪs ❌", show_alert=True)

    elif query.data.startswith("hnalert"):
        ident, from_user = query.data.split("#")  # Hindi Not Available
        if int(query.from_user.id) == int(from_user):
            user = await client.get_users(from_user)
            await query.answer(
                f"Hᴇʏ {user.first_name}, Tʜɪꜱ ɪꜱ Nᴏᴛ Aᴠᴀɪʟᴀʙʟᴇ ɪɴ Hɪɴᴅɪ ❌",
                show_alert=True
            )
        else:
            await query.answer("Nᴏᴛ ᴀʟʟᴏᴡᴇᴅ — ʏᴏᴜ ᴀʀᴇ ɴᴏᴛ ᴛʜᴇ ʀᴇǫᴜᴇꜱᴛᴇʀ ❌", show_alert=True)

    elif query.data.startswith("nralert"):
        ident, from_user = query.data.split("#")  # Not Released
        if int(query.from_user.id) == int(from_user):
            user = await client.get_users(from_user)
            await query.answer(
                f"Hᴇʏ {user.first_name}, Tʜᴇ Mᴏᴠɪᴇ/ꜱʜᴏᴡ ɪꜱ Nᴏᴛ Rᴇʟᴇᴀꜱᴇᴅ Yᴇᴛ 🆕",
                show_alert=True
            )
        else:
            await query.answer("Yᴏᴜ ᴄᴀɴ'ᴛ ᴅᴏ ᴛʜɪꜱ ᴀꜱ ʏᴏᴜ ᴀʀᴇ ɴᴏᴛ ᴛʜᴇ ᴏʀɪɢɪɴᴀʟ ʀᴇǫᴜᴇꜱᴛᴇʀ ❌", show_alert=True)

    elif query.data.startswith("wsalert"):
        ident, from_user = query.data.split("#")  # Wrong Spelling
        if int(query.from_user.id) == int(from_user):
            user = await client.get_users(from_user)
            await query.answer(
                f"Hᴇʏ {user.first_name}, Yᴏᴜʀ Rᴇǫᴜᴇꜱᴛ ᴡᴀꜱ ʀᴇᴊᴇᴄᴛᴇᴅ ᴅᴜᴇ ᴛᴏ ᴡʀᴏɴɢ sᴘᴇʟʟɪɴɢ ❗",
                show_alert=True
            )
        else:
            await query.answer("Yᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ ᴘᴇʀᴍɪssɪᴏɴ ᴛᴏ sᴇᴇ ᴛʜɪꜱ ❌", show_alert=True)

    elif DreamxData.startswith("generate_stream_link"):
        _, file_id = DreamxData.split(":")
        try:
            user_id = query.from_user.id
            username = query.from_user.mention
            log_msg = await client.send_cached_media(chat_id=BIN_CHANNEL, file_id=file_id,)
            fileName = {quote_plus(get_name(log_msg))}
            dreamx_stream = f"{URL}watch/{str(log_msg.id)}/{quote_plus(get_name(log_msg))}?hash={get_hash(log_msg)}"
            dreamx_download = f"{URL}{str(log_msg.id)}/{quote_plus(get_name(log_msg))}?hash={get_hash(log_msg)}"
            xo = await query.message.reply_text(f'💘')
            await asyncio.sleep(1)
            await xo.delete()
            await log_msg.reply_text(
                text=f"•• ʟɪɴᴋ ɢᴇɴᴇʀᴀᴛᴇᴅ ꜰᴏʀ ɪᴅ #{user_id} \n•• ᴜꜱᴇʀɴᴀᴍᴇ : {username} \n\n•• ᖴᎥᒪᗴ Nᗩᗰᗴ : {fileName}",
                quote=True,
                disable_web_page_preview=True,
                reply_markup=InlineKeyboardMarkup([[green("🚀 Fast Download", url=dreamx_download),  # we download Link
                                                    blue('🖥️ Watch online', url=dreamx_stream)]])  # web stream Link
            )
            dreamcinezone = await query.edit_message_reply_markup(
                reply_markup=InlineKeyboardMarkup([
                    [
                        green("🚀 Download", url=dreamx_download),
                        blue('🖥️ Watch', url=dreamx_stream)
                    ],
                    [
                        blue('📌 ᴊᴏɪɴ ᴜᴘᴅᴀᴛᴇꜱ ᴄʜᴀɴɴᴇʟ 📌', url=UPDATE_CHNL_LNK)
                    ]
                ])
            )
            delete_later(DELETE_TIME, dreamcinezone)
            return
        except Exception as e:
            print(e)
            await query.answer(f"⚠️ SOMETHING WENT WRONG STREAM LINK  \n\n{e}", show_alert=True)
            return
        
        
    elif query.data == "prestream":
        await query.answer(text=script.PRE_STREAM_ALERT, show_alert=True)
        dreamcinezone = await client.send_photo(
            chat_id=query.message.chat.id,
            photo="https://i.ibb.co/whf8xF7j/photo-2025-07-26-10-42-46-7531339305176793100.jpg", 
            caption=script.PRE_STREAM,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🚀 Buy Premium 🚀", callback_data="premium_info")]
            ])
        )
        delete_later(DELETE_TIME, dreamcinezone)


    elif query.data == "pagesn1":
        await query.answer(text=script.PAGE_TXT, show_alert=True)

    elif query.data == "sinfo":
        await query.answer(text=script.SINFO, show_alert=True)

    elif query.data == "start":
        caption = script.START_TXT.format(query.from_user.mention)
        markup = start_buttons()
        if getattr(query.message, "photo", None) and START_PICS:
            try:
                await client.edit_message_media(
                    query.message.chat.id, query.message.id,
                    InputMediaPhoto(random.choice(START_PICS), caption=caption, parse_mode=enums.ParseMode.HTML),
                    reply_markup=markup,
                )
            except Exception:
                await _edit_start_panel(query.message, caption, markup)
        else:
            await _edit_start_panel(query.message, caption, markup)
        await query.answer()

    elif query.data == "wanda_search":
        await query.answer("Send a movie or series name in this chat to search.", show_alert=True)

    elif query.data == "donation":
        rows = []
        if is_valid_http_url(OWNER_LNK):
            rows.append([green('💬 Contact owner', url=OWNER_LNK)])
        if is_valid_http_url(QR_CODE):
            rows.append([blue('📷 Open QR code', url=QR_CODE)])
        rows.append([blue('← Back', callback_data='about')])
        upi = str(OWNER_UPI_ID or '').strip()
        details = f"UPI ID: <code>{html.escape(upi)}</code>" if re.fullmatch(r'[A-Za-z0-9._-]+@[A-Za-z0-9.-]+', upi) else "Donation details are not configured yet."
        await _edit_start_panel(query.message, "<b>💝 Support the bot</b>\n\n" + details, InlineKeyboardMarkup(rows))
        await query.answer()

    elif query.data == "help":
        buttons = [[
            blue('🏠 ʙᴀᴄᴋ ᴛᴏ ʜᴏᴍᴇ', callback_data='start')
        ]]
        reply_markup = InlineKeyboardMarkup(buttons)
        await _edit_start_panel(query.message, script.HELP_TXT, reply_markup)
        await query.answer()

    elif query.data == "about":
        buttons = [[blue('📜 Disclaimer', callback_data='disclaimer'), blue('👨‍💻 Source', callback_data='source')],
                   [blue('💝 Support', callback_data='donation')],
                   [blue('🏠 Back to Home', callback_data='start')]]
        reply_markup = InlineKeyboardMarkup(buttons)
        about = script.ABOUT_TXT.format(
            html.escape(str(temp.U_NAME or ""), quote=True),
            html.escape(str(temp.B_NAME or "Wanda 2.0")),
        )
        await _edit_start_panel(query.message, about, reply_markup)
        await query.answer()

    elif query.data == "give_trial":
        try:
            user_id = query.from_user.id
            has_free_trial = await db.check_trial_status(user_id)
            if has_free_trial:
                await query.answer(
                    "🚸 ʏᴏᴜ'ᴠᴇ ᴀʟʀᴇᴀᴅʏ ᴄʟᴀɪᴍᴇᴅ ʏᴏᴜʀ ꜰʀᴇᴇ ᴛʀɪᴀʟ ᴏɴᴄᴇ !\n\n📌 ᴄʜᴇᴄᴋᴏᴜᴛ ᴏᴜʀ ᴘʟᴀɴꜱ ʙʏ : /plan",
                    show_alert=True
                )
                return
            else:            
                await db.give_free_trial(user_id)
                await query.answer("✅ Trial activated!", show_alert=True)

                msg = await client.send_photo(
                    chat_id=query.message.chat.id,
                    photo="https://i.ibb.co/0jC8MSDZ/photo-2025-07-26-10-42-36-7531339283701956616.jpg", 
                    caption=(
                        "<b>🥳 ᴄᴏɴɢʀᴀᴛᴜʟᴀᴛɪᴏɴꜱ\n\n"
                        "🎉 ʏᴏᴜ ᴄᴀɴ ᴜsᴇ ꜰʀᴇᴇ ᴛʀᴀɪʟ ꜰᴏʀ <u>5 ᴍɪɴᴜᴛᴇs</u> ꜰʀᴏᴍ ɴᴏᴡ !\n\n"
                        "ɴᴇᴇᴅ ᴘʀᴇᴍɪᴜᴍ 👉🏻 /plan</b>"
                    ),
                    parse_mode=enums.ParseMode.HTML,
                    reply_markup=InlineKeyboardMarkup([[
                        InlineKeyboardButton("🚀 Buy Premium 🚀", callback_data="premium_info")
                    ]])
                )
                delete_later(DELETE_TIME, msg)
                return
        except Exception as e:
            logging.exception("Error in give_trial callback")



    elif query.data == "source":
        buttons = [[InlineKeyboardButton('📂 Source code', url='https://github.com/uv8904/Minato.1.0')],
                   [blue('← Back', callback_data='about')]]
        await _edit_start_panel(query.message, "<b>👨‍💻 Source code</b>\n\nExplore the project on GitHub.", InlineKeyboardMarkup(buttons))
        await query.answer()

    elif query.data == "ref_point":
        points = await referdb.get_refer_points(query.from_user.id)
        await query.answer(f'You Have: {points} Refferal points.', show_alert=True)
    
    elif query.data == "disclaimer":
            btn = [[
                    InlineKeyboardButton("⇋ ʙᴀᴄᴋ ⇋", callback_data="about")
                  ]]
            reply_markup = InlineKeyboardMarkup(btn)
            await _edit_start_panel(query.message, script.DISCLAIMER_TXT, reply_markup)
            await query.answer()

    elif query.data == "premium_info":
        try:
            btn = [[
                green('💎 ʙᴜʏ ᴘʀᴇᴍɪᴜᴍ 💎', callback_data='buy_info'),
            ],[
                blue('👥 ʀᴇꜰᴇʀ ꜰʀɪᴇɴᴅꜱ', callback_data='reffff'),
                blue('🎁 ꜰʀᴇᴇ ᴛʀɪᴀʟ', callback_data='give_trial')
            ],[            
                blue('🏠 ʙᴀᴄᴋ ᴛᴏ ʜᴏᴍᴇ', callback_data='start')
            ]]
            reply_markup = InlineKeyboardMarkup(btn)                        
            if getattr(query.message, "photo", None):
                try:
                    await client.edit_message_media(
                        chat_id=query.message.chat.id,
                        message_id=query.message.id,
                        media=InputMediaPhoto(media=SUBSCRIPTION, caption=script.BPREMIUM_TXT, parse_mode=enums.ParseMode.HTML),
                        reply_markup=reply_markup
                    )
                except Exception:
                    await _edit_start_panel(query.message, script.BPREMIUM_TXT, reply_markup)
            else:
                await _edit_start_panel(query.message, script.BPREMIUM_TXT, reply_markup)
            await query.answer()
        except Exception as e:
            logging.exception("Exception in 'premium_info' callback")


    elif query.data == "buy_info":
        try:
            btn = [[ 
                green('⭐ ꜱᴛᴀʀ', callback_data='star_info'),
                green('💳 ᴜᴘɪ', callback_data='upi_info')
            ],[
                green('⚡ ꜰᴀᴍᴘᴀʏ (ᴀᴜᴛᴏ)', callback_data='fampay_info')
            ],[
                blue('⇋ ʙᴀᴄᴋ ᴛᴏ ᴘʀᴇᴍɪᴜᴍ ⇋', callback_data='premium_info')
            ]]
            reply_markup = InlineKeyboardMarkup(btn)
            await client.edit_message_media(
                chat_id=query.message.chat.id,
                message_id=query.message.id,
                media=InputMediaPhoto(media=SUBSCRIPTION, caption=script.PREMIUM_TEXT, parse_mode=enums.ParseMode.HTML),
                reply_markup=reply_markup
            )
        except Exception as e:
            logging.exception("Exception in 'buy_info' callback")

    elif query.data == "upi_info":
        try:
            btn = [[ 
                green('📲 ꜱᴇɴᴅ ᴘᴀʏᴍᴇɴᴛ ꜱᴄʀᴇᴇɴꜱʜᴏᴛ', url=OWNER_LNK),
            ],[
                blue('⇋ ʙᴀᴄᴋ ⇋', callback_data='buy_info')
            ]]
            reply_markup = InlineKeyboardMarkup(btn)
            await client.edit_message_media(
                chat_id=query.message.chat.id,
                message_id=query.message.id,
                media=InputMediaPhoto(media=SUBSCRIPTION, caption=script.PREMIUM_UPI_TEXT.format(OWNER_UPI_ID), parse_mode=enums.ParseMode.HTML),
                reply_markup=reply_markup
            )
        except Exception as e:
            logging.exception("Exception in 'upi_info' callback")

    elif query.data == "star_info":
        try:
            btn = [
                InlineKeyboardButton(f"{stars}⭐", callback_data=f"buy_{stars}")
                for stars, days in STAR_PREMIUM_PLANS.items()
            ]
            buttons = [btn[i:i + 2] for i in range(0, len(btn), 2)]
            buttons.append([InlineKeyboardButton("⋞ ʙᴀᴄᴋ", callback_data="buy_info")])
            reply_markup = InlineKeyboardMarkup(buttons)
            await client.edit_message_media(
                chat_id=query.message.chat.id,
                message_id=query.message.id,
                media=InputMediaPhoto(media=SUBSCRIPTION, caption=script.PREMIUM_STAR_TEXT, parse_mode=enums.ParseMode.HTML),
                reply_markup=reply_markup
            )
        except Exception as e:
            logging.exception("Exception in 'star' callback")


    elif query.data.startswith("grp_pm"):
        _, grp_id = query.data.split("#")
        user_id = query.from_user.id if query.from_user else None
        if not await is_check_admin(client, int(grp_id), user_id):
            return await query.answer(script.NT_ADMIN_ALRT_TXT, show_alert=True)

        btn = await group_setting_buttons(int(grp_id))
        dreamx = await client.get_chat(int(grp_id))
        await query.message.edit(text=f"ᴄʜᴀɴɢᴇ ʏᴏᴜʀ ɢʀᴏᴜᴘ ꜱᴇᴛᴛɪɴɢꜱ ✅\nɢʀᴏᴜᴘ ɴᴀᴍᴇ - '{dreamx.title}'</b>⚙", reply_markup=InlineKeyboardMarkup(btn))

    elif query.data.startswith("removegrp"):
        user_id = query.from_user.id
        data = query.data
        grp_id = int(data.split("#")[1])
        if not await is_check_admin(client, grp_id, query.from_user.id):
            return await query.answer(script.NT_ADMIN_ALRT_TXT, show_alert=True)
        await db.remove_group_connection(grp_id, user_id)
        await query.answer("Group removed from your connections.", show_alert=True)
        connected_groups = await db.get_connected_grps(user_id)
        if not connected_groups:
            await query.edit_message_text("Nᴏ Cᴏɴɴᴇᴄᴛᴇᴅ Gʀᴏᴜᴘs Fᴏᴜɴᴅ .")
            return
        group_list = []
        for group in connected_groups:
            try:
                Chat = await client.get_chat(group)
                group_list.append([
                    InlineKeyboardButton(
                        text=Chat.title, callback_data=f"grp_pm#{Chat.id}")
                ])
            except Exception as e:
                print(f"Error In PM Settings Button - {e}")
                pass
        await query.edit_message_text(
            "⚠️ ꜱᴇʟᴇᴄᴛ ᴛʜᴇ ɢʀᴏᴜᴘ ᴡʜᴏꜱᴇ ꜱᴇᴛᴛɪɴɢꜱ ʏᴏᴜ ᴡᴀɴᴛ ᴛᴏ ᴄʜᴀɴɢᴇ.\n\n"
            "ɪꜰ ʏᴏᴜʀ ɢʀᴏᴜᴘ ɪꜱ ɴᴏᴛ ꜱʜᴏᴡɪɴɢ ʜᴇʀᴇ,\n"
            "ᴜꜱᴇ /reload ɪɴ ᴛʜᴀᴛ ɢʀᴏᴜᴘ ᴀɴᴅ ɪᴛ ᴡɪʟʟ ᴀᴘᴘᴇᴀʀ ʜᴇʀᴇ.",
            reply_markup=InlineKeyboardMarkup(group_list)
        )

    elif query.data.startswith("setgs"):
        ident, set_type, status, grp_id = query.data.split("#")
        userid = query.from_user.id if query.from_user else None
        if not await is_check_admin(client, int(grp_id), userid):
            await query.answer(script.NT_ADMIN_ALRT_TXT, show_alert=True)
            return
        if status == "True":
            await save_group_settings(int(grp_id), set_type, False)
            await query.answer("ᴏꜰꜰ ✗")
        else:
            await save_group_settings(int(grp_id), set_type, True)
            await query.answer("ᴏɴ ✓")
        settings = await get_settings(int(grp_id))
        if settings is not None:
            buttons = [
                [
                    InlineKeyboardButton('ʀᴇꜱᴜʟᴛ ᴘᴀɢᴇ',
                                         callback_data=f'setgs#button#{settings.get("button")}#{str(grp_id)}'),
                    InlineKeyboardButton('ʙᴜᴛᴛᴏɴ' if settings.get("button") else 'ᴛᴇxᴛ',
                                         callback_data=f'setgs#button#{settings.get("button")}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton('ꜰɪʟᴇ ꜱᴇᴄᴜʀᴇ',
                                         callback_data=f'setgs#file_secure#{settings["file_secure"]}#{str(grp_id)}'),
                    InlineKeyboardButton('✔ Oɴ' if settings["file_secure"] else '✘ Oғғ',
                                         callback_data=f'setgs#file_secure#{settings["file_secure"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton(
                        'ɪᴍᴅʙ ᴘᴏꜱᴛᴇʀ', callback_data=f'setgs#imdb#{settings["imdb"]}#{str(grp_id)}'),
                    InlineKeyboardButton('✔ Oɴ' if settings["imdb"] else '✘ Oғғ',
                                         callback_data=f'setgs#imdb#{settings["imdb"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton(
                        'ᴡᴇʟᴄᴏᴍᴇ ᴍꜱɢ', callback_data=f'setgs#welcome#{settings["welcome"]}#{str(grp_id)}'),
                    InlineKeyboardButton('✔ Oɴ' if settings["welcome"] else '✘ Oғғ',
                                         callback_data=f'setgs#welcome#{settings["welcome"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton('ᴀᴜᴛᴏ ᴅᴇʟᴇᴛᴇ',
                                         callback_data=f'setgs#auto_delete#{settings["auto_delete"]}#{str(grp_id)}'),
                    InlineKeyboardButton('✔ Oɴ' if settings["auto_delete"] else '✘ Oғғ',
                                         callback_data=f'setgs#auto_delete#{settings["auto_delete"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton('ᴍᴀx ʙᴜᴛᴛᴏɴꜱ',
                                         callback_data=f'setgs#max_btn#{settings["max_btn"]}#{str(grp_id)}'),
                    InlineKeyboardButton('10' if settings["max_btn"] else f'{MAX_B_TN}',
                                         callback_data=f'setgs#max_btn#{settings["max_btn"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton('ꜱᴘᴇʟʟ ᴄʜᴇᴄᴋ',
                                         callback_data=f'setgs#spell_check#{settings["spell_check"]}#{str(grp_id)}'),
                    InlineKeyboardButton('✔ Oɴ' if settings["spell_check"] else '✘ Oғғ',
                                         callback_data=f'setgs#spell_check#{settings["spell_check"]}#{str(grp_id)}')
                ],
                [
                    InlineKeyboardButton(
                        'Vᴇʀɪғʏ', callback_data=f'setgs#is_verify#{settings.get("is_verify", IS_VERIFY)}#{grp_id}'),
                    InlineKeyboardButton('✔ Oɴ' if settings.get("is_verify", IS_VERIFY) else '✘ Oғғ',
                                         callback_data=f'setgs#is_verify#{settings.get("is_verify", IS_VERIFY)}#{grp_id}'),
                ],
                [
                    red("❌ Remove ❌ ", callback_data=f"removegrp#{grp_id}")
                ],
                [
                    red('⇋ ᴄʟᴏꜱᴇ ꜱᴇᴛᴛɪɴɢꜱ ᴍᴇɴᴜ ⇋',
                        callback_data='close_data'
                        )
                ]
            ]
            reply_markup = InlineKeyboardMarkup(buttons)
            await query.message.edit_reply_markup(reply_markup)
    await query.answer(MSG_ALRT)


async def auto_filter(client, msg, spoll=False, _spell_depth=0):
    # ``_spell_depth`` caps the spell-fix → re-search recursion. A corrected
    # title that contains a stripped stop-word ("The New Mutants" -> "the
    # mutants") used to bounce between correction and search forever.
    started = perf_counter()
    premium_lock_doc = None  # set when a premium user searches locked content (Early Access badge)
    if not spoll:
        message = msg
        if message.text.startswith("/"):
            return
        if re.findall(r"((^\/|^,|^!|^\.|^[\U0001F600-\U000E007F]).*)", message.text):
            return
        if len(message.text) < 100:
            search = message.text
            search = search.lower()
            display_search = search
            find = search.split(" ")
            search = ""
            removes = ["in", "upload", "series", "full",
                       "horror", "thriller", "mystery", "print", "file"]
            for x in find:
                if x in removes:
                    continue
                else:
                    search = search + x + " "
            search = re.sub(r"\b(pl(i|e)*?(s|z+|ease|se|ese|(e+)s(e)?)|((send|snd|giv(e)?|gib)(\sme)?)|movie(s)?|new|latest|bro|bruh|broh|helo|that|find|dubbed|link|venum|iruka|pannunga|pannungga|anuppunga|anupunga|anuppungga|anupungga|film|undo|kitti|kitty|tharu|kittumo|kittum|movie|any(one)|with\ssubtitle(s)?)", "", search, flags=re.IGNORECASE)
            search = re.sub(r"\s+", " ", search).strip()
            search = search.replace("-", " ")
            search = search.replace(":", "").strip()
            if not search:
                # Stop-word-only messages ("bro", "please send", "new movie")
                # are not searches. The old code searched "" which matches
                # EVERY file and handed out random results.
                return
            # Respond before database/premium lookups, so slow searches never feel dead.
            m = await message.reply_text(
                f'<b>🔍 Searching…</b>\n<code>{html.escape(display_search)}</code>',
                reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML,
            )
            # ===== Premium Exclusive Early Access gate =====
            # Check BEFORE any heavy search: if this query is premium-locked and
            # the user is not premium/admin/shortlink-verified → lock screen
            # (which offers BOTH: free shortlink-verify unlock + buy premium).
            premium_lock_doc = None
            try:
                raw_query = message.text or display_search or search
                locked_doc = await is_premium_locked_query(raw_query) or await is_premium_locked_query(search) or await is_premium_locked_query(display_search)
                if locked_doc:
                    uid = message.from_user.id if message.from_user else 0
                    if await can_access_locked(uid, locked_doc):
                        # premium / admin / verified user -> allow, badge later
                        premium_lock_doc = locked_doc
                    else:
                        await show_premium_lock(client, message, locked_doc, progress_msg=m)
                        return
            except Exception as e:
                logger.debug(f"premium gate check failed: {e}")
            try:
                files, offset, total_results = await get_search_results(message.chat.id, search, offset=0, filter=True)
            except Exception as exc:
                logger.error("Search backend failed (%s)", type(exc).__name__)
                await m.edit_text("<b>Something went wrong.</b> Please try again.", parse_mode=enums.ParseMode.HTML)
                return
            settings = await get_settings(message.chat.id)
            if not files:
                if settings["spell_check"] and _spell_depth < 2:
                    ai_sts = await m.edit('𝐏𝐋𝐄𝐀𝐒𝐄 𝐖𝐀𝐈𝐓, 𝐀𝐈 𝐂𝐇𝐄𝐂𝐊𝐈𝐍𝐆 𝐘𝐎𝐔𝐑 𝐒𝐏𝐄𝐋𝐋𝐈𝐍𝐆...')
                    is_misspelled = await ai_spell_check(chat_id=message.chat.id, wrong_name=search)
                    fixed_by_ai = bool(is_misspelled)
                    if not is_misspelled:
                        # Groq/IMDb couldn't fix it — ask our own file DB (fuzzy
                        # match against titles that actually exist, no Google needed).
                        try:
                            is_misspelled = await db_auto_pick_title(message.chat.id, search)
                        except Exception as e:
                            logger.warning("db auto pick failed: %s", e)
                            is_misspelled = None
                    if is_misspelled:
                        head = '𝐀𝐈 𝐒𝐔𝐆𝐆𝐄𝐒𝐓𝐄𝐃 ✅' if fixed_by_ai else '🪄 SPELLING FIXED'
                        await ai_sts.edit(f'{head} ➜ <code>{html.escape(str(is_misspelled))}</code>\n🔍 Searching for it...', parse_mode=enums.ParseMode.HTML)
                        message.text = is_misspelled
                        await ai_sts.delete()
                        return await auto_filter(client, message, _spell_depth=_spell_depth + 1)
                    await ai_sts.delete()
                    return await advantage_spell_chok(client, message)
                else:
                    await m.delete()
                    return await advantage_spell_chok(client, message)
        else:
            return
    else:
        message = msg.message.reply_to_message
        search, files, offset, total_results = spoll
        m = await message.reply_text(f'**🔎 sᴇᴀʀᴄʜɪɴɢ** `{search}`', reply_to_message_id=message.id)
        settings = await get_settings(message.chat.id)
        await msg.message.delete()
    key = f"{message.chat.id}-{message.id}"
    FRESH[key] = search
    SORTS[key] = "newest"
    temp.GETALL[key] = files
    temp.SHORT[message.from_user.id] = message.chat.id
    req = message.from_user.id if message.from_user else 0

    btn = await build_search_buttons(
        key=key,
        files=files,
        offset=0,
        next_offset=offset,
        total_results=total_results,
        req_user_id=req,
        settings=settings,
        with_catalog=getattr(message.chat, "type", None) == enums.ChatType.PRIVATE,
    )

    imdb = await get_poster(search, file=(files[0]).file_name) if settings["imdb"] else None

    remaining_seconds = f"{perf_counter() - started:.2f}"
    TEMPLATE = script.IMDB_TEMPLATE_TXT
    settings = await get_settings(message.chat.id)
    if settings['template']:
        TEMPLATE = settings['template']

    if imdb and settings["imdb"]:
        cap = TEMPLATE.format(
            query=search,
            title=imdb['title'],
            votes=imdb['votes'],
            aka=imdb["aka"],
            seasons=imdb["seasons"],
            box_office=imdb['box_office'],
            localized_title=imdb['localized_title'],
            kind=imdb['kind'],
            imdb_id=imdb["imdb_id"],
            cast=imdb["cast"],
            runtime=imdb["runtime"],
            countries=imdb["countries"],
            certificates=imdb["certificates"],
            languages=imdb["languages"],
            director=imdb["director"],
            writer=imdb["writer"],
            producer=imdb["producer"],
            composer=imdb["composer"],
            cinematographer=imdb["cinematographer"],
            music_team=imdb["music_team"],
            distributors=imdb["distributors"],
            release_date=imdb['release_date'],
            year=imdb['year'],
            genres=imdb['genres'],
            poster=imdb['poster'],
            plot=imdb['plot'],
            rating=imdb['rating'],
            url=imdb['url'],
            **locals()
        )
        temp.IMDB_CAP[message.from_user.id] = cap
        # The files themselves are never pasted into the caption: each one is
        # already an inline button (see build_search_buttons), so the text
        # stays clean with no links in message mode.
    else:
        cap = f"Results For 🔍  {html.escape(search)}"

    # 💎 Early Access badge — premium user unlocked a premium-exclusive title
    if premium_lock_doc:
        try:
            badge_title = html.escape(str(premium_lock_doc.get("display_title") or premium_lock_doc.get("keyword") or ""))
            cap = (f"<b>{script.PREMIUM_EARLY_ACCESS_BADGE}</b> — <i>{badge_title} · you have instant access</i>\n\n{cap}")
        except Exception:
            cap = f"<b>{script.PREMIUM_EARLY_ACCESS_BADGE}</b>\n\n{cap}"

    if imdb and imdb.get('poster') and settings["imdb"]:
        try:
            result = await message.reply_photo(photo=imdb.get('poster'), caption=cap, reply_markup=InlineKeyboardMarkup(btn), parse_mode=enums.ParseMode.HTML)
        except (MediaEmpty, PhotoInvalidDimensions, WebpageMediaEmpty):
            poster = imdb.get('poster').replace('.jpg', "._V1_UX360.jpg")
            result = await message.reply_photo(photo=poster, caption=cap, reply_markup=InlineKeyboardMarkup(btn), parse_mode=enums.ParseMode.HTML)
        except Exception as e:
            logger.exception(e)
            result = await message.reply_text(text=cap, reply_markup=InlineKeyboardMarkup(btn), parse_mode=enums.ParseMode.HTML)
    else:
        result = await message.reply_text(text=cap, reply_markup=InlineKeyboardMarkup(btn), disable_web_page_preview=True, parse_mode=enums.ParseMode.HTML)
    # Timers must not hold one of the finite dispatcher workers for DELETE_TIME.
    # Schedule before deleting the progress message: cleanup still runs if that
    # message was already removed or Telegram rejects its deletion.
    if 'auto_delete' not in settings:
        await save_group_settings(message.chat.id, 'auto_delete', True)
    if settings.get('auto_delete', True):
        delete_later(DELETE_TIME, result, message)
    try:
        await m.delete()
    except Exception:
        logger.debug("Search progress message already gone", exc_info=True)


async def ai_spell_check(chat_id, wrong_name):
    """Groq title correction, then IMDb + fuzzy fallback (see dreamxbotz.util.ai_spell)."""
    try:
        return await groq_correct_title(wrong_name, chat_id=chat_id)
    except Exception as e:
        logger.warning("ai_spell_check failed: %s", e)
        return None


async def advantage_spell_chok(client, message):
    """No-results screen: "did you mean" buttons instead of sending users to Google.

    1. Closest titles from our own file DB (blue buttons, callback ``sdb#``).
    2. IMDb suggestions (classic behaviour, callback ``spol#``).
    3. Only when neither finds anything close, the old "check your spelling"
       message with the Google button.
    """
    mv_id = message.id
    search = message.text
    chat_id = message.chat.id
    key = f"{chat_id}-{mv_id}"
    user = message.from_user.id if message.from_user else 0
    remember_search(key, search)

    # 1) fuzzy matches against titles that actually exist in the file DB
    db_titles = []
    try:
        db_titles = await db_title_suggest(chat_id, search, limit=5)
    except Exception as e:
        logger.warning("db suggestions failed: %s", e)
        db_titles = []

    # 2) IMDb suggestions (old behaviour)
    movies = []
    try:
        movies = await get_poster(search, bulk=True) or []
    except Exception as e:
        logger.warning("imdb suggestions failed: %s", e)
        movies = []

    if not db_titles and not movies:
        # Truly nothing close - old no-results screen (with Google button).
        keyboard = notify_keyboard(key, user, search)
        if getattr(message.chat, "type", None) == enums.ChatType.PRIVATE:
            keyboard.inline_keyboard.append([blue("🔍 Search again", callback_data="menu:search")])
        k = await message.reply_text(text=f'<b>🔍 No results found for “{html.escape(search[:100])}”.</b>\n\nTry the full title, add the year, or check spelling.', reply_markup=keyboard, parse_mode=enums.ParseMode.HTML)
        delete_later(60, k, message)
        return

    buttons = []
    if db_titles:
        SUGG[key] = [title for title, _score in db_titles]
        while len(SUGG) > 500:
            SUGG.pop(next(iter(SUGG)))
        for i, (title, _score) in enumerate(db_titles):
            buttons.append([blue("🎬 " + title, callback_data=f"sdb#{key}#{i}#{user}")])
    for movie in movies[:5]:
        buttons.append([blue(movie.get('title'), callback_data=f"spol#{movie.movieID}#{user}")])
    buttons += notify_rows(key, user, search)
    if getattr(message.chat, "type", None) == enums.ChatType.PRIVATE:
        buttons.append([blue("🔍 Search again", callback_data="menu:search")])
    buttons.append([red("🚫 ᴄʟᴏsᴇ 🚫", callback_data='close_data')])
    d = await message.reply_text(text=f'<b>🔍 No results found for “{html.escape(search[:100])}”.</b>\n\nTry the full title, add the year, or check spelling.\n\n<b>Did you mean:</b>', reply_markup=InlineKeyboardMarkup(buttons), reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML)
    delete_later(60, d, message)
