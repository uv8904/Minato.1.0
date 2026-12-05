import re
import os
from os import environ, getenv
from urllib.parse import urlparse
from Script import script

# Clone workers receive a deliberately allow-listed environment from the
# supervisor. Do not re-load the deployment's .env file inside those isolated
# processes, or they would inherit secrets that were not passed to the clone.
if os.environ.get("MINATO_CLONE_CHILD") != "1":
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

# Utility functions
id_pattern = re.compile(r'^.\d+$')

def is_enabled(value, default):
    """Parse an env value as a boolean. Accepts true/false/yes/no/1/0/on/off."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    value = str(value).strip().lower()
    if value in ("true", "yes", "1", "enable", "enabled", "y", "on"):
        return True
    if value in ("false", "no", "0", "disable", "disabled", "n", "off"):
        return False
    return default

def env_int(key, default=0):
    raw = environ.get(key, '')
    if raw is None or str(raw).strip() == '':
        return int(default)
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return int(default)

def env_str(*keys, default=''):
    """First non-empty env value. Strips whitespace and surrounding quotes (Koyeb/Heroku paste)."""
    for key in keys:
        raw = environ.get(key)
        if raw is None:
            continue
        value = str(raw).strip().strip('"').strip("'")
        if value:
            return value
    return default


def normalize_shortener_site(site):
    """Return the bare shortener host (e.g. ``arolinks.com``) Shortzy expects.

    Shortzy builds ``https://{site}/api`` and ``https://{site}/st`` itself, so a
    value pasted as a full URL (``https://arolinks.com``, ``arolinks.com/api``,
    ``http://www.arolinks.com/st?x=1`` …) must be reduced to just the domain —
    otherwise the API URL becomes ``https://https://arolinks.com/api`` and every
    verify link breaks.
    """
    if not site:
        return ''
    site = str(site).strip().strip('"').strip("'")
    if not site:
        return ''
    if '://' not in site:
        site = 'https://' + site
    parsed = urlparse(site)
    host = (parsed.netloc or parsed.path.split('/')[0]).strip()
    if '@' in host:                       # drop any pasted userinfo
        host = host.rsplit('@', 1)[1]
    host = host.lower().strip().rstrip('.')
    # Must look like a real hostname[:port] — reject garbage like "!!!".
    if not re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)+(?::\d+)?', host):
        return ''
    return host


def is_valid_http_url(url):
    """True for a real absolute http(s) URL with a clean host (no doubled scheme)."""
    if not isinstance(url, str):
        return False
    url = url.strip()
    if not url or any(ch.isspace() for ch in url):
        return False
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        return False
    # ``https://https://arolinks.com/x`` parses with netloc ``https:`` — the
    # host must look like a real hostname[:port], never scheme debris. (``://``
    # inside the query string is legal and allowed.)
    return bool(re.fullmatch(r'(?:\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)(?::\d+)?', parsed.netloc))

# ============================
# Bot Information Configuration
# ============================
SESSION = environ.get('SESSION', 'dreamxbotz_search')   # Session name for the bot
# No credentials or third-party identifiers ship with the source.  The real
# values must come from the environment; required_config_issues() is called at
# startup so a misconfigured deployment fails fast with an actionable message.
API_ID = env_int('API_ID', 0)  # API ID from my.telegram.org (required)
API_HASH = env_str('API_HASH', default='')  # API Hash from my.telegram.org (required)
BOT_TOKEN = env_str('BOT_TOKEN', default='')  # Bot token from @BotFather (required)
SESSION_WORKDIR = env_str('SESSION_WORKDIR', default='')  # Optional main-bot session directory; clones use CLONE_SESSION_WORKDIR

# ============================
# Bot Settings Configuration
# ============================
CACHE_TIME = env_int('CACHE_TIME', 300)    # Cache time in seconds (default: 5 minutes)
# Process-local search cache: 0 disables it. Conservative RAM/TTL caps.
SEARCH_CACHE_SIZE = min(1024, max(0, env_int('SEARCH_CACHE_SIZE', 128)))
SEARCH_CACHE_TTL = min(300, max(0, env_int('SEARCH_CACHE_TTL', 30)))
USE_CAPTION_FILTER = is_enabled(environ.get('USE_CAPTION_FILTER', 'True'), True)  # Use caption filter for search results
INDEX_CAPTION = is_enabled(environ.get('SAVE_CAPTION', 'True'), True) # Save caption in db when indexing; set False if you don't use USE_CAPTION_FILTER
#Making it false will not save caption in db SO you can save some storage space


PICS = (environ.get('PICS', 'https://graph.org/vTelegraphBot-08-29-30')).split()  # Other bot screens
# /start has its own Wanda banner; PICS remains unchanged for other screens.
# An absolute path makes the bundled banner work from any working directory.
START_PICS = env_str('START_PIC', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'wanda_start.jpg')).split()
NOR_IMG = environ.get("NOR_IMG", "https://graph.org/file/6e86ea65aeb5fc8ab8472-383f063d185e0df342.jpg")
MELCOW_PHOTO = environ.get("MELCOW_PHOTO", "https://graph.org/file/3da6943698d9832d65e1f-64ceff21cf6121c3bb.jpg")
SPELL_IMG = environ.get("SPELL_IMG", "https://graph.org/file/5c07ed7076cce434a6147-8731b76b6031d4512f.jpg")
SUBSCRIPTION = (environ.get('SUBSCRIPTION', 'https://graph.org/file/29f442bf51cc185974822-00901f9d2f2fc1ee3d.jpg'))
FSUB_PICS = (environ.get('FSUB_PICS', 'https://graph.org/file/6d70cacead407c34d0606-1d86dd5024e769358c.jpg')).split()  # Fsub pic

# ============================
# Auto-Import Userbot (optional) — docs/AUTO_IMPORT.md
# ============================
# Apne Telegram account ka Pyrogram StringSession (tools/generate_session.py se
# banakar yahan daalo). Set karne par tumhare account pe PM me aayi files —
# jinhe tum /watch se watchlist me daalte ho — automatically file-channel me
# copy ho jati hain, jahan se bot normal auto-index kar leta hai.
# Khali ('') chhoda to ye feature band rahega, bot ka kaam kisi tarah affect
# nahi hoga.
USER_SESSION = environ.get('USER_SESSION', '')
AUTO_IMPORT_DELAY = env_int('AUTO_IMPORT_DELAY', 3)   # har copy ke beech gap (seconds) — flood-safe
AUTO_IMPORT_RETRY_DELAY = env_int('AUTO_IMPORT_RETRY_DELAY', 300)  # userbot self-heal retry (seconds)

# ============================
# Admin, Channels & Users Configuration
# ============================
ADMINS = [int(admin) if id_pattern.search(admin) else admin for admin in env_str('ADMINS', default='').split()]
CHANNELS = [int(ch) if id_pattern.search(ch) else ch for ch in env_str('CHANNELS', default='').split()]

LOG_CHANNEL = env_int('LOG_CHANNEL', 0)  # Log channel id (make sure bot is admin)
MESSAGE_LOGGING = is_enabled(environ.get("MESSAGE_LOGGING", "True"), True)
BIN_CHANNEL = env_int('BIN_CHANNEL', 0)  # Bin channel id (make sure bot is admin)
PREMIUM_LOGS = env_int('PREMIUM_LOGS', 0)  # Premium logs channel id
DELETE_CHANNELS = [int(dch) if id_pattern.search(dch) else dch for dch in env_str('DELETE_CHANNELS', default='').split()]
support_chat_id = env_str('SUPPORT_CHAT_ID', default='')
reqst_channel = env_str('REQST_CHANNEL_ID', default='')
SUPPORT_CHAT = env_str('SUPPORT_CHAT', default='')

# FORCE_SUB
auth_req_channels = env_str("AUTH_REQ_CHANNELS", default='')
auth_channels = env_str("AUTH_CHANNELS", default='')

# ============================
# Payment Configuration
# ============================
QR_CODE = environ.get('QR_CODE', '')    # QR code image for payments
PLAN_IMG = environ.get('PLAN_IMG', 'assets/plan_qr.png')    # Image (UPI QR) sent with /plan command (repo path or direct URL)
OWNER_UPI_ID = environ.get('OWNER_UPI_ID', 'ɴᴏ ᴀᴠᴀɪʟᴀʙʟᴇ ʀɪɢʜᴛ ɴᴏᴡ')    # Owner UPI ID for payments

# Premium plans — made more expensive (premium exclusive early-access value)
# Old: 10/20/40/55/75  →  New: ~2x with early-access branding
STAR_PREMIUM_PLANS = {
    25: "7day",
    45: "15day",
    79: "1month",
    109: "45day",
    149: "60day",
}  # Premium plans with their respective durations (Stars = ₹ price for FamPay)

# Premium Exclusive Content (Early Access) — Owner can mark movies/series as
# premium-only. Premium users get instant results; normal users see a lock
# screen with direct buy + notify option. Owner releases when ready.
PREMIUM_CONTENT_ENABLED = is_enabled(environ.get('PREMIUM_CONTENT_ENABLED', 'True'), True)
PREMIUM_CONTENT_COLLECTION = env_str('PREMIUM_CONTENT_COLLECTION', default='premium_contents')

# ============================
# FamPay Auto-Approval Configuration
# ============================
# FamPay (FamApp) has no official merchant API, so payments are verified in one
# of two ways – both need NOTHING but your own accounts:
#   1. Gmail IMAP scan (primary, free) – FamApp emails the Gmail linked to your
#      @fam UPI id on every credit; the bot matches amount + UTR itself.
#   2. FamGateway API (fallback/instant) – optional third-party service; set
#      FAMGATEWAY_API_KEY to enable order creation, status polling + webhook.
# Docs: docs/FAMPAY_SETUP.md
FAMPAY_ENABLED = is_enabled(environ.get('FAMPAY_ENABLED', 'True'), True)  # Master switch for UPI auto-approval
FAMPAY_UPI_ID = env_str('FAMPAY_UPI_ID', 'OWNER_UPI_ID', default='')    # Your @fam UPI id (falls back to OWNER_UPI_ID when it looks like a VPA)
if '@' not in FAMPAY_UPI_ID:
    FAMPAY_UPI_ID = ''                                                # ignore placeholder text like "ɴᴏ ᴀᴠᴀɪʟᴀʙʟᴇ..."
FAMPAY_PAYEE_NAME = env_str('FAMPAY_PAYEE_NAME', default='DreamXBotz')    # Name shown in the payer's UPI app
FAMPAY_ORDER_EXPIRY_MINUTES = env_int('FAMPAY_ORDER_EXPIRY_MINUTES', 10)  # How long a QR stays payable
FAMPAY_POLL_INTERVAL = env_int('FAMPAY_POLL_INTERVAL', 20)            # Seconds between background status checks
FAMPAY_ORDERS_COLLECTION = env_str('FAMPAY_ORDERS_COLLECTION', default='fampay_orders')  # MongoDB collection for orders
# Persistent de-duplication log for unmatched incoming UTR alerts. Keeping it
# separate from orders means a Koyeb restart cannot alert admins about the same
# unmatched bank credit again.
FAMPAY_EVENTS_COLLECTION = env_str('FAMPAY_EVENTS_COLLECTION', default='fampay_events')

# --- Gmail IMAP verification (primary verifier) ---
FAMPAY_IMAP_ENABLED = is_enabled(environ.get('FAMPAY_IMAP_ENABLED', 'True'), True)
FAMPAY_EMAIL = env_str('FAMPAY_EMAIL', 'FAMPAY_IMAP_USER', 'FAMPAY_GMAIL', default='')           # Gmail linked to your FamPay account
FAMPAY_EMAIL_PASSWORD = env_str('FAMPAY_EMAIL_PASSWORD', 'FAMPAY_IMAP_PASSWORD', default='')     # 16-char Google App Password (NOT your Gmail password)
FAMPAY_IMAP_HOST = env_str('FAMPAY_IMAP_HOST', default='imap.gmail.com')
FAMPAY_IMAP_PORT = env_int('FAMPAY_IMAP_PORT', 993)
FAMPAY_IMAP_MAILBOX = env_str('FAMPAY_IMAP_MAILBOX', default='INBOX')
FAMPAY_EMAIL_SENDER_FILTER = env_str('FAMPAY_EMAIL_SENDER_FILTER', default='famapp.in')  # Only scan FamApp notification mails
FAMPAY_IMAP_LOOKBACK_HOURS = env_int('FAMPAY_IMAP_LOOKBACK_HOURS', 12)  # (info only) how far back emails are considered on boot

# --- FamGateway API verification (fallback verifier, optional) ---
FAMGATEWAY_ENABLED = is_enabled(environ.get('FAMGATEWAY_ENABLED', 'True'), True)
FAMGATEWAY_API_KEY = env_str('FAMGATEWAY_API_KEY', default='')          # Dashboard → API Keys
FAMGATEWAY_BASE_URL = env_str('FAMGATEWAY_BASE_URL', default='https://famgateway.in').rstrip('/')
FAMGATEWAY_WEBHOOK_SECRET = env_str('FAMGATEWAY_WEBHOOK_SECRET', default='')  # Optional; defaults to the API key (how FamGateway signs)

def _parse_fampay_plans(raw, fallback):
    """'10:7day,20:15day' -> {10: '7day', 20: '15day'} (keeps the env overridable)."""
    plans = {}
    for chunk in str(raw or '').split(','):
        chunk = chunk.strip()
        if not chunk or ':' not in chunk:
            continue
        price, _, plan_time = chunk.partition(':')
        try:
            plans[int(float(price.strip()))] = plan_time.strip()
        except ValueError:
            continue
    return plans or dict(fallback)

FAMPAY_PLANS = _parse_fampay_plans(environ.get('FAMPAY_PLANS', ''), STAR_PREMIUM_PLANS)  # ₹ price -> duration, e.g. 10: "7day"

# ============================
# MongoDB Configuration
# ============================
DATABASE_URI = env_str('DATABASE_URI', default='')  # MongoDB URI — required, never committed
DATABASE_NAME = env_str('DATABASE_NAME', default='dreamxbotz')  # Database name
COLLECTION_NAME = env_str('COLLECTION_NAME', default='dreamcinezone_files')

# Opt-in only: a second database must be configured explicitly.
MULTIPLE_DB = is_enabled(os.environ.get('MULTIPLE_DB', "False"), False)
DATABASE_URI2 = env_str('DATABASE_URI2', default='')  # Required when MULTIPLE_DB is True

# ============================
# User-created bot clones
# ============================
# Cloning is fail-closed unless a persistent Fernet key is configured. Each
# clone gets a separate OS process and database; the hard cap + RAM reserve
# stop public /clone requests from turning into unbounded workers.
# Default False — same as required_config_issues() and .env.example assume.
# (The old default True disagreed with the validator's False, so the
# "CLONE_ENABLED=True requires ..." errors never fired for the default.)
CLONE_ENABLED = is_enabled(environ.get('CLONE_ENABLED', 'False'), False)
CLONE_COLLECTION = env_str('CLONE_COLLECTION', default='minato_user_clones')
CLONE_SESSION_WORKDIR = env_str('CLONE_SESSION_WORKDIR', default='/tmp/minato_clone_sessions')
CLONE_ENCRYPTION_KEY = env_str('CLONE_ENCRYPTION_KEY', default='')
CLONE_MAX_BOTS = min(max(env_int('CLONE_MAX_BOTS', 1), 0), 10)
CLONE_MAX_RECORDS = min(max(env_int('CLONE_MAX_RECORDS', 100), 1), 1000)
CLONE_MIN_FREE_RAM_MB = min(max(env_int('CLONE_MIN_FREE_RAM_MB', 256), 0), 8192)
CLONE_START_TIMEOUT = min(max(env_int('CLONE_START_TIMEOUT', 60), 10), 180)
CLONE_CHILD_MODE = is_enabled(environ.get('MINATO_CLONE_CHILD', 'False'), False)
CLONE_CHILD_ID = env_int('MINATO_CLONE_ID', 0)
CLONE_CHILD_OWNER_ID = env_int('MINATO_CLONE_OWNER_ID', 0)
# Clones must not inherit the host's Mongo credentials. Give them a separate,
# least-privilege URI (or disable cloning) and this becomes a hard boundary.
CLONE_DATABASE_URI = env_str('CLONE_DATABASE_URI', default='')
# Optional shared secret for the HTTP admin/analytics dashboards. When unset,
# only configured numeric ADMINS may use them; the dashboards are never public.
ADMIN_DASHBOARD_TOKEN = env_str('ADMIN_DASHBOARD_TOKEN', default='')
ADMIN_DASHBOARD_PUBLIC = is_enabled(environ.get('ADMIN_DASHBOARD_PUBLIC', 'False'), False)
# Telegram ids are public, so ?admin_id= is NOT authentication. Only enable
# this legacy shortcut if you accept that anyone who knows an admin's id can
# read the dashboards. Prefer ADMIN_DASHBOARD_TOKEN.
ADMIN_DASHBOARD_ALLOW_ID = is_enabled(environ.get('ADMIN_DASHBOARD_ALLOW_ID', 'False'), False)
# ============================
# Movie Notification & Update Settings
# ============================
MOVIE_UPDATE_NOTIFICATION = is_enabled(environ.get('MOVIE_UPDATE_NOTIFICATION', 'True'), True)  # Notification On / Off
MOVIE_UPDATE_CHANNEL = env_int('MOVIE_UPDATE_CHANNEL', 0)  # Notification channel
DREAMXBOTZ_IMAGE_FETCH = is_enabled(environ.get('DREAMXBOTZ_IMAGE_FETCH', 'True'), True)  # On / Off
LINK_PREVIEW = is_enabled(environ.get('LINK_PREVIEW', 'True'), True) # Shows link preview in notification msg instead of image
ABOVE_PREVIEW = is_enabled(environ.get('ABOVE_PREVIEW', 'True'), True) # Shows link preview above the text in notification msg if True else below the msg
# Accepted spellings of the TMDB key variable.  ``TMDB_API_KEY`` is the documented
# one; the rest are forgiving fall-backs for owners who typed the name slightly
# differently in their host's config panel ("tmdb api key", "TMDB_KEY", …).
TMDB_KEY_VARIABLES = ('TMDB_API_KEY', 'TMDB_KEY', 'TMDB_API', 'TMDB_TOKEN', 'TMDB_API_TOKEN',
                      'TMDB_READ_ACCESS_TOKEN', 'TMDB_V4_TOKEN', 'TMDB_BEARER_TOKEN')
_KEY_JUNK = ' \t\r\n*`"\'<>«»“”‘’'


def _clean_tmdb_key(raw):
    """Drop quotes/markdown/`TMDB_API_KEY=` that get pasted along with the key."""
    key = str(raw or '').strip().strip(_KEY_JUNK)
    for _ in range(2):
        key = re.sub(r'^(?:tmdb[_ -]?api[_ -]?key|api[_ -]?key|bearer)\s*[:=]?\s*', '', key, flags=re.IGNORECASE).strip(_KEY_JUNK)
    return key


def tmdb_key_from_env(env=None):
    """First non-empty TMDB key in ``env`` – exact names first, then case/space-insensitive ones."""
    env = environ if env is None else env
    for name in TMDB_KEY_VARIABLES:
        key = _clean_tmdb_key(env.get(name))
        if key:
            return key
    wanted = set(TMDB_KEY_VARIABLES)
    for name, value in env.items():  # "tmdb api key", "Tmdb-Api-Key", "tmdb_api_key" …
        normalised = re.sub(r'[^A-Z0-9]+', '_', str(name).upper()).strip('_')
        if normalised in wanted:
            key = _clean_tmdb_key(value)
            if key:
                return key
    return ''


TMDB_API_KEY = tmdb_key_from_env() # prefer to use your own tmdb API Key get it from https://www.themoviedb.org/settings/api
TMDB_POSTER = is_enabled(environ.get('TMDB_POSTER', 'True'), True) # Shows TMDB poster in notification msg
LANDSCAPE_POSTER = is_enabled(environ.get('LANDSCAPE_POSTER', 'True'), True) # Shows landscape poster in notification msg

# ============================
# Verification Settings
# ============================
IS_VERIFY = is_enabled(environ.get('IS_VERIFY', 'True'), True)  # Verification On (True) / Off (False)
LOG_VR_CHANNEL = env_int('LOG_VR_CHANNEL', 0)  # Verification channel id
LOG_API_CHANNEL = env_int('LOG_API_CHANNEL', 0)  # Shortener-config audit channel
VERIFY_IMG = env_str("VERIFY_IMG", default="https://telegra.ph/file/9ecc5d6e4df5b83424896.jpg")

TUTORIAL = env_str("TUTORIAL", default="")
TUTORIAL_2 = env_str("TUTORIAL_2", default="")
TUTORIAL_3 = env_str("TUTORIAL_3", default="")

# Verification (Must Fill All Variables. Else You Got Error)
# NOTE: Shortzy wants the bare domain (arolinks.com) — NOT a full URL. Values
# are normalized here so `https://arolinks.com` in env/panel also works.
SHORTENER_API = env_str("SHORTENER_API", default="")  # Shortener API key — required for verification links
SHORTENER_WEBSITE = normalize_shortener_site(env_str("SHORTENER_WEBSITE", default=""))

SHORTENER_API2 = env_str("SHORTENER_API2", default="")
SHORTENER_WEBSITE2 = normalize_shortener_site(env_str("SHORTENER_WEBSITE2", default=""))

SHORTENER_API3 = env_str("SHORTENER_API3", default="")
SHORTENER_WEBSITE3 = normalize_shortener_site(env_str("SHORTENER_WEBSITE3", default="")) # Shortener website for third website

TWO_VERIFY_GAP = int(environ.get('TWO_VERIFY_GAP', "43200")) # Time gap for two-step verification in seconds (default: 12 hours)
THREE_VERIFY_GAP = int(environ.get('THREE_VERIFY_GAP', "43200"))    # Time gap for three-step verification in seconds (default: 12 hours)

# ============================
# Channel & Group Links Configuration
# ============================
GRP_LNK = env_str('GRP_LNK', default='')
OWNER_LNK = env_str('OWNER_LNK', default='')
UPDATE_CHNL_LNK = env_str('UPDATE_CHNL_LNK', default='')

# ============================
# User Configuration
# ============================
auth_users = [int(user) if id_pattern.search(user) else user for user in environ.get('AUTH_USERS', '').split()]
AUTH_USERS = (auth_users + ADMINS) if auth_users else []
PREMIUM_USER = [int(user) if id_pattern.search(user) else user for user in environ.get('PREMIUM_USER', '').split()]

# ============================
# Miscellaneous Configuration
# ============================
MAX_B_TN = environ.get("MAX_B_TN", "10") # Maximum number of buttons in a row (default: 5)
PORT = environ.get("PORT", "8080")  # Port for the web server (default: 8080)
MSG_ALRT = environ.get('MSG_ALRT', 'Welcome to Hidden Leaf Village 🌿') # Alert message for users
DELETE_TIME = env_int("DELETE_TIME", 300)  # deletion time in seconds (default: 5 minutes). Adjust as per your needs.
CUSTOM_FILE_CAPTION = environ.get("CUSTOM_FILE_CAPTION", f"{script.CAPTION}")   # Custom caption for files
BATCH_FILE_CAPTION = environ.get("BATCH_FILE_CAPTION", CUSTOM_FILE_CAPTION) # Custom caption for batch files
IMDB_TEMPLATE = environ.get("IMDB_TEMPLATE", f"{script.IMDB_TEMPLATE_TXT}")     # Custom IMDB template 
MAX_LIST_ELM = environ.get("MAX_LIST_ELM", None) # Maximum number of elements in a list (default: None, no limit)
INDEX_REQ_CHANNEL = int(environ.get('INDEX_REQ_CHANNEL', LOG_CHANNEL))  # Index Request Channel ID (make sure bot is admin)
NO_RESULTS_MSG = is_enabled(environ.get("NO_RESULTS_MSG", "True"), True)  # True if you want no results messages in Log Channel
MAX_BTN = is_enabled(environ.get('MAX_BTN', "True"), True)    # Max Button On (True) / Off (False)
P_TTI_SHOW_OFF = is_enabled(environ.get('P_TTI_SHOW_OFF', "False"), False)    # P_TTI_SHOW_OFF On (True) / Off (False)
IMDB = is_enabled(environ.get('IMDB', "False"), False)    # IMDB Results On (True) / Off (False)
AUTO_FFILTER = is_enabled(environ.get('AUTO_FFILTER', "True"), True) # Auto Filter On (True) / Off (False)
AUTO_DELETE = is_enabled(environ.get('AUTO_DELETE', "True"), True) # Auto Delete On (True) / Off (False)
LONG_IMDB_DESCRIPTION = is_enabled(environ.get("LONG_IMDB_DESCRIPTION", "False"), False) # Long IMDB Description On (True) / Off (False)
SPELL_CHECK_REPLY = is_enabled(environ.get("SPELL_CHECK_REPLY", "True"), True) # Spell Check Mode On (True) / Off (False)
MELCOW_NEW_USERS = is_enabled(environ.get('MELCOW_NEW_USERS', "False"), False) # Melcow New Users On (True) / Off (False)
PROTECT_CONTENT = is_enabled(environ.get('PROTECT_CONTENT', "False"), False) # Protect Content On (True) / Off (False)
PM_SEARCH = is_enabled(environ.get('PM_SEARCH', "True"), True)  # PM Search On (True) / Off (False)
EMOJI_MODE = is_enabled(environ.get('EMOJI_MODE', "False"), False)  # Emoji status On (True) / Off (False)
BUTTON_MODE = is_enabled(environ.get('BUTTON_MODE', "True"), True) # Default for new group settings; search results always use inline buttons
STREAM_MODE = is_enabled(environ.get('STREAM_MODE', "True"), True) # Set Stream mode True or False
PREMIUM_STREAM_MODE = is_enabled(environ.get('PREMIUM_STREAM_MODE', "False"), False) # Stream mode only for premium users
COLOR_BUTTONS = is_enabled(environ.get('COLOR_BUTTONS', "True"), True) # Coloured inline buttons (blue/green/red) On (True) / Off (False)
# Premium animated emoji on buttons. Format: "<emoji>=<custom_emoji_id>;..."
# A button whose label starts with a listed emoji shows that Telegram Premium
# animated emoji as its icon instead (the plain emoji is removed from the text).
# Get an id with /btnemoji (reply to a message containing the premium emoji).
BUTTON_PREMIUM_EMOJI = environ.get('BUTTON_PREMIUM_EMOJI', '')

# ============================
# AI Spell Check (Groq + IMDb fallback)
# ============================
AI_SPELL_CHECK = is_enabled(environ.get('AI_SPELL_CHECK', "True"), True)  # Use Groq/IMDb to fix misspelled titles
# On a search miss, fuzzy-match the typed text against titles that exist in
# the file DB and show coloured "did you mean" buttons (or auto-fix when the
# match is obvious). See dreamxbotz/util/title_suggest.py.
DB_SUGGEST = is_enabled(environ.get('DB_SUGGEST', "True"), True)  # File-DB "did you mean" suggestions On/Off
# Koyeb/Heroku: set GROQ_API_KEY (gsk_... from https://console.groq.com/keys).
# GROK_API_KEY is accepted as a common typo/alias. This is Groq, not xAI Grok.
GROQ_API_KEY = env_str('GROQ_API_KEY', 'GROK_API_KEY', default='regsk_mZGhZ131cAQeY1y4vO0yWGdyb3FYNwcYcq4IWfPsfIgae1M54e2h')
GROQ_MODEL = env_str('GROQ_MODEL', 'GROK_MODEL', default='llama-3.1-8b-instant')

# ============================
# Notify Me When Uploaded
# ============================
# Shown on the "no files found" screen; the user is PM'd once a matching file
# is indexed (see dreamxbotz/util/title_notify.py).
TITLE_NOTIFY = is_enabled(environ.get('TITLE_NOTIFY', "True"), True)  # Notify-me button On (True) / Off (False)
TITLE_NOTIFY_TTL_DAYS = env_int('TITLE_NOTIFY_TTL_DAYS', 30)  # Forget a request after this many days
TITLE_NOTIFY_MAX_PER_USER = env_int('TITLE_NOTIFY_MAX_PER_USER', 5)  # Max pending requests kept per user


# ============================================================
# Stream Mode · "Newly Uploaded Movies" web section
# ============================================================
# Every newly indexed movie is stored in a small `recent_movies` collection and
# rendered by /api/movies/new on the bot's own web server.  Posters are resolved
# in the background from TMDB/IMDb.  See docs/NEWLY_UPLOADED_MOVIES.md.
NEW_UPLOADED_MOVIES = is_enabled(environ.get('NEW_UPLOADED_MOVIES', "True"), True)  # Master switch: tracking + API + section
NEW_UPLOADED_LIMIT = min(max(env_int('NEW_UPLOADED_LIMIT', 20), 1), 20)  # Cards shown (hard cap: 20)
NEW_UPLOADED_ONLY_MOVIES = is_enabled(environ.get('NEW_UPLOADED_ONLY_MOVIES', "True"), True)  # Skip S01E02 style series for this section
NEW_UPLOADED_POSTER_FETCH = is_enabled(environ.get('NEW_UPLOADED_POSTER_FETCH', "True"), True)  # Look posters up automatically (TMDB → IMDb)
NEW_UPLOADED_POSTER_LOOKUPS = min(max(env_int('NEW_UPLOADED_POSTER_LOOKUPS', 60), 1), 200)  # Max posters backfilled per run
NEW_UPLOADED_POSTER_RETRY_HOURS = max(env_int('NEW_UPLOADED_POSTER_RETRY_HOURS', 48), 1)  # Re-try a failed poster after N hours
try:
    NEW_UPLOADED_POSTER_TIMEOUT = float(environ.get('NEW_UPLOADED_POSTER_TIMEOUT') or 25)  # Per-lookup timeout (seconds)
except (TypeError, ValueError):
    NEW_UPLOADED_POSTER_TIMEOUT = 25.0
NEW_UPLOADED_POSTER_HOSTS = environ.get('NEW_UPLOADED_POSTER_HOSTS', '')  # Extra allowed poster hosts (space separated)
NEW_UPLOADED_POSTER_ANY_HOST = is_enabled(environ.get('NEW_UPLOADED_POSTER_ANY_HOST', "False"), False)  # Allow any https poster host (trusted sources only)
NEW_UPLOADED_CACHE_TTL = min(max(env_int('NEW_UPLOADED_CACHE_TTL', 60), 0), 3600)  # Browser cache for /api/movies/new (seconds)
NEW_UPLOADED_POLL = min(max(env_int('NEW_UPLOADED_POLL', 60), 0), 3600)  # Live refresh: page re-checks /api/movies/new every N seconds while visible (0 = off)
NEW_UPLOADED_COLLECTION = environ.get('NEW_UPLOADED_COLLECTION', 'recent_movies')  # Mongo collection name

# ============================
# Daily Index Report Configuration
# ============================
DAILY_INDEX_REPORT = is_enabled(environ.get('DAILY_INDEX_REPORT', "True"), True)  # Post the previous day's indexed-files list to LOG_CHANNEL every morning
DAILY_INDEX_REPORT_TIME = environ.get('DAILY_INDEX_REPORT_TIME', '08:00')  # Report time (HH:MM, Asia/Kolkata)
INDEX_LOG_COLLECTION = environ.get('INDEX_LOG_COLLECTION', 'index_log')  # Mongo collection tracking indexed files for the report
NEW_UPLOADED_MAX_MOVIES = max(env_int('NEW_UPLOADED_MAX_MOVIES', 500), 20)  # Housekeeping: keep only the newest N entries
NEW_UPLOADED_CORS_ORIGIN = environ.get('NEW_UPLOADED_CORS_ORIGIN', '')  # Only needed when the website is hosted elsewhere
# API_URL — base URL of the Stream Mode movie API used by the web pages.
#   Leave EMPTY (recommended) when the pages are served by this bot's own web
#   server: the section then calls "/api/movies/new" on the same origin.
#   Set it only if the website lives on another domain, e.g.
#       API_URL = https://my-minato-api.onrender.com
#   The endpoint itself is always NEW_UPLOADED_API_PATH (or API_URL + that path).
API_URL = env_str('API_URL', 'NEW_UPLOADED_API_URL', default='')
NEW_UPLOADED_API_PATH = env_str('NEW_UPLOADED_API_PATH', default='/api/movies/new')

# ----- Watch-page movie hero (strip above the video player) ----------------- #
#   Shows the poster of the movie that is streaming plus its Telegram deep link
#   (https://t.me/BOT_USERNAME?start=movie_MOVIE_ID).  The strip itself is
#   rendered server side by render_template.py; only the artwork is fetched by
#   /static/watch_hero.js from WATCH_HERO_API_PATH.
WATCH_HERO = is_enabled(environ.get('WATCH_HERO', "True"), True)  # Master switch for the hero strip
WATCH_HERO_ART_FETCH = is_enabled(environ.get('WATCH_HERO_ART_FETCH', "True"), True)  # Look missing artwork up on demand (TMDB → IMDb)
try:
    WATCH_HERO_ART_TIMEOUT = float(environ.get('WATCH_HERO_ART_TIMEOUT') or 8)  # Per-lookup timeout (seconds) - a page view must stay snappy
except (TypeError, ValueError):
    WATCH_HERO_ART_TIMEOUT = 8.0
WATCH_HERO_ART_RETRY_HOURS = max(env_int('WATCH_HERO_ART_RETRY_HOURS', 24), 1)  # Re-try missing artwork after N hours
WATCH_HERO_API_PATH = env_str('WATCH_HERO_API_PATH', default='/api/movies/art')  # Artwork endpoint (API_URL + this path)
MOVIE_ART_COLLECTION = environ.get('MOVIE_ART_COLLECTION', 'movie_art')  # Mongo collection caching poster/backdrop URLs

# ----- Stream Mode · "Coming Soon" rail (upcoming releases + countdown) ------ #
#   Movies that are NOT out yet, pulled from TMDB /3/movie/upcoming and shown
#   with a live ticking countdown.  Every card deep-links to
#   https://t.me/BOT_USERNAME?start=movie_MOVIE_ID and /comingsoon lets a user
#   register for a "notify me when uploaded" alert, which the existing
#   title_notify pipeline fires the moment a file of that movie is indexed.
#   See docs/COMING_SOON.md.
COMING_SOON = is_enabled(environ.get('COMING_SOON', "True"), True)  # Master switch: rail + API + /comingsoon
COMING_SOON_LIMIT = min(max(env_int('COMING_SOON_LIMIT', 12), 1), 24)  # Cards shown (hard cap: 24)
COMING_SOON_REFRESH_HOURS = min(max(env_int('COMING_SOON_REFRESH_HOURS', 6), 1), 168)  # Re-read TMDB every N hours
COMING_SOON_GRACE_DAYS = min(max(env_int('COMING_SOON_GRACE_DAYS', 3), 0), 30)  # Keep a released movie for N days ("now released")
COMING_SOON_SOON_DAYS = min(max(env_int('COMING_SOON_SOON_DAYS', 7), 0), 60)  # Gold "releasing soon" chip within N days
COMING_SOON_CACHE_TTL = min(max(env_int('COMING_SOON_CACHE_TTL', 600), 0), 86400)  # Browser cache for /api/movies/upcoming (seconds)
# Live feed refresh while the tab is visible (0 = off, the default).  The
# countdown itself is computed in the browser from the release date and needs
# no polling at all – this only re-reads the *list*, which changes at most once
# every COMING_SOON_REFRESH_HOURS, so leaving it off is the cheap choice.
COMING_SOON_POLL = min(max(env_int('COMING_SOON_POLL', 0), 0), 3600)
COMING_SOON_COLLECTION = environ.get('COMING_SOON_COLLECTION', 'upcoming_movies')  # Mongo collection name
COMING_SOON_META_COLLECTION = environ.get('COMING_SOON_META_COLLECTION', 'upcoming_meta')  # Refresh-timestamp document
COMING_SOON_API_PATH = env_str('COMING_SOON_API_PATH', default='/api/movies/upcoming')  # API_URL + this path


# ============================================================
# Stream Mode · JioHotstar OTT homepage (Option A)
# ============================================================
# A full OTT storefront served by the bot's own web server: trailer hero,
# genre rails, /search with filters, My List and Continue Watching.
#   /home   (and "/" as well)  -> dreamxbotz/template/ott_home.html
#   /search                    -> dreamxbotz/template/ott_search.html
#   /api/ott/home · /api/ott/search · /api/ott/genres · /api/ott/movie/<id>
# Everything is read from the *same* data the bot already has (recent_movies,
# upcoming_movies, the search-trend table) plus TMDB genre/trailer metadata
# cached in OTT_META_COLLECTION.  No file id, download link or bot token ever
# reaches the browser.  See docs/OTT_HOMEPAGE.md.
OTT_HOME = is_enabled(environ.get('OTT_HOME', "True"), True)  # Master switch: pages + APIs
OTT_HOME_AT_ROOT = is_enabled(environ.get('OTT_HOME_AT_ROOT', "True"), True)  # Also answer "/" with the homepage (the old JSON probe stays on /health)
OTT_HOME_PATH = env_str('OTT_HOME_PATH', default='/home')  # Storefront path ("" = only "/")
OTT_SEARCH_PATH = env_str('OTT_SEARCH_PATH', default='/search')  # Search page path
OTT_HOME_API_PATH = env_str('OTT_HOME_API_PATH', default='/api/ott/home')  # Hero + rails JSON
OTT_SEARCH_API_PATH = env_str('OTT_SEARCH_API_PATH', default='/api/ott/search')  # Search/filter JSON
OTT_GENRES_API_PATH = env_str('OTT_GENRES_API_PATH', default='/api/ott/genres')  # Genre list + counts
OTT_MOVIE_API_PATH = env_str('OTT_MOVIE_API_PATH', default='/api/ott/movie')  # One movie (detail sheet)
OTT_SUGGEST_API_PATH = env_str('OTT_SUGGEST_API_PATH', default='/api/ott/suggest')  # Type-ahead suggestions
OTT_RAIL_LIMIT = min(max(env_int('OTT_RAIL_LIMIT', 18), 4), 40)  # Cards per rail (hard cap: 40)
OTT_RAILS_MAX = min(max(env_int('OTT_RAILS_MAX', 12), 1), 20)  # Genre/topic rails rendered on the home page
OTT_RAIL_MIN_ITEMS = min(max(env_int('OTT_RAIL_MIN_ITEMS', 4), 2), 12)  # Hide a rail with fewer cards than this
OTT_SERVER_RAILS = min(max(env_int('OTT_SERVER_RAILS', 4), 1), 20)  # Rails rendered into the HTML (the rest arrive via the JSON bootstrap)
OTT_HERO_LIMIT = min(max(env_int('OTT_HERO_LIMIT', 6), 1), 12)  # Trailer-hero rotation size
OTT_GENRES = environ.get('OTT_GENRES', '')  # Preferred rail order, comma separated (e.g. "Action,Thriller,Comedy")
OTT_CACHE_TTL = min(max(env_int('OTT_CACHE_TTL', 120), 0), 3600)  # Server-side page/API cache (seconds, 0 = off)
OTT_BROWSER_CACHE_TTL = min(max(env_int('OTT_BROWSER_CACHE_TTL', 60), 0), 3600)  # Browser cache for the JSON APIs (seconds)
OTT_POLL = min(max(env_int('OTT_POLL', 90), 0), 3600)  # Live refresh of the rails while the tab is visible (0 = off)
OTT_SEARCH_LIMIT = min(max(env_int('OTT_SEARCH_LIMIT', 24), 6), 48)  # Search results per page (default page size)
OTT_SEARCH_MAX_LIMIT = min(max(env_int('OTT_SEARCH_MAX_LIMIT', 60), 6), 120)  # Hard cap for ?limit= on /api/ott/search
OTT_SUGGEST_LIMIT = min(max(env_int('OTT_SUGGEST_LIMIT', 8), 2), 20)  # Type-ahead suggestions per keystroke
# ----- Genre/trailer metadata (TMDB → cached in Mongo) ---------------------- #
OTT_META_FETCH = is_enabled(environ.get('OTT_META_FETCH', "True"), True)  # Look genres/trailers up automatically
OTT_TRAILER_FETCH = is_enabled(environ.get('OTT_TRAILER_FETCH', "True"), True)  # Trailer hero (YouTube key via TMDB)
OTT_META_LOOKUPS = min(max(env_int('OTT_META_LOOKUPS', 40), 1), 200)  # Max movies enriched per background pass
OTT_META_RETRY_HOURS = max(env_int('OTT_META_RETRY_HOURS', 72), 1)  # Re-try a failed lookup after N hours
try:
    OTT_META_TIMEOUT = float(environ.get('OTT_META_TIMEOUT') or 8)  # Per-lookup timeout (seconds)
except (TypeError, ValueError):
    OTT_META_TIMEOUT = 8.0
OTT_META_COLLECTION = environ.get('OTT_META_COLLECTION', 'ott_meta')  # Mongo collection caching genre/trailer metadata
OTT_TRAILER_VOLUME = is_enabled(environ.get('OTT_TRAILER_VOLUME', "True"), True)  # Hero trailers start muted+autoplay (browser rules)
# Live search analytics ("Trending on MinatoVerse" rail) – read from the same
# table the bot's /top command uses, then matched against the movie DB.
OTT_TRENDING_RAIL = is_enabled(environ.get('OTT_TRENDING_RAIL', "True"), True)  # Build the trending rail
OTT_TRENDING_LIMIT = min(max(env_int('OTT_TRENDING_LIMIT', 12), 2), 24)  # Trending queries considered for the rail

# ============================================================
# Inline Mode (@bot search) — Option B
# ============================================================
# Type "@YourBot <movie>" in any chat: the bot answers with poster cards built
# from its own file index; a tap opens that exact movie in the bot
# (https://t.me/BOT_USERNAME?start=movie_MOVIE_ID).  See docs/INLINE_SEARCH.md.
INLINE_SEARCH = is_enabled(environ.get('INLINE_SEARCH', "True"), True)  # Master switch for inline mode
INLINE_SEARCH_LIMIT = min(max(env_int('INLINE_SEARCH_LIMIT', 20), 1), 50)  # Results per inline query (hard cap: 50)
INLINE_SEARCH_CACHE_TTL = min(max(env_int('INLINE_SEARCH_CACHE_TTL', 60), 0), 600)  # Telegram-side result cache (seconds)
INLINE_SEARCH_POSTERS = is_enabled(environ.get('INLINE_SEARCH_POSTERS', "True"), True)  # Poster cards (falls back to text cards)
INLINE_SEARCH_GROUPS = is_enabled(environ.get('INLINE_SEARCH_GROUPS', "True"), True)  # Allow inline search outside PM
INLINE_SEARCH_TOP = min(max(env_int('INLINE_SEARCH_TOP', 6), 0), 20)  # Results shown for an empty query (top searches)
INLINE_SEARCH_MAX_QUERY = min(max(env_int('INLINE_SEARCH_MAX_QUERY', 64), 8), 128)  # Longest inline query accepted
def inline_rate_limit(raw, default=240):
    """Per-user hourly budget; 0 keeps its documented 'unlimited' meaning."""
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        value = default
    if value == 0:
        return 0
    return min(max(value, 10), 2000)


INLINE_SEARCH_MAX_REQUESTS = inline_rate_limit(environ.get('INLINE_SEARCH_MAX_REQUESTS', '240'))


# ============================
# Bot Configuration
# ============================

AUTH_REQ_CHANNELS = [int(ch) for ch in auth_req_channels.split() if ch and id_pattern.match(ch)] 
AUTH_CHANNELS = [int(ch) for ch in auth_channels.split() if ch and id_pattern.match(ch)]
REQST_CHANNEL = int(reqst_channel) if reqst_channel and id_pattern.search(reqst_channel) else None
SUPPORT_CHAT_ID = int(support_chat_id) if support_chat_id and id_pattern.search(support_chat_id) else None
LANGUAGES = {"ᴍᴀʟᴀʏᴀʟᴀᴍ":"mal","ᴛᴀᴍɪʟ":"tam","ᴇɴɢʟɪsʜ":"eng","ʜɪɴᴅɪ":"hin","ᴛᴇʟᴜɢᴜ":"tel","ᴋᴀɴɴᴀᴅᴀ":"kan","ɢᴜᴊᴀʀᴀᴛɪ":"guj","ᴍᴀʀᴀᴛʜɪ":"mar","ᴘᴜɴᴊᴀʙɪ":"pun"}
QUALITIES = ["360P", "480P", "720P", "1080P", "1440P", "2160P", "4K"]

SEASON_COUNT = 12
SEASONS = [f"S{str(i).zfill(2)}" for i in range(1, SEASON_COUNT + 1)]

BAD_WORDS = {
    "PrivateMovieZ",
    "toonworld4all",
    "themoviesboss",
    "1tamilmv",
    "tamilblasters",
    "1tamilblasters",
    "skymovieshd",
    "extraflix",
    "hdm2",
    "moviesmod",
    "hdhub4u",
    "mkvcinemas",
    "primefix",
    "join",
    "www",
    "villa",
    "tg",
    "original"
} # Set of bad words to filter out
   

# ============================
# Server & Web Configuration
# ============================

NO_PORT = is_enabled(environ.get('NO_PORT', 'False'), False)
ON_HEROKU = 'DYNO' in environ
APP_NAME = environ.get('APP_NAME') if ON_HEROKU else None
BIND_ADRESS = str(getenv('WEB_SERVER_BIND_ADDRESS', '0.0.0.0'))
if getenv('FQDN'):
    FQDN = str(getenv('FQDN'))
elif ON_HEROKU and APP_NAME:
    FQDN = APP_NAME + '.herokuapp.com'
else:
    FQDN = BIND_ADRESS
HAS_SSL = is_enabled(getenv('HAS_SSL', 'True'), True)
_scheme = 'https' if HAS_SSL else 'http'
ON_KOYEB = 'KOYEB_APP_NAME' in environ or str(FQDN).endswith('.koyeb.app')
if ON_HEROKU or ON_KOYEB or NO_PORT:
    URL = f"{_scheme}://{FQDN}/"
else:
    URL = f"{_scheme}://{FQDN}:{PORT}/"
SLEEP_THRESHOLD = env_int('SLEEP_THRESHOLD', 60)
WORKERS = env_int('WORKERS', 4)
SESSION_NAME = str(environ.get('SESSION_NAME', 'dreamXBotz'))
MULTI_CLIENT = False
name = str(environ.get('name', 'DREAMXBOTZ'))
PING_INTERVAL = env_int("PING_INTERVAL", 1200)  # 20 minutes

# ============================
# Reactions Configuration
# ============================
REACTIONS = ["🤝", "😇", "🤗", "😍", "👍", "🎅", "😐", "🥰", "🤩", "😱", "🤣", "😘", "👏", "😛", "😈", "🎉", "⚡️", "🫡", "🤓", "😎", "🏆", "🔥", "🤭", "🌚", "🆒", "👻", "😁"]

# ============================
# Start-flash media (the little emoji/sticker/GIF shown right before the
# start photo). Admins can change it live with /setstartemoji, so this env
# var is only the default. Supported values:
#   🌿 / any emoji / short text      -> sent as text
#   https://...gif|.mp4|.webm|.mov   -> sent as animation
#   https://...(other)               -> sent as photo
#   sticker:<file_id>                -> sent as sticker
#   anim:<file_id|url> / photo:<...> / video:<file_id> -> forced type
#   off                              -> disable the flash completely
# ============================
START_EMOJI = environ.get('START_EMOJI', '🔮')

# Sticker/GIF shown by /alive (same value formats as START_EMOJI).
ALIVE_STICKER = environ.get('ALIVE_STICKER', 'sticker:CAACAgIAAxkBAAEBVAlmCYqbLub_o5pVUOEwbqhV8kRytgACRBkAAgjh2UlSqev16oISqB4E')

# ============================
# Commands Bot
# ============================
Bot_cmds = {
    "start": "Sᴛᴀʀᴛ Mᴇ Bᴀʙʏ",
    "stats": "Gᴇᴛ Bᴏᴛ Sᴛᴀᴛs",
    "alive": " Cʜᴇᴄᴋ Bᴏᴛ Aʟɪᴠᴇ ᴏʀ Nᴏᴛ ",
    "settings": "ᴄʜᴀɴɢᴇ sᴇᴛᴛɪɴɢs",
    "id": "ɢᴇᴛ ɪᴅ ᴛᴇʟᴇɢʀᴀᴍ ",
    "info": "Gᴇᴛ Usᴇʀ ɪɴғᴏ ",
    "del_msg": "ʀᴇᴍᴏᴠᴇ ғɪʟᴇ ɴᴀᴍᴇ ᴄᴏʟʟᴇᴄᴛɪᴏɴ ɴᴏтɪғɪᴄᴀᴛɪᴏɴ...",
    "movie_update": "ᴏɴ ᴏғғ ᴀᴄᴄᴏʀᴅɪɴɢ ʏᴏᴜʀ ɴᴇᴇᴅᴇᴅ...",
    "posters": "ꜱᴛʀᴇᴀᴍ ᴍᴏᴅᴇ ᴘᴏꜱᴛᴇʀ ꜱᴛᴀᴛᴜꜱ (ᴀᴅᴍɪɴ) · /posters retry",
    "setposter": "ꜱᴇᴛ ᴀ ᴍᴏᴠɪᴇ ᴘᴏꜱᴛᴇʀ ʙʏ ʜᴀɴᴅ (ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴘʜᴏᴛᴏ)",
    "pm_search": "ᴘᴍ sᴇᴀʀᴄʜ ᴏɴ ᴏғғ ᴀᴄᴄᴏʀᴅɪɴɢ ʏᴏᴜʀ ɴᴇᴇᴅᴇᴅ...",
    "trendlist": "Gᴇᴛ Tᴏᴘ Tʀᴀɴᴅɪɴɢ Sᴇᴀʀᴄʜ Lɪsᴛ",
    "broadcast": "ʙʀᴏᴀᴅᴄᴀꜱᴛ ᴀ ᴍᴇꜱꜱᴀɢᴇ ᴛᴏ ᴀʟʟ ᴜꜱᴇʀꜱ.",
    "grp_broadcast": "ʙʀᴏᴀᴅᴄᴀsᴛ ᴀ ᴍᴇssᴀɢᴇ ᴛᴏ ᴀʟʟ ᴄᴏɴɴᴇᴄᴛᴇᴅ ɢʀᴏᴜᴘs",
    "send": "ꜱᴇɴᴅ ᴍᴇꜱꜱᴀɢᴇ ᴛᴏ ᴀ ᴘᴀʀᴛɪᴄᴜʟᴀʀ ᴜꜱᴇʀ.",
    "add_premium": "ᴀᴅᴅ ᴀɴʏ ᴜꜱᴇʀ ᴛᴏ ᴘʀᴇᴍɪᴜᴍ.",
    "remove_premium": "ʀᴇᴍᴏᴠᴇ ᴀɴʏ ᴜꜱᴇʀ ꜰʀᴏᴍ ᴘʀᴇᴍɪᴜᴍ.",
    "premium_users": "ɢᴇᴛ ʟɪꜱᴛ ᴏꜰ ᴘʀᴇᴍɪᴜᴍ ᴜꜱᴇʀꜱ.",
    "add_premium_content": "🔒 ᴍᴀʀᴋ ᴍᴏᴠɪᴇ/sᴇʀɪᴇs ᴀꜱ ᴘʀᴇᴍɪᴜᴍ-ᴏɴʟʏ (ᴇᴀʀʟʏ ᴀᴄᴄᴇss).",
    "del_premium_content": "🗑 ʀᴇᴍᴏᴠᴇ ᴘʀᴇᴍɪᴜᴍ-ᴏɴʟʏ ʟᴏᴄᴋ ꜰʀᴏᴍ ᴀ ᴛɪᴛʟᴇ.",
    "release_premium": "🔓 ʀᴇʟᴇᴀꜱᴇ ᴘʀᴇᴍɪᴜᴍ-ᴏɴʟʏ ᴛɪᴛʟᴇ ᴛᴏ ᴇᴠᴇʀʏᴏɴᴇ.",
    "schedule_release": "⏰ ᴀᴜᴛᴏ-ʀᴇʟᴇᴀꜱᴇ ᴀ ᴘʀᴇᴍɪᴜᴍ ᴛɪᴛʟᴇ ᴀꜰᴛᴇʀ ɴ ᴍɪɴᴜᴛᴇs.",
    "premium_content": "💎 ʟɪꜱᴛ ᴀʟʟ ᴘʀᴇᴍɪᴜᴍ-ᴇxᴄʟᴜꜱɪᴠᴇ ᴛɪᴛʟᴇs.",
    "premium_content_status": "📊 ᴘʀᴇᴍɪᴜᴍ-ᴇxᴄʟᴜꜱɪᴠᴇ ꜰᴇᴀᴛᴜʀᴇ ꜱᴛᴀᴛᴜꜱ.",
    "restart": "ʀᴇꜱᴛᴀʀᴛ ᴛʜᴇ ʙᴏᴛ.",
    "group_cmd": "ɢʀᴏᴜᴘ ᴄᴏᴍᴍᴀɴᴅ ʟɪsᴛ",
    "admin_cmd": "ᴀᴅᴍɪɴ ᴄᴏᴍᴍᴀɴᴅs ʟɪsᴛ.",
    "reset_group": "Group Setting Default",
    "trial_reset": "User Trial Reset",
    "aispell": "AI movie title spell check",
    "setstartemoji": "ꜱᴛᴀʀᴛ ꜰʟᴀꜱʜ (🌿) ᴇᴍᴏᴊɪ/ꜱᴛɪᴄᴋᴇʀ/ɢɪꜰ ᴄʜᴀɴɢᴇ (ᴀᴅᴍɪɴ)",
    "setalivesticker": "ᴀʟɪᴠᴇ ꜱᴛɪᴄᴋᴇʀ ᴄʜᴀɴɢᴇ (ᴀᴅᴍɪɴ)"
}


# When a second DB is not configured, reuse the primary URI.
if not MULTIPLE_DB or not DATABASE_URI2:
    DATABASE_URI2 = DATABASE_URI


# ---------------------------------------------------------------------------
# Deployment validation
# ---------------------------------------------------------------------------
def _env_value(env, key, default=""):
    """Read one env value, tolerating quotes pasted by hosting dashboards."""
    return str(env.get(key, default) or "").strip().strip('"').strip("'")


def required_config_issues(env=None):
    """Return actionable error strings for missing *required* configuration.

    Kept as a pure function so it can be unit-tested without importing a
    Telegram client. ``bot.py`` calls it before starting; importing config for
    offline tests therefore stays safe.
    """
    env = environ if env is None else env
    issues = []
    token = _env_value(env, "BOT_TOKEN")
    if not token or ":" not in token:
        issues.append("BOT_TOKEN is missing or invalid (get it from @BotFather)")
    try:
        api_id = int(_env_value(env, "API_ID", "0") or 0)
    except ValueError:
        api_id = 0
    if api_id <= 0:
        issues.append("API_ID is missing or invalid (get it from my.telegram.org)")
    if not _env_value(env, "API_HASH"):
        issues.append("API_HASH is missing (get it from my.telegram.org)")
    database_uri = _env_value(env, "DATABASE_URI")
    if not database_uri.startswith(("mongodb://", "mongodb+srv://")):
        issues.append("DATABASE_URI is missing or not a mongodb:// URI")
    if is_enabled(_env_value(env, "MULTIPLE_DB", "False"), False):
        if not _env_value(env, "DATABASE_URI2").startswith(("mongodb://", "mongodb+srv://")):
            issues.append("MULTIPLE_DB=True requires a valid DATABASE_URI2")
    if is_enabled(_env_value(env, "CLONE_ENABLED", "False"), False):
        if not _env_value(env, "CLONE_ENCRYPTION_KEY"):
            issues.append("CLONE_ENABLED=True requires a persistent CLONE_ENCRYPTION_KEY")
        if not _env_value(env, "CLONE_DATABASE_URI"):
            issues.append("CLONE_ENABLED=True requires a scoped CLONE_DATABASE_URI for user clones")
    return issues


def config_warnings(env=None):
    """Non-fatal configuration gaps worth surfacing once at startup."""
    env = environ if env is None else env
    warnings = []
    if not _env_value(env, "ADMINS"):
        warnings.append("ADMINS is empty: nobody will be recognised as a bot admin")
    if not _env_value(env, "LOG_CHANNEL"):
        warnings.append("LOG_CHANNEL is empty: restart/payment logs will not be delivered")
    if is_enabled(_env_value(env, "IS_VERIFY", "True"), True) and not _env_value(env, "SHORTENER_API"):
        warnings.append("SHORTENER_API is empty: verification links cannot be generated")
    if not _env_value(env, "FQDN") and "DYNO" not in env and "KOYEB_APP_NAME" not in env:
        warnings.append("FQDN is unset: public stream links default to https://0.0.0.0:<PORT>/")
    if is_enabled(_env_value(env, "STREAM_MODE", "True"), True) and not _env_value(env, "BIN_CHANNEL"):
        warnings.append(
            "STREAM_MODE is on but BIN_CHANNEL is unset: stream/download links cannot work. "
            "Create a private channel, make the bot admin there, and set BIN_CHANNEL to its -100 id"
        )
    return warnings


# ============================
# Logs Configuration
# ============================
LOG_STR = "Current Customized Configurations are:-\n"
LOG_STR += ("IMDB Results are enabled, Bot will be showing imdb details for your queries.\n" if IMDB else "IMDB Results are disabled.\n")
LOG_STR += ("P_TTI_SHOW_OFF found, Users will be redirected to send /start to Bot PM instead of sending file directly.\n" if P_TTI_SHOW_OFF else "P_TTI_SHOW_OFF is disabled, files will be sent in PM instead of starting the bot.\n")
LOG_STR += (f"BUTTON_MODE = {BUTTON_MODE} (default for new groups), search results are always sent as one inline button per file (size • SxxExx/Exx • filename), never as text links.\n")
LOG_STR += (f"CUSTOM_FILE_CAPTION enabled with value {CUSTOM_FILE_CAPTION}, your files will be sent along with this customized caption.\n" if CUSTOM_FILE_CAPTION else "No CUSTOM_FILE_CAPTION Found, Default captions of file will be used.\n")
LOG_STR += ("Long IMDB storyline enabled." if LONG_IMDB_DESCRIPTION else "LONG_IMDB_DESCRIPTION is disabled, Plot will be shorter.\n")
LOG_STR += ("Spell Check Mode is enabled, bot will be suggesting related movies if movie name is misspelled.\n" if SPELL_CHECK_REPLY else "Spell Check Mode is disabled.\n")

