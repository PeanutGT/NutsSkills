# 計畫：極簡寫法（lean coding）與程式碼關係圖（code graph）

開發用文件，不打包進 Release zip。狀態：**已核准（2026-12-13，第四節四題皆選 A）**。P1–P4 已實作（PR #41–#44），各階段未實測項目見 progress.md。

## 一、目標

補上兩個缺口，以自己的設計與文字實作，不複製參考專案的文字或名稱：

1. **極簡寫法**：在「寫程式之前」就擋下不必要的程式碼；也能事後在 diff 或整個 repo 找出過度設計、列出刻意留下的捷徑。
   參考：Ponytail（github.com/DietrichGebert/ponytail，六階檢查、lite/full/ultra 強度、`ponytail:` 註記、review／audit／debt 指令、never-cut 清單）。
2. **程式碼關係圖**：讓 `repo-map` 回答結構問題，而不只是「X 在哪定義」：改 X 會波及哪些檔案、A 到 B 怎麼連、哪些檔案是核心、專案分成哪幾群。
   參考：graphify（github.com/safishamsi/graphify，知識圖、path／explain／query、god nodes、社群分群、多模態）。

## 二、現況（已有的部分）

| 需求 | 現有 | 缺 |
|---|---|---|
| 寫前先問需不需要 | nutshell 底線 2「Simplest thing that works」 | 沒有具體的檢查順序（標準庫 → 平台功能 → 既有依賴 → 一行 → 才寫） |
| 不可省的東西 | 無 | 信任邊界驗證、會掉資料的錯誤處理、安全性、無障礙 |
| 強度切換 | 無 | 使用者說「照做就好」或「能砍就砍」時的行為 |
| 捷徑註記與技術債清單 | 無 | 固定註記格式＋一個 grep 就能列出的清單 |
| diff 過度設計審查 | code-review 的 standards 軸、simplify 的 smells | 沒有「這段可以刪掉／換成標準庫」的專門檢查 |
| 全 repo 過度設計稽核 | 無 | 有順序的稽核步驟與報告格式 |
| 符號在哪、誰用它 | repo-map `--find`、import／used by | — |
| 影響範圍 | 只有一層 used by | 遞移的反向依賴（改 X 波及誰） |
| 兩點路徑、核心節點、分群 | 無 | `--path`、`--hubs`、`--clusters` |
| 文件、schema 進圖 | 無 | Markdown 標題與連結、SQL 表格（選做） |

## 三、不做的事

- 不做 LLM 抽取概念、圖片／PDF 理解、互動式 HTML 圖、外部圖資料庫。repo-map 維持 **Python 標準庫、無網路**。
- 不加環境變數或設定檔來切強度；強度只用對話中的一句話切換。
- 不做函式層級的跨語言呼叫圖（成本高、正則抓不準）；圖以「檔案」為節點，符號層級沿用 `--find`。

## 四、設計決定（2026-12-13 使用者選：1A 2A 3A 4A）

**1. 極簡寫法放哪裡**
- **A（建議）分散到既有 skill**：寫前檢查順序與不可省清單加進 nutshell 底線（每次都會載入，最常生效）；diff 過度設計檢查加進 code-review；全 repo 稽核與技術債清單加進 simplify。不增加 skill 數量，觸發不會互搶。
- B 新增一個 skill（例如 `lean`）全部放一起，nutshell 表格指向它。功能集中好找，但多一個 skill 要觸發，寫程式前不一定會被載入。
- C 只做寫前檢查（nutshell），稽核與技術債清單先不做。

**2. 強度切換**
- **A（建議）三段、只用一句話切換**：「寬鬆」照做但點出更簡單的作法；「標準」（預設）照檢查順序做；「嚴格」先交最小版本，並質疑需求本身。寫成 nutshell 裡的一個小表。
- B 不分段，只有標準行為。
- C 三段＋設定檔（與參考專案相同），要寫設定讀取，與「只用 SKILL.md」的設計不合。

**3. 捷徑註記格式**
- **A（建議）`SHORTCUT:` 註解**：`# SHORTCUT: 只支援 UTC；要時區時改用 zoneinfo`，寫明限制與升級路徑。simplify 用一個 grep 列出成技術債清單。
- B 不在程式碼註記，只寫在 PR 說明。
- C 註記＋另存 `docs/shortcuts.md` 清單檔（要維護兩份，容易不同步）。

**4. 程式碼關係圖做到哪裡**
- **A（建議）檔案層級的圖查詢**：`--impact X`（遞移反向依賴）、`--path A B`、`--hubs`、`--clusters`，加上 `--mermaid` 輸出某一群的圖。全用既有的 import 資料，標準庫實作。
- B A＋把 Markdown 文件（標題、互相連結、提到的檔名）也當節點，可回答「哪份文件講到這個模組」。
- C 只做 `--impact`，其餘之後再說。

## 五、分階段（一階段一個 branch／PR）

| 階段 | 內容 | 改哪裡 | 驗收 |
|---|---|---|---|
| **P0** | 本計畫 | `plans/`、progress.md 指標 | 使用者選完第四節（已完成） |
| **P1** | 寫前檢查順序＋不可省清單＋強度表 | nutshell（1.3.0） | 新增行為案例：「加一個日期選擇器」「解析 CSV」各有／無 skill 對照，看是否先用標準庫／平台功能；nutshell 觸發測試不退步 |
| **P2** | diff 過度設計檢查；全 repo 稽核步驟＋`SHORTCUT:` 技術債清單 | code-review（1.2.0）、simplify（1.1.0） | 新增含過度設計的 fixture diff（單一實作的介面、包一層的 wrapper、自寫的標準庫功能），看 review 是否抓到；description 有改就重跑兩者觸發測試 |
| **P3** | `--impact`、`--path` | repo_map.py、tests、SKILL.md（1.2.0） | 單元測試；progress 待辦 6 的「改這個欄位會影響哪些地方」題目，比較 `--impact` 與 grep 的工具呼叫數 |
| **P4** | `--hubs`、`--clusters`、`--mermaid` | 同上（1.3.0） | 單元測試；在本 repo 與一個中型開源專案上跑，分群結果人工檢查合理 |

每階段完成後：更新該 skill 的 CHANGELOG 與 `metadata.version`、套組 CHANGELOG 的 Unreleased 段、progress.md；回報 PR 編號、哪些沒實測、怎麼測。發版另問。

### 演算法備忘（P3、P4）
- 圖：節點＝原始碼檔，邊＝已解析的 import（Python、JS/TS；其他語言目前沒有 import 解析，P4 再評估 Go／Rust 的簡單解析）。
- `--impact X`：X 可為檔案或符號（符號先用 `--find` 找到定義檔）；沿 `used_by` 做 BFS，依距離分層輸出，預設最多 3 層。
- `--path A B`：無向 BFS 最短路徑，輸出每一步的 import 方向。
- `--hubs`：依（被 import 數＋import 數）排序取前 N，附被誰用。
- `--clusters`：原訂標籤傳播，實作時發現平手規則會讓整張圖併成一群，改用貪婪模組度合併（平手取較小 id，輸出穩定）；每群列出檔案與群間 import 數。不引入 networkx。

## 六、風險
- 底線加長會讓 nutshell 變重：P1 限制新增 ≤ 15 行，並重跑觸發測試。
- 「嚴格」模式可能砍掉使用者真的要的東西：規定先交最小版本並列出被省略的部分，由使用者決定。
- 分群在小 repo 沒有意義：檔案數 < 15 時直接說不分群。
