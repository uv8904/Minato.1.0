"""The Wanda welcome must work with both Telegram photos and text fallback."""
import asyncio
from pathlib import Path
from types import SimpleNamespace

from Script import script
import utils
import plugins.commands as commands
import plugins.pmfilter as pmfilter


def test_home_keyboard_is_compact_and_uses_real_callbacks(monkeypatch):
    monkeypatch.setattr(utils.temp, "U_NAME", "WandaBot")
    monkeypatch.setattr(utils, "CLONE_ENABLED", False)
    buttons = utils.start_buttons(["Jawan", "Fake trending title"]).inline_keyboard
    assert len(buttons) == 7
    assert buttons[0][0].callback_data == "menu:search"
    callbacks = {b.callback_data for row in buttons for b in row if b.callback_data}
    assert callbacks == {"menu:search", "menu:trending", "menu:latest", "menu:top", "menu:series", "menu:genres", "menu:settings", "menu:about", "comingsoon_home", "premium_info", "reffff"}
    assert buttons[-1][0].url == "https://t.me/WandaBot?startgroup=true"
    assert all(len(row) <= 2 for row in buttons)


def test_default_banner_exists():
    assert (Path(__file__).resolve().parents[1] / 'assets' / 'wanda_start.jpg').is_file()


def test_start_uses_banner_and_has_no_fabricated_statistics(monkeypatch):
    messages = []
    async def no_flash(*args, **kwargs):
        return None
    class Message:
        from_user = SimpleNamespace(mention="<a href='tg://user?id=1'>Test</a>")
        async def reply_photo(self, **kwargs):
            messages.append(kwargs)
    monkeypatch.setattr(commands, 'send_start_flash', no_flash)
    monkeypatch.setattr(commands, 'START_PICS', ['banner.jpg'])
    monkeypatch.setattr(utils.temp, 'U_NAME', 'WandaBot')
    asyncio.run(commands._send_start_home(Message()))
    assert messages[0]['photo'] == 'banner.jpg'
    assert 'WANDA 2.0' in messages[0]['caption']
    assert '50K+' not in messages[0]['caption']
    assert 'Test' in messages[0]['caption']


def test_help_and_back_edit_both_media_and_text(monkeypatch):
    monkeypatch.setattr(utils.temp, 'U_NAME', 'WandaBot')
    monkeypatch.setattr(pmfilter, 'START_PICS', ['banner.jpg'])
    for has_photo in (True, False):
        edits = []
        class Message:
            photo = object() if has_photo else None
            chat = SimpleNamespace(id=1)
            id = 2
            async def edit_caption(self, **kwargs):
                edits.append(('caption', kwargs))
            async def edit_text(self, **kwargs):
                edits.append(('text', kwargs))
        class Client:
            async def edit_message_media(self, *args, **kwargs):
                edits.append(('media', kwargs))
        class Query:
            message = Message()
            from_user = SimpleNamespace(mention="Tester")
            data = 'help'
            async def answer(self, *args, **kwargs):
                pass
        query = Query()
        asyncio.run(pmfilter.cb_handler(Client(), query))
        assert edits[-1][0] == ('caption' if has_photo else 'text')
        query.data = 'start'
        asyncio.run(pmfilter.cb_handler(Client(), query))
        assert edits[-1][0] == ('media' if has_photo else 'text')
        if not has_photo:
            assert 'WANDA 2.0' in edits[-1][1]['text']


def test_search_button_explains_how_to_search():
    answers = []
    class Query:
        data = 'wanda_search'
        async def answer(self, message, **kwargs):
            answers.append((message, kwargs))
    asyncio.run(pmfilter.cb_handler(None, Query()))
    assert 'movie or series name' in answers[0][0]
    assert answers[0][1]['show_alert'] is True


def test_premium_falls_back_to_caption_if_media_fails():
    edits = []
    class Message:
        photo = object()
        chat = SimpleNamespace(id=1)
        id = 2
        async def edit_caption(self, **kwargs):
            edits.append(kwargs)
    class Client:
        async def edit_message_media(self, **kwargs):
            raise RuntimeError('photo unavailable')
    class Query:
        data = 'premium_info'
        message = Message()
        async def answer(self, *args, **kwargs):
            pass
    asyncio.run(pmfilter.cb_handler(Client(), Query()))
    assert edits and edits[0]['caption'] == script.BPREMIUM_TXT


def test_support_uses_only_configured_details(monkeypatch):
    edits = []
    class Message:
        photo = None
        async def edit_text(self, **kwargs):
            edits.append(kwargs)
    class Query:
        data = 'donation'
        message = Message()
        async def answer(self, *args, **kwargs):
            pass
    monkeypatch.setattr(pmfilter, 'OWNER_UPI_ID', 'owner@example')
    monkeypatch.setattr(pmfilter, 'OWNER_LNK', '')
    monkeypatch.setattr(pmfilter, 'QR_CODE', '')
    asyncio.run(pmfilter.cb_handler(None, Query()))
    assert 'owner@example' in edits[0]['text']
    assert 'advitiyaaaa@fam' not in edits[0]['text']
