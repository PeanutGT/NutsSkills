# mc-noteblock-schematic

把一首歌變成可以在 Minecraft 裡播放的音符盒建築（`.litematic`，用 Litematica 模組放置）。

- 輸入：YouTube 連結、音訊檔（`.wav`、`.mp3`、`.flac`…）或 MIDI 檔
- 輸出：`<歌名>.litematic`、預覽圖 `<歌名>_preview.png`、預覽音檔 `<歌名>_preview.wav`（蓋之前先聽，和建築播的完全一樣）

## 怎麼用

在 Claude Code 直接說，例如：

> 把這首歌做成 Minecraft 音符盒 https://www.youtube.com/watch?v=...

> 用這個 MIDI 做音符盒 schematic：C:\Users\你\Downloads\song.mid

給 YouTube 連結時，Claude 會**先找這首歌的 MIDI**（音符準確、主旋律有獨立音軌，成品明顯比較好），列出最多 3 個讓你選；不選或找不到，就直接轉錄原曲。

## 成品長什麼樣

- 每個聲部一層，上下堆疊：鼓、bass、和弦、和聲、副旋律、主旋律
- 所有層用同一條時間軸，同時從同一個位置發聲，鼓不會跟不上
- 頂層青金石方塊上的石頭按鈕是起點（旁邊有海燈籠）；按下後跟著播放的位置走，音符盒大約 48 格內才聽得到
- 預設是「乾淨、聽得出是哪首歌」的版本：主旋律清楚在上，和弦簡化；鼓的每一下都保留

## 需求

- 在自己電腦上用 Claude Code（或 Codex）執行，不適用 Claude.ai 網頁版的沙箱
- Python 3.10 或 3.11（在 3.11 測過；basic-pitch 不支援更新的版本）
- 音訊輸入需要 ffmpeg（Windows：`winget install Gyan.FFmpeg`）
- 第一次執行會在 skill 資料夾建立 `.venv` 並安裝約 1.5 GB 的套件（torch、TensorFlow、Demucs）
- 有安裝 Minecraft Java 時，預覽音檔會用遊戲裡的音符盒原音（只讀取你電腦上的檔案，不會複製或散布）

## 常用選項

| 選項 | 作用 |
|---|---|
| `--full` | 比較滿的編曲（更多和聲與和弦） |
| `--lead-track N` | MIDI：指定第 N 軌當主旋律 |
| `--polyphony N` | 每個 tick 最多幾個不同的音，預設 12 |
| `--ticks-per-beat N` | 強制每拍的 tick 數（拍子抓錯時用） |
| `--transpose T` | 升降 T 個半音 |

完整選項與流程見 [SKILL.md](SKILL.md)。
