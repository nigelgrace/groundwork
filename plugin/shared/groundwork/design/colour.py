"""Read colours and work out their contrast, as WCAG 2.2 defines it."""

import colorsys
import math
import re

Colour = tuple[float, float, float]

NAMES = {
    "white": "#ffffff",
    "black": "#000000",
    "red": "#ff0000",
    "green": "#008000",
    "blue": "#0000ff",
    "yellow": "#ffff00",
    "orange": "#ffa500",
    "purple": "#800080",
    "gray": "#808080",
    "grey": "#808080",
    "silver": "#c0c0c0",
    "lightgray": "#d3d3d3",
    "lightgrey": "#d3d3d3",
    "darkgray": "#a9a9a9",
    "darkgrey": "#a9a9a9",
}
HEX = re.compile(r"#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b", re.IGNORECASE)
CALL = re.compile(r"(rgb|hsl|oklch)a?\(([^()]*)\)", re.IGNORECASE)


def read_hex(text: str) -> Colour | None:
    """Read "#abc" or "#aabbcc". See-through colours depend on what is behind them."""
    digits = text[1:]
    if len(digits) in {3, 4}:
        digits = "".join(d * 2 for d in digits)
    if len(digits) == 8 and digits[6:].lower() != "ff":
        return None
    red, green, blue = (int(digits[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return red, green, blue


def read_number(text: str, whole: float) -> float:
    """Read "50%" as a share of the whole, or a plain number."""
    if text.endswith("%"):
        return float(text[:-1]) / 100 * whole
    return float(text.removesuffix("deg"))


def from_oklch(light: float, strength: float, hue: float) -> Colour:
    """Turn an OKLCH colour, as shadcn/ui uses, into red, green and blue."""
    a = strength * math.cos(math.radians(hue))
    b = strength * math.sin(math.radians(hue))
    long = (light + 0.3963377774 * a + 0.2158037573 * b) ** 3
    medium = (light - 0.1055613458 * a - 0.0638541728 * b) ** 3
    short = (light - 0.0894841775 * a - 1.2914855480 * b) ** 3
    parts = (
        4.0767416621 * long - 3.3077115913 * medium + 0.2309699292 * short,
        -1.2684380046 * long + 2.6097574011 * medium - 0.3413193965 * short,
        -0.0041960863 * long - 0.7034186147 * medium + 1.7076147010 * short,
    )
    red, green, blue = (
        12.92 * p if p <= 0.0031308 else 1.055 * p ** (1 / 2.4) - 0.055
        for p in (min(1.0, max(0.0, p)) for p in parts)
    )
    return red, green, blue


def read_colour(text: str) -> Colour | None:
    """Return a colour, or None if it is see-through or we cannot read it."""
    text = text.strip().lower()
    text = NAMES.get(text, text)
    if HEX.fullmatch(text):
        return read_hex(text)
    call = CALL.fullmatch(text)
    if not call:
        return None
    parts = [p for p in re.split(r"[\s,/]+", call[2].strip()) if p]
    try:
        if len(parts) == 4 and read_number(parts.pop(), 1) < 1:
            return None
        first, second, third = parts
        if call[1] == "rgb":
            red, green, blue = (read_number(p, 255) / 255 for p in parts)
            return red, green, blue
        if call[1] == "hsl":
            hue = read_number(first, 360) / 360 % 1
            return colorsys.hls_to_rgb(hue, read_number(third, 1), read_number(second, 1))
        return from_oklch(read_number(first, 1), read_number(second, 0.4), read_number(third, 360))
    except ValueError:
        return None


def brightness(colour: Colour) -> float:
    """Return how bright a colour looks, from 0 to 1."""
    parts = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in colour)
    return sum(p * share for p, share in zip(parts, (0.2126, 0.7152, 0.0722), strict=True))


def contrast(first: Colour, second: Colour) -> float:
    """Return the contrast, from 1 (the same) to 21 (black on white)."""
    dark, light = sorted((brightness(first), brightness(second)))
    return (light + 0.05) / (dark + 0.05)


# Roles ------------------------------------------------------------------------

TEXT, SHAPE = 4.5, 3.0

# Which colours sit on which, and how clear each pair must be.
PAIRS = [
    ("text", "background", TEXT),
    ("text", "surface", TEXT),
    ("muted text", "background", TEXT),
    ("muted text", "surface", TEXT),
    ("structure text", "structure", TEXT),
    ("accent text", "accent", TEXT),
    ("accent", "background", SHAPE),
    ("control border", "background", SHAPE),
    ("control border", "surface", SHAPE),
    *((name, back, TEXT) for name in ("error", "success", "warning") for back in ("background",)),
    *((name, back, TEXT) for name in ("error", "success", "warning") for back in ("surface",)),
]
ROLES = sorted({role for pair in PAIRS for role in pair[:2]})


def shown(ratio: float) -> str:
    """Return a contrast without rounding a failure up to a pass."""
    return f"{math.floor(ratio * 10) / 10:g} to 1"


def faulty_pairs(colours: dict[str, str]) -> list[str]:
    """Return each pair of colours that is too hard to see."""
    problems = []
    for front, back, needed in PAIRS:
        first, second = read_colour(colours.get(front, "")), read_colour(colours.get(back, ""))
        if first and second and (ratio := contrast(first, second)) < needed:
            problems.append(
                f"{front} {colours[front]} on {back} {colours[back]} is {shown(ratio)}. "
                f"It needs {needed:g} to 1"
            )
    return problems
