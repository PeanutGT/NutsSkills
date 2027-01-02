# nuts-engineering 進度與交接

開發用筆記，不會打包進 Release zip。上半部是**設計決策**（很少改），下半部是**現況與待辦**（每次改版更新）。

---

## 一、設計決策

- 套組 = 路由 `nutshell`（四條行為底線＋挑選下一個 skill）＋各階段一個 skill：roadmap、clarify、spec、plan、tdd、debug、verify、code-review、design、simplify、ship、writing-skills、fresh-eyes，加上工具型的 `repo-map`
- 上游版本與模型的對照紀錄見下方「取材來源」，下次同步從那裡接
- 每個 skill 獨立可用，彼此只用「Related: …」互相指引，不互相 import
- 參考外部頂尖 skill（mattpocock/skills、obra/superpowers、addyosmani/agent-skills、google/elephant-goldfish-model）時**以自己的話改寫**，不複製原文
- 每個 skill 都要有 `evals/triggers.json`（3 應觸發／2 不應觸發）與 `evals/behavior/`；宣稱「有幫助」前要跑過沒有 skill 的 baseline
- 評測結果集中寫在 `suites/nuts-engineering/skills/nutshell/evals/RESULTS.md`，每輪標日期、受測模型與 n
- Antigravity（Gemini）：同一個套組目錄另放 `.antigravity-plugin/plugin.json`（優先於根目錄 plugin.json，可與 `.claude-plugin/` 並存）；Antigravity 讀 `skills/<名稱>/SKILL.md`，SKILL.md 不必為它改寫。`agy plugin install <GitHub 網址>` 只讀 repo 根目錄，多 plugin 的 repo 要 clone 後用本機路徑安裝
- 目錄：套組本身就是 plugin 目錄（`.claude-plugin/plugin.json`＋`skills/<名稱>/`），marketplace 用 `"source": "./suites/nuts-engineering"`。claude.ai 市集同步需要 plugin 有自己的 manifest，不能用 `source: "./"`＋`strict: false`＋`skills` 清單（#29）
- 發版：各 skill 的 `metadata.version`／CHANGELOG 照常維護，套組版本寫在 `suites/nuts-engineering/CHANGELOG.md`，推 `nuts-engineering-v<版本>` tag 或手動觸發 Release，每個 skill 各一個 zip

---

## 二、現況

- **最新已發布：1.3.0**（Release `nuts-engineering-v1.3.0`，2027-01-02，15 個 skill zip；同步上游與最新模型、repo-map／code-review／規則矛盾修正）
- 目前各 skill 版本：nutshell 1.4.0；clarify、plan、tdd、verify、ship、writing-skills 1.2.0；repo-map 1.3.1；code-review 1.2.1；design 1.1.1；simplify、debug、spec 1.1.0；fresh-eyes、roadmap 1.0.1
- 有效的部分（Sonnet、Opus 都有改善）：design、clarify、ship。debug、verify 對 Opus 沒有額外效果
- 2026-11-07：新增更難的 code-review 評測題 `skills/code-review/evals/review-cross-file/`（4 個要讀 diff 以外的檔案才看得到的錯誤＋1 個誘答）。每個錯誤都已在 fixture 實際重現，**還沒跑有／無 skill 對照**
- 2026-11-15：#29 改成獨立 plugin 目錄（PR #31 已合併，已發布 1.1.1）。**還沒在 claude.ai「新增市集」實際同步確認**，也還沒在 Claude Code 重裝確認 15 個 skill 都載入
- 2026-12-06：新增 `roadmap`（PR #34 已合併）。參考 Ethan-OwO/Project-planning-skill（MIT），以自己的話改寫成通用版（不限 Claude Code Projects，文件預設放 repo 的 docs/）。有 triggers.json 與行為案例，觸發測試已跑（5/5），**還沒跑有／無 skill 對照**
- 2026-12-13：支援 Google Antigravity（Gemini）（PR #35 已合併）。依官方文件（antigravity.google/docs/build-plugins、/docs/skills、plugin.json schema）寫成，**還沒在真的 Antigravity 安裝實測**（雲端環境連不到 antigravity.google，也沒有 `agy`）
- 2026-12-13：文件與 skill 內容檢視，修正過時資訊與矛盾（repo-map 完成條件、兩份 plugin.json 要同步的規則）；另一個 PR 整理措辭：code-review／design／ship 補完成條件、clarify 指向 roadmap、roadmap description 縮短
- 2026-12-13：15 個 skill 觸發測試重跑：Sonnet 74/75、Opus 75/75。nutshell 從 0/3 修到 3/3，roadmap 與 clarify 分界正常（見 RESULTS.md 第四輪）
- 2026-12-24：repo-map 1.3.1 修 `--impact` 誤報、中文檔名漏掉、刪檔中斷。同次檢視還有未處理項目：`--find` 漏掉經 `__init__.py` 轉出的呼叫端；README／marketplace 寫 map 約原始碼 1/20–1/30，本 repo 實測 13.3 倍

### 取材來源（2026-12-31 對照）

| 來源 | 看到的最新版 | 結果 |
|---|---|---|
| obra/superpowers | v7.1.0（12-12） | 採用：小改動不寫文件、送審前跑計畫檢查、刪除前列檔案 |
| addyosmani/agent-skills | 0.6.22（12-30，第三方摘要頁） | 採用：repo 測試規定優先 |
| mattpocock/skills | v1.3.2（10-29） | 上次已涵蓋 |
| DietrichGebert/ponytail | v5.4.0（12-12） | 不採用：task-to-pr 與 ship／code-review 重疊 |
| Graphify-Labs/graphify | 0.9.133（12-23） | 不採用：多為它自己的解析器修正 |
| google/elephant-goldfish-model | 無版本號 | 流程沒有看到需要跟進的變化 |
| Ethan-OwO/Project-planning-skill | **沒讀到**（抓取服務限流） | 下次補看 |

模型：Claude Fable 5.2、Opus 5.6、Sonnet 5.6、Haiku 5.5（官方 models overview）。2027-01-02 已在 Opus 5.6、Sonnet 5.6、Haiku 5.5 跑行為與觸發測試（RESULTS.md 第五輪，只跑 with skill）。Haiku 的兩類問題（tdd 一次寫多個測試、觸發 74/78）已修並重跑通過。

## 三、待辦（依優先順序）

0. **極簡寫法＋程式碼關係圖**：計畫見 `plans/lean-coding-and-code-graph.md`（2026-12-13 核准，四題皆 A；分 P1–P4 實作）。P1（nutshell 1.3.0 寫前檢查）已做，新增行為案例 `skills/nutshell/evals/lean-date-picker/`、`lean-csv-parse/`，**有／無 skill 對照還沒跑**；description 未改，不需重跑觸發測試。P2（code-review 1.2.0 過度設計檢查、simplify 1.1.0 稽核＋技術債清單）已做，新增 `skills/code-review/evals/review-over-engineering/`（5 個可省的地方＋2 個誘答），**有／無 skill 對照還沒跑**；觸發測試 Sonnet 77/77。P3（repo-map 1.2.0 `--impact`、`--path`）已做，單元測試 26 個通過，觸發測試 76/78（repo-map 6/6，nutshell 2 題判斷者變異）；**待辦 6 的結構題（`--impact` 與 grep 比工具呼叫數）還沒跑**。P4（repo-map 1.3.0 `--hubs`、`--clusters`、`--mermaid`）已做，單元測試 43 個通過；在本 repo 與 pallets/flask 試跑，分群大致合理，但 flask 的 `src/flask/__init__.py` 被 52 個檔案 import，把大部分測試拉成同一群（SKILL.md 已註明先看 `--hubs`）
1. **市集同步確認**：claude.ai／桌面版重新同步市集，確認 nuts-engineering 出現、15 個 skill 都在；Claude Code `/plugin marketplace update nutsskills` 後重裝確認。（1.3.0 已發布）
2. **Antigravity 實測**（在 MSI 上）：`agy plugin validate --strict ./suites/nuts-engineering` 無錯誤 → `agy plugin install ./suites/nuts-engineering` → `agy plugin list --json` 列出 15 個 skill → 新對話說「幫我修這個 failing test」看 nutshell／debug 是否觸發；`/repo-map` 能跑 `scripts/repo_map.py`。App 端：資料夾複製到 `~/.gemini/config/plugins/` 後 Customizations → Installed 看得到。有問題記在這裡
3. 跑 `review-cross-file`：Sonnet、Opus 各跑有／無 skill，結果寫進 RESULTS.md
4. 重跑改版後 debug、verify、code-review 的行為 eval（1.1.0 改版後沒重跑）
5. 跑 `roadmap` 價格追蹤行為案例的有／無 skill 對照
6. repo-map：沒有明顯關鍵字的結構題（例如「改這個欄位會影響哪些地方」），測 `--find` 是否比 grep 省
