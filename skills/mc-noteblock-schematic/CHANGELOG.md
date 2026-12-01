# mc-noteblock-schematic 更新紀錄

格式參考 [Keep a Changelog](https://keepachangelog.com/zh-TW/1.1.0/)，版本號遵循 [語意化版本](https://semver.org/lang/zh-TW/)。

## [1.0.0] - 2026-12-01

### 新增
- 第一版：把歌曲（YouTube 連結、音訊檔或 MIDI）轉成可以在 Minecraft 播放的音符盒 `.litematic`，附預覽圖 `_preview.png` 和預覽音檔 `_preview.wav`
- **先找 MIDI**：給 YouTube 連結時先搜尋同一首歌的 MIDI，列出最多 3 個候選讓使用者挑（不會下載沒選的檔案），用 `midi_tools.py check` 檢查長度與音軌；找不到才轉錄原曲
- **原曲轉錄**：Demucs 分軌、Beat This! 抓拍子、CREPE 抓人聲旋律、basic-pitch 抓合成器與 bass、和弦辨識與調性偵測（不確定時不硬套調）
- **編曲**：主旋律、副旋律、和聲、和弦、bass、鼓分開；預設乾淨版（`--full` 較滿），鼓一律完整保留；主旋律、bass、大鼓用多個相同音符盒加強
- **拍子鎖定**：把 BPM 調成整數個紅石 tick，拍子不會漂移
- **建築**：每個聲部一層、上下堆疊，同一條時間軸同步發聲；頂層的青金石方塊上有起點按鈕，旁邊有海燈籠標示
- **預覽音檔**：用使用者自己電腦上 Minecraft Java 的音符盒原音（只在記憶體讀取，不複製、不散布），音高與遊戲相同；沒裝 Minecraft 時改用合成音
- 限制執行緒數並降低行程優先權，轉錄時不會讓電腦卡住
