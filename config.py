"""Cấu hình trung tâm của GODDESS — Femme Soule.

TOÀN BỘ công thức scaling, tham số AI, luật quỷ, thẻ bài... nằm ở đây.
Các module khác chỉ gọi hàm/hằng trong file này, không hardcode công thức.
"""
from __future__ import annotations

import math
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

# --------------------------------------------------------------------------- #
# Môi trường
# --------------------------------------------------------------------------- #
TOKEN: str = os.getenv("DISCORD_TOKEN", "").strip()
PREFIX: str = os.getenv("BOT_PREFIX", "M!")
DB_PATH: str = os.getenv("DB_PATH", str(BASE_DIR / "data" / "goddess.db"))
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()
# Chỉ bật nếu đã bật "Server Members Intent" trong Developer Portal.
# Dùng để tự hủy trận khi người chơi rời server.
ENABLE_MEMBERS_INTENT: bool = os.getenv("ENABLE_MEMBERS_INTENT", "0") == "1"

# --------------------------------------------------------------------------- #
# Scaling theo Level  (Chaos = "Say" trong game gốc)
# --------------------------------------------------------------------------- #
VIAL_COUNT = 3

# Ngưỡng gục (thua) của từng bên — KHÁC NHAU, đều tăng theo Level.
PLAYER_THRESHOLD_BASE = 10
PLAYER_THRESHOLD_PER_LEVEL = 4.9
BOSS_THRESHOLD_BASE = 10
BOSS_THRESHOLD_PER_LEVEL = 9.82

# Giá trị Chaos của mỗi Vial (ẩn): ngẫu nhiên trong [vial_min, vial_max].
VIAL_MIN_BASE = 1
VIAL_MIN_EVERY_LEVELS = 10      # +1 vial_min mỗi 10 level
VIAL_MAX_BASE = 9
VIAL_MAX_PER_LEVEL = 1.0

# Số lần "Change" (đổi bộ ly) mỗi lượt; bị siết dần khi Level cao.
CHANGES_BASE = 2
CHANGES_LOST_EVERY_LEVELS = 40


def _round(x: float) -> int:
    return int(math.floor(x + 0.5))


def player_threshold(level: int) -> int:
    return max(1, _round(PLAYER_THRESHOLD_BASE + PLAYER_THRESHOLD_PER_LEVEL * (level - 1)))


def boss_threshold(level: int) -> int:
    return max(1, _round(BOSS_THRESHOLD_BASE + BOSS_THRESHOLD_PER_LEVEL * (level - 1)))


def vial_max(level: int) -> int:
    return max(2, _round(VIAL_MAX_BASE + VIAL_MAX_PER_LEVEL * (level - 1)))


def vial_min(level: int) -> int:
    return min(VIAL_MIN_BASE + (level - 1) // VIAL_MIN_EVERY_LEVELS, vial_max(level) - 1)


def changes_per_turn(level: int) -> int:
    return max(0, CHANGES_BASE - (level - 1) // CHANGES_LOST_EVERY_LEVELS)


# --------------------------------------------------------------------------- #
# Bài (thẻ kỹ năng)
# --------------------------------------------------------------------------- #
HAND_START = 3
HAND_MAX = 5
DRAW_PER_ROUND = 1
BOSS_HAND_START = 2
BOSS_HAND_MAX = 4
BOSS_DRAW_CHANCE = 0.5
# Điều kiện: Chaos hiện tại của chủ thẻ phải >= giá trị này mới dùng được.
CARD_MIN_CHAOS = {"heaven_or_hell": 2, "breakthrough": 2}
# Trọng số rút bài.
CARD_WEIGHTS = {"resetting_shot": 3, "check": 3, "heaven_or_hell": 2, "breakthrough": 2, "bell_of_confusion": 2}

# --------------------------------------------------------------------------- #
# Luật Quỷ (Demonic Rule)
# --------------------------------------------------------------------------- #
RULE_TRIGGER_EVERY = 3        # sau mỗi N lần Femme uống
RULE_TRIGGER_CHANCE = 0.8     # xác suất kích hoạt khi đạt mốc

# --------------------------------------------------------------------------- #
# Trận đấu
# --------------------------------------------------------------------------- #
MAX_ROUNDS = 200              # chốt an toàn chống trận kéo dài vô hạn
HIGH_LEVEL_SPEECH = 30        # từ level này Femme có thể mở màn bằng câu thoại "high_level"
HIGH_LEVEL_IMAGE = 50         # từ level này dùng ảnh "high_level" khi biểu cảm đang "normal"
VIEW_TIMEOUT = 600            # giây không thao tác -> khóa nút (trận vẫn được lưu để resume)
STALE_BATTLE_HOURS = 24       # trận treo quá lâu sẽ bị dọn khi khởi động (không phạt level)
LEADERBOARD_SIZE = 10
HISTORY_SIZE = 10

# --------------------------------------------------------------------------- #
# AI Femme Soule — các phong cách theo Level (thêm cấp mới = thêm 1 dòng)
#   noise       : độ nhiễu khi ước lượng giá trị ly (0 = nhìn thấu)
#   epsilon     : xác suất chọn ngẫu nhiên có kiểm soát
#   temperature : độ "mềm" của softmax (nhỏ = quyết đoán)
#   card_chance : xác suất dùng thẻ khi thấy hợp lý
# --------------------------------------------------------------------------- #
AI_STYLES = [
    dict(name="Beginner",  min_level=1,   noise=0.60, epsilon=0.30, temperature=3.0, card_chance=0.25),
    dict(name="Tactical",  min_level=11,  noise=0.40, epsilon=0.18, temperature=2.0, card_chance=0.45),
    dict(name="Advanced",  min_level=26,  noise=0.25, epsilon=0.10, temperature=1.2, card_chance=0.65),
    dict(name="Expert",    min_level=51,  noise=0.10, epsilon=0.05, temperature=0.6, card_chance=0.85),
    dict(name="Nightmare", min_level=101, noise=0.00, epsilon=0.02, temperature=0.2, card_chance=1.00),
]

# --------------------------------------------------------------------------- #
# Hình ảnh nhân vật  (assets/characters/<state>.png|jpg|gif|webp  hoặc URL)
# --------------------------------------------------------------------------- #
IMAGE_STATES = ["normal", "happy", "smug", "angry", "confused", "surprised", "victory", "defeat", "high_level"]
IMAGE_DIR = BASE_DIR / "assets" / "characters"
IMAGE_EXTENSIONS = (".png", ".gif", ".webp", ".jpg", ".jpeg")
# URL có thể đặt qua biến môi trường GODDESS_IMG_<STATE>, ví dụ GODDESS_IMG_SMUG=https://...
# Nếu có URL thì ưu tiên URL (nhanh hơn upload file mỗi lần bấm nút).
IMAGE_URLS = {
    s: os.getenv(f"GODDESS_IMG_{s.upper()}", "").strip()
    for s in IMAGE_STATES
    if os.getenv(f"GODDESS_IMG_{s.upper()}", "").strip()
}
SHOW_IMAGE_PLACEHOLDER_HINT = True
