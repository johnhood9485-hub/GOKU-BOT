# DORAEMON — Quaxly 512 MB Stable Build

Built for PUBG MOBILE / BGMI esports communities.

## Included
- Prefix + slash commands
- Scrims: create, reserve, unban, slotinfo, slotlist
- Tournament manager
- Room ID/password sharing
- Slot manager, banlog, EasyTag/TagCheck, screenshot verification modules already in the project
- Ticket system
- XP / levels / leaderboard
- Ping / status / setup / invite / source / about
- Premium status commands
- Owner sync command
- SQLite/Tortoise database with autofill
- 512 MB memory-conscious settings

## Quaxly startup
Startup command:
`sh start.sh`

The bot reads `/home/container/bot/.env` first for a non-empty token.
Do not post the bot token publicly.

## Slash commands
At startup the bot performs global sync and, if `SERVER_ID` is configured and the bot is in that server, copies the current tree to that guild and syncs it there for immediate availability.

Use `d sync guild` in the configured server for an immediate manual guild sync.
Use `d sync global` for global synchronization.

## XT ESPORTS admin panels (added)
- `/manageperms` opens an ephemeral interactive panel to choose channels/categories, permission flags, and target roles/users. The bot needs **Manage Channels** and **Manage Roles**; selected permissions are granted while unrelated overwrite values are preserved.
- `/pmanage action:<status|info|claim|transfer> [target] [duration]` displays current premium status/info. Claim and transfer are bot-owner-only. Duration examples: `30d`, `90d`, `1y`, `lifetime`. Transfer moves this server's existing premium record to the target server ID; it does not create premium from nothing.
- `/createrole name:<name> [colour:#RRGGBB] [permissions:view_channel,send_messages]` creates a role with selected supported permissions. The bot needs **Manage Roles**, and its highest role must be above the new role's intended position.

These commands are registered through the `cogs.admin_panels` extension. Restart the bot and allow application-command sync to complete. Test in a private server before using on a production server.
