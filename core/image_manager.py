"""Image Manager: chọn ảnh Femme Soule theo biểu cảm (file trong assets/characters hoặc URL cấu hình).

Không bao giờ tự bịa URL. Nếu thiếu ảnh -> trả None và UI hiển thị placeholder văn bản.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional

import config
from core.types import Phase


@dataclass(frozen=True)
class ImageAsset:
    state: str
    url: Optional[str] = None      # ảnh từ URL
    path: Optional[Path] = None    # ảnh từ file cục bộ

    @property
    def filename(self) -> str:
        return f"{self.state}{self.path.suffix.lower()}" if self.path else ""


class ImageManager:
    def __init__(self, directory: Path = config.IMAGE_DIR, urls: Optional[Dict[str, str]] = None) -> None:
        self.directory = Path(directory)
        self.urls = dict(config.IMAGE_URLS if urls is None else urls)
        self._files: Dict[str, Path] = {}
        self.reload()

    def reload(self) -> None:
        self._files = {}
        for state in config.IMAGE_STATES:
            for ext in config.IMAGE_EXTENSIONS:
                p = self.directory / f"{state}{ext}"
                if p.is_file():
                    self._files[state] = p
                    break

    def get(self, state: str) -> Optional[ImageAsset]:
        for s in (state, "normal"):
            if s in self.urls:
                return ImageAsset(s, url=self.urls[s])
            if s in self._files:
                return ImageAsset(s, path=self._files[s])
        return None

    @staticmethod
    def state_for(battle) -> str:
        """Biểu cảm theo diễn biến trận."""
        if battle.phase == Phase.FINISHED:
            return "defeat" if battle.result is not None and battle.result.value == "win" else "victory"
        mood = battle.mood if battle.mood in config.IMAGE_STATES else "normal"
        if mood == "normal" and battle.level >= config.HIGH_LEVEL_IMAGE:
            return "high_level"
        return mood
