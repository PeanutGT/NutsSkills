# NutsSkills — Claude Code 工作說明

PeanutGT（曹萬生）的 Claude Skills 合集，公開於 https://github.com/PeanutGT/NutsSkills ，有其他人在使用。和使用者溝通用**繁體中文**。

## 先讀哪裡

| 要做什麼 | 先讀 |
|---|---|
| 任何 exam-prep 的工作 | `skills/exam-prep/progress.md`（現況、決策、待辦） |
| 任何 music-studio 的工作 | `skills/music-studio/progress.md` |
| 任何 nuts-engineering 的工作 | `suites/nuts-engineering/progress.md`，評測結果見 `suites/nuts-engineering/skills/nutshell/evals/RESULTS.md` |
| 新增 skill、發版流程 | `CONTRIBUTING.md` |

## 規則（使用者明確要求）

- **git commit 作者只有使用者**：`PeanutGT <55914825+PeanutGT@users.noreply.github.com>`（GitHub noreply 信箱，2026-11-01 起；不要用 gmail）。不加 `Co-Authored-By`、不加任何 Claude／session 連結的 trailer 行。commit 前確認 `git config user.name` / `user.email`
- 授權 Apache-2.0；每個 SKILL.md frontmatter 要有 `license: Apache-2.0`
- 不要在 issue、範例或測試檔中放有版權的課程講義或考卷
- **branch 名稱要說出目標**：用簡短的英文 kebab-case 描述這個 branch 要做什麼，例如 `exam-prep-plugin-version`、`music-studio-loudness-fix`。不要用 thread 或 session 編號（例如 `claude/project-thread-31g3c9`）；工具規定要加前綴時（例如 `claude/`），前綴後面接目標，例如 `claude/exam-prep-plugin-version`

## Repo 結構與慣例

- `skills/<name>/`（單獨的 skill）或 `suites/<套組>/skills/<name>/`（套組的 skill，例如 nuts-engineering 的 15 個）：資料夾名＝SKILL.md 的 `name`。frontmatter 只能用 `name`、`description`、`license`、`allowed-tools`、`metadata`、`compatibility`（Claude.ai 上傳限制）；`description` ≤ 1024 字且不可有 `<` `>`
- 版本號在 `metadata.version`（語意化版本），每次改版同時在該 skill 的 `CHANGELOG.md` 最上方加條目
- 新 skill 要加進 `README.md`、`README.en.md` 的表格與 `.claude-plugin/marketplace.json`（套組的 skill 放進套組 `skills/` 即可）
- 套組目錄就是 plugin 來源：要有 `.claude-plugin/plugin.json`，marketplace 條目只寫 `"source": "./suites/<套組>"`，不要 `strict`／`skills`；不能有 symlink（claude.ai 市集同步會失敗）
- nuts-engineering 另有 `.antigravity-plugin/plugin.json`（Google Antigravity）：改套組的名稱、描述或 skill 清單時，兩份 plugin.json 與 marketplace 條目要一起改
- `evals/` 是測試案例，不會打包進 Release zip
- `docs/images/` 放 README 用圖，不打包

## 常用指令

```bash
pip install pyyaml && python tools/validate_skills.py        # 格式檢查（CI 也會跑）
python tools/smoke_test.py --out dist/smoke                  # exam-prep 端到端：三主題渲染＋ingest＋preview
python tools/build_zip.py exam-prep                          # 打包 dist/exam-prep-<版本>.zip
```

smoke test 需要 Node.js、Chromium（Playwright）、poppler、Noto CJK 字型、Python 的 matplotlib／scipy／sympy／pillow／python-pptx／schemdraw。

## 發版

改 `metadata.version` → 寫 CHANGELOG → 推上 main 且 CI 綠燈 → 任一：
- GitHub → Actions → **Release** → Run workflow → 輸入 skill 名稱
- 或 `git tag exam-prep-v2.2.0 && git push origin exam-prep-v2.2.0`（tag 版本須與 metadata.version 一致）

套組（`suites/<名稱>/` 自成 plugin、底下多個 skill，例如 nuts-engineering）：在 `suites/<名稱>/CHANGELOG.md` 最上方加版本條目，再推 `nuts-engineering-v1.1.0` 這樣的 tag。Release 會驗證套組裡每個 skill，並各附一個 zip。各 skill 自己的 `metadata.version` 與 CHANGELOG 照常維護。

CI：`.github/workflows/validate.yml`（每次 push／PR），`release.yml`（建立 Release 並附 zip）。
