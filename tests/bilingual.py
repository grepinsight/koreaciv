"""Test helper: turn a synthetic dataset written with plain strings into one that follows the text contract."""

import json
from pathlib import Path

from pipeline import text_fields
from pipeline.build import lenses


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


def write_web(web_dir: Path, web: dict) -> None:
    """Write a synthetic dataset {file name: document} as the files the pipeline writes. The lens document holds one
    value per map cell and is written as the builder writes it: the index and one part per lens."""
    world = web.get("world.json")
    for name, doc in web.items():
        if doc is None:
            continue
        doc = as_text(name, doc)
        if name == lenses.INDEX:
            owner = world["owner"] if world else [0] * len(doc["lenses"][0]["values"])
            for lens in doc["lenses"]:  # a part holds whole numbers at up to four decimals, as the builder rounds
                lens["values"] = [round(v, lenses.MAX_FACTOR_DIGITS) if isinstance(v, float) else v for v in lens["values"]]
            lenses.write_split(doc, owner, web_dir)
        else:
            (Path(web_dir) / name).write_text(json.dumps(doc))
