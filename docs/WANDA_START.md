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
