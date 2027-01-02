# exam-prep 更新紀錄

格式參考 [Keep a Changelog](https://keepachangelog.com/zh-TW/1.1.0/)，版本號遵循 [語意化版本](https://semver.org/lang/zh-TW/)。

## [2.5.0] - 2027-01-02

### 新增
- 產出的 PDF 有書籤：在閱讀器側欄可直接跳到章、節、每張題型解題卡與 Cornell 主題，標題裡的數學符號也會顯示（上下標顯示成一般字元，例如 λ1）。PDF 同時帶有標題等結構標籤，螢幕閱讀器可用
- `ingest.py` 支援舊格式 `.ppt`、`.doc`（需要 LibreOffice）：`.ppt` 保留講者備註，`.doc` 轉成 PDF 讀取，方程式和圖可以看圖確認。沒有 LibreOffice 時報告會說明怎麼處理
- `ingest.py`：同一份資料給了兩種格式（例如 `ch1.pptx` 和 `ch1.pdf`）時，報告提醒先比對、內容相同只讀一份

### 修正
- `ingest.py`：同名檔案（不同格式，或不同資料夾的 `slides.pdf`）的輸出會互相覆蓋，前一份的文字不見而且沒有提示。現在後面的檔案改用 `ch1_2` 這樣的檔名，並寫在報告裡

## [2.4.2] - 2026-11-15

### 修正
- claude.ai／桌面版「新增市集」同步 `PeanutGT/NutsSkills` 失敗：plugin 改以 `skills/exam-prep` 為根目錄，並新增 `.claude-plugin/plugin.json`（claude.ai 要求每個 plugin 自帶 manifest）。Release zip 不含 `.claude-plugin/`

## [2.4.1] - 2026-11-04

修正 2.3.0／2.4.0 程式碼審查找到的問題，每項都加進 smoke test。

### 修正
- `solve_circuit`：畫了兩個以上的接地符號時沒有視為同一個節點，算出錯的答案（例：應為 6/5 A，算出 0）且不報錯；斷線檢查也把接地點當成已連接
- `ingest.py`：頁碼範圍寫反（`180-120`）或寫 0 時，原本會讀進整份 PDF；現在直接報錯並說明正確寫法
- `ingest.py` 向量圖偵測改成只數描邊的線條（螢光底是填色，不算），並扣掉每頁同位置重複的模板線條（最多扣 5 條）。用電路學課本、數位邏輯、Java、企管投影片校準：原本漏掉的小電路（約 7 條線）現在抓得到，螢光底投影片不再誤判
- `render.mjs`：英文只有「shown below／above」或「shown in the figure／circuit…」才算指向圖，「as shown in Theorem 2」不再誤報 `figure missing`
- `ingest.py`：Git Bash 會把 `/c/x.pdf:1-3` 轉成 `\c\x.pdf`，現在會還原成 `C:/x.pdf`；錯誤訊息改用 UTF-8 輸出

### 變更
- `setup.py --check` 也檢查 `pdftocairo`、`pdftohtml`、`pdfimages`（選用）
- 字型與 LibreOffice 的安裝位置集中到 `scripts/local_paths.py`，Windows 路徑改由環境變數決定
- smoke test 的輸出改用 UTF-8（Windows 中文主控台印出失敗紀錄時不再中止）
- 實測確認：簡體中文、日文、韓文、emoji 檔名在 Windows 上都能讀取與預覽

## [2.4.0] - 2026-11-04

需要看圖的題目（電路圖等）不再缺圖，而且圖和解答一定對得起來。

### 新增
- `figures.schematic`：用 schemdraw 畫電路圖、邏輯閘圖，沿用 figures.py 的字型與配色，標籤可用中文；畫完檢查懸空的端點（少畫導線）
- `figures.R`／`V`／`I`／`C`／`L`／`Vdep`／`Idep` 與 `figures.solve_circuit`：元件帶數值，直接從畫出來的接線做節點分析求解，解答對照圖驗算。實測抓到手寫方程式抓不到的錯：電源極性畫反、少一段導線
- `ingest.py` 偵測向量圖（電路圖、方塊圖、圖表）：這類頁面文字層完整又沒有圖片，以前被當成「文字就夠」，模型從頭到尾看不到電路。用 pdftocairo 數每頁畫的線條，和同一份檔案最空的頁比較（扣掉投影片模板）
- `render.mjs` 防呆：題目寫了「如圖」「下列電路」「as shown」等卻沒有附圖時印出 `figure missing`，圖檔路徑錯誤時印出 `image not found`
- SKILL.md 第 2 步新增「題目附圖」問題（電路、力學、幾何、圖論等科目才問）：需要圖的題目都畫圖，或只出文字能說清楚的題目

### 變更
- question-design.md 新增「需要圖的題目」：圖放在題目卡裡、數值和題幹與 `verify.py` 共用同一份、畫不出就改寫題目
- figures.md 新增電路圖一節；reading-inputs.md 要求把考古題的圖用文字記進 materials.md
- `setup.py` 會安裝 schemdraw（選用）；smoke test 加測電路圖求解、極性與斷線、向量圖偵測、兩種防呆警告

### 修正
- 整本書目錄：書籤最外層只有一個書名時，往下多顯示一層（原本只列到「章」，看不到「節」）
- `ingest.py` 讀大檔案的指定頁：`pdfimages` 原本掃整本書，1,000 頁的課本讀 18 頁要 29 秒，現在約 7 秒
- `verify_helpers.py` 在 Windows 中文主控台輸出 Ω、Δ、中文時變亂碼

## [2.3.0] - 2026-10-31

整本課本不再整本讀進來。

### 新增
- `ingest.py`：超過 150 頁的 PDF（`--book-pages` 可調）當成整本書，不抽全文，改寫 `text/<檔名>-outline.md`：由 PDF 書籤整理的目錄，每章附 PDF 頁碼範圍；沒有書籤時給前 30 頁的文字（印出來的目錄通常在這裡）。實測一本 1,345 頁的課本：原本 80 秒、抽出約 230 萬字（約 70 萬 tokens），現在幾秒內完成、目錄約 20 KB
- `ingest.py`：`"檔案.pdf:起-迄,起-迄"` 只讀指定頁（PDF 頁碼），PPTX 也適用；輸出檔名帶範圍，同一本書可分段讀。超出總頁數時報告會提醒

### 變更
- SKILL.md、reading-inputs.md：「先讀完再問範圍」對整本課本改為先用目錄問範圍，再只讀選定章節
- smoke test 加測整本書模式與範圍讀取

## [2.2.2] - 2026-10-31

在 Windows 11（Claude Code）上實測後的修正。

### 修正
- `ingest.py`：Git for Windows 內附 xpdf 版的 `pdftotext`，在 Git Bash 和 PowerShell 裡都排在 poppler 前面。xpdf 預設輸出 Latin-1，中文會整段消失（不會報錯），數學符號也會變亂碼。現在 poppler 工具一律優先取用和 `pdfinfo` 同資料夾的那一份，並明確指定 `-enc UTF-8`
- `ingest.py`：沒裝 poppler 時，報告寫「找不到 pdfinfo，請安裝 poppler」，不再是看不懂的「[WinError 2] 系統找不到指定的檔案」
- `setup.py --check`：認出 xpdf 版 `pdftotext` 並標 ✗（原本誤判為 ✓），用和 `ingest.py` 相同的方式找 poppler

### 變更
- Windows 安裝 poppler 的提示改以 `winget install oschwartz10612.Poppler` 為主（Windows 11 內建 winget），並提醒裝好後要重開終端機
- smoke test：子程序輸出改以 UTF-8 解碼（原本在 cp950 下讀取執行緒會丟例外）；ingest 多檢查考古題的中文確實有抽出來
- `tools/validate_skills.py`：在 cp950 主控台印 ✓／✗ 會中止，stdout 改為 UTF-8

## [2.2.1] - 2026-10-30

Windows 相容性修正。

### 修正
- `ingest.py`：在 Windows 繁中環境（cp950）讀不了含中文的 PDF／DOCX——poppler 與 pandoc 輸出 UTF-8，但 Python 預設用系統語系解碼，每份檔案都會變成「讀取失敗」；現在固定以 UTF-8 解碼
- `ingest.py`、`preview.py`：輸出被導向時（例如 Claude Code 執行指令），報告中的 `↳` 等符號在 cp950 無法輸出，程式會在最後中止；stdout 改為 UTF-8
- `preview.py`：PDF 資訊同樣固定以 UTF-8 解碼

### 變更
- 總覽圖的頁碼標籤字型加入 Windows、macOS 的路徑；都找不到時改用 20px 的內建字型（原本是 10px；Pillow 10.1 以前的內建字型不能調大小，仍是 10px）
- 找 LibreOffice 時也檢查 Windows、macOS 的預設安裝位置（通常不在 PATH 裡），`ingest.py` 與 `setup.py` 一致
- README 執行需求補上各平台安裝 poppler 的方式

## [2.2.0] - 2026-10-30

支援 OpenAI Codex。

### 新增
- `scripts/setup.py`：`--check` 列出缺少的執行環境（Node.js、npm 套件、Chromium、Python 套件、poppler、中文字型），不安裝、離線也能跑；不加參數則一次裝好能自動安裝的部分。Codex 預設沙箱不能連網、不能寫入專案以外的地方，可以先在終端機跑一次
- `agents/openai.yaml`：Codex 介面顯示的名稱、簡介與預設提示
- README 加入 Codex 的安裝方式（plugin marketplace 或複製到 `~/.codex/skills/`）

### 變更
- SKILL.md 加入「0. 環境」步驟，並說明 `<skill-dir>` 是 SKILL.md 所在的資料夾
- `render.mjs`：npm 套件裝不起來時（沒有網路或沙箱擋住）直接說明原因並指向 `setup.py`，不再丟出一長串 npm 錯誤
- 交付檔案與 Google Drive 的說明不再假設一定有傳檔工具或連接器，沒有時改給檔案路徑、請使用者把檔案放進工作資料夾

## [2.1.0] - 2026-10-29

減少 token 用量：原始資料只讀一次、只看真正需要看的頁面、只載入需要的說明。

### 新增
- `scripts/ingest.py`：一次讀完所有資料（PDF、PPTX、DOCX、照片、文字檔），抽出文字並自動判斷哪些頁面需要看圖（掃描頁、公式被拆碎、圖表、照片），只把這些頁面以低解析度拼成總覽圖；PPTX 的講者備註也會讀進來
- `materials.md` 流程：讀完寫成一份標好出處的整理稿，之後所有文件都只根據它與 `concepts.md` 撰寫，不再重讀原始檔
- `scripts/preview.py`：整份 PDF 拼成縮圖總覽檢查排版，只放大有問題的頁
- 能派出子代理的環境（Claude Code、Claude app 的代理式工作環境），資料多時把讀取工作交給子代理，主對話只拿回整理結果

### 變更
- description 縮短約一半（每個對話都會載入的部分）
- SKILL.md 從約 4,900 降到約 3,200 tokens；五種整理方式的寫法拆到 `references/styles/`，只讀這次要產出的那幾份
- 指示改用一般說法（「有提問工具就用，沒有就用文字問」），不綁定特定工具名稱

## [2.0.0] - 2026-10-25

### 新增
- **整理方式可複選，每種一份 PDF**：題型解題卡（依考試題型重組：辨識 → SOP → 範例 → 陷阱）、Cornell 回憶筆記（左欄提示、右欄答案）、分層講義（30 秒／5 分鐘／完整）
- **概念分析**：寫文件前先整理每個概念的前置依賴、出處、考古題出現次數；講解順序依依賴關係排列
- **概念地圖**：每份整理文件都有全範圍總圖與每章章節圖（Mermaid）
- **教學圖表**：`scripts/figures.py`（分布長條圖、機率面積、直方圖、盒鬚圖、迴歸、文氏圖、線性變換、函數圖）
- 找不到 Chromium 時自動嘗試安裝，失敗時給出明確的處理方式

### 變更
- 執行時的詢問改為「整理方式」與「章節式詳細程度」分開問
- 圖上的數值也納入驗算；`pmf_bar` 在被標示的機率有尾巴沒畫進圖時會警告

## [1.1.0] - 2026-10-24

### 新增
- 學習講義（詳盡、可自學的章節講義）
- 練習題語言可選：跟考古題一樣／中文／英文／中英對照
- 支援 Google Drive 檔案與資料夾連結作為輸入

## [1.0.0] - 2026-10-24

### 新增
- 第一版：重點整理、練習題、獨立解答本、公式小抄
- 三套主題（現代筆記風、教科書風、精簡小抄風）
- KaTeX 數學公式排版、計算題 SymPy 驗算
