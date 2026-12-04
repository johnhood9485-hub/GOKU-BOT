# Quaxly setup

1. Stop the server.
2. Extract this package into `/home/container/`.
3. Keep your existing `bot/doraemon.db` if you want existing data.
4. Edit `/home/container/bot/.env`.
5. Put the complete raw Discord Bot Token in `DISCORD_TOKEN=`.
6. Ensure Quaxly Environment does not contain a conflicting token value; an empty environment token is safe with this build, but removing it is recommended.
7. Start command: `sh start.sh`.
8. After login, run `d sync guild` in the configured test server.

Do not share the token in screenshots or chat.
