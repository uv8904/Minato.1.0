"""Offline tests of discovery, scoped pagination and safe menu fallbacks."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from pyrogram import enums
from dreamxbotz.util import wanda_menu as wm, ott_catalog
from plugins.pmfilter import cb_handler


@pytest.fixture(autouse=True)
def clear_sessions():
    wm._sessions.clear()
    wm._recent_taps.clear()
    wm._inflight.clear()
    yield
    wm._sessions.clear()
    wm._recent_taps.clear()
    wm._inflight.clear()


def run(coro):
    return asyncio.run(coro)


def make_query(data='menu:latest', user=7, message_id=10, photo=False):
    class Message:
        id = message_id
        chat = SimpleNamespace(id=user, type=enums.ChatType.PRIVATE)
        async def edit_caption(self, **kwargs):
            edits.append(kwargs)
        async def edit_text(self, **kwargs):
            edits.append(kwargs)
    edits = []
    message = Message()
    message.photo = object() if photo else None
    class Query:
        async def answer(self, *args, **kwargs):
            answers.append((args, kwargs))
    answers = []
    query = Query()
    query.message = message
    query.from_user = SimpleNamespace(id=user, mention='Tester')
    query.data = data
    return query, edits, answers


def fixture_catalog():
    movies = [{'_id': f'movie-{n}-2020', 'title': f'Movie {n}', 'year': 2020,
               'is_series': n == 1, 'qualities': ['720p']} for n in range(12)]
    meta = {m['_id']: {'genres': ['Drama'], 'rating': 6.5, 'overview': '<bad> & good'} for m in movies}
    return ott_catalog.Catalog(movies, meta), meta


def test_discovery_paginates_and_details_preserve_file_gate(monkeypatch):
    catalog, metas = fixture_catalog()
    monkeypatch.setattr(wm, '_catalog', AsyncMock(return_value=catalog))
    monkeypatch.setattr(wm, '_page_size', AsyncMock(return_value=5))
    monkeypatch.setattr(wm.ott_catalog, 'load_metas', AsyncMock(return_value=metas))
    client = SimpleNamespace(me=SimpleNamespace(id=123, username='TestBot'))
    q, edits, answers = make_query(photo=True)
    run(cb_handler(client, q))
    assert answers and len(edits) == 2
    text = edits[-1]['caption']
    assert 'Page 1/3' in text and 'Movie 5' not in text
    rows = edits[-1]['reply_markup'].inline_keyboard
    detail = rows[0][0].callback_data
    next_data = next(b.callback_data for row in rows for b in row if b.text == 'Next ▶️')
    assert all(len(b.callback_data.encode()) <= 64 for row in rows for b in row if b.callback_data)
    q.data = next_data
    run(cb_handler(client, q))
    assert 'Page 2/3' in edits[-1]['caption']
    q.data = detail
    run(cb_handler(client, q))
    assert '&lt;bad&gt; &amp; good' in edits[-1]['caption']
    detail_rows = edits[-1]['reply_markup'].inline_keyboard
    assert detail_rows[0][0].url.startswith('https://t.me/TestBot?start=movie_')
    assert all(not (b.callback_data or '').startswith('file#') for row in detail_rows for b in row)
    assert any(b.text == '⬅️ Back to results' for row in detail_rows for b in row)


def test_stale_and_foreign_sessions_show_safe_message(monkeypatch):
    catalog, _ = fixture_catalog()
    monkeypatch.setattr(wm, '_catalog', AsyncMock(return_value=catalog))
    monkeypatch.setattr(wm, '_page_size', AsyncMock(return_value=5))
    client = SimpleNamespace(me=SimpleNamespace(id=123, username='TestBot'))
    q, edits, _ = make_query()
    run(wm.handle_menu(client, q))
    detail = edits[-1]['reply_markup'].inline_keyboard[0][0].callback_data
    foreign, out, _ = make_query(detail, user=9)
    run(wm.handle_menu(client, foreign))
    assert 'expired' in out[-1]['text']


def test_genres_and_empty_top_are_safe(monkeypatch):
    catalog, _ = fixture_catalog()
    monkeypatch.setattr(wm, '_catalog', AsyncMock(return_value=catalog))
    monkeypatch.setattr(wm, '_page_size', AsyncMock(return_value=5))
    client = SimpleNamespace(me=SimpleNamespace(id=1, username='TestBot'))
    q, edits, _ = make_query('menu:genres')
    run(wm.handle_menu(client, q))
    genre = edits[-1]['reply_markup'].inline_keyboard[0][0].callback_data
    q.data = genre
    run(wm.handle_menu(client, q))
    assert 'Drama' in edits[-1]['text']
    assert 'Page 1/3' in edits[-1]['text']


def test_preference_is_persisted_per_bot_and_user(monkeypatch):
    class Collection:
        def __init__(self): self.rows = {}
        async def update_one(self, key, change, upsert=False): self.rows[key['_id']] = change['$set']
        async def find_one(self, key): return self.rows.get(key['_id'])
    collection = Collection()
    monkeypatch.setattr(wm, 'db', SimpleNamespace(db=SimpleNamespace(wanda_preferences=collection)))
    a, b = SimpleNamespace(me=SimpleNamespace(id=1)), SimpleNamespace(me=SimpleNamespace(id=2))
    run(wm._save_page_size(a, 7, 8))
    assert run(wm._page_size(a, 7)) == 8
    assert run(wm._page_size(b, 7)) == 5
    assert run(wm._page_size(a, 8)) == 5


def test_unknown_menu_is_answered_and_safe(monkeypatch):
    query, edits, answers = make_query('menu:bad:<script>')
    run(wm.handle_menu(SimpleNamespace(), query))
    assert answers
    assert 'Something went wrong' in edits[-1]['text']
    assert '<script>' not in edits[-1]['text']


def test_search_title_cards_restore_original_file_keyboard(monkeypatch):
    from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    import plugins.pmfilter as pmfilter
    catalog, _ = fixture_catalog()
    monkeypatch.setattr(wm, '_catalog', AsyncMock(return_value=catalog))
    monkeypatch.setattr(wm, '_page_size', AsyncMock(return_value=5))
    monkeypatch.setitem(pmfilter.FRESH, '7-77', 'Movie')
    q, edits, _ = make_query('menu:q:7-77')
    q.message.text = 'Results for <Movie>'
    q.message.reply_markup = InlineKeyboardMarkup([[InlineKeyboardButton('File', callback_data='file#123')]])
    client = SimpleNamespace(me=SimpleNamespace(id=1, username='TestBot'))
    run(wm.handle_menu(client, q))
    assert 'Title matches' in edits[-1]['text']
    rows = edits[-1]['reply_markup'].inline_keyboard
    q.data = next(b.callback_data for row in rows for b in row if b.text == '📂 Back to files')
    run(wm.handle_menu(client, q))
    assert edits[-1]['text'] == 'Results for &lt;Movie&gt;'
    assert edits[-1]['reply_markup'].inline_keyboard[0][0].callback_data == 'file#123'


def test_catalog_timeout_restores_file_results(monkeypatch):
    from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    import plugins.pmfilter as pmfilter
    monkeypatch.setattr(wm, '_catalog', AsyncMock(side_effect=TimeoutError()))
    monkeypatch.setitem(pmfilter.FRESH, '7-77', 'Movie')
    q, edits, _ = make_query('menu:q:7-77')
    q.message.text = 'File results'
    q.message.reply_markup = InlineKeyboardMarkup([[InlineKeyboardButton('File', callback_data='file#123')]])
    run(wm.handle_menu(SimpleNamespace(), q))
    assert edits[-1]['text'] == 'File results'
    assert edits[-1]['reply_markup'].inline_keyboard[0][0].callback_data == 'file#123'


def test_poster_is_restricted_to_tmdb():
    assert wm._trusted_poster({'poster': 'https://image.tmdb.org/t/p/w500/test.jpg'})
    assert not wm._trusted_poster({'poster': 'https://image.tmdb.org.evil.test/test.jpg'})
    assert not wm._trusted_poster({'poster': 'http://image.tmdb.org/test.jpg'})


def test_duplicate_taps_are_throttled(monkeypatch):
    catalog, _ = fixture_catalog()
    monkeypatch.setattr(wm, '_catalog', AsyncMock(return_value=catalog))
    monkeypatch.setattr(wm, '_page_size', AsyncMock(return_value=5))
    q, edits, answers = make_query()
    run(wm.handle_menu(SimpleNamespace(), q))
    before = len(edits)
    run(wm.handle_menu(SimpleNamespace(), q))
    assert len(edits) == before
    assert 'wait' in answers[-1][0][0].lower()
