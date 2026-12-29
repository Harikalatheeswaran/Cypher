"""What Cypher remembers between runs: the theme and one checkbox. Never a password, never a path."""
from __future__ import annotations

import json
import logging
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

log = logging.getLogger(__name__)

THEMES = ("light", "dark", "joker")
DEFAULT_THEME = "dark"


def default_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "Cypher" / "settings.json"


@dataclass
class Settings:
    theme: str = DEFAULT_THEME
    verify: bool = True

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        settings = cls()
        try:
            data = json.loads((path or default_path()).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return settings
        if isinstance(data, dict):
            if data.get("theme") in THEMES:
                settings.theme = data["theme"]
            if isinstance(data.get("verify"), bool):
                settings.verify = data["verify"]
        return settings

    def save(self, path: Path | None = None) -> None:
        path = path or default_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        except OSError:
            log.warning("Could not save the settings to %s", path, exc_info=True)
