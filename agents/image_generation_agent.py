"""Image generation agent that converts strategy into reusable visual assets."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
import random
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from integrations.local_image_adapter import LocalImageAdapter, LocalImageRequest


class ImageGenerationAgent:
    """Creates campaign image assets from text prompts via local image adapter."""

    def __init__(self, client: LocalImageAdapter) -> None:
        self.client = client
        self.logger = logging.getLogger("sponzo_growth_agent.image_generation")

    def generate_visual(
        self,
        *,
        gemini_image_prompt: str,
        output_dir: Path,
        file_stem: str,
        variant_count: int = 1,
    ) -> dict[str, Any]:
        """Generate image variants and return dashboard-friendly metadata.

        Returns a dict to keep this V1 beginner-friendly while still extensible.
        """
        request = LocalImageRequest(
            prompt=gemini_image_prompt,
            output_dir=output_dir,
            file_stem=file_stem,
            variant_count=max(1, variant_count),
        )

        results = self.client.generate_images(request)
        if results:
            primary = results[0].path
            return {
                "primary_image_path": primary,
                "variant_paths": [item.path for item in results],
                "fallback_used": False,
            }

        fallback_path = output_dir / f"{file_stem}-fallback.png"
        layout_name = self._write_fallback_png(fallback_path, gemini_image_prompt)
        self.logger.info("Fallback layout selected: %s", layout_name)
        self.logger.info("Premium editorial fallback generated ✅")
        return {
            "primary_image_path": fallback_path,
            "variant_paths": [fallback_path],
            "fallback_used": True,
        }

    @staticmethod
    def _write_fallback_png(path: Path, topic_prompt: str) -> str:
        """Render a premium 1200x1200 social creative using deterministic layout rotation."""
        width, height = 1200, 1200
        seed_material = f"{path.stem}|{topic_prompt}"
        seed_value = int(hashlib.sha256(seed_material.encode("utf-8")).hexdigest()[:8], 16)
        rng = random.Random(seed_value)

        # Brand colors
        bg_dark = (26, 27, 30)
        charcoal = (43, 45, 48)
        warm_orange = (255, 153, 102)
        cream = (255, 248, 240)

        image = Image.new("RGBA", (width, height), (*bg_dark, 255))
        draw = ImageDraw.Draw(image)

        ImageGenerationAgent._paint_gradient_backdrop(image, bg_dark, charcoal)
        ImageGenerationAgent._paint_orange_glow(image, warm_orange, rng)

        headline = ImageGenerationAgent._extract_headline(topic_prompt)
        subtext = (
            "Trust compounds when creators and sponsors align. "
            "Build category-defining partnerships with Sponzo."
        )

        # Try DM Sans / Space Mono style fallbacks with graceful fallback.
        title_font = ImageGenerationAgent._load_font(["DMSans-Bold.ttf", "Arial Bold.ttf"], 74)
        sub_font = ImageGenerationAgent._load_font(["DMSans-Regular.ttf", "Arial.ttf"], 33)
        label_font = ImageGenerationAgent._load_font(["SpaceMono-Regular.ttf", "Courier New.ttf"], 24)

        layouts = [
            ("device_hero", ImageGenerationAgent._layout_device_hero),
            ("editorial_poster", ImageGenerationAgent._layout_editorial_poster),
            ("multi_device", ImageGenerationAgent._layout_multi_device),
        ]
        layout_index = seed_value % len(layouts)
        layout_name, layout_fn = layouts[layout_index]

        layout_fn(
            image=image,
            draw=draw,
            headline=headline,
            subtext=subtext,
            title_font=title_font,
            sub_font=sub_font,
            label_font=label_font,
            colors={
                "cream": cream,
                "orange": warm_orange,
                "charcoal": charcoal,
            },
            rng=rng,
        )

        # Brand mark
        brand_text = "SPONZO"
        draw.text((80, 72), brand_text, fill=cream, font=label_font)
        draw.text((80, 104), "FOUNDER MODE", fill=warm_orange, font=label_font)

        path.parent.mkdir(parents=True, exist_ok=True)
        image.convert("RGB").save(path, format="PNG", optimize=True)
        return layout_name

    @staticmethod
    def _extract_headline(topic_prompt: str) -> str:
        text = (topic_prompt or "Creator trust compounds marketplace growth").strip()
        if len(text) > 110:
            text = text[:110].rsplit(" ", 1)[0] + "..."
        return text

    @staticmethod
    def _paint_gradient_backdrop(image: Image.Image, top_color: tuple[int, int, int], bottom_color: tuple[int, int, int]) -> None:
        width, height = image.size
        overlay = Image.new("RGB", (width, height), bottom_color)
        mask = Image.new("L", (width, height))
        mask_pixels = mask.load()
        for y in range(height):
            alpha = int(255 * (y / max(1, height - 1)))
            for x in range(width):
                mask_pixels[x, y] = alpha
        image.paste(overlay, (0, 0), mask)

        # Soft vignette
        vignette = Image.new("L", (width, height), 0)
        vdraw = ImageDraw.Draw(vignette)
        vdraw.ellipse((-180, -120, width + 180, height + 160), fill=230)
        vignette = vignette.filter(ImageFilter.GaussianBlur(120))
        shadow = Image.new("RGB", (width, height), (10, 10, 12))
        image.paste(shadow, (0, 0), vignette)

    @staticmethod
    def _paint_orange_glow(image: Image.Image, glow_color: tuple[int, int, int], rng: random.Random) -> None:
        width, height = image.size
        glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(glow)
        cx = int(width * (0.75 + rng.uniform(-0.07, 0.05)))
        cy = int(height * (0.26 + rng.uniform(-0.05, 0.06)))
        radius = int(width * 0.30)
        for i, alpha in enumerate([85, 65, 45, 28, 18]):
            r = radius + i * 34
            gdraw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(*glow_color, alpha))
        glow = glow.filter(ImageFilter.GaussianBlur(28))
        image.alpha_composite(glow.convert("RGBA"))

    @staticmethod
    def _layout_device_hero(
        *,
        image: Image.Image,
        draw: ImageDraw.ImageDraw,
        headline: str,
        subtext: str,
        title_font: ImageFont.ImageFont,
        sub_font: ImageFont.ImageFont,
        label_font: ImageFont.ImageFont,
        colors: dict[str, tuple[int, int, int]],
        rng: random.Random,
    ) -> None:
        width, height = image.size
        cream = colors["cream"]
        orange = colors["orange"]

        # Glass panel
        panel = Image.new("RGBA", image.size, (0, 0, 0, 0))
        pdraw = ImageDraw.Draw(panel)
        pdraw.rounded_rectangle((70, 260, 690, 1030), radius=34, fill=(255, 255, 255, 26), outline=(255, 255, 255, 60), width=2)
        panel = panel.filter(ImageFilter.GaussianBlur(0.6))
        image.alpha_composite(panel)

        # Device hero silhouette
        draw.rounded_rectangle((730, 190, 1110, 980), radius=42, fill=(25, 26, 29), outline=(255, 255, 255), width=2)
        draw.rounded_rectangle((765, 255, 1075, 905), radius=26, fill=(38, 40, 45))
        draw.rounded_rectangle((805, 318, 1030, 360), radius=18, fill=(255, 153, 102))
        draw.rounded_rectangle((805, 386, 1030, 730), radius=20, fill=(58, 60, 66))
        draw.rounded_rectangle((805, 756, 1030, 816), radius=16, fill=(80, 84, 92))

        ImageGenerationAgent._draw_wrapped_text(draw, headline, 115, 340, 530, title_font, cream, line_spacing=16)
        ImageGenerationAgent._draw_wrapped_text(draw, subtext, 115, 730, 520, sub_font, cream, line_spacing=10)
        draw.text((115, 980), "READ THE PLAYBOOK", fill=orange, font=label_font)

    @staticmethod
    def _layout_editorial_poster(
        *,
        image: Image.Image,
        draw: ImageDraw.ImageDraw,
        headline: str,
        subtext: str,
        title_font: ImageFont.ImageFont,
        sub_font: ImageFont.ImageFont,
        label_font: ImageFont.ImageFont,
        colors: dict[str, tuple[int, int, int]],
        rng: random.Random,
    ) -> None:
        width, height = image.size
        cream = colors["cream"]
        orange = colors["orange"]

        # Editorial bars
        for i in range(6):
            y = 260 + i * 118
            alpha = 80 - i * 9
            bar = Image.new("RGBA", image.size, (0, 0, 0, 0))
            bdraw = ImageDraw.Draw(bar)
            bdraw.rectangle((72, y, width - 72, y + 56), fill=(255, 255, 255, max(8, alpha)))
            image.alpha_composite(bar)

        draw.rounded_rectangle((84, 150, width - 84, 1050), radius=24, outline=(255, 255, 255), width=2)
        draw.text((112, 188), "STRATEGIC MEMO", fill=orange, font=label_font)

        ImageGenerationAgent._draw_wrapped_text(draw, headline.upper(), 112, 290, width - 224, title_font, cream, line_spacing=18)
        ImageGenerationAgent._draw_wrapped_text(draw, subtext, 112, 838, width - 240, sub_font, cream, line_spacing=10)
        draw.text((112, 1000), "SPONZO / CREATOR ECONOMY", fill=orange, font=label_font)

    @staticmethod
    def _layout_multi_device(
        *,
        image: Image.Image,
        draw: ImageDraw.ImageDraw,
        headline: str,
        subtext: str,
        title_font: ImageFont.ImageFont,
        sub_font: ImageFont.ImageFont,
        label_font: ImageFont.ImageFont,
        colors: dict[str, tuple[int, int, int]],
        rng: random.Random,
    ) -> None:
        width, height = image.size
        cream = colors["cream"]
        orange = colors["orange"]

        # Multi-device silhouettes
        devices = [
            (130, 330, 440, 940, 30),
            (455, 260, 760, 1000, 34),
            (780, 370, 1080, 930, 28),
        ]
        for x1, y1, x2, y2, r in devices:
            draw.rounded_rectangle((x1, y1, x2, y2), radius=r, fill=(30, 31, 35), outline=(255, 255, 255), width=2)
            draw.rounded_rectangle((x1 + 24, y1 + 50, x2 - 24, y2 - 26), radius=max(12, r - 8), fill=(46, 49, 55))

        # Glass cards
        card_layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
        cdraw = ImageDraw.Draw(card_layer)
        cdraw.rounded_rectangle((86, 102, 1110, 282), radius=26, fill=(255, 255, 255, 28), outline=(255, 255, 255, 68), width=2)
        cdraw.rounded_rectangle((86, 988, 1110, 1120), radius=22, fill=(255, 153, 102, 36), outline=(255, 153, 102, 118), width=2)
        image.alpha_composite(card_layer)

        ImageGenerationAgent._draw_wrapped_text(draw, headline, 118, 132, 948, title_font, cream, line_spacing=16)
        ImageGenerationAgent._draw_wrapped_text(draw, subtext, 118, 1018, 936, sub_font, cream, line_spacing=10)
        draw.text((118, 1088), "BUILT FOR LINKEDIN + INSTAGRAM", fill=orange, font=label_font)

    @staticmethod
    def _draw_wrapped_text(
        draw: ImageDraw.ImageDraw,
        text: str,
        x: int,
        y: int,
        max_width: int,
        font: ImageFont.ImageFont,
        color: tuple[int, int, int],
        line_spacing: int,
    ) -> None:
        words = text.split()
        lines: list[str] = []
        current: list[str] = []
        for word in words:
            candidate = " ".join(current + [word])
            bbox = draw.textbbox((0, 0), candidate, font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                current.append(word)
            else:
                if current:
                    lines.append(" ".join(current))
                current = [word]
        if current:
            lines.append(" ".join(current))

        cursor_y = y
        for line in lines[:6]:
            draw.text((x, cursor_y), line, fill=color, font=font)
            hbox = draw.textbbox((x, cursor_y), line, font=font)
            cursor_y += (hbox[3] - hbox[1]) + line_spacing

    @staticmethod
    def _load_font(candidates: list[str], size: int) -> ImageFont.ImageFont:
        for name in candidates:
            try:
                return ImageFont.truetype(name, size)
            except Exception:
                continue
        return ImageFont.load_default()
