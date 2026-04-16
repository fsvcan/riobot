import discord
from discord.ext import commands, tasks
import json
import aiohttp
import asyncio
from datetime import datetime, time
import pytz

# ── Config ────────────────────────────────────────────────────────────────────
with open("config.json") as f:
    config = json.load(f)

DISCORD_TOKEN   = config["discord_token"]
LEADERBOARD_CHANNEL_ID = int(config["leaderboard_channel_id"])
TOP_SCORE_ROLE_ID       = int(config.get("top_score_role_id", 0))  # optional
REGION          = "eu"

# Weekly reset: Tuesday 08:00 UTC for EU
RESET_DAY  = 1          # Tuesday (Monday=0)
RESET_TIME = time(8, 5) # 08:05 UTC — just after reset

intents = discord.Intents.default()
intents.members = True
intents.message_content = True

bot = commands.Bot(command_prefix="/", intents=intents)

# ── Data helpers ───────────────────────────────────────────────────────────────
DATA_FILE = "characters.json"

def load_data() -> dict:
    try:
        with open(DATA_FILE) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

def save_data(data: dict):
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=2)

# ── Raider.IO API ──────────────────────────────────────────────────────────────
async def fetch_rio_score(realm: str, name: str) -> dict | None:
    """Return character info dict or None on failure."""
    url = (
        f"https://raider.io/api/v1/characters/profile"
        f"?region={REGION}&realm={realm}&name={name}"
        f"&fields=mythic_plus_scores_by_season:current,mythic_plus_best_runs"
    )
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as resp:
            if resp.status != 200:
                return None
            return await resp.json()

# ── Leaderboard builder ────────────────────────────────────────────────────────
async def build_leaderboard_embed(guild: discord.Guild) -> discord.Embed:
    data = load_data()
    if not data:
        embed = discord.Embed(
            title="🏆 M+ Score Leaderboard",
            description="No characters registered yet! Use `/register <Name-Realm>` to join.",
            color=0xF5A623,
        )
        return embed

    scores = []
    async with aiohttp.ClientSession() as session:
        for user_id, chars in data.items():
            for char in chars:
                url = (
                    f"https://raider.io/api/v1/characters/profile"
                    f"?region={REGION}&realm={char['realm']}&name={char['name']}"
                    f"&fields=mythic_plus_scores_by_season:current"
                )
                async with session.get(url) as resp:
                    if resp.status != 200:
                        continue
                    info = await resp.json()

                score_data = info.get("mythic_plus_scores_by_season", [])
                score = 0
                if score_data:
                    score = score_data[0].get("scores", {}).get("all", 0)

                member = guild.get_member(int(user_id))
                display = member.display_name if member else f"<@{user_id}>"

                scores.append({
                    "display": display,
                    "user_id": user_id,
                    "name": info.get("name", char["name"]),
                    "realm": info.get("realm", char["realm"]),
                    "class": info.get("class", "Unknown"),
                    "score": score,
                    "thumbnail": info.get("thumbnail_url", ""),
                    "profile_url": info.get("profile_url", ""),
                })

    scores.sort(key=lambda x: x["score"], reverse=True)

    medals = ["🥇", "🥈", "🥉"]
    class_colors = {
        "Death Knight": 0xC41E3A, "Demon Hunter": 0xA330C9, "Druid": 0xFF7C0A,
        "Evoker": 0x33937F, "Hunter": 0xAAD372, "Mage": 0x3FC7EB,
        "Monk": 0x00FF98, "Paladin": 0xF48CBA, "Priest": 0xFFFFFF,
        "Rogue": 0xFFF468, "Shaman": 0x0070DD, "Warlock": 0x8788EE,
        "Warrior": 0xC69B3A,
    }
    top_class = scores[0]["class"] if scores else "Warrior"
    embed_color = class_colors.get(top_class, 0xF5A623)

    embed = discord.Embed(
        title="🏆 Mythic+ Score Leaderboard",
        description=f"**Season rankings for this server**\nUpdated <t:{int(datetime.utcnow().timestamp())}:R>",
        color=embed_color,
    )

    rows = []
    for i, entry in enumerate(scores[:15]):  # top 15
        medal = medals[i] if i < 3 else f"`#{i+1}`"
        score_fmt = f"**{entry['score']:.1f}**" if entry["score"] > 0 else "*No score*"
        char_link = f"[{entry['name']}-{entry['realm']}]({entry['profile_url']})"
        rows.append(f"{medal} {char_link} ({entry['class']}) — {score_fmt} — {entry['display']}")

    embed.add_field(name="\u200b", value="\n".join(rows) if rows else "No scores found.", inline=False)

    if scores:
        winner = scores[0]
        embed.set_footer(text=f"👑 This week's top scorer: {winner['name']}-{winner['realm']} ({winner['score']:.1f})")

    return embed, scores[0] if scores else None

# ── Weekly reset task ──────────────────────────────────────────────────────────
@tasks.loop(time=time(8, 5))  # runs every day at 08:05 UTC
async def weekly_leaderboard():
    now = datetime.now(pytz.utc)
    if now.weekday() != RESET_DAY:  # only run on Tuesday
        return

    channel = bot.get_channel(LEADERBOARD_CHANNEL_ID)
    if not channel:
        return

    await channel.send("⚙️ Weekly reset! Fetching updated M+ scores...")
    result = await build_leaderboard_embed(channel.guild)
    embed, top_entry = result

    await channel.send(embed=embed)

    # Assign top scorer role if configured
    if TOP_SCORE_ROLE_ID and top_entry:
        role = channel.guild.get_role(TOP_SCORE_ROLE_ID)
        if role:
            # Remove from everyone first
            for member in role.members:
                await member.remove_roles(role)
            # Give to winner
            winner_member = channel.guild.get_member(int(top_entry["user_id"]))
            if winner_member:
                await winner_member.add_roles(role)
                await channel.send(f"👑 {winner_member.mention} is this week's top M+ scorer!")

# ── Commands ───────────────────────────────────────────────────────────────────
@bot.tree.command(name="register", description="Register a WoW character to the leaderboard")
async def register(interaction: discord.Interaction, character: str):
    """Usage: /register Name-Realm  e.g. /register Thrall-Silvermoon"""
    await interaction.response.defer(ephemeral=True)

    if "-" not in character:
        await interaction.followup.send(
            "❌ Please use the format `Name-Realm`, e.g. `Thrall-Silvermoon`", ephemeral=True
        )
        return

    name, realm = character.split("-", 1)
    name  = name.strip().capitalize()
    realm = realm.strip().lower().replace(" ", "-")

    info = await fetch_rio_score(realm, name)
    if not info:
        await interaction.followup.send(
            f"❌ Could not find **{name}-{realm}** on Raider.IO. Check spelling and try again.",
            ephemeral=True,
        )
        return

    data = load_data()
    user_id = str(interaction.user.id)
    if user_id not in data:
        data[user_id] = []

    # Prevent duplicate
    for c in data[user_id]:
        if c["name"].lower() == name.lower() and c["realm"].lower() == realm.lower():
            await interaction.followup.send(f"⚠️ **{name}-{realm}** is already registered!", ephemeral=True)
            return

    # Cap at 3 characters per user
    if len(data[user_id]) >= 3:
        await interaction.followup.send("⚠️ You can register up to **3 characters**. Use `/unregister` to remove one first.", ephemeral=True)
        return

    data[user_id].append({"name": name, "realm": realm})
    save_data(data)

    score_data = info.get("mythic_plus_scores_by_season", [])
    score = score_data[0].get("scores", {}).get("all", 0) if score_data else 0

    embed = discord.Embed(
        title="✅ Character Registered!",
        color=0x00FF98,
    )
    embed.set_thumbnail(url=info.get("thumbnail_url", ""))
    embed.add_field(name="Character", value=f"{info['name']}-{info['realm'].title()}", inline=True)
    embed.add_field(name="Class", value=info.get("class", "Unknown"), inline=True)
    embed.add_field(name="M+ Score", value=f"{score:.1f}" if score else "None yet", inline=True)
    embed.add_field(name="Profile", value=f"[View on Raider.IO]({info.get('profile_url', '')})", inline=False)

    await interaction.followup.send(embed=embed, ephemeral=True)


@bot.tree.command(name="unregister", description="Remove a registered character")
async def unregister(interaction: discord.Interaction, character: str):
    """Usage: /unregister Name-Realm"""
    user_id = str(interaction.user.id)
    data = load_data()

    if user_id not in data or not data[user_id]:
        await interaction.response.send_message("❌ You have no registered characters.", ephemeral=True)
        return

    if "-" not in character:
        await interaction.response.send_message("❌ Use the format `Name-Realm`", ephemeral=True)
        return

    name, realm = character.split("-", 1)
    name  = name.strip().capitalize()
    realm = realm.strip().lower().replace(" ", "-")

    before = len(data[user_id])
    data[user_id] = [c for c in data[user_id] if not (c["name"].lower() == name.lower() and c["realm"].lower() == realm.lower())]

    if len(data[user_id]) == before:
        await interaction.response.send_message(f"❌ **{name}-{realm}** not found in your registrations.", ephemeral=True)
        return

    save_data(data)
    await interaction.response.send_message(f"✅ **{name}-{realm}** has been removed.", ephemeral=True)


@bot.tree.command(name="mystats", description="Check your own registered characters and scores")
async def mystats(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    user_id = str(interaction.user.id)
    data = load_data()

    if user_id not in data or not data[user_id]:
        await interaction.followup.send("You have no registered characters. Use `/register Name-Realm` to add one!", ephemeral=True)
        return

    embed = discord.Embed(title=f"📊 Your Characters", color=0x3FC7EB)
    for char in data[user_id]:
        info = await fetch_rio_score(char["realm"], char["name"])
        if not info:
            embed.add_field(name=f"{char['name']}-{char['realm']}", value="Could not fetch data", inline=False)
            continue
        score_data = info.get("mythic_plus_scores_by_season", [])
        score = score_data[0].get("scores", {}).get("all", 0) if score_data else 0
        embed.add_field(
            name=f"{info['name']}-{info['realm'].title()} ({info.get('class','?')})",
            value=f"Score: **{score:.1f}** | [Raider.IO]({info.get('profile_url','')})",
            inline=False,
        )
    await interaction.followup.send(embed=embed, ephemeral=True)


@bot.tree.command(name="leaderboard", description="Show the current M+ score leaderboard")
async def leaderboard(interaction: discord.Interaction):
    await interaction.response.defer()
    embed, _ = await build_leaderboard_embed(interaction.guild)
    await interaction.followup.send(embed=embed)


# ── Bot events ─────────────────────────────────────────────────────────────────
@bot.event
async def on_ready():
    print(f"✅ Logged in as {bot.user} ({bot.user.id})")
    await bot.tree.sync()
    print("✅ Slash commands synced")
    weekly_leaderboard.start()
    print("✅ Weekly leaderboard task started")


bot.run(DISCORD_TOKEN)
