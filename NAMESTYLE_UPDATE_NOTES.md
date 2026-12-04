# DORAEMON NameStyle Update

The `/namestyle` slash command provides an interactive editor for a bot's server nickname.

- The selected font is converted to Unicode characters and applied to the actual nickname.
- The selected effect is represented with supported Unicode decorations around the nickname.
- Color 1 is applied through a dedicated `DORAEMON NameStyle <bot-id>` role when the bot has Manage Roles permission.
- The role is reused and its color updated on later edits.
- The command checks Manage Nicknames permission and bot role hierarchy before changing the nickname.

## Discord limitations

Discord does not allow a bot to set a custom typeface, gradient, glow, animated effect, or per-character color on a nickname. The font choices therefore use Unicode alphabets; the effects use visible Unicode framing; and the color role supplies one solid name color. Gradient/Neon/Toon/Pop/Gummy/Prism cannot be rendered as true graphical text effects in Discord.

## Required permissions

- Manage Nicknames
- Manage Roles (optional, for the selected solid name color)

The bot's highest role must be above the target bot's highest role. The DORAEMON NameStyle role must also remain below the bot's highest role so the bot can manage it.
