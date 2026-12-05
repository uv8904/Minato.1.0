"""Private Wanda discovery screens built on the existing public OTT catalogue.

File delivery remains in the established /start movie_ search flow. Sessions
are short-lived, bounded and tied to the user, chat and original message.
"""
from __future__ import annotations

import asyncio
import html
import logging
import math
import secrets
import time
from collections import OrderedDict

from pyrogram import enums
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto

from database.users_chats_db import db
from dreamxbotz.util import ott_catalog
from dreamxbotz.util.movie_titles import build_deeplink
from info import is_valid_http_url, UPDATE_CHNL_LNK, START_PICS
from urllib.parse import urlparse

logger = logging.getLogger(__name__)
HELP_TEXT = (
    '<b>ℹ️ Wanda 2.0 · Help</b>\n─────────────────\n'
    'Find movies and series in the indexed library. Send a title to search; '
    'add a year or season to narrow it down.\n\n'
    '<b>Commands:</b> /start · /help · /about · /settings\n'
    'No results? Try a shorter title or check the spelling.\n\n'
    '<i>Wanda 2.0 · your movie universe</i>'
)
SESSION_TTL = 600
MAX_SESSIONS = 250
PAGE_SIZES = (5, 8)
_sessions = OrderedDict()
_inflight = set()
_recent_taps = OrderedDict()
TAP_COOLDOWN = 0.4


def _text(value, limit=120):
    return html.escape(str(value or '').strip()[:limit])


def _button(text, data):
    assert len(data.encode('utf-8')) <= 64
    return InlineKeyboardButton(text, callback_data=data)


def _scope(query):
    return (query.from_user.id, query.message.chat.id, query.message.id)


def _remember(query, cards, title, genres=None, original=None):
    now = time.monotonic()
    for key, session in list(_sessions.items()):
        if session['expires'] <= now:
            _sessions.pop(key, None)
    while len(_sessions) >= MAX_SESSIONS:
        _sessions.popitem(last=False)
    token = secrets.token_urlsafe(6)
    _sessions[token] = {'scope': _scope(query), 'expires': now + SESSION_TTL,
                        'cards': list(cards)[:500], 'title': title, 'genres': genres or [], 'original': original}
    return token


def _session(query, token):
    value = _sessions.get(token)
    if not value or value['expires'] <= time.monotonic() or value['scope'] != _scope(query):
        return None
    return value


async def _page_size(client, user_id):
    bot_id = getattr(getattr(client, 'me', None), 'id', 0)
    try:
        row = await asyncio.wait_for(db.db.wanda_preferences.find_one({'_id': f'{bot_id}:{user_id}'}), 2)
        size = int((row or {}).get('page_size', 5))
        return size if size in PAGE_SIZES else 5
    except Exception:
        logger.warning('Unable to load discovery preference')
        return 5


async def _save_page_size(client, user_id, size):
    bot_id = getattr(getattr(client, 'me', None), 'id', 0)
    await asyncio.wait_for(db.db.wanda_preferences.update_one(
        {'_id': f'{bot_id}:{user_id}'}, {'$set': {'page_size': size}}, upsert=True), 2)


async def edit_panel(message, text, keyboard):
    """Edit a photo caption or a text-only fallback with the same interface."""
    markup = InlineKeyboardMarkup(keyboard)
    if getattr(message, 'photo', None):
        return await message.edit_caption(caption=text, reply_markup=markup, parse_mode=enums.ParseMode.HTML)
    return await message.edit_text(text=text, reply_markup=markup, parse_mode=enums.ParseMode.HTML,
                                   disable_web_page_preview=True)


async def _edit_photo(client, message, photo, text, rows):
    """Try switching artwork; retain a working caption if the image fails."""
    if getattr(message, 'photo', None) and photo:
        try:
            await client.edit_message_media(
                chat_id=message.chat.id, message_id=message.id,
                media=InputMediaPhoto(photo, caption=text, parse_mode=enums.ParseMode.HTML),
                reply_markup=InlineKeyboardMarkup(rows),
            )
            return True
        except Exception:
            logger.info('Unable to change menu image; keeping current artwork')
    await edit_panel(message, text, rows)
    return False


def _trusted_poster(meta):
    """Only cached TMDB poster URLs; never send a relative or arbitrary URL."""
    poster = str(meta.get('poster') or '')
    try:
        parsed = urlparse(poster)
        return poster if parsed.scheme == 'https' and parsed.netloc == 'image.tmdb.org' else ''
    except ValueError:
        return ''


def _navigation():
    return [[_button('🔍 Search again', 'menu:search'), _button('🏠 Home', 'menu:home')]]


def list_screen(session, token, page, size):
    cards = session['cards']
    pages = max(1, math.ceil(len(cards) / size))
    page = min(max(0, page), pages - 1)
    start = page * size
    lines = [f"<b>{_text(session['title'])}</b>", '─────────────────']
    rows = []
    for index, card in enumerate(cards[start:start + size], start):
        title = _text(card.get('title'), 80)
        year = f" · {_text(card['year'], 4)}" if card.get('year') else ''
        rating = f" · ⭐ {_text(card['rating'], 8)}" if card.get('rating') else ''
        icon = '📺' if card.get('is_series') else '🎬'
        lines.append(f"{index + 1}. {icon} <b>{title}</b>{year}{rating}")
        label = str(card.get('title') or 'Untitled')[:34]
        rows.append([_button(f'{icon} {label}', f'menu:d:{token}:{index}:{page}')])
    if not cards:
        lines.append('Nothing to show yet. Try another section or search by title.')
    lines.append(f'\n<i>Page {page + 1}/{pages} · select a title for details</i>')
    nav = []
    if page > 0:
        nav.append(_button('◀️ Previous', f'menu:p:{token}:{page - 1}'))
    if page + 1 < pages:
        nav.append(_button('Next ▶️', f'menu:p:{token}:{page + 1}'))
    if nav:
        rows.append(nav)
    if session.get('original'):
        rows.append([_button('📂 Back to files', f'menu:files:{token}')])
    return '\n'.join(lines), rows + _navigation()


def detail_screen(card, meta, token, index, page, bot_username):
    title = _text(card.get('title') or 'Untitled')
    year = f" ({_text(card.get('year'), 4)})" if card.get('year') else ''
    lines = [f"<b>{'📺' if card.get('is_series') else '🎬'} {title}{year}</b>",
             '─────────────────', f"<b>Type:</b> {'Series' if card.get('is_series') else 'Movie'}"]
    if card.get('rating'):
        lines.append(f"<b>Rating:</b> ⭐ {_text(card['rating'], 8)}")
    if card.get('runtime'):
        lines.append(f"<b>Runtime:</b> {_text(card['runtime'], 8)} min")
    if card.get('genres'):
        lines.append(f"<b>Genres:</b> {_text(', '.join(card['genres'][:4]), 100)}")
    overview = str(meta.get('overview') or '').strip()
    if overview:
        lines.append(f"\n{_text(overview, 300)}")
    else:
        lines.append('\n<i>Plot details are not available yet.</i>')
    lines.append('\n<i>Open in the bot to search available files.</i>')
    rows = []
    link = build_deeplink(bot_username, card.get('id', ''))
    if link:
        rows.append([InlineKeyboardButton('🔗 Open in bot', url=link)])
    if card.get('genres'):
        rows.append([_button('🎬 More like this', f'menu:r:{token}:{index}')])
    rows.append([_button('⬅️ Back to results', f'menu:p:{token}:{page}'),
                 _button('🔍 New search', 'menu:search')])
    rows.append([_button('🏠 Home', 'menu:home')])
    return '\n'.join(lines), rows


async def _catalog():
    # Load only the indexed library and cached metadata; do not block on the
    # unrelated upcoming feed or initiate network metadata enrichment.
    movies = await ott_catalog.load_movies(500)
    metas = await ott_catalog.load_metas([m.get('_id') for m in movies])
    return ott_catalog.Catalog(movies, metas)


async def handle_menu(client, query):
    """Answer immediately, then update the existing message; bound slow work."""
    data = str(query.data or '')
    parts = data.split(':')
    action = parts[1] if len(parts) > 1 else ''
    if not getattr(query, 'message', None) or not getattr(query, 'from_user', None):
        return await query.answer()
    if getattr(query.message.chat, 'type', None) not in (None, enums.ChatType.PRIVATE):
        return await query.answer('Open the bot in a private chat.', show_alert=True)
    if action == 'search':
        return await query.answer('Send a movie or series name in this chat to search.', show_alert=True)
    scope = _scope(query)
    now = time.monotonic()
    tap_key = (scope, data)
    if scope in _inflight or now - _recent_taps.get(tap_key, -10) < TAP_COOLDOWN:
        return await query.answer('Please wait a moment.')
    _recent_taps[tap_key] = now
    _recent_taps.move_to_end(tap_key)
    while len(_recent_taps) > MAX_SESSIONS * 4:
        _recent_taps.popitem(last=False)
    _inflight.add(scope)
    try:
        await query.answer()
        if action == 'home':
            from Script import script
            from utils import start_buttons
            await _edit_photo(client, query.message, START_PICS[0] if START_PICS else '',
                              script.START_TXT.format(query.from_user.mention), start_buttons().inline_keyboard)
            return
        if action in ('settings', 'size'):
            if action == 'size':
                if len(parts) != 3 or parts[2] not in ('5', '8'):
                    raise ValueError('invalid setting')
                await _save_page_size(client, query.from_user.id, int(parts[2]))
            size = await _page_size(client, query.from_user.id)
            rows = [[_button(('✓ ' if size == n else '') + f'{n} titles', f'menu:size:{n}') for n in PAGE_SIZES]]
            rows += [[_button('🏠 Home', 'menu:home')]]
            await edit_panel(query.message, f'<b>⚙️ Discovery settings</b>\n─────────────────\nTitles per discovery page: <b>{size}</b>\n\n<i>File search and group settings are unchanged. Use /settings to manage connected groups.</i>', rows)
            return
        if action == 'about':
            rows = []
            if is_valid_http_url(UPDATE_CHNL_LNK):
                rows.append([InlineKeyboardButton('💬 Support / Updates', url=UPDATE_CHNL_LNK)])
            rows.append([_button('🏠 Home', 'menu:home')])
            await edit_panel(query.message, HELP_TEXT, rows)
            return
        if action == 'q':
            # Query text never travels in callback_data. Use only the existing
            # per-message search key and require it to belong to this PM.
            from plugins.pmfilter import FRESH
            if len(parts) != 3 or not parts[2].startswith(f'{query.message.chat.id}-'):
                raise ValueError('invalid search key')
            search = FRESH.get(parts[2])
            original_markup = getattr(query.message, 'reply_markup', None)
            original_text = getattr(query.message, 'caption', None) or getattr(query.message, 'text', None)
            if not search or not original_markup or not original_text:
                await edit_panel(query.message, '<b>This search expired.</b> Send the title again.', _navigation())
                return
            # Telegram's text/caption is plain text with separate entities;
            # escape it before using HTML on restore, rather than re-parsing it.
            original_photo = getattr(getattr(query.message, 'photo', None), 'file_id', '')
            original = (html.escape(str(original_text)), original_markup.inline_keyboard, original_photo)
            await edit_panel(query.message, '<b>🎬 Finding title cards…</b>', _navigation())
            try:
                catalog = await asyncio.wait_for(_catalog(), 6)
                cards = catalog.search(str(search), limit=100)['results']
            except Exception:
                logger.warning('Title catalogue lookup failed; restoring file results')
                await edit_panel(query.message, original[0], original[1])
                return
            token = _remember(query, cards, '🎬 Title matches', original=original)
            text, rows = list_screen(_sessions[token], token, 0, await _page_size(client, query.from_user.id))
            await edit_panel(query.message, text, rows)
            return
        if action == 'files':
            if len(parts) != 3:
                raise ValueError('invalid search key')
            session = _session(query, parts[2])
            if not session or not session.get('original'):
                await edit_panel(query.message, '<b>This search expired.</b> Send the title again.', _navigation())
                return
            text, rows, original_photo = session['original']
            if session.pop('poster_visible', False):
                await _edit_photo(client, query.message, original_photo, text, rows)
            else:
                await edit_panel(query.message, text, rows)
            return
        if action in ('trending', 'latest', 'top', 'series', 'genres'):
            await edit_panel(query.message, '<b>🎬 Finding titles…</b>\n<i>Please wait a moment.</i>', _navigation())
            catalog = await asyncio.wait_for(_catalog(), 6)
            cards = list(catalog.cards)
            if action == 'genres':
                genres = [name for name, _count in catalog.genres][:24]
                token = _remember(query, cards, 'Genres', genres)
                rows = [[_button(name[:30], f'menu:g:{token}:{i}') for i, name in enumerate(genres[j:j+2], j)] for j in range(0, len(genres), 2)]
                await edit_panel(query.message, '<b>🎭 Genres</b>\n─────────────────\n' + ('Choose a genre.' if genres else 'Genres are not available yet.'), rows + _navigation())
                return
            if action == 'trending':
                queries = await asyncio.wait_for(ott_catalog.load_trending_queries(20), 3)
                cards = ott_catalog.match_trending(catalog, queries, limit=50)
            elif action == 'top':
                cards = sorted([c for c in cards if c.get('rating')], key=lambda c: c['rating'], reverse=True)
            elif action == 'series':
                cards = [c for c in cards if c.get('is_series')]
            # 'latest' retains the recent index's upload order, not release date.
            titles = {'trending': '🔥 Trending', 'latest': '🆕 Recently added', 'top': '⭐ Top rated', 'series': '📺 TV series'}
            token = _remember(query, cards, titles[action])
            text, rows = list_screen(_sessions[token], token, 0, await _page_size(client, query.from_user.id))
            await edit_panel(query.message, text, rows)
            return
        if action in ('p', 'd', 'g', 'r'):
            if len(parts) < 4 or not parts[3].isdigit():
                raise ValueError('invalid callback')
            token, index = parts[2], int(parts[3])
            session = _session(query, token)
            if not session:
                await edit_panel(query.message, '<b>This menu expired.</b>\nOpen a section again to continue.', _navigation())
                return
            if action == 'p':
                text, rows = list_screen(session, token, index, await _page_size(client, query.from_user.id))
                if session.pop('poster_visible', False):
                    original_photo = (session.get('original') or (None, None, ''))[2]
                    await _edit_photo(client, query.message, original_photo or (START_PICS[0] if START_PICS else ''), text, rows)
                    return
            elif action == 'g':
                if index >= len(session['genres']):
                    raise ValueError('invalid genre')
                genre = session['genres'][index]
                cards = [c for c in session['cards'] if genre in c.get('genres', [])]
                token = _remember(query, cards, f'🎭 {genre}')
                text, rows = list_screen(_sessions[token], token, 0, await _page_size(client, query.from_user.id))
            elif action == 'r':
                if index >= len(session['cards']):
                    raise ValueError('invalid title')
                original = session['cards'][index]
                catalog = await asyncio.wait_for(_catalog(), 6)
                genres = set(original.get('genres') or [])
                cards = [c for c in catalog.cards if c['id'] != original['id'] and genres.intersection(c.get('genres') or [])]
                token = _remember(query, cards, '🎬 More like this', original=session.get('original'))
                _sessions[token]['poster_visible'] = session.get('poster_visible', False)
                text, rows = list_screen(_sessions[token], token, 0, await _page_size(client, query.from_user.id))
            else:
                if index >= len(session['cards']) or len(parts) != 5 or not parts[4].isdigit():
                    raise ValueError('invalid title')
                card = session['cards'][index]
                metas = await asyncio.wait_for(ott_catalog.load_metas([card['id']]), 4)
                username = getattr(getattr(client, 'me', None), 'username', '') or ''
                meta = metas.get(card['id'], {})
                text, rows = detail_screen(card, meta, token, index, int(parts[4]), username)
                poster = _trusted_poster(meta)
                if poster:
                    session['poster_visible'] = await _edit_photo(client, query.message, poster, text, rows)
                    return
            await edit_panel(query.message, text, rows)
            return
        raise ValueError('invalid action')
    except Exception:
        logger.warning('Wanda menu failed (action=%s)', action[:20])
        try:
            await edit_panel(query.message, '<b>Something went wrong.</b> Please try again.', _navigation())
        except Exception:
            logger.warning('Could not show Wanda menu error')
    finally:
        _inflight.discard(scope)
