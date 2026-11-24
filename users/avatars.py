import random
from io import BytesIO
from uuid import uuid4

from django.conf import settings
from django.core.files.base import ContentFile
from PIL import Image, ImageDraw, ImageFont

AVATAR_SIZE = 256
# шрифт из стартового набора, кириллица в нём есть (проверено)
FONT_PATH = settings.BASE_DIR / "static" / "fonts" / "Neue_Haas_Grotesk_Display_Pro_75_Bold.otf"
# пастельные цвета, чтобы тёмную букву было хорошо видно,
# а фон не был слишком ярким
BACKGROUND_COLORS = [
    "#F3D9C4", "#D9E8D3", "#D4E4F1", "#E8D9EE",
    "#F4E7C1", "#D3ECE8", "#F2D4D7", "#DEDCF2",
]
TEXT_COLOR = "#2B2B2B"


def _load_font(size):
    try:
        return ImageFont.truetype(str(FONT_PATH), size)
    except OSError:
        # если шрифт вдруг не найдётся, беру встроенный шрифт pillow
        return ImageFont.load_default(size=size)


def generate_avatar(name):
    # картинка с первой буквой имени на однотонном фоне
    letter = (name or "").strip()[:1].upper() or "?"
    image = Image.new("RGB", (AVATAR_SIZE, AVATAR_SIZE), random.choice(BACKGROUND_COLORS))
    draw = ImageDraw.Draw(image)
    center = AVATAR_SIZE // 2
    draw.text((center, center), letter, font=_load_font(AVATAR_SIZE // 2),
              fill=TEXT_COLOR, anchor="mm")

    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return ContentFile(buffer.getvalue(), name=f"avatar_{uuid4().hex}.png")
