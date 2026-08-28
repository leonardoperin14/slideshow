"""Pipeline de slideshows para TikTok."""
import sys

# Alguns terminais do Windows usam cp1252 e quebram ao imprimir "✓"/acentos.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # stream sem reconfigure (ex.: redirecionado)
        pass
