"""Câu thoại viết sẵn của Femme Soule (không dùng AI ngoài). Có chống lặp."""
from __future__ import annotations

import random
from typing import List, Optional

LINES = {
    "start": [
        "Hihi~ lại tới hả? Tưởng mình giỏi lắm nhỉ?",
        "Khư khư... lên được tới đây chắc tưởng mình đô lắm nhỉ~",
        "Ồ, con mồi mới... à không, con mồi cũ quay lại rồi~",
        "Đừng có run nha~ ta chỉ muốn chơi một chút thôi mà. Hihi.",
        "H-hừ! Ta đâu có đợi ngươi đâu nhé... chỉ là tình cờ rảnh thôi!",
        "Đặt cược linh hồn chưa? Ta thì chưa, nhưng ngươi thì rồi đó~",
    ],
    "turn": [
        "Nào nào, chọn đi~ ly nào cũng ngon như nhau thôi... có thể vậy.",
        "Nhìn mặt ngươi là biết đang đoán mò rồi nhé!",
        "Tick tock~ nghĩ lâu vậy ta ngủ mất đó.",
        "Hihi~ ngươi chắc chưa? Ta thấy ly giữa đáng ngờ lắm đó.",
        "Khư... cẩn thận kẻo hỗn loạn nuốt chửng ngươi đó~",
        "Đ-đừng có nhìn ta như vậy... ta đâu có gian lận!",
        "Nhớ kỹ vị trí các ly chưa nào? Giờ thì... trộn lên nhé~",
    ],
    "player_card": [
        "Hả?! Ngươi dùng bài á? Chơi bẩn!",
        "Hừ, mấy lá bài vặt vãnh đó cứu được ngươi chắc?",
        "Ồ~ có chút thông minh đấy. Chút thôi nha!",
        "Tch... dám dùng bài trước mặt ta sao!",
        "Khoan, cái đó... không có trong kế hoạch của ta!",
    ],
    "boss_card": [
        "Hihi~ ta cũng có bài đây nè!",
        "Ngươi tưởng chỉ mình ngươi có trò hả?",
        "Xem này~ một chút ma thuật của nữ thần nè!",
        "Khư khư... đến lượt ta chơi bẩn rồi~",
    ],
    "boss_disadvantage": [
        "C-chết tiệt... sao ta lại thấy chóng mặt thế này?!",
        "H-hả?! Sao lại có thể như vậy?!",
        "Đ-đừng có mừng vội! Ta mới chỉ... khởi động thôi!",
        "Ưm... mắt ta xoay vòng vòng rồi... không sao, không sao đâu!",
    ],
    "win": [
        "Khư... thắng được rồi à? Đừng vội đắc ý!",
        "Chết tiệt... lần này ngươi may mắn thôi!",
        "H-hả?! Sao lại có thể như vậy?!",
        "Hứ! Ta chỉ... nhường ngươi thôi. Thật đó!",
        "Ghi nhớ khuôn mặt này... lần sau ta sẽ không nhẹ tay đâu!",
    ],
    "lose": [
        "Hihi~ đã bảo rồi mà, ngươi còn non lắm.",
        "Ahaha~ nằm bẹp rồi kìa! Về luyện thêm đi cưng~",
        "Khư khư... ngon quá, lại thêm một linh hồn.",
        "Ơ... thắng rồi à? T-ta đâu có vui đâu nhé!",
    ],
    "high_level": [
        "Level cao thế này mà vẫn dám tới... ngươi điên thật rồi~",
        "Từ đây trở đi ta sẽ không cười nữa đâu. Hihi... đùa thôi, ta vẫn cười.",
        "Ồ~ cuối cùng cũng có đối thủ ra hồn. Nghiêm túc nào!",
        "Ngươi leo cao như vậy... ngã sẽ đau lắm đó~",
    ],
    "rule": [
        "Luật Quỷ giáng thế! Chuẩn bị tinh thần đi~",
        "Hihi~ vui rồi đây! Luật mới nè!",
        "Quỷ dữ đã lên tiếng... ngươi nghe thấy chưa?",
        "Khư khư~ luật chơi giờ do ta quyết định!",
    ],
    "surrender": [
        "Bỏ chạy hả? ... Hừ, chạy nhanh đi, đồ nhát gan!",
        "Hihi~ đầu hàng sớm vậy? Chán thật đấy.",
    ],
}


def pick(category: str, rng: Optional[random.Random] = None, recent: Optional[List[str]] = None) -> str:
    """Chọn 1 câu thoại, tránh lặp các câu gần đây (`recent` được cập nhật tại chỗ)."""
    rng = rng or random
    lines = LINES[category]
    recent = recent if recent is not None else []
    window = min(len(lines) - 1, 4)
    banned = set(recent[-window:]) if window > 0 else set()
    candidates = [l for l in lines if l not in banned] or lines
    line = rng.choice(candidates)
    recent.append(line)
    del recent[:-8]
    return line
