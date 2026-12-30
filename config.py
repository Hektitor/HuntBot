import os
import ssl
from pathlib import Path

import certifi
import discord
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env", override=True)

if not os.getenv("SSL_CERT_FILE"):
    os.environ["SSL_CERT_FILE"] = certifi.where()


def build_ssl_context() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=certifi.where())


DB_PATH = os.getenv("HUNT_DB_PATH", "hunt.db")
Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)

_guild_id_raw = os.getenv("GUILD_ID", "").strip()
GUILD_ID = discord.Object(id=int(_guild_id_raw)) if _guild_id_raw.isdigit() else None