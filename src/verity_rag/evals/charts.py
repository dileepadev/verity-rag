"""Small SVG charts for the reports, with no plotting library: a scatter of points on
two linear axes, with some points highlighted. GitHub shows SVG files inline."""

from collections.abc import Sequence
from html import escape

WIDTH, HEIGHT = 520, 380
LEFT, RIGHT, TOP, BOTTOM = 64, 24, 40, 56
TICKS = 5


def scatter_svg(
    points: Sequence[tuple[float, float]],
    *,
    title: str,
    x_label: str,
    y_label: str,
    x_range: tuple[float, float] = (0.0, 1.0),
    y_range: tuple[float, float] = (0.0, 1.0),
    highlight: Sequence[tuple[float, float]] = (),
    labels: Sequence[tuple[float, float, str]] = (),
) -> str:
    """An SVG document: grey points, highlighted points in blue, optional text labels."""

    def x_at(value: float) -> float:
        low, high = x_range
        return LEFT + (value - low) / ((high - low) or 1) * (WIDTH - LEFT - RIGHT)

    def y_at(value: float) -> float:
        low, high = y_range
        return HEIGHT - BOTTOM - (value - low) / ((high - low) or 1) * (HEIGHT - TOP - BOTTOM)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" font-family="sans-serif" font-size="12">',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="white"/>',
        f'<text x="{WIDTH / 2}" y="22" text-anchor="middle" font-size="14">{escape(title)}</text>',
    ]
    for tick in range(TICKS):
        fraction = tick / (TICKS - 1)
        x_value = x_range[0] + fraction * (x_range[1] - x_range[0])
        y_value = y_range[0] + fraction * (y_range[1] - y_range[0])
        x, y = x_at(x_value), y_at(y_value)
        parts += [
            f'<line x1="{x:.1f}" y1="{TOP}" x2="{x:.1f}" y2="{HEIGHT - BOTTOM}" stroke="#eee"/>',
            f'<line x1="{LEFT}" y1="{y:.1f}" x2="{WIDTH - RIGHT}" y2="{y:.1f}" stroke="#eee"/>',
            f'<text x="{x:.1f}" y="{HEIGHT - BOTTOM + 16}" text-anchor="middle">'
            f"{_tick(x_value)}</text>",
            f'<text x="{LEFT - 6}" y="{y + 4:.1f}" text-anchor="end">{_tick(y_value)}</text>',
        ]
    parts += [
        f'<line x1="{LEFT}" y1="{HEIGHT - BOTTOM}" x2="{WIDTH - RIGHT}" y2="{HEIGHT - BOTTOM}" '
        'stroke="#333"/>',
        f'<line x1="{LEFT}" y1="{TOP}" x2="{LEFT}" y2="{HEIGHT - BOTTOM}" stroke="#333"/>',
        f'<text x="{(LEFT + WIDTH - RIGHT) / 2}" y="{HEIGHT - 16}" text-anchor="middle">'
        f"{escape(x_label)}</text>",
        f'<text x="16" y="{(TOP + HEIGHT - BOTTOM) / 2}" text-anchor="middle" '
        f'transform="rotate(-90 16 {(TOP + HEIGHT - BOTTOM) / 2})">{escape(y_label)}</text>',
    ]
    parts += [
        f'<circle cx="{x_at(x):.1f}" cy="{y_at(y):.1f}" r="3" fill="#999" fill-opacity="0.6"/>'
        for x, y in points
    ]
    parts += [
        f'<circle cx="{x_at(x):.1f}" cy="{y_at(y):.1f}" r="5" fill="#1f6feb"/>'
        for x, y in highlight
    ]
    parts += [
        f'<text x="{x_at(x) + 7:.1f}" y="{y_at(y) - 7:.1f}">{escape(text)}</text>'
        for x, y, text in labels
    ]
    return "\n".join([*parts, "</svg>"]) + "\n"


def _tick(value: float) -> str:
    return f"{value:,.0f}" if abs(value) >= 10 else f"{value:.2f}".rstrip("0").rstrip(".")
