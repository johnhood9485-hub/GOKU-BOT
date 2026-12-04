# DORAEMON installation (this ZIP build)

This package is the DORAEMON SQLite build. It does **not** use the older Quo `src/` layout or PostgreSQL configuration from the upstream-style documentation.

## Requirements
- Python 3.11 or newer (Python 3.12 is the version noted by this package's requirements file).
- A Discord application and bot token. Enable **Server Members Intent** and **Message Content Intent** in the Discord Developer Portal.

## Install
1. Upload and extract this ZIP so `bot.py`, `config.py`, `cogs/`, `core/`, and `models/` are in the same `bot/` directory.
2. Install packages: `python -m pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and set `DISCORD_TOKEN`. Set `OWNER_ID` and optional `DEVS` to numeric Discord user IDs.
4. Invite the bot with the `bot` and `applications.commands` scopes and the permissions required by the features you plan to use.
5. Start it with `python bot.py`.

The SQLite database is created automatically on first startup. Set `DATABASE_PATH` only if you want a different database filename or absolute path. Do not add PostgreSQL credentials to this build.

## Important configuration
- `ERROR_LOG` should be a Discord webhook URL if you want `/report` to deliver reports.
- `REPOSITORY` should be the full Git repository URL if you want `/contributors` to link to the contributor page.
- `SERVER_ID`, `PREMIUM_ROLE`, `VOTER_ROLE`, and `TOURNEY_CSV_CHANNEL` must be numeric Discord IDs when configured.
- `BOT_STATUS` accepts `online`, `idle`, `dnd`, or `invisible`.

## Commands restored in this repair
- `qsetup` is an alias for `setup`.
- `ssidp` is a prefix-command alias for the existing tier-wise `didp` IDP dashboard.
- `report` sends a report to the configured `ERROR_LOG` webhook.
- `contributors` links to the repository contributor page when `REPOSITORY` is set.
- Developer-only commands `listservers`, `leaveserver`, and `rempremium user|server ID` are registered through the Quomisc extension.
- `blacklist` is an alias for the existing `bl` blocklist group.

Developer commands require the caller to be listed in `OWNER_ID`, `DEVS`, or marked `is_dev` in the database.

## Notes
- `senddrop` is not restored as a standalone command in this build. The existing scrim UI includes a team drop-location button and map/drop configuration button.
- `pmanage` is an application command in `admin_panels.py`; the old `pctl` / `premiumctl` names are not aliases in this build.
- Do not upload a populated `.env` or live database files into a public repository.
