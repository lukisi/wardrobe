"""Readable Italian-style password generation for in-app user management."""

from __future__ import annotations

import secrets

# Short Italian words — easy to read/type, no ambiguous glyphs (0/O, 1/l/I).
_AGGETTIVI = (
    'alto', 'ampio', 'bello', 'calmo', 'chiaro', 'corto', 'dolce', 'fresco',
    'grande', 'lento', 'lieve', 'lungo', 'nuovo', 'piano', 'pieno', 'rapido',
    'sereno', 'solido', 'spesso', 'verde', 'vivo',
)
_NOMI = (
    'albero', 'borgo', 'campo', 'cielo', 'fiume', 'fiore', 'lago', 'libro',
    'mare', 'monte', 'noto', 'ombra', 'porto', 'ponte', 'sole', 'stella',
    'terra', 'vento', 'villa', 'volto',
)


def generate_readable_password() -> str:
    """Return a password like ``Verde-Mare-482`` (readable, copy-friendly)."""
    adj = secrets.choice(_AGGETTIVI).capitalize()
    noun = secrets.choice(_NOMI).capitalize()
    number = secrets.randbelow(900) + 100  # 100–999
    return f'{adj}-{noun}-{number}'
