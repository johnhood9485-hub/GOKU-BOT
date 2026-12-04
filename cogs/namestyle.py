import io
import math
import os
import re
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands
from PIL import Image, ImageDraw, ImageFilter, ImageFont


FONT_OPTIONS: list[tuple[str, str]] = [
    ("gg_sans", "GG Sans"),
    ("tempo", "Tempo"),
    ("sakura", "Sakura"),
    ("jellybean", "Jellybean"),
    ("modern", "Modern"),
    ("medieval", "Medieval"),
    ("8bit", "8Bit"),
    ("vampyre", "Vampyre"),
    ("monkey_bars", "Monkey Bars"),
    ("mainframe", "Mainframe"),
    ("headbang", "Headbang"),
    ("journal", "Journal"),
]

EFFECT_OPTIONS: list[tuple[str, str]] = [
    ("solid", "Solid"),
    ("gradient", "Gradient"),
    ("neon", "Neon"),
    ("toon", "Toon"),
    ("pop", "Pop"),
    ("gummy", "Gummy"),
    ("prism", "Prism"),
]

NICKNAME_FONT_MAP: dict[str, str] = {
    # Discord's UI font cannot be changed per member. These Unicode alphabets
    # make the selected font visibly different in the actual nickname.
    "gg_sans": "sans",
    "tempo": "italic_sans",
    "sakura": "script",
    "jellybean": "bold_sans",
    "modern": "double_struck",
    "medieval": "fraktur",
    "8bit": "mono",
    "vampyre": "bold_fraktur",
    "monkey_bars": "bold_serif",
    "mainframe": "fullwidth",
    "headbang": "bold_italic",
    "journal": "italic_serif",
}


def _translation(upper: str, lower: str, digits: str = "") -> dict[int, str]:
    source = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    target = upper + lower + (digits or "0123456789")
    return str.maketrans(source, target)


_FONT_TABLES = {
    "bold_sans": _translation(
        "𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭",
        "𝗮𝗯𝗰𝗱𝗲𝗳𝗴𝗵𝗶𝗷𝗸𝗹𝗺𝗻𝗼𝗽𝗾𝗿𝘀𝘁𝘂𝘃𝘄𝘅𝘆𝘇",
        "𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵",
    ),
    "italic_sans": str.maketrans(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝘈𝘉𝘊𝘋𝘌𝘍𝘎𝘏𝘐𝘑𝘒𝘓𝘔𝘕𝘖𝘗𝘘𝘙𝘚𝘛𝘜𝘝𝘞𝘟𝘠𝘡𝘢𝘣𝘤𝘥𝘦𝘧𝘨𝘩𝘪𝘫𝘬𝘭𝘮𝘯𝘰𝘱𝘲𝘳𝘴𝘵𝘶𝘷𝘸𝘹𝘺𝘻",
    ),
    "bold_italic": str.maketrans(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝘼𝘽𝘾𝘿𝙀𝙁𝙂𝙃𝙄𝙅𝙆𝙇𝙈𝙉𝙊𝙋𝙌𝙍𝙎𝙏𝙐𝙑𝙒𝙓𝙔𝙕𝙖𝙗𝙘𝙙𝙚𝙛𝙜𝙝𝙞𝙟𝙠𝙡𝙢𝙣𝙤𝙥𝙦𝙧𝙨𝙩𝙪𝙫𝙬𝙭𝙮𝙯",
    ),
    "mono": _translation(
        "𝙰𝙱𝙲𝙳𝙴𝙵𝙶𝙷𝙸𝙹𝙺𝙻𝙼𝙽𝙾𝙿𝚀𝚁𝚂𝚃𝚄𝚅𝚆𝚇𝚈𝚉",
        "𝚊𝚋𝚌𝚍𝚎𝚏𝚐𝚑𝚒𝚓𝚔𝚕𝚖𝚗𝚘𝚙𝚚𝚛𝚜𝚝𝚞𝚟𝚠𝚡𝚢𝚣",
        "𝟶𝟷𝟸𝟹𝟺𝟻𝟼𝟽𝟾𝟿",
    ),
    "script": str.maketrans(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝒜𝐵𝒞𝒟𝐸𝐹𝒢𝐻𝐼𝒥𝒦𝐿𝑀𝒩𝒪𝒫𝒬𝑅𝒮𝒯𝒰𝒱𝒲𝒳𝒴𝒵𝒶𝒷𝒸𝒹𝑒𝒻𝑔𝒽𝒾𝒿𝓀𝓁𝓂𝓃𝑜𝓅𝓆𝓇𝓈𝓉𝓊𝓋𝓌𝓍𝓎𝓏",
    ),
    "fraktur": str.maketrans(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝔄𝔅ℭ𝔇𝔈𝔉𝔊ℌℑ𝔍𝔎𝔏𝔐𝔑𝔒𝔓𝔔ℜ𝔖𝔗𝔘𝔙𝔚𝔛𝔜ℨ𝔞𝔟𝔠𝔡𝔢𝔣𝔤𝔥𝔦𝔧𝔨𝔩𝔪𝔫𝔬𝔭𝔮𝔯𝔰𝔱𝔲𝔳𝔴𝔵𝔶𝔷",
    ),
    "bold_fraktur": str.maketrans(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝕬𝕭𝕮𝕯𝕰𝕱𝕲𝕳𝕴𝕵𝕶𝕷𝕸𝕹𝕺𝕻𝕼𝕽𝕾𝕿𝖀𝖁𝖂𝖃𝖄𝖅𝖆𝖇𝖈𝖉𝖊𝖋𝖌𝖍𝖎𝖏𝖐𝖑𝖒𝖓𝖔𝖕𝖖𝖗𝖘𝖙𝖚𝖛𝖜𝖝𝖞𝖟",
    ),
    "sans": _translation(
        "𝖠𝖡𝖢𝖣𝖤𝖥𝖦𝖧𝖨𝖩𝖪𝖫𝖬𝖭𝖮𝖯𝖰𝖱𝖲𝖳𝖴𝖵𝖶𝖷𝖸𝖹",
        "𝖺𝖻𝖼𝖽𝖾𝖿𝗀𝗁𝗂𝗃𝗄𝗅𝗆𝗇𝗈𝗉𝗊𝗋𝗌𝗍𝗎𝗏𝗐𝗑𝗒𝗓",
        "𝟢𝟣𝟤𝟥𝟦𝟧𝟨𝟩𝟪𝟫",
    ),
    "double_struck": str.maketrans(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝔸𝔹ℂ𝔻𝔼𝔽𝔾ℍ𝕀𝕁𝕂𝕃𝕄ℕ𝕆ℙℚℝ𝕊𝕋𝕌𝕍𝕎𝕏𝕐ℤ𝕒𝕓𝕔𝕕𝕖𝕗𝕘𝕙𝕚𝕛𝕜𝕝𝕞𝕟𝕠𝕡𝕢𝕣𝕤𝕥𝕦𝕧𝕨𝕩𝕪𝕫",
    ),
    "italic_serif": str.maketrans(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        "𝐴𝐵𝐶𝐷𝐸𝐹𝐺𝐻𝐼𝐽𝐾𝐿𝑀𝑁𝑂𝑃𝑄𝑅𝑆𝑇𝑈𝑉𝑊𝑋𝑌𝑍𝑎𝑏𝑐𝑑𝑒𝑓𝑔ℎ𝑖𝑗𝑘𝑙𝑚𝑛𝑜𝑝𝑞𝑟𝑠𝑡𝑢𝑣𝑤𝑥𝑦𝑧",
    ),
    "bold_serif": _translation(
        "𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙",
        "𝐚𝐛𝐜𝐝𝐞𝐟𝐠𝐡𝐢𝐣𝐤𝐥𝐦𝐧𝐨𝐩𝐪𝐫𝐬𝐭𝐮𝐯𝐰𝐱𝐲𝐳",
        "𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗",
    ),
    "fullwidth": str.maketrans(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
        "ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ０１２３４５６７８９",
    ),
}

# Discord does not support true gradients/glows in nicknames. These effects
# use visible Unicode framing; the selected Color 1 is also applied through
# a member-specific role when the bot has Manage Roles permission.
_EFFECT_FRAMES = {
    "solid": ("", ""),
    "gradient": ("✦ ", " ✦"),
    "neon": ("⚡", "⚡"),
    "toon": ("『", "』"),
    "pop": ("★", "★"),
    "gummy": ("꒰", "꒱"),
    "prism": ("✧", "✧"),
}


def style_nickname_text(text: str, font_key: str, effect_key: str = "solid") -> str:
    mode = NICKNAME_FONT_MAP.get(font_key, "bold_sans")
    styled = text.translate(_FONT_TABLES.get(mode, _FONT_TABLES["bold_sans"]))
    prefix, suffix = _EFFECT_FRAMES.get(effect_key, ("", ""))
    # Discord nickname limit is 32 characters. Preserve both decorations.
    available = max(0, 32 - len(prefix) - len(suffix))
    return f"{prefix}{styled[:available]}{suffix}"

def hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    cleaned = hex_str.strip().lstrip("#")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def parse_hex(raw: str) -> Optional[str]:
    cleaned = raw.strip().lstrip("#").lower()
    if re.fullmatch(r"[0-9a-f]{6}", cleaned):
        return f"#{cleaned}"
    return None


def load_pil_font(font_key: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_paths_by_style: dict[str, list[str]] = {
        "gg_sans": ["data/font/robo-bold.ttf", "data/font/Ubuntu-Regular.ttf"],
        "tempo": ["data/font/robo-italic.ttf", "data/font/Ubuntu-Regular.ttf"],
        "sakura": ["data/font/robo-italic.ttf", "data/font/Ubuntu-Regular.ttf"],
        "jellybean": ["data/font/robo-bold.ttf", "data/font/Ubuntu-Regular.ttf"],
        "modern": ["data/font/Ubuntu-Regular.ttf", "data/font/robo-bold.ttf"],
        "medieval": ["data/font/robo-bold.ttf"],
        "8bit": ["data/font/Ubuntu-Regular.ttf"],
        "vampyre": ["data/font/robo-bold.ttf"],
        "monkey_bars": ["data/font/robo-bold.ttf"],
        "mainframe": ["data/font/Ubuntu-Regular.ttf"],
        "headbang": ["data/font/robo-bold.ttf"],
        "journal": ["data/font/robo-italic.ttf", "data/font/Ubuntu-Regular.ttf"],
    }
    candidates = font_paths_by_style.get(font_key, []) + [
        "data/font/robo-bold.ttf",
        "data/font/Ubuntu-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def draw_styled_word(
    canvas: Image.Image,
    xy: tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    effect_key: str,
    color1_hex: str,
    color2_hex: str,
    anchor: str = "mm",
) -> None:
    c1 = hex_to_rgb(color1_hex)
    c2 = hex_to_rgb(color2_hex)
    draw = ImageDraw.Draw(canvas)
    bbox = draw.textbbox(xy, text, font=font, anchor=anchor)
    x0, y0, x1, y1 = bbox
    w = max(1, x1 - x0 + 24)
    h = max(1, y1 - y0 + 24)

    mask = Image.new("L", (w, h), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.text((12, 12), text, font=font, fill=255)

    fill_img = Image.new("RGBA", (w, h), (*c1, 255))
    if effect_key == "gradient":
        grad = Image.new("RGBA", (w, h))
        gdraw = ImageDraw.Draw(grad)
        for x in range(w):
            t = x / max(1, w - 1)
            r = int(c1[0] * (1 - t) + c2[0] * t)
            g = int(c1[1] * (1 - t) + c2[1] * t)
            b = int(c1[2] * (1 - t) + c2[2] * t)
            gdraw.line([(x, 0), (x, h)], fill=(r, g, b, 255))
        fill_img = grad
    elif effect_key == "prism":
        prism = Image.new("RGBA", (w, h))
        pdraw = ImageDraw.Draw(prism)
        for x in range(w):
            t = (x / max(1, w - 1)) * 2 * math.pi
            r = int(155 + 100 * math.sin(t))
            g = int(155 + 100 * math.sin(t + 2.09))
            b = int(155 + 100 * math.sin(t + 4.18))
            pdraw.line([(x, 0), (x, h)], fill=(r, g, b, 255))
        fill_img = prism

    paste_pos = (x0 - 12, y0 - 12)

    if effect_key == "neon":
        glow = Image.new("RGBA", (w, h), (*c1, 0))
        glow.putalpha(mask)
        glow_blurred = glow.filter(ImageFilter.GaussianBlur(radius=7))
        canvas.alpha_composite(glow_blurred, paste_pos)
        canvas.alpha_composite(glow_blurred, paste_pos)
    elif effect_key == "toon":
        outline_mask = mask.filter(ImageFilter.MaxFilter(5))
        outline = Image.new("RGBA", (w, h), (15, 16, 20, 255))
        canvas.paste(outline, paste_pos, outline_mask)
    elif effect_key == "pop":
        shadow = Image.new("RGBA", (w, h), (*c2, 230))
        canvas.paste(shadow, (paste_pos[0] + 4, paste_pos[1] + 4), mask)
    elif effect_key == "gummy":
        glow = Image.new("RGBA", (w, h), (*c1, 140))
        glow.putalpha(mask.point(lambda p: int(p * 0.55)))
        canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(radius=3)), paste_pos)

    canvas.paste(fill_img, paste_pos, mask)


def render_preview_card(
    bot_name: str,
    bot_tag: str,
    font_key: str,
    font_label: str,
    effect_key: str,
    effect_label: str,
    color1: str,
    color2: str,
    avatar_bytes: Optional[bytes] = None,
) -> io.BytesIO:
    width, height = 760, 320
    img = Image.new("RGBA", (width, height), (30, 31, 34, 255))
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle([24, 52, width - 24, height - 18], radius=18, fill=(17, 18, 20, 255))

    av_size = 104
    av_x, av_y = 44, 18
    draw.ellipse([av_x - 5, av_y - 5, av_x + av_size + 5, av_y + av_size + 5], fill=(30, 31, 34, 255))
    if avatar_bytes:
        try:
            av = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((av_size, av_size))
            av_mask = Image.new("L", (av_size, av_size), 0)
            ImageDraw.Draw(av_mask).ellipse([0, 0, av_size, av_size], fill=255)
            img.paste(av, (av_x, av_y), av_mask)
        except Exception:
            draw.ellipse([av_x, av_y, av_x + av_size, av_y + av_size], fill=(88, 101, 242, 255))
    else:
        draw.ellipse([av_x, av_y, av_x + av_size, av_y + av_size], fill=(88, 101, 242, 255))

    draw.ellipse([av_x + av_size - 24, av_y + av_size - 24, av_x + av_size + 2, av_y + av_size + 2], fill=(17, 18, 20, 255))
    draw.ellipse([av_x + av_size - 20, av_y + av_size - 20, av_x + av_size - 2, av_y + av_size - 2], fill=(242, 63, 67, 255))

    name_font = load_pil_font(font_key, 30)
    tag_font = load_pil_font("modern", 16)
    draw_styled_word(img, (172, 86), bot_name, name_font, effect_key, color1, color2, anchor="lm")
    draw.text((172, 114), bot_tag, font=tag_font, fill=(181, 186, 193, 255))

    draw.rounded_rectangle([44, 146, 468, height - 36], radius=12, fill=(24, 25, 28, 255))
    label_font = load_pil_font("gg_sans", 12)
    body_font = load_pil_font("modern", 15)
    draw.text((62, 162), "ABOUT", font=label_font, fill=(148, 155, 164, 255))
    draw.text((62, 186), "Display Name Style Live Preview", font=body_font, fill=(219, 222, 225, 255))
    draw.text((62, 208), f"Nickname: {style_nickname_text(bot_name, font_key, effect_key)}", font=body_font, fill=(181, 186, 193, 255))

    val_font = load_pil_font("gg_sans", 19)
    draw.text((494, 156), "FONT", font=label_font, fill=(148, 155, 164, 255))
    draw.text((716, 152), font_label, font=val_font, fill=(255, 255, 255, 255), anchor="ra")

    draw.text((494, 196), "EFFECT", font=label_font, fill=(148, 155, 164, 255))
    draw.text((716, 192), effect_label, font=val_font, fill=(255, 255, 255, 255), anchor="ra")

    draw.text((494, 236), "COLORS", font=label_font, fill=(148, 155, 164, 255))
    c1_rgb = hex_to_rgb(color1)
    if effect_key == "gradient":
        c2_rgb = hex_to_rgb(color2)
        draw.ellipse([664, 230, 688, 254], fill=(*c1_rgb, 255))
        draw.ellipse([694, 230, 718, 254], fill=(*c2_rgb, 255))
    else:
        draw.ellipse([694, 230, 718, 254], fill=(*c1_rgb, 255))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def render_word_banner(
    word: str,
    font_key: str,
    effect_key: str,
    color1: str,
    color2: str,
) -> io.BytesIO:
    width, height = 640, 180
    img = Image.new("RGBA", (width, height), (30, 31, 34, 255))
    font = load_pil_font(font_key, 64)
    draw_styled_word(img, (width // 2, height // 2), word, font, effect_key, color1, color2, anchor="mm")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


class NameStyleView(discord.ui.View):
    """Interactive embed-based name-style editor."""

    def __init__(
        self,
        bot: commands.Bot,
        actor: discord.Member,
        target: discord.Member,
        display_name: str,
        avatar_bytes: Optional[bytes] = None,
    ):
        super().__init__(timeout=300)
        self.bot = bot
        self.member = actor  # Only the person who opened the editor can operate it.
        self.target = target
        self.avatar_bytes = avatar_bytes
        self.display_name = display_name[:32]
        self.font_key = "jellybean"
        self.effect_key = "gradient"
        self.color1 = "#7DE7D8"
        self.color2 = "#FFFFFF"
        self.page = "preview"
        self.message: Optional[discord.WebhookMessage] = None
        self._refresh_controls()

    def _refresh_controls(self) -> None:
        self.clear_items()
        self.add_item(NameStylePageButton("Preview", "preview", self.page == "preview"))
        self.add_item(NameStylePageButton("Font", "font", self.page == "font"))
        self.add_item(NameStylePageButton("Effect", "effect", self.page == "effect"))
        self.add_item(NameStylePageButton("Colors", "colors", self.page == "colors"))
        self.add_item(NameStyleUpdateButton())

        if self.page == "font":
            self.add_item(NameStyleSelect("font"))
        elif self.page == "effect":
            self.add_item(NameStyleSelect("effect"))
        elif self.page == "colors":
            self.add_item(NameStyleColorButton())

    def _make_embed_file(self):
        font_label = dict(FONT_OPTIONS).get(self.font_key, "GG Sans")
        effect_label = dict(EFFECT_OPTIONS).get(self.effect_key, "Solid")
        bot_name = self.target.display_name
        bot_tag = f"@{self.target.name} • Bot account"
        image = render_preview_card(
            self.display_name, bot_tag, self.font_key, font_label,
            self.effect_key, effect_label, self.color1, self.color2,
            avatar_bytes=self.avatar_bytes,
        )
        file = discord.File(image, filename="namestyle-preview.png")

        headings = {
            "preview": "Preview",
            "font": "Font",
            "effect": "Effect",
            "colors": "Colors",
        }
        embed = discord.Embed(
            title=f"{bot_name} • Display Name Style",
            description=f"## {headings[self.page]}",
            color=discord.Color.from_str(self.color1),
        )
        embed.add_field(name="Name", value=f"`{discord.utils.escape_markdown(self.display_name)}`", inline=True)
        embed.add_field(name="Font", value=dict(FONT_OPTIONS).get(self.font_key, "GG Sans"), inline=True)
        embed.add_field(name="Effect", value=dict(EFFECT_OPTIONS).get(self.effect_key, "Solid"), inline=True)
        embed.add_field(name="Colors", value=f"`{self.color1}`  ·  `{self.color2}`", inline=False)
        embed.set_image(url="attachment://namestyle-preview.png")
        embed.set_footer(text="Choose a tab below, customize your style, then press Update.")
        return embed, file

    async def redraw(self, interaction: discord.Interaction) -> None:
        self._refresh_controls()
        embed, file = self._make_embed_file()
        await interaction.response.edit_message(
            embed=embed, attachments=[file], view=self
        )

    async def on_timeout(self) -> None:
        for item in self.children:
            item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass


class NameStylePageButton(discord.ui.Button):
    def __init__(self, label: str, page: str, selected: bool):
        super().__init__(
            label=label,
            style=discord.ButtonStyle.primary if selected else discord.ButtonStyle.secondary,
            row=0,
        )
        self.page = page

    async def callback(self, interaction: discord.Interaction) -> None:
        view: NameStyleView = self.view  # type: ignore
        if interaction.user.id != view.member.id:
            await interaction.response.send_message("Only the command user can edit this preview.", ephemeral=True)
            return
        view.page = self.page
        await view.redraw(interaction)


class NameStyleSelect(discord.ui.Select):
    def __init__(self, kind: str):
        self.kind = kind
        options_source = FONT_OPTIONS if kind == "font" else EFFECT_OPTIONS
        options = [
            discord.SelectOption(label=label, value=key)
            for key, label in options_source
        ]
        super().__init__(
            placeholder="Select Font Style" if kind == "font" else "Select Effect",
            min_values=1, max_values=1, options=options, row=1,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        view: NameStyleView = self.view  # type: ignore
        if interaction.user.id != view.member.id:
            await interaction.response.send_message("Only the command user can edit this preview.", ephemeral=True)
            return
        if self.kind == "font":
            view.font_key = self.values[0]
        else:
            view.effect_key = self.values[0]
        await view.redraw(interaction)


class NameStyleColorModal(discord.ui.Modal, title="Choose Name Style Colors"):
    color1 = discord.ui.TextInput(
        label="Color 1 (HEX)", placeholder="#7DE7D8", max_length=7
    )
    color2 = discord.ui.TextInput(
        label="Color 2 (HEX)", placeholder="#FFFFFF", max_length=7
    )

    def __init__(self, view: NameStyleView):
        super().__init__()
        self.editor = view
        self.color1.default = view.color1
        self.color2.default = view.color2

    async def on_submit(self, interaction: discord.Interaction) -> None:
        first = parse_hex(str(self.color1.value))
        second = parse_hex(str(self.color2.value))
        if not first or not second:
            await interaction.response.send_message(
                "Enter valid six-digit HEX colors, for example `#5865F2`.",
                ephemeral=True,
            )
            return
        self.editor.color1 = first
        self.editor.color2 = second
        self.editor.page = "colors"
        await self.editor.redraw(interaction)


class NameStyleColorButton(discord.ui.Button):
    def __init__(self):
        super().__init__(label="Edit Colors", style=discord.ButtonStyle.secondary, row=1)

    async def callback(self, interaction: discord.Interaction) -> None:
        view: NameStyleView = self.view  # type: ignore
        if interaction.user.id != view.member.id:
            await interaction.response.send_message("Only the command user can edit this preview.", ephemeral=True)
            return
        await interaction.response.send_modal(NameStyleColorModal(view))


class NameStyleUpdateButton(discord.ui.Button):
    def __init__(self):
        super().__init__(label="Update", style=discord.ButtonStyle.success, row=0)

    async def callback(self, interaction: discord.Interaction) -> None:
        view: NameStyleView = self.view  # type: ignore
        if interaction.user.id != view.member.id:
            await interaction.response.send_message("Only the command user can update this style.", ephemeral=True)
            return
        if interaction.guild is None:
            await interaction.response.send_message("This command must be used inside a server.", ephemeral=True)
            return
        if not view.target.bot:
            await interaction.response.send_message("The selected member is not a bot account.", ephemeral=True)
            return
        guild = interaction.guild
        me = guild.me
        if me is None or not me.guild_permissions.manage_nicknames:
            await interaction.response.send_message(
                "I need the **Manage Nicknames** permission to change this bot's server nickname.",
                ephemeral=True,
            )
            return
        if view.target.id != me.id and view.target.top_role >= me.top_role:
            await interaction.response.send_message(
                "I cannot manage that bot because its highest role is equal to or above my highest role. Move my bot's highest role above the target bot's roles.",
                ephemeral=True,
            )
            return

        nickname = style_nickname_text(view.display_name, view.font_key, view.effect_key)
        try:
            updated_member = await view.target.edit(
                nick=nickname,
                reason=f"Name style updated by {interaction.user} using /namestyle",
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                "Discord denied the nickname update. Check **Manage Nicknames** and the bot role hierarchy.",
                ephemeral=True,
            )
            return
        except discord.HTTPException as exc:
            await interaction.response.send_message(
                f"Discord could not update the nickname: `{str(exc)[:180]}`",
                ephemeral=True,
            )
            return

        # Apply Color 1 using a dedicated role. Discord roles only support one
        # solid color; Gradient/Neon/etc. are represented by Unicode frames.
        color_result = ""
        if me.guild_permissions.manage_roles:
            role_name = f"DORAEMON NameStyle {view.target.id}"
            style_role = discord.utils.get(guild.roles, name=role_name)
            try:
                role_color = discord.Color.from_str(view.color1)
                if style_role is None:
                    style_role = await guild.create_role(
                        name=role_name,
                        color=role_color,
                        mentionable=False,
                        reason="DORAEMON NameStyle color role",
                    )
                elif style_role.color != role_color:
                    await style_role.edit(color=role_color, reason="DORAEMON NameStyle color update")
                if style_role not in updated_member.roles:
                    await updated_member.add_roles(style_role, reason="DORAEMON NameStyle color role")
                color_result = " Color role applied."
            except (discord.Forbidden, discord.HTTPException):
                color_result = " Nickname updated, but Discord did not allow the color role to be applied."
        else:
            color_result = " Nickname updated; add **Manage Roles** to apply the selected name color."

        await interaction.response.send_message(
            f"Updated **{discord.utils.escape_markdown(view.target.display_name)}** to **{discord.utils.escape_markdown(nickname)}**.{color_result}\n\nNote: Discord supports Unicode decorations and one solid role color, not true gradient/glow text.",
            ephemeral=True,
        )


class NameStyle(commands.Cog):
    """Interactive embed-based name-style editor."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="namestyle", description="Customize the server nickname of a bot in this server.")
    @app_commands.describe(
        target="Choose the bot whose server nickname you want to style",
        name="New display name (defaults to the selected bot's current nickname)",
    )
    async def namestyle(
        self,
        interaction: discord.Interaction,
        target: discord.Member,
        name: Optional[str] = None,
    ) -> None:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "Use this command inside a server.", ephemeral=True
            )
            return
        if target.guild.id != interaction.guild.id:
            await interaction.response.send_message(
                "Choose a bot from this server.", ephemeral=True
            )
            return
        if not target.bot:
            await interaction.response.send_message(
                "The selected member is not a bot account. Select a bot from the target picker.",
                ephemeral=True,
            )
            return

        display_name = (name or target.display_name).strip()[:32]
        if not display_name:
            await interaction.response.send_message("Please provide a name to style.", ephemeral=True)
            return

        avatar_bytes = None
        try:
            avatar_bytes = await target.display_avatar.replace(size=128).read()
        except (discord.HTTPException, OSError):
            pass

        view = NameStyleView(
            self.bot, interaction.user, target, display_name, avatar_bytes
        )
        embed, file = view._make_embed_file()
        # Public response: everyone in the channel can see the embed and controls.
        await interaction.response.send_message(
            embed=embed, file=file, view=view, ephemeral=False
        )
        try:
            view.message = await interaction.original_response()
        except discord.HTTPException:
            view.message = None


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(NameStyle(bot))
