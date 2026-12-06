"""String lookup for API output. All wording lives in i18n/*.json."""

from __future__ import annotations

from app.engine.knowledge import Knowledge


class _Params(dict[str, str]):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def t(kb: Knowledge, lang: str, key: str, params: dict[str, str] | None = None) -> str:
    """Look up a string for ``lang`` (falling back to English) and fill its placeholders."""
    table = kb.i18n.get(lang) or kb.i18n["en"]
    template = table.get(key) or kb.i18n["en"].get(key) or key
    return template.format_map(_Params(params or {})) if params else template
