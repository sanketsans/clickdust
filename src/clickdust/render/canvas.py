"""SVG scaffolding shared by every style: framing, screens, caption."""

from ..store import Day
from . import palette

WIDTH = 1600  # nominal output width in pixels
MIN_WIDTH = 760  # room for the caption beside the colour key, even for portrait screens


class Canvas:
    def __init__(self, day: Day):
        self.day = day
        rects = list(day.screens)
        points = [(c.x, c.y) for c in day.clicks] + [(c.x2, c.y2) for c in day.clicks]
        points += [(m.x, m.y) for m in day.moves]
        xs = [r[0] for r in rects] + [r[0] + r[2] for r in rects] + [p[0] for p in points]
        ys = [r[1] for r in rects] + [r[1] + r[3] for r in rects] + [p[1] for p in points]
        if not xs:
            xs, ys = [0, 1440], [0, 900]
        self.x0, self.y0 = min(xs), min(ys)
        self.w, self.h = max(max(xs) - self.x0, 1), max(max(ys) - self.y0, 1)
        self.unit = max(self.w, self.h * 1.6) / WIDTH  # one output pixel in screen coordinates
        extra = max(MIN_WIDTH * self.unit - self.w, 0)
        self.x0, self.w = self.x0 - extra / 2, self.w + extra
        self.defs = []
        self.items = []
        self.show_screens = True

    def add(self, element: str) -> None:
        self.items.append(element)

    def circle(self, x, y, r, fill="none", opacity=1.0, stroke=None, width=1.0) -> None:
        extra = f' stroke="{stroke}" stroke-width="{width * self.unit:.2f}" stroke-opacity="{opacity:.3f}"' if stroke else ""
        self.add(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r * self.unit:.2f}" fill="{fill}" fill-opacity="{opacity:.3f}"{extra}/>'
        )

    def line(self, x1, y1, x2, y2, stroke, opacity=1.0, width=1.0) -> None:
        self.add(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" '
            f'stroke-opacity="{opacity:.3f}" stroke-width="{width * self.unit:.2f}" stroke-linecap="round"/>'
        )

    def path(self, points, stroke, opacity=1.0, width=1.0) -> None:
        d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in points)
        self.add(
            f'<path d="{d}" fill="none" stroke="{stroke}" stroke-opacity="{opacity:.3f}" '
            f'stroke-width="{width * self.unit:.2f}" stroke-linecap="round" stroke-linejoin="round"/>'
        )

    def svg(self, caption: bool = True) -> str:
        u = self.unit
        pad, foot = 40 * u, (90 * u if caption else 0)
        vx, vy = self.x0 - pad, self.y0 - pad
        vw, vh = self.w + 2 * pad, self.h + 2 * pad + foot
        out = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vx:.1f} {vy:.1f} {vw:.1f} {vh:.1f}" '
            f'width="{WIDTH}" height="{round(WIDTH * vh / vw)}">',
            f"<defs>{''.join(self.defs)}</defs>",
            f'<rect x="{vx:.1f}" y="{vy:.1f}" width="{vw:.1f}" height="{vh:.1f}" fill="{palette.BACKGROUND}"/>',
        ]
        if self.show_screens:
            for x, y, w, h in self.day.screens:
                out.append(
                    f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{12 * u:.1f}" '
                    f'fill="{palette.SCREEN}" stroke="{palette.OUTLINE}" stroke-width="{1.5 * u:.2f}"/>'
                )
        out += self.items
        if caption:
            out += self._caption(self.y0 + self.h + pad)
        out.append("</svg>")
        return "\n".join(out)

    def _caption(self, top):
        u = self.unit
        day = self.day.date
        title = f"{day:%A} {day.day} {day:%B %Y}"
        count = len(self.day.clicks)
        font = 'font-family="ui-monospace, Menlo, monospace"'
        out = [
            f'<text x="{self.x0:.1f}" y="{top + 24 * u:.1f}" {font} font-size="{20 * u:.1f}" fill="{palette.TEXT}">{title}</text>',
            f'<text x="{self.x0:.1f}" y="{top + 48 * u:.1f}" {font} font-size="{14 * u:.1f}" fill="{palette.MUTED}">'
            f'{count:,} click{"" if count == 1 else "s"}</text>',
        ]
        # colour key: midnight to midnight
        step, left = 15 * u, self.x0 + self.w - 24 * 15 * u
        for hour in range(24):
            out.append(
                f'<rect x="{left + hour * step:.1f}" y="{top + 14 * u:.1f}" width="{step - 2 * u:.1f}" '
                f'height="{10 * u:.1f}" rx="{2 * u:.1f}" fill="{palette.at_hour(hour + 0.5)}"/>'
            )
        for hour in (0, 6, 12, 18, 24):
            anchor = "start" if hour == 0 else "end" if hour == 24 else "middle"
            out.append(
                f'<text x="{left + hour * step:.1f}" y="{top + 44 * u:.1f}" {font} font-size="{12 * u:.1f}" '
                f'text-anchor="{anchor}" fill="{palette.MUTED}">{hour:02d}h</text>'
            )
        return out
