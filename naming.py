"""Filename templates are data. Only substitute a fixed list of plain tokens."""
from datetime import date
import re

TOKEN = re.compile(r"\{(author|id|num|date|resolution|type)\}")
INVALID = "Используйте только доступные поля и обычное имя файла без пути."


def validate(pattern):
    if not isinstance(pattern, str) or len(pattern) > 100:
        raise ValueError(INVALID)
    literal = TOKEN.sub("x", pattern)
    if pattern and (not literal.strip() or pattern != pattern.strip() or literal.lstrip().startswith((".", "-"))
                    or not re.fullmatch(r"[\w .()\-]+", literal) or '..' in literal):
        raise ValueError(INVALID)
    return pattern


def stem(pattern, grouped, author, ident, index, kind, width, height, ext):
    pattern = validate(pattern)
    resolution = f"{width}x{height}" if width and height else "original"
    if not pattern:
        pattern = ("" if grouped else "{author}_") + "{id}_{num}"
        if ext == "mp4" and width and height:
            pattern += "_{resolution}"
    values = dict(author=author, id=ident, num=f"{index+1:02}", date=date.today().isoformat(),
                  resolution=resolution, type=kind)
    text = TOKEN.sub(lambda m: values[m.group(1)], pattern).strip(" .")
    name = text.encode('utf-8')[:220].decode('utf-8', errors='ignore').rstrip(" .")
    if not name or '/' in name or chr(0) in name:
        raise ValueError(INVALID)
    return name
