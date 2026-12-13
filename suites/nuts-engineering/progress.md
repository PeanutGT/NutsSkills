# nuts-engineering 進度與交接

開發用筆記，不會打包進 Release zip。上半部是**設計決策**（很少改），下半部是**現況與待辦**（每次改版更新）。

---

## 一、設計決策

- 套組 = 路由 `nutshell`（四條行為底線＋挑選下一個 skill）＋各階段一個 skill：roadmap、clarify、spec、plan、tdd、debug、verify、code-review、design、simplify、ship、writing-skills、fresh-eyes，加上工具型的 `repo-map`
- 每個 skill 獨立可用，彼此只用「Related: …」互相指引，不互相 import
- 參考外部頂尖 skill（mattpocock/skills、obra/superpowers、addyosmani/agent-skills、google/elephant-goldfish-model）時**以自己的話改寫**，不複製原文
- 每個 skill 都要有 `evals/triggers.json`（3 應觸發／2 不應觸發）與 `evals/behavior/`；宣稱「有幫助」前要跑過沒有 skill 的 baseline
- 評測結果集中寫在 `suites/nuts-engineering/skills/nutshell/evals/RESULTS.md`，每輪標日期、受測模型與 n
- Antigravity（Gemini）：同一個套組目錄另放 `.antigravity-plugin/plugin.json`（優先於根目錄 plugin.json，可與 `.claude-plugin/` 並存）；Antigravity 讀 `skills/<名稱>/SKILL.md`，SKILL.md 不必為它改寫。`agy plugin install <GitHub 網址>` 只讀 repo 根目錄，多 plugin 的 repo 要 clone 後用本機路徑安裝
- 目錄：套組本身就是 plugin 目錄（`.claude-plugin/plugin.json`＋`skills/<名稱>/`），marketplace 用 `"source": "./suites/nuts-engineering"`。claude.ai 市集同步需要 plugin 有自己的 manifest，不能用 `source: "./"`＋`strict: false`＋`skills` 清單（#29）
- 發版：各 skill 的 `metadata.version`／CHANGELOG 照常維護，套組版本寫在 `suites/nuts-engineering/CHANGELOG.md`，推 `nuts-engineering-v<版本>` tag 或手動觸發 Release，每個 skill 各一個 zip

---

## 二、現況

- **最新套組版本：1.1.0**（2026-11-06 已發布 Release `nuts-engineering-v1.1.0`）。各 skill 1.1.0，`simplify`、`fresh-eyes` 為 1.0.0
- 有效的部分（Sonnet、Opus 都有改善）：design、clarify、ship。debug、verify 對 Opus 沒有額外效果
- 2026-11-07：新增更難的 code-review 評測題 `suites/nuts-engineering/skills/code-review/evals/review-cross-file/`（4 個要讀 diff 以外的檔案才看得到的錯誤＋1 個誘答）。每個錯誤都已在 fixture 實際重現，**還沒跑有／無 skill 對照**

- 2026-11-15：#29 改成獨立 plugin 目錄（套組 1.1.1，未發布）。**還沒在 claude.ai「新增市集」實際同步確認**，也還沒在 Claude Code 重裝確認 15 個 skill 都載入

- 2026-12-06：新增 `roadmap`（套組 1.2.0，未發布）。參考 Ethan-OwO/Project-planning-skill（MIT），以自己的話改寫成通用版（不限 Claude Code Projects，文件預設放 repo 的 docs/）。有 triggers.json 與行為案例，**還沒跑觸發測試，也還沒跑有／無 skill 對照**

- 2026-12-13：支援 Google Antigravity（Gemini），套組 1.2.0 一起出（未發布）。依官方文件（antigravity.google/docs/build-plugins、/docs/skills、plugin.json schema）寫成，**還沒在真的 Antigravity 安裝實測**（雲端環境連不到 antigravity.google，也沒有 `agy`）

## 三、待辦（依優先順序）

- **Antigravity 實測**（在 MSI 上）：`agy plugin validate --strict ./suites/nuts-engineering` 無錯誤 → `agy plugin install ./suites/nuts-engineering` → `agy plugin list --json` 列出 15 個 skill → 新對話說「幫我修這個 failing test」看 nutshell／debug 是否觸發；`/repo-map` 能跑 `scripts/repo_map.py`。App 端：資料夾複製到 `~/.gemini/config/plugins/` 後 Customizations → Installed 看得到。有問題記在這裡

0. 合併 #29 的 PR 後：claude.ai／桌面版重新同步市集，確認 nuts-engineering 出現、15 個 skill 都在；Claude Code `/plugin marketplace update nutsskills` 後重裝確認；再決定是否發 1.1.1
1. 跑 `review-cross-file`：Sonnet、Opus 各跑有／無 skill，結果寫進 RESULTS.md
2. 重跑觸發測試：1.1.0 改寫了 nutshell 與 code-review 的 description，改寫後沒有重跑（上次 nutshell 0/3）
3. 重跑改版後 debug、verify、code-review 的行為 eval（1.1.0 改版後沒重跑）
4. 跑 `roadmap`：觸發測試（特別是和 clarify 的分界）＋價格追蹤行為案例的有／無 skill 對照
5. repo-map：沒有明顯關鍵字的結構題（例如「改這個欄位會影響哪些地方」），測 `--find` 是否比 grep 省
