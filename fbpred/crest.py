"""Tarcza drużyny i flaga ligi do list i kart: skrót nazwy na barwach klubu. To nie jest herb (herby są zastrzeżone).

Barwy znamy dla popularnych klubów; każdy inny dostaje neutralny fiolet aplikacji, żeby nie zgadywać kolorów.
"""
from __future__ import annotations

import re
import unicodedata

from markupsafe import Markup, escape

NEUTRAL = ("#5b4f70", "#fff")
COLORS: dict[str, tuple[str, str]] = {
    # Anglia
    "Arsenal": ("#d0202e", "#fff"), "Aston Villa": ("#7a1f3d", "#fff"), "Bournemouth": ("#b5121b", "#fff"), "Brentford": ("#c8102e", "#fff"),
    "Brighton": ("#1767c2", "#fff"), "Chelsea": ("#1d4fb8", "#fff"), "Coventry": ("#6cb4e8", "#10222e"), "Crystal Palace": ("#1b458f", "#fff"),
    "Everton": ("#20449c", "#fff"), "Fulham": ("#ececec", "#17181a"), "Hull": ("#f0a030", "#17181a"), "Ipswich": ("#2a4fa0", "#fff"),
    "Leeds": ("#f2f2f2", "#1d3f8f"), "Liverpool": ("#b3122c", "#fff"), "Man City": ("#7ab8e0", "#10222e"), "Man United": ("#c4161c", "#fff"),
    "Newcastle": ("#26282b", "#fff"), "Nott'm Forest": ("#cc1022", "#fff"), "Sunderland": ("#d3172e", "#fff"), "Tottenham": ("#1c2650", "#fff"),
    "West Ham": ("#7b2638", "#fff"), "Wolves": ("#f2a900", "#17181a"), "Burnley": ("#6c1d45", "#fff"),
    # Hiszpania, Niemcy
    "Real Madrid": ("#f2f2f2", "#2a2f6b"), "Barcelona": ("#8a1538", "#fff"), "Ath Madrid": ("#c8202f", "#fff"), "Ath Bilbao": ("#d2122e", "#fff"),
    "Sevilla": ("#f2f2f2", "#b8121f"), "Betis": ("#0a8a4a", "#fff"), "Valencia": ("#f2f2f2", "#17181a"), "Villarreal": ("#f5dc3c", "#17305c"),
    "Sociedad": ("#1a59a8", "#fff"), "Celta": ("#8cc4ea", "#10222e"),
    "Bayern Munich": ("#d0112b", "#fff"), "Dortmund": ("#f8dc1c", "#17181a"), "Leverkusen": ("#d6131f", "#fff"), "RB Leipzig": ("#f2f2f2", "#c4122f"),
    "Schalke 04": ("#1b4fa0", "#fff"), "Werder Bremen": ("#1a8a4e", "#fff"), "M'gladbach": ("#17181a", "#fff"), "Ein Frankfurt": ("#17181a", "#fff"),
    # Włochy, Francja, Holandia, Portugalia
    "Juventus": ("#17181a", "#fff"), "Milan": ("#b81420", "#fff"), "Inter": ("#1550a0", "#fff"), "Napoli": ("#1c86c8", "#fff"),
    "Roma": ("#8a1a2c", "#f5c242"), "Lazio": ("#8ccaf0", "#10222e"), "Fiorentina": ("#5a2d86", "#fff"), "Atalanta": ("#1d5fa8", "#fff"),
    "Paris SG": ("#14305e", "#fff"), "Marseille": ("#f2f2f2", "#1a7fb4"), "Lyon": ("#f2f2f2", "#1a3f8a"), "Monaco": ("#d3152a", "#fff"), "Lille": ("#c8152a", "#fff"),
    "Ajax": ("#f2f2f2", "#c8102e"), "Feyenoord": ("#c8102e", "#fff"), "PSV Eindhoven": ("#d81e2c", "#fff"),
    "Benfica": ("#d0141f", "#fff"), "Porto": ("#1b4a9c", "#fff"), "Sp Lisbon": ("#0a7a48", "#fff"),
}


def short(name: str) -> str:
    """Trzy litery: „Arsenal” -> ARS, „Man City” -> MCI, „Aston Villa” -> AVI."""
    plain = unicodedata.normalize("NFKD", str(name).replace("ł", "l").replace("Ł", "L")).encode("ascii", "ignore").decode()
    words = re.findall(r"[A-Za-z]+", plain.replace("'", ""))
    if not words:
        return "?"
    return (words[0][:3] if len(words) == 1 else words[0][:1] + words[1][:2]).upper()


def svg(name: str, size: int = 30) -> Markup:
    bg, fg = COLORS.get(name, NEUTRAL)
    return Markup(f'<svg class="crest" aria-hidden="true" width="{int(size)}" height="{int(size)}" viewBox="0 0 32 32">'
                  f'<path d="M4 4h24v13c0 6-5 10-12 12.5C9 27 4 23 4 17z" fill="{bg}" stroke="rgba(255,255,255,.3)"/>'
                  f'<text x="16" y="18.5" text-anchor="middle" font-size="9" font-weight="700" fill="{fg}">{escape(short(name))}</text></svg>')


_H, _V = "h", "v"                                       # pasy poziome / pionowe
FLAGS: dict[str, tuple[str, list[str]]] = {
    "ESP": (_H, ["#c60b1e", "#ffc400", "#ffc400", "#c60b1e"]), "GER": (_H, ["#1a1a1a", "#dd0000", "#ffce00"]),
    "ITA": (_V, ["#009246", "#fff", "#ce2b37"]), "FRA": (_V, ["#0055a4", "#fff", "#ef4135"]), "NED": (_H, ["#ae1c28", "#fff", "#21468b"]),
    "BEL": (_V, ["#1a1a1a", "#fae042", "#ed2939"]), "POR": (_V, ["#006600", "#006600", "#d00", "#d00", "#d00"]),
    "GRE": (_H, ["#0d5eaf", "#fff", "#0d5eaf", "#fff", "#0d5eaf"]),
}
EXTRA = {
    "ENG": '<path fill="#fff" d="M0 0h20v20H0z"/><path fill="#ce1124" d="M8 0h4v20H8zM0 8h20v4H0z"/>',
    "SCO": '<path fill="#0065bd" d="M0 0h20v20H0z"/><path stroke="#fff" stroke-width="3" d="M0 0l20 20M20 0L0 20"/>',
    "TUR": '<path fill="#e30a17" d="M0 0h20v20H0z"/><circle cx="8.500" cy="10" r="4.500" fill="#fff"/><circle cx="9.800" cy="10" r="3.600" fill="#e30a17"/><circle cx="14" cy="10" r="1.300" fill="#fff"/>',
    "EUR": '<path fill="#1f3a93" d="M0 0h20v20H0z"/><circle cx="10" cy="10" r="5.500" fill="none" stroke="#ffcc00" stroke-width="1.800" stroke-dasharray="1.500 2.820"/>',
    "": '<path fill="#6d6280" d="M0 0h20v20H0z"/><path fill="none" stroke="#fff" stroke-width="1.600" d="M10 3v14M3 10h14"/><circle cx="10" cy="10" r="6.500" fill="none" stroke="#fff" stroke-width="1.600"/>',
}


def flag(country: str) -> Markup:
    """Okrągła flaga kraju ligi (uproszczona), do kafelków i pasków lig."""
    if country in FLAGS:
        way, cols = FLAGS[country]
        w = 20 / len(cols)
        inner = "".join(f'<path fill="{c}" d="M0 {i * w:.2f}h20v{w:.2f}H0z"/>' if way == _H else f'<path fill="{c}" d="M{i * w:.2f} 0h{w:.2f}v20h-{w:.2f}z"/>'
                        for i, c in enumerate(cols))
    else:
        inner = EXTRA.get(country, EXTRA[""])
    return Markup(f'<svg class="flag" aria-hidden="true" viewBox="0 0 20 20">{inner}</svg>')
