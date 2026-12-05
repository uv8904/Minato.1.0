# Wanda 2.0 /start

The private `/start` screen uses a bundled, dark scarlet Wanda 2.0 banner and
a compact inline keyboard. Search is a prompt to type a title directly in the
bot; Trending, Recently Added, Coming Soon, Premium, Help, About, referrals and
Add to Group retain their existing flows. The full-width clone action appears
only on the host when `CLONE_ENABLED=True`.

- `START_PIC`: optional photo URL, Telegram file ID, or local file path; several
  space-separated values are chosen randomly. If unset, the bundled
  `assets/wanda_start.jpg` is used even when `PICS` is set. To keep the old
  start image, copy your `PICS` value to `START_PIC`. Docker copies the asset
  with the app.
- `START_EMOJI`: flash before the home screen, default 🔮. Set it to `off` to
  disable it; an admin's saved `/setstartemoji` setting still takes precedence.
- `COLOR_BUTTONS` continues to control supported Telegram button styles.
  Telegram clients control the rest of the keyboard's appearance and may ignore
  colours; a custom red/black button theme cannot be forced on all clients.

If a photo cannot be sent, the bot still sends the same home as text. The home,
help and about panels support both photo captions and text-only messages.

## Discovery and navigation

The private home screen has Trending, Recently Added, Top Rated, TV Series and
Genres. These use the existing recent-movies index (up to 500 titles), cached
TMDB metadata and existing search-trend records; they do not search all of
TMDB or fabricate ratings. An empty category is normal if the index or metadata
has not been populated. “Latest Releases” means recently **indexed**, not
necessarily the latest theatrical release.

Lists show five titles by default, with Previous/Next and details. Settings
stores a 5/8 **discovery** page-size preference per user and bot in MongoDB;
it does not change the existing file-result page size or administrator group
settings. Menus expire after ten minutes or a restart. Stale and foreign buttons
show an expiration message. Title details offer a deep link into the existing
bot search; premium/verification/file-delivery rules remain there. Cached TMDB
posters are attempted on photo messages; unavailable artwork falls back to the
existing image or text.

In private file search, **Browse title cards** offers the indexed catalog view;
**Back to files** restores the existing file keyboard. Search itself continues
to use the file index, existing spelling suggestions and configured PM/group
search policies. `/help` and `/about` show the help panel in private chats;
`/settings` continues to manage connected groups. The preferences button does
not add language selection or notification controls, since those are not
implemented as per-user UI preferences in the existing bot.

## Manual smoke test

1. Start a configured bot and send `/start`; try each menu button, Home and
   Back. Availability depends on indexed titles and metadata.
2. Search `Inception`, then `Breaking Bad` (or titles present in your own
   index). Choose Browse title cards, open a detail and return to files.
3. Search a nonexistent title; check the friendly error and suggestions.
4. Browse a section with more than five titles and use Next/Previous.
5. Choose 8 titles in Settings, navigate away and back, and verify persistence.
6. Test photo delivery with and without a reachable cached poster, and repeat
   with a text-only start fallback. Test a restricted title and verify its
   existing premium/verification flow still applies.
