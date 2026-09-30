"""
Permaweld Presentation Maker
1. Create new PPT from topic using AI
2. Upload old PPT → improve with new style
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import os
import io
import json
import base64
from datetime import datetime
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt
import anthropic

# ── Colors (Permaweld Premium Theme) ─────────────────────────
C_DARK   = RGBColor(0x05, 0x2E, 0x16)   # Dark green
C_MID    = RGBColor(0x14, 0x53, 0x2D)   # Mid green
C_LIGHT  = RGBColor(0x16, 0xA3, 0x4A)   # Light green
C_ACCENT = RGBColor(0x4A, 0xDE, 0x80)   # Bright green
C_WHITE  = RGBColor(0xFF, 0xFF, 0xFF)
C_GRAY   = RGBColor(0xF1, 0xF5, 0xF9)
C_TEXT   = RGBColor(0x1E, 0x29, 0x3B)
C_MUTED  = RGBColor(0x64, 0x74, 0x8B)

SLIDE_W = Inches(13.33)
SLIDE_H = Inches(7.5)


# ════════════════════════════════════════════════════════════
# HELPER FUNCTIONS
# ════════════════════════════════════════════════════════════
def add_rect(slide, left, top, width, height, color, radius=None):
    shape = slide.shapes.add_shape(
        1,  # MSO_SHAPE_TYPE.RECTANGLE
        Inches(left), Inches(top), Inches(width), Inches(height)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    return shape


def add_text(slide, text, left, top, width, height,
             size=18, bold=False, color=None, align=PP_ALIGN.LEFT):
    txBox = slide.shapes.add_textbox(
        Inches(left), Inches(top), Inches(width), Inches(height)
    )
    tf = txBox.text_frame
    tf.word_wrap = True
    p  = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = color
    return txBox


def set_bg(slide, color):
    background = slide.background
    fill = background.fill
    fill.solid()
    fill.fore_color.rgb = color


# ════════════════════════════════════════════════════════════
# SLIDE BUILDERS
# ════════════════════════════════════════════════════════════
def build_title_slide(prs, title, subtitle, company="Permaweld Pvt Ltd"):
    slide_layout = prs.slide_layouts[6]  # Blank
    slide = prs.slides.add_slide(slide_layout)
    set_bg(slide, C_DARK)

    # Full background gradient effect with shapes
    add_rect(slide, 0, 0, 13.33, 7.5, C_DARK)
    
    # Decorative circle top right
    shape = slide.shapes.add_shape(9, Inches(10), Inches(-1), Inches(4), Inches(4))
    shape.fill.solid()
    shape.fill.fore_color.rgb = C_MID
    shape.line.fill.background()

    # Decorative circle bottom left
    shape2 = slide.shapes.add_shape(9, Inches(-1), Inches(5), Inches(3), Inches(3))
    shape2.fill.solid()
    shape2.fill.fore_color.rgb = C_MID
    shape2.line.fill.background()

    # Green accent bar
    add_rect(slide, 0.8, 3.2, 0.06, 1.5, C_ACCENT)

    # Company name
    add_text(slide, company.upper(), 1.2, 1.5, 8, 0.5,
             size=11, color=C_ACCENT, align=PP_ALIGN.LEFT)

    # Title
    add_text(slide, title, 1.2, 2.2, 9, 2,
             size=44, bold=True, color=C_WHITE, align=PP_ALIGN.LEFT)

    # Subtitle
    add_text(slide, subtitle, 1.2, 4.9, 8, 0.8,
             size=18, color=RGBColor(0x86, 0xEF, 0xAC), align=PP_ALIGN.LEFT)

    # Date
    add_text(slide, datetime.now().strftime("%B %Y"), 1.2, 6.5, 4, 0.5,
             size=12, color=RGBColor(0x6B, 0x72, 0x80), align=PP_ALIGN.LEFT)

    return slide


def build_content_slide(prs, title, bullets, slide_num=1):
    slide_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(slide_layout)
    set_bg(slide, C_WHITE)

    # Top bar
    add_rect(slide, 0, 0, 13.33, 1.2, C_DARK)

    # Slide number
    add_text(slide, str(slide_num).zfill(2), 12.3, 0.25, 0.8, 0.6,
             size=22, bold=True, color=C_ACCENT, align=PP_ALIGN.RIGHT)

    # Title
    add_text(slide, title, 0.8, 0.2, 10, 0.8,
             size=26, bold=True, color=C_WHITE, align=PP_ALIGN.LEFT)

    # Content area with cards
    colors = [C_DARK, C_MID, C_LIGHT, RGBColor(0x1D, 0x4E, 0xD8)]
    
    if len(bullets) <= 3:
        # Card layout
        card_w = 3.8
        card_gap = 0.2
        for i, bullet in enumerate(bullets[:3]):
            x = 0.5 + i * (card_w + card_gap)
            add_rect(slide, x, 1.5, card_w, 4.5, colors[i % len(colors)])
            
            # Number
            add_text(slide, f"0{i+1}", x + 0.3, 1.8, 0.8, 0.8,
                     size=32, bold=True, color=C_ACCENT)
            
            # Bullet title and content
            parts = bullet.split(':', 1)
            if len(parts) == 2:
                add_text(slide, parts[0].strip(), x + 0.3, 2.8, card_w - 0.6, 0.7,
                         size=15, bold=True, color=C_WHITE)
                add_text(slide, parts[1].strip(), x + 0.3, 3.6, card_w - 0.6, 2.2,
                         size=12, color=RGBColor(0xA5, 0xD6, 0xA7))
            else:
                add_text(slide, bullet, x + 0.3, 2.8, card_w - 0.6, 3.0,
                         size=13, color=C_WHITE)
    else:
        # List layout
        add_rect(slide, 0, 0, 0.08, 7.5, C_ACCENT)
        for i, bullet in enumerate(bullets[:6]):
            y = 1.5 + i * 0.9
            # Dot
            shape = slide.shapes.add_shape(9, Inches(0.5), Inches(y + 0.15), 
                                           Inches(0.12), Inches(0.12))
            shape.fill.solid()
            shape.fill.fore_color.rgb = C_ACCENT
            shape.line.fill.background()
            # Text
            add_text(slide, bullet, 0.8, y, 11.5, 0.8,
                     size=15, color=C_TEXT)

    # Bottom bar
    add_rect(slide, 0, 7.1, 13.33, 0.4, C_GRAY)
    add_text(slide, "Permaweld Pvt Ltd — Confidential", 0.5, 7.1, 8, 0.35,
             size=9, color=C_MUTED)

    return slide


def build_section_slide(prs, section_title, section_num):
    slide_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(slide_layout)
    set_bg(slide, C_MID)

    # Big number
    add_text(slide, str(section_num).zfill(2), 0.8, 1.5, 3, 3,
             size=120, bold=True, color=RGBColor(0x16, 0xA3, 0x4A))

    # Section title
    add_text(slide, section_title, 0.8, 4.5, 10, 1.5,
             size=36, bold=True, color=C_WHITE)

    # Decorative
    add_rect(slide, 0.8, 4.2, 1.5, 0.06, C_ACCENT)

    return slide


def build_stats_slide(prs, title, stats):
    """Stats slide with big numbers"""
    slide_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(slide_layout)
    set_bg(slide, C_WHITE)

    add_rect(slide, 0, 0, 13.33, 1.2, C_DARK)
    add_text(slide, title, 0.8, 0.2, 10, 0.8,
             size=26, bold=True, color=C_WHITE)

    cols = min(len(stats), 4)
    card_w = (13.33 - 1.0) / cols
    bg_colors = [C_DARK, C_MID, RGBColor(0x1D, 0x4E, 0xD8), RGBColor(0x9A, 0x34, 0x12)]

    for i, (label, value, delta) in enumerate(stats[:4]):
        x = 0.5 + i * card_w
        add_rect(slide, x, 1.5, card_w - 0.2, 4.5, bg_colors[i % len(bg_colors)])
        add_text(slide, value, x + 0.3, 2.5, card_w - 0.6, 1.5,
                 size=48, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)
        add_text(slide, label, x + 0.3, 4.2, card_w - 0.6, 0.7,
                 size=13, color=RGBColor(0xA5, 0xD6, 0xA7), align=PP_ALIGN.CENTER)
        if delta:
            delta_color = RGBColor(0x4A, 0xDE, 0x80) if "↑" in delta or "+" in delta else RGBColor(0xF8, 0x71, 0x71)
            add_text(slide, delta, x + 0.3, 5.0, card_w - 0.6, 0.5,
                     size=11, color=delta_color, align=PP_ALIGN.CENTER)

    add_rect(slide, 0, 7.1, 13.33, 0.4, C_GRAY)
    add_text(slide, "Permaweld Pvt Ltd — Confidential", 0.5, 7.1, 8, 0.35,
             size=9, color=C_MUTED)
    return slide


def build_end_slide(prs, message="Thank You", contact=""):
    slide_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(slide_layout)
    set_bg(slide, C_DARK)

    shape = slide.shapes.add_shape(9, Inches(4.5), Inches(-1), Inches(5), Inches(5))
    shape.fill.solid()
    shape.fill.fore_color.rgb = C_MID
    shape.line.fill.background()

    add_rect(slide, 0.8, 3.2, 0.06, 1.2, C_ACCENT)
    add_text(slide, message, 1.2, 2.5, 10, 1.5,
             size=54, bold=True, color=C_WHITE, align=PP_ALIGN.LEFT)
    add_text(slide, "Permaweld Pvt Ltd", 1.2, 4.3, 8, 0.6,
             size=16, color=C_ACCENT, align=PP_ALIGN.LEFT)
    if contact:
        add_text(slide, contact, 1.2, 5.0, 8, 0.5,
                 size=13, color=RGBColor(0x86, 0xEF, 0xAC), align=PP_ALIGN.LEFT)
    return slide


# ════════════════════════════════════════════════════════════
# AI CONTENT GENERATOR
# ════════════════════════════════════════════════════════════
def generate_ppt_content(topic: str, num_slides: int = 8) -> dict:
    """Use Claude to generate PPT content"""
    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    prompt = f"""Create a professional business presentation for Permaweld Pvt Ltd.

Topic: {topic}
Number of slides: {num_slides}

Return ONLY valid JSON in this exact format:
{{
    "title": "Main presentation title",
    "subtitle": "Subtitle or tagline",
    "slides": [
        {{
            "type": "content",
            "title": "Slide title",
            "bullets": ["Point 1: Details here", "Point 2: Details here", "Point 3: Details here"]
        }},
        {{
            "type": "stats",
            "title": "Key Numbers",
            "stats": [
                ["Revenue", "₹2.3 Cr", "↑ 18%"],
                ["Clients", "142", "↑ 12 new"],
                ["Products", "25+", "Imported"],
                ["Years", "10+", "Experience"]
            ]
        }}
    ]
}}

Include a mix of content slides and stats slides.
Make content relevant to an Indian industrial company.
Return ONLY the JSON, no other text."""

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=3000,
        messages=[{"role": "user", "content": prompt}]
    )

    raw = response.content[0].text.strip()
    if "```json" in raw: raw = raw.split("```json")[1].split("```")[0]
    elif "```" in raw:   raw = raw.split("```")[1].split("```")[0]

    return json.loads(raw.strip())


# ════════════════════════════════════════════════════════════
# EXTRACT OLD PPT CONTENT
# ════════════════════════════════════════════════════════════
def extract_ppt_content(pptx_bytes: bytes) -> str:
    """Extract text content from uploaded PPT"""
    prs = Presentation(io.BytesIO(pptx_bytes))
    content = []
    for i, slide in enumerate(prs.slides, 1):
        slide_text = []
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text.strip():
                slide_text.append(shape.text.strip())
        if slide_text:
            content.append(f"Slide {i}:\n" + "\n".join(slide_text))
    return "\n\n".join(content)


def improve_ppt_content(old_content: str) -> dict:
    """Use Claude to improve old PPT content"""
    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    prompt = f"""You are a professional presentation designer.

Here is the content from an existing presentation:
{old_content}

Improve and restructure this content for Permaweld Pvt Ltd.
Make it more professional, clear, and impactful.

Return ONLY valid JSON:
{{
    "title": "Improved title",
    "subtitle": "Better subtitle",
    "slides": [
        {{
            "type": "content",
            "title": "Slide title",
            "bullets": ["Point 1: Details", "Point 2: Details"]
        }}
    ]
}}

Keep all original data but improve the presentation.
Return ONLY JSON, no other text."""

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4000,
        messages=[{"role": "user", "content": prompt}]
    )

    raw = response.content[0].text.strip()
    if "```json" in raw: raw = raw.split("```json")[1].split("```")[0]
    elif "```" in raw:   raw = raw.split("```")[1].split("```")[0]

    return json.loads(raw.strip())


# ════════════════════════════════════════════════════════════
# MASTER PPT BUILDER
# ════════════════════════════════════════════════════════════
def build_presentation(content: dict) -> bytes:
    """Build complete premium PPT from content dict"""
    prs = Presentation()
    prs.slide_width  = SLIDE_W
    prs.slide_height = SLIDE_H

    # Title slide
    build_title_slide(prs,
                      content.get("title", "Presentation"),
                      content.get("subtitle", "Permaweld Pvt Ltd"))

    # Content slides
    slide_num = 1
    for slide_data in content.get("slides", []):
        slide_type = slide_data.get("type", "content")

        if slide_type == "stats":
            build_stats_slide(prs,
                              slide_data.get("title", "Key Numbers"),
                              slide_data.get("stats", []))
        elif slide_type == "section":
            build_section_slide(prs,
                                slide_data.get("title", "Section"),
                                slide_data.get("number", slide_num))
        else:
            build_content_slide(prs,
                                slide_data.get("title", ""),
                                slide_data.get("bullets", []),
                                slide_num)
        slide_num += 1

    # End slide
    build_end_slide(prs, "Thank You",
                    content.get("contact", ""))

    # Save to bytes
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


if __name__ == "__main__":
    print("Testing presentation maker...")
    content = generate_ppt_content("Annual Business Review 2024-25", 6)
    print("Generated content:", content.get("title"))
    pptx_bytes = build_presentation(content)
    out = r"C:\Users\rajpu\Desktop\permaweld_ai\test_presentation.pptx"
    with open(out, "wb") as f:
        f.write(pptx_bytes)
    print(f"Saved: {out}")