import os
import ssl
import certifi
from dotenv import load_dotenv
from commands import tester, admin

load_dotenv()

from config import DB_PATH, GUILD_ID
from db import init_db
from client import HuntBot



def main() -> None:
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise RuntimeError("DISCORD_TOKEN missing from .env or environment")

    init_db(DB_PATH)

    # bot = HuntBot(guild_id=GUILD_ID, ssl_context=build_ssl_context())
    bot = HuntBot()
    tester.register(bot.tree, db_path=DB_PATH)
    admin.register(bot.tree, db_path=DB_PATH)

    bot.run(token)


if __name__ == "__main__":
    main()