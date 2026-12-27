"""Shared style choices and language validation for /settings preference commands."""

import re
from discord import app_commands

STYLE_CHOICES = [
    app_commands.Choice(name="Short", value="short"),
    app_commands.Choice(name="Normal", value="normal"),
    app_commands.Choice(name="Detailed", value="detailed"),
]
_LANGUAGE_PATTERN = re.compile(r"^[\w][\w .'-]{0,34}$", re.UNICODE)
