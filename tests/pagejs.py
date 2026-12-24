"""Pomocnik testów: od 0.11.0 skrypty stron leżą w static/, więc do sprawdzania ich treści i kolejności wstawiamy je w HTML."""
import re

from fbpred import config


def with_js(html: str) -> str:
    return re.sub(r'<script src="/static/([\w.]+)\?v=[^"]*"></script>',
                  lambda m: "<script>" + (config.ROOT / "static" / m.group(1)).read_text(encoding="utf-8") + "</script>", html)
