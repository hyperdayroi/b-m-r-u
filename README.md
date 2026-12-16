# 🍶 GODDESS — Femme Soule (Discord Game Bot)

Game đấu 1v1 theo lượt giữa người chơi và AI Boss **Femme Soule**, lấy cảm hứng từ gameplay "Drunken Goddess Reflux".
Python 3.12+, discord.py 2.x, SQLite. Không dùng AI API ngoài — Boss là AI nội bộ (`core/ai_engine.py`).

> Ghi chú IP: "Say/ABV" được chuyển thành hệ **Chaos** (hỗn loạn) và ly rượu thành **Vial** (lọ thuốc) theo yêu cầu. Ảnh nhân vật **không** đi kèm — bạn tự thêm ảnh hợp lệ (xem bên dưới).

## Cách chơi
1. Mỗi lượt có **3 Vial** với giá trị Chaos ẩn. Ở giai đoạn **Chốt Ly** bạn thấy giá trị → bấm **Chốt Ly (Lock In)** (ly bị úp & xáo trộn) hoặc **Đổi Ly** (số lần giảm dần khi Level cao).
2. Dùng **bài** (trước hoặc sau khi chốt, tuỳ thẻ), rồi **Bắt Đầu Hành Động** → chọn ly để uống.
3. Femme uống ly còn lại (Bell of Confusion: uống tất cả ly còn lại). Chaos của mỗi bên **≥ ngưỡng riêng của bên đó** là gục; kiểm tra ngay sau mỗi lần uống, người chơi uống/kiểm tra trước.
4. Thắng **+1 Level**, thua/đầu hàng **−1 Level** (tối thiểu Lv.1, không giới hạn trên). Ngưỡng và độ khó tăng theo Level; AI đổi phong cách: Beginner (1–10) → Tactical (11–25) → Advanced (26–50) → Expert (51–100) → Nightmare (101+).
5. Sau mỗi 3 lần Femme uống có thể kích hoạt **Luật Quỷ** (Trăng Máu, Chuông Câm, Ly Đóng Băng, Đảo Nghịch, Khát Khao, Thuế Máu, Ân Huệ Say, Quà Của Quỷ).

### Thẻ bài
| Thẻ | Hiệu ứng | Điều kiện |
|---|---|---|
| Resetting Shot | Đổi toàn bộ bộ ly | trước/sau khi chốt |
| Check | Soi giá trị thật của 1 ly (chỉ mình bạn thấy qua tin nhắn riêng và dòng "đã soi") | chỉ khi ly đã úp |
| Heaven or Hell | Tung xu: ly bạn uống lượt này bị ép thành Chaos thấp nhất / cao nhất | Chaos ≥ 2 |
| Breakthrough | Bỏ qua lượt uống của bạn | Chaos ≥ 2 |
| Bell of Confusion | Femme phải uống tất cả ly còn lại | — |

Femme cũng có tay bài riêng (Check / Heaven or Hell / Breakthrough) và quyết định dùng theo tình thế.

**Các diễn giải do mình tự đặt** (screenshot chỉ cho mô tả ngắn, chỉnh trong `core/card_engine.py` & `config.py`): hiệu ứng chính xác của Heaven or Hell, ý nghĩa "Cần 2 Say" (= điều kiện Chaos tối thiểu, không bị trừ), công thức vial/ngưỡng (đã khớp các mốc trong ảnh: Lv.9 người chơi 49, Lv.56 người chơi 280 / Femme 550).

## Lệnh (prefix `M!`, không phân biệt hoa/thường)
`M!goddess start` · `profile [@user]` · `stats` · `leaderboard` · `history` · `surrender` · `help`
Alias: `gd`, `femme`; `play`/`s`, `p`/`me`, `lb`/`top`, `hist`, `giveup`/`quit`.

## Cài đặt & chạy local
1. Tạo ứng dụng: https://discord.com/developers/applications → **New Application** → tab **Bot** → **Reset Token** (copy token).
2. Trong tab **Bot** bật **Message Content Intent** (bắt buộc cho lệnh prefix). Muốn tự hủy trận khi người chơi rời server: bật thêm **Server Members Intent** và đặt `ENABLE_MEMBERS_INTENT=1`.
3. Mời bot: tab **OAuth2 → URL Generator**, scope `bot`; quyền: *View Channels, Send Messages, Embed Links, Attach Files, Read Message History*.
4. Chạy:
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # điền DISCORD_TOKEN
python main.py
```
Database `data/goddess.db` tự tạo; dữ liệu giữ nguyên khi restart.

## Thêm ảnh Femme Soule
Bỏ file vào `assets/characters/` đặt tên theo biểu cảm: `normal, happy, smug, angry, confused, surprised, victory, defeat, high_level` (`.png/.gif/.webp/.jpg`) — hoặc đặt biến `GODDESS_IMG_<STATE>` bằng URL của bạn. Thiếu ảnh → placeholder văn bản, bot vẫn chạy.

## Deploy Railway
1. Đẩy code lên GitHub → Railway **New Project → Deploy from GitHub repo**.
2. **Variables**: `DISCORD_TOKEN`, `DB_PATH=/data/goddess.db`, (tuỳ chọn) `ENABLE_MEMBERS_INTENT`.
3. Thêm **Volume** gắn vào `/data` (nếu không, SQLite sẽ mất khi redeploy).
4. Start command: `python main.py` (đã có `Procfile`, loại *worker*, không cần cổng HTTP).

## GitHub Actions
Actions **không phù hợp để chạy bot 24/7** (job tối đa vài giờ, không có ổ đĩa bền vững). Repo kèm `.github/workflows/ci.yml` để chạy test mỗi lần push. Hãy host bot bằng Railway/VPS.

## Kiến trúc
```
main.py            khởi tạo bot, prefix không phân biệt hoa/thường, xử lý lỗi toàn cục
config.py          MỌI công thức scaling, tham số AI, luật, thẻ, ảnh
core/battle.py     Battle Engine (luật, thắng/thua, lưu/khôi phục)
core/ai_engine.py  AI Femme Soule (ước lượng nhiễu, softmax, epsilon, quyết định dùng thẻ)
core/card_engine.py / demonic_rules.py   Card & Luật Quỷ (registry, thêm mới không sửa Battle)
core/level_system.py, dialogue.py, image_manager.py, manager.py
database/manager.py  SQLite (WAL, giao dịch nguyên tử, lịch sử, trận đang chơi)
cogs/              lệnh Discord      ui/  embed + view (nút)
tests/             unit test (Battle, AI, Level, DB, fuzz) + smoke test tầng Discord
```
Mở rộng: thêm thẻ = 1 hàm + `@register(CardDef(...))`; thêm luật = 1 `DemonicRule` trong `RULES`; thêm cấp AI = 1 dòng trong `config.AI_STYLES`.

## Độ bền
- Chỉ chủ trận bấm được nút; `defer()` ngay để tránh interaction timeout; bấm nhanh/trùng được khóa bằng lock + kiểm tra phase.
- Mỗi người 1 trận (khởi tạo có lock). Trận lưu vào DB sau mỗi bước: bot restart hoặc view hết hạn (10 phút) → `M!goddess start` để **resume**. Trận treo >24h bị dọn khi khởi động.
- Lỗi lệnh/tương tác/DB được bắt và log, không làm crash bot. Trận có chốt tối đa 200 lượt.

## Test
```bash
python -m unittest discover -s tests -t . -v
```
