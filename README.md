<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/header-zh-dark.svg">
    <img src="docs/images/readme/header-zh-light.svg" alt="NutsSkills，PeanutGT 的 Skills 工具合集" width="880">
  </picture>
</h1>

<p align="center">
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/badge/license-Apache%202.0-blue.svg"></a>
  <a href="https://github.com/PeanutGT/NutsSkills/actions/workflows/validate.yml"><img alt="Validate" src="https://github.com/PeanutGT/NutsSkills/actions/workflows/validate.yml/badge.svg"></a>
  <a href="https://github.com/PeanutGT/NutsSkills/releases"><img alt="Release" src="https://img.shields.io/github/v/release/PeanutGT/NutsSkills?display_name=tag&sort=date"></a>
</p>

<p align="center">繁體中文 | <a href="README.en.md">English</a></p>

## Skills

| Skill | 說明 | 版本 |
|---|---|---|
| [exam-prep](skills/exam-prep/) | 把講義、投影片、整本課本、手寫筆記照片、考古題（可直接上傳或給 Google Drive 連結）重新組織成排版精美的 PDF：章節講義／重點、**題型解題卡**、**Cornell 回憶筆記**、**分層講義**，附概念地圖與統計、線代、電路圖；另可出練習題、獨立解答本、公式小抄。計算答案用程式驗算，電路題直接從畫出來的電路圖求解；整本課本先看目錄、只讀選定的章節 | [![exam-prep release](https://img.shields.io/github/v/release/PeanutGT/NutsSkills?filter=exam-prep-v%2A&label=release)](https://github.com/PeanutGT/NutsSkills/releases)<br>[更新紀錄](skills/exam-prep/CHANGELOG.md) |
| [music-studio](skills/music-studio/) | 在你的 NVIDIA 顯卡上用 ACE-Step 1.5 本機生成純音樂／配樂（遊戲無縫循環、影片配樂、讀書工作背景音、個人創作）：可指定或避開樂器，每次生成後自動檢查爆音、咔噠聲、截斷，匯出時套用影片／遊戲／讀書的響度預設；附可自訂的預設值、風格庫、中文描述詞庫與本機儀表板 | 用 Claude Code 安裝，跟著 main 更新（不發 zip）<br>[更新紀錄](skills/music-studio/CHANGELOG.md) |
| [mc-noteblock-schematic](skills/mc-noteblock-schematic/) | 把歌曲（YouTube 連結、音訊檔或 MIDI）變成可以在 Minecraft 播放的音符盒建築 `.litematic`，附預覽圖和預覽音檔（用你電腦上 Minecraft 的音符盒原音）：先找這首歌的 MIDI、找不到才轉錄原曲；主旋律、副旋律、和聲、和弦、bass、鼓分層堆疊、同步發聲，拍子鎖在紅石 tick 上，鼓的每一下都保留 | 用 Claude Code 安裝，跟著 main 更新（不發 zip）<br>[更新紀錄](skills/mc-noteblock-schematic/CHANGELOG.md) |
| [nuts-engineering](suites/nuts-engineering/skills/nutshell/) | 寫程式用的軟體工程流程套組（15 個 skill）：路由 [nutshell](suites/nuts-engineering/skills/nutshell/) 依情境挑選 [roadmap](suites/nuts-engineering/skills/roadmap/)（多階段專案先定里程碑）、[clarify](suites/nuts-engineering/skills/clarify/)、[spec](suites/nuts-engineering/skills/spec/)、[plan](suites/nuts-engineering/skills/plan/)、[tdd](suites/nuts-engineering/skills/tdd/)、[debug](suites/nuts-engineering/skills/debug/)、[verify](suites/nuts-engineering/skills/verify/)、[code-review](suites/nuts-engineering/skills/code-review/)、[design](suites/nuts-engineering/skills/design/)、[simplify](suites/nuts-engineering/skills/simplify/)、[ship](suites/nuts-engineering/skills/ship/)、[writing-skills](suites/nuts-engineering/skills/writing-skills/)、[fresh-eyes](suites/nuts-engineering/skills/fresh-eyes/)（交付或定案前讓沒有上下文的 reviewer 冷讀），涵蓋專案規劃 → 釐清需求 → 規格 → 拆任務 → TDD → 除錯 → 完成前驗證 → review → 出貨；[repo-map](suites/nuts-engineering/skills/repo-map/) 產生檔案／符號／依賴地圖（大小約原始碼的 1/20–1/30），`--find` 直接列出某個函式在哪些行被使用。附有／無 skill 對照的評測結果 | [![nuts-engineering release](https://img.shields.io/github/v/release/PeanutGT/NutsSkills?filter=nuts-engineering-v%2A&label=release)](https://github.com/PeanutGT/NutsSkills/releases)<br>[更新紀錄](suites/nuts-engineering/CHANGELOG.md)・[評測結果](suites/nuts-engineering/skills/nutshell/evals/RESULTS.md) |

<p align="center">
  <img src="docs/images/exam-prep/overview.png" alt="exam-prep 產出的題型解題卡、Cornell 回憶筆記、分層講義頁面範例" width="720">
  <br>
  <sub>exam-prep 的產出：題型解題卡、Cornell 回憶筆記、分層講義（同一份機統筆記照片產出）</sub>
</p>

### music-studio 試聽

全部由 ACE-Step 1.5 在 RTX 3050 Laptop 4 GB 上生成，沒有人工修音或壓縮，只剪片段並用純增益調整音量（約 −14 到 −16 LUFS）。更多試聽見 [music-studio 的 README](skills/music-studio/README.md#試聽)。

**像素風小鎮・無縫循環**：`rpg-town`，99 BPM D 大調，24 秒，**循環版**：第 12 秒就是循環接縫。caption：`fantasy rpg town theme, acoustic guitar, flute, light hand percussion, warm, cheerful, medieval folk, loopable`

VIDEO_URL_RPG_TOWN

**戰爭安魂曲**：`war-requiem`，64 BPM D 小調，從 60 秒的曲子剪 25 秒，非循環版。caption：`epic sad orchestral, full string orchestra, solo cello lament, brass choir, deep timpani, slow military snare, adagio, tragic, film score`

VIDEO_URL_WAR_REQUIEM

## 安裝

### Claude.ai／Claude 桌面版

適用 exam-prep 與 nuts-engineering。music-studio 要用你電腦上的顯卡、mc-noteblock-schematic 要在你電腦上安裝 Python 套件，請用下面的 Claude Code 安裝。nuts-engineering 的 Release 附有每個 skill 各自的 zip，要逐一上傳（建議先上傳 `nutshell`）；用 Claude Code、Codex 或 Antigravity 則一次裝好全部。

1. 到 [Releases](https://github.com/PeanutGT/NutsSkills/releases) 下載要用的 skill 的 zip（檔名是 `<skill 名稱>-<版本>.zip`，例如 `exam-prep-<版本>.zip`），**不用解壓縮**
2. 確認已開啟程式碼執行：**Settings → Capabilities →「Code execution and file creation」**（Team／Enterprise 需由管理員在組織設定開啟）
3. 前往 **[Customize → Skills](https://claude.ai/customize/skills)**，按 **＋ → Create skill → Upload a skill**，選擇剛下載的 zip
4. 在清單中確認 skill 已開啟，開一個新對話即可使用

> 更新版本時，下載新的 zip 重新上傳，取代舊版即可。

### Claude Code

```text
/plugin marketplace add PeanutGT/NutsSkills
/plugin install exam-prep@nutsskills
/plugin install music-studio@nutsskills   # 需要 NVIDIA 顯卡
/plugin install mc-noteblock-schematic@nutsskills   # 歌曲轉 Minecraft 音符盒
/plugin install nuts-engineering@nutsskills   # 寫程式用的工程流程套組
```

**開啟自動更新**（建議）：Claude Code 對自己加入的市集預設不自動更新，裝好後會一直停在安裝當下的版本。輸入 `/plugin`，到 Marketplaces 選 `nutsskills` →「Enable auto-update」，之後每次啟動 Claude Code 都會更新到最新版。也可以直接在 `~/.claude/settings.json` 加上：

```json
{
  "extraKnownMarketplaces": {
    "nutsskills": {
      "source": { "source": "github", "repo": "PeanutGT/NutsSkills" },
      "autoUpdate": true
    }
  }
}
```

不開自動更新時，手動更新：`claude plugin marketplace update nutsskills`，再 `claude plugin update exam-prep@nutsskills`，重開 Claude Code 生效。

或手動複製到 skills 資料夾（不會自動更新，要更新就重新 `git pull` 再複製）：

```bash
git clone https://github.com/PeanutGT/NutsSkills.git
cp -r NutsSkills/skills/exam-prep ~/.claude/skills/          # 所有專案可用
# 或 cp -r NutsSkills/skills/exam-prep <專案>/.claude/skills/  # 只給單一專案
```

### OpenAI Codex

```bash
codex plugin marketplace add PeanutGT/NutsSkills
codex plugin install exam-prep@nutsskills
codex plugin install nuts-engineering@nutsskills
```

或手動複製到 skills 資料夾：

```bash
git clone https://github.com/PeanutGT/NutsSkills.git
cp -r NutsSkills/skills/exam-prep ~/.codex/skills/           # 所有專案可用（Windows：%USERPROFILE%\.codex\skills\）
# 或 cp -r NutsSkills/skills/exam-prep <專案>/.agents/skills/  # 只給單一專案
```

Codex 預設的沙箱不能連網，也不能寫入專案資料夾以外的地方，exam-prep 第一次渲染時沒辦法自動安裝套件。請先在一般終端機執行一次 `python ~/.codex/skills/exam-prep/scripts/setup.py`；用 plugin 安裝的話，在 Codex 裡說「幫我安裝 exam-prep 的執行環境」，再核准它在沙箱外執行。之後輸入 `$exam-prep` 或直接描述需求即可使用。

### Google Antigravity（Gemini）

目前支援 nuts-engineering。Antigravity 的 `agy plugin install <GitHub 網址>` 只會讀 repo 根目錄，這個 repo 有多個 plugin，所以請先 clone 再從本機路徑安裝：

```bash
git clone https://github.com/PeanutGT/NutsSkills.git
agy plugin install ./NutsSkills/suites/nuts-engineering
agy plugin list            # 確認 nuts-engineering 已啟用
```

更新：`git -C NutsSkills pull` 後再執行一次 `agy plugin install`。用 Antigravity App（沒有用 CLI）的話，把 `NutsSkills/suites/nuts-engineering` 整個資料夾複製到 `~/.gemini/config/plugins/`（只給單一專案：`<專案>/.agents/plugins/`），再到 Customizations → Installed 確認已啟用。

或只複製 skill 資料夾（不會自動更新）：

```bash
cp -r NutsSkills/suites/nuts-engineering/skills/* ~/.gemini/config/skills/    # 所有專案可用（Windows：%USERPROFILE%\.gemini\config\skills\）
# 或 cp -r NutsSkills/suites/nuts-engineering/skills/* <專案>/.agents/skills/  # 只給單一專案
```

用 `/nutshell` 或直接描述工作即可觸發。所有 skill 的名稱與描述共用 Antigravity 的自訂內容額度，用不到的 skill 可以在 Customizations 停用。

## 使用

安裝後不需要特別呼叫，直接描述你要做的事，例如：

> 下週四期中考，附上講義和考古題，幫我做題型解題卡、出 12 題練習題

> 做一首 60 秒、可以無縫循環的像素風遊戲 BGM

> 把這首歌做成 Minecraft 音符盒 https://www.youtube.com/watch?v=...

> 這個測試在 CI 上會隨機失敗，幫我查原因

exam-prep 會先讀完資料（整本課本則先讀目錄、問你要哪幾章），再詢問範圍、整理方式、主題等細節，然後產出 PDF。exam-prep、music-studio、mc-noteblock-schematic 的用法與需求見各自資料夾的 README，nuts-engineering 見 [suites/nuts-engineering/skills/nutshell/README.md](suites/nuts-engineering/skills/nutshell/README.md)。

## 常見問題

**上傳時出現錯誤？**
確認上傳的是 Releases 下載的 zip 原檔（裡面第一層是 `exam-prep/` 資料夾），不要自己解壓縮後重新壓縮。

**Claude 沒有使用 skill？**
確認 skill 在 Customize → Skills 中是開啟的，且已開啟程式碼執行；也可以在訊息中直接說「用 exam-prep skill」。

**產生 PDF 時失敗？**
Skill 需要在執行環境中安裝 npm 與 pip 套件，以及 Chromium。在自己的電腦上可以請 Claude 執行 `scripts/setup.py --check` 看缺什麼、`scripts/setup.py` 一次裝好。還是不行，請把 Claude 回報的錯誤訊息貼到 [Issue](https://github.com/PeanutGT/NutsSkills/issues/new/choose)。

## 回報問題與建議

- 遇到錯誤：[回報 Bug](https://github.com/PeanutGT/NutsSkills/issues/new?template=bug_report.yml)
- 想要新功能：[功能建議](https://github.com/PeanutGT/NutsSkills/issues/new?template=feature_request.yml)
- 想貢獻程式碼或新 skill：見 [CONTRIBUTING.md](CONTRIBUTING.md)

⚠️ 回報問題時，**請不要上傳有版權的課程講義、考卷，或含有個人資料的檔案**。用文字描述，或只附產出 PDF 中出問題那一頁的截圖。

## Repo 結構

```
NutsSkills/
├── skills/<skill-name>/         # 每個 skill 一個資料夾，SKILL.md 是本體
│   ├── SKILL.md
│   ├── CHANGELOG.md
│   ├── README.md / README.en.md
│   ├── scripts/ references/ assets/
│   └── evals/                   # 測試案例（不會打包進 zip）
├── suites/<套組名稱>/            # 套組自成一個 plugin：.claude-plugin/plugin.json（Antigravity 用 .antigravity-plugin/plugin.json）、CHANGELOG.md、skills/<skill-name>/
├── .claude-plugin/marketplace.json   # plugin marketplace（Claude Code、Codex 都讀這份）
├── tools/                       # 驗證與打包腳本
└── .github/                     # CI、Issue 範本
```

## 授權

[Apache License 2.0](LICENSE) © 2026 PeanutGT。可以自由使用、修改、散布（包含商業用途），但須保留版權與授權聲明，並註明修改過的檔案。
