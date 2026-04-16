# 🏆 RaiderIO Leaderboard Bot

A Discord bot that tracks Mythic+ scores for your WoW server using the Raider.IO API.
Posts an automatic weekly leaderboard every Tuesday at EU reset time (08:05 UTC).

---

## Features

- `/register Name-Realm` — Register a character (up to 3 per user)
- `/unregister Name-Realm` — Remove a character
- `/leaderboard` — Show the current leaderboard on demand
- `/mystats` — Check your own characters and scores
- ⏰ **Auto-posts every Tuesday at 08:05 UTC** (EU weekly reset)
- 👑 Optionally assigns a "Top Scorer" role to the weekly winner

---

## Setup

### 1. Create a Discord Bot

1. Go to https://discord.com/developers/applications
2. Click **New Application** → give it a name (e.g. "RIO Leaderboard")
3. Go to **Bot** → click **Add Bot**
4. Under **Token**, click **Reset Token** and copy it
5. Under **Privileged Gateway Intents**, enable:
   - ✅ Server Members Intent
   - ✅ Message Content Intent
6. Go to **OAuth2 → URL Generator**:
   - Scopes: `bot` + `applications.commands`
   - Bot Permissions: `Send Messages`, `Embed Links`, `Manage Roles` (if using top scorer role)
7. Copy the generated URL and open it to invite the bot to your server

### 2. Get your Channel & Role IDs

- In Discord, go to **Settings → Advanced → Enable Developer Mode**
- Right-click your `#leaderboard` channel → **Copy Channel ID**
- Right-click your "Top Scorer" role (if using one) → **Copy Role ID**

### 3. Configure the bot

Edit `config.json`:

```json
{
  "discord_token": "your_token_here",
  "leaderboard_channel_id": "123456789012345678",
  "top_score_role_id": "123456789012345678"
}
```

> Set `top_score_role_id` to `"0"` if you don't want to use the role feature.

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Run the bot

```bash
python bot.py
```

You should see:
```
✅ Logged in as RIO Leaderboard#1234
✅ Slash commands synced
✅ Weekly leaderboard task started
```

> **Note:** Slash commands may take up to 1 hour to appear in Discord after first sync.

---

## Keeping it running 24/7

### Option A: Free — Railway.app
1. Push this folder to a GitHub repo
2. Go to https://railway.app and connect your repo
3. Add your `config.json` values as environment variables
4. Deploy!

### Option B: Cheap VPS (recommended)
Any $5/month VPS (DigitalOcean, Vultr, Hetzner) works great.
Use `screen` or `pm2` to keep it running after you disconnect.

```bash
# Using screen
screen -S riobot
python bot.py
# Press Ctrl+A then D to detach
```

---

## File structure

```
riobot/
├── bot.py            # Main bot code
├── config.json       # Your tokens and IDs
├── characters.json   # Auto-created, stores registered characters
└── requirements.txt  # Python dependencies
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Commands not showing up | Wait up to 1 hour after first run for Discord to sync |
| Character not found | Double-check spelling; realm name should match Raider.IO |
| Bot goes offline | Use Railway, a VPS, or a process manager like pm2 |
| Role not being assigned | Make sure the bot's role is **above** the Top Scorer role in server settings |
