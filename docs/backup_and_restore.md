# 專案備份與復原（12/15 demo前）

目前沒有GitHub遠端，所有成果只在這台電腦。`analysis_results/`（demo工作、錄影、參考庫）、`models/`與`.venv-analysis/`也都不在Git裡。demo前請至少備份一次到隨身碟或其他磁碟。

## 備份

插上隨身碟（例如磁碟機`E:`），在專案根目錄執行：

```powershell
.\scripts\backup_project.cmd E:\pitch-analysis-backup
```

- 複製整個專案，含`.git`（完整版本歷史）、`analysis_results/`、`models/`、`.venv-analysis/`與`config/`。11/28實測約17.4 GB、75,779個檔案，32 GB隨身碟即可。
- 略過`.claude`（Claude的工作區）、`.cache`與`__pycache__`。
- 不會刪除目的地既有檔案；再次執行會覆蓋同名檔案、補上新檔案。
- 不能指定到專案資料夾裡面。
- 完成時顯示「備份完成」，紀錄寫在目的地的`backup_log.txt`。

## 復原

1. 把備份資料夾整個複製回`D:\project\pitch-analysis`（**同一路徑**最省事）。
2. 執行`.\scripts\start_demo.cmd /check`，全部`[OK]`即可demo。
3. 若放在不同路徑或不同電腦，`.venv-analysis`裡的Python路徑可能失效：依README的環境建立步驟重建`.venv-analysis`，再執行第2步。

## 備份不到的東西

- 分析**新影片**時用的人物偵測／骨架模型，部分快取在使用者目錄（例如`~/.cache`），沒有包含在備份中。demo只回放已保存結果，不需要這些模型；換電腦後若要現場分析新影片，需依README重新準備。
- Claude的工作分支在`.claude/worktrees`內，未備份；所有已完成的工作都已快轉到主目錄的`codex/comparison-angle-evidence`，會隨`.git`一起備份。
