# Changelog

## 1.3.1 — 2026-12-24

- 修正 `--impact` 誤報「沒有任何檔案 import 它」：能解析不在 repo 根目錄的 Python 套件與 `tsconfig.json`／`jsconfig.json` 的路徑別名；解析不到的 import 會列出「可能也有用到」；Go、Rust 等不解析 import 的語言改為明說未知，並列出文字比對到的檔案（`--find` 同樣改為搜尋同語言的檔案）。
- 修正 git repo 裡的中文等非 ASCII 檔名從 map 消失。
- 修正已刪除但未 stage 的檔案讓腳本中斷。

## 1.3.0 — 2026-12-13

- 新增 `--hubs [N]`（被最多檔案 import 的核心檔案）、`--clusters`（以 import 關係做貪婪模組度分群，輸出穩定；連在一起的檔案少於 15 個時不分群）、`--mermaid X`（某一群或某個檔案與其鄰居的 Mermaid 圖）。description 未改。

## 1.2.0 — 2026-12-13

- 新增 `--impact X`（改 X 可能波及哪些檔案，依距離分層，預設 3 層，`--depth` 可調；X 是符號時只從真正提到它的 importer 開始）與 `--path A B`（兩個檔案或符號之間最短的 import 路徑，每一步標方向）。只看 import，動態呼叫與設定檔看不到。description 加上「改動可能影響哪些檔案」。

## 1.1.1 — 2026-12-13

- 修正完成條件與流程矛盾：流程說知道名稱就先用 `--find`，完成條件卻要求一定要建 map。現在 `--find` 或建 map 任一即可。

## 1.1.0 — 2026-11-05

- `--find` 改成列出真正提到該名稱的行（`referenced at: 檔案:行`），只看定義檔與匯入它的檔案；以前只列出「匯入了這個檔案」的檔案，會把只 import 卻沒呼叫的檔案（例如 music-studio 的 `pipeline.py`）誤列為呼叫者。
- 修正：腳本互相用 `import common` 這種同資料夾寫法時，import 與「used by」沒有被解析（music-studio、exam-prep 的 scripts 都是這種寫法）。
- SKILL.md：知道名稱就先用 `--find`；大型 repo 不要整份讀 map，只讀相關段落；問題有明確關鍵字時 grep 一樣好。依據是行為 eval：舊版流程在「有關鍵字可 grep」的題目上比不用 skill 多花 2–5% token。

## 1.0.0 — 2026-11-05

- 初版：`scripts/repo_map.py` 產生檔案、公開符號、import 與反向 import 的精簡地圖；`--find` 查符號定義與使用者。屬於 nuts-engineering 套組。
- 實測：NutsSkills 本身 19.8 倍、Python 標準庫 email 29.9 倍、asyncio 21.2 倍、json 26.2 倍（地圖字元數 vs 原始碼字元數）。
