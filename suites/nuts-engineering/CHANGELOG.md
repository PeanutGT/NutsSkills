# Changelog

nuts-engineering 套組的版本紀錄。各 skill 自己的版本見 `skills/<name>/CHANGELOG.md`（本目錄底下）。

## 1.3.0 — 2027-01-02

依上游取材對象的新版本與 Claude 最新模型（Fable 5.2、Opus 5.6、Sonnet 5.6、Haiku 5.5）的提示指南調整。內容以自己的話改寫。

- **nutshell 1.4.0**：措辭放緩；只有會改變結果或難以回復時才提問。
- **clarify 1.2.0、plan 1.2.0**：小改動直接提方案；沒有 spec 的小改動不必寫計畫檔。
- **tdd 1.2.0**：repo 自己的測試規定優先。
- **verify 1.2.0**：回報列出改動、假設與沒測的部分。
- **ship 1.2.0**：刪 branch／worktree 前列出會遺失的檔案並詢問。
- **fresh-eyes 1.0.1**，以及 nutshell、tdd 的描述：修 Haiku 5.5 的觸發漏選；tdd 明確要求一次一個測試。
- **writing-skills 1.2.0**：對齊官方 skill 寫作指南。
- **code-review 1.2.1、repo-map 1.3.1、roadmap 1.0.1** 修正（#47–#49）：repo-map 不再對解析不了的 import 回報「沒人使用」；code-review 審目前工作時納入未 commit 的改動；clarify／roadmap／nutshell／debug 的矛盾規則。

## 1.2.0 — 2026-12-13

- **新增 `roadmap`**：多里程碑專案或要分給多個 session／thread／agent 的工作，先定目標、技術選擇與里程碑，再逐一進 spec／plan。未知分成「問使用者就能決定」與「要實測才知道」（標 `VERIFY FIRST:` 並寫決定規則，不編暫定值），`USER:` 標出只有使用者能做的步驟，session 間用自足的 brief 交接。參考 Ethan-OwO/Project-planning-skill（MIT）的做法，以自己的話改寫。
- **nutshell 1.2.0**：路由表與流程加入 `roadmap`。
- **支援 Google Antigravity（Gemini）**：套組加上 `.antigravity-plugin/plugin.json`，可用 `agy plugin install ./NutsSkills/suites/nuts-engineering` 安裝，或把 skill 資料夾複製到 `~/.gemini/config/skills/`／`<專案>/.agents/skills/`。skill 內容沒有改；Claude Code、Codex 的安裝方式不變。`validate_skills.py` 會檢查這份 manifest 的名稱與欄位。
- **內容整理**：clarify、code-review、design、ship、writing-skills 1.1.1（code-review／design／ship 補上完成條件；clarify 指向 roadmap；writing-skills 完成條件包含 README）；roadmap description 刪掉流程摘要。
- **repo-map 1.1.1**：完成條件改成「跑過 `--find` 或建過 map」，和流程第 1 步一致。
- **nutshell 1.3.0**：寫程式前的極簡檢查順序、絕不能省清單、`SHORTCUT:` 捷徑註記、寬鬆／標準／嚴格三段強度。
- **code-review 1.2.0**：審查時檢查 diff 能不能更小（過度設計清單）。
- **simplify 1.1.0**：全 repo 過度設計稽核、`SHORTCUT:` 技術債清單。
- **repo-map 1.3.0**：`--impact`（改動會波及哪些檔案）、`--path`（兩點之間的 import 路徑）、`--hubs`（核心檔案）、`--clusters`（分群）、`--mermaid`（圖）。

## 1.1.1 — 2026-11-15

- **修正 claude.ai／Claude 桌面版「新增市集」同步失敗**（#29）：套組改成自己的 plugin 目錄 `suites/nuts-engineering/`，加上 `.claude-plugin/plugin.json`，14 個 skill 搬到 `suites/nuts-engineering/skills/`。marketplace 條目改為 `"source": "./suites/nuts-engineering"`，不再用 `strict: false` 加 `skills` 清單。
- skill 內容沒有改；Claude Code 已安裝的使用者執行 `/plugin marketplace update nutsskills` 後重新安裝即可。

## 1.1.0 — 2026-11-06

參考 mattpocock/skills、obra/superpowers v7、addyosmani/agent-skills、google/elephant-goldfish-model 的最新版本改版，內容以自己的話改寫。

- **新增 `fresh-eyes`**：交付 spec／plan、做難以回頭的決策或審查大型 diff 前，讓沒有對話脈絡的 reviewer 冷讀，回饋分四類處理。
- **debug**：先做出會針對這個 bug 變紅的單一指令，才開始猜原因；3–5 個可證偽假設、帶標籤的除錯 log、回歸測試放在真實的 seam。
- **verify**：需求逐條對照；回歸測試要用「還原修正 → 必須失敗」證明；委派的工作要自己看 diff。
- **code-review**：「是否符合 spec」與「是否符合規範」兩軸分開審，回報前每條發現都要對照程式碼查證。
- **repo-map 1.1.0**：`--find` 只列出真正提到該名稱的行；能解析同資料夾的 import。
- **tdd、clarify、spec、plan、design、ship、writing-skills、nutshell**：先決定 seam 與測試反模式、先判斷是否需要提問、builder check、計畫自我檢查等小幅更新。
- 評測結果（Sonnet 與 Opus 對照、更難的 code-review 題、repo-map token 實測）見 `suites/nuts-engineering/skills/nutshell/evals/RESULTS.md`。

## 1.0.0 — 2026-11-05

- 初版：13 個 skill。路由 `nutshell`（含四條行為底線），加上 clarify、spec、plan、tdd、debug、verify、code-review、design、simplify、ship、writing-skills 與 repo-map。
