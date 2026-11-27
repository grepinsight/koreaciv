"""Test helper: turn a synthetic dataset written with plain strings into one that follows the text contract."""

from pipeline import text_fields


def as_text(name: str, doc):
    """`doc` with every plain string at a text path wrapped as {en, ko} (an empty one becomes null), in place."""
    patterns = text_fields._compile(text_fields.TEXT.get(name, []))

    def walk(value, path):
        if isinstance(value, dict) and not text_fields.is_bi(value):
            for key, item in value.items():
                value[key] = walk(item, f"{path}.{key}" if path else str(key))
        elif isinstance(value, list):
            value[:] = [walk(item, path + "[]") for item in value]
        elif isinstance(value, str) and any(p.match(path) for p in patterns):
            return {"en": value, "ko": value} if value else None
        return value

    return walk(doc, "")
