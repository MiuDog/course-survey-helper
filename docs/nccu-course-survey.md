# 政大期末教學意見調查使用說明

本文件說明如何用 Course Survey Helper 填寫政大（NCCU）期末教學意見調查與核心能力自評。

## 1. 安裝

需要 Python 3.10 以上。在專案資料夾執行：

```powershell
pip install -r requirements.txt
playwright install chromium
```

## 2. 必填設定（config.json）

本程式不讀取系統環境變數，所有設定都寫在專案根目錄的 `config.json`。第一次使用時先複製範本：

```powershell
Copy-Item config.example.json config.json
```

`config.json` 已列在 `.gitignore`，不會被推上 Git。

| 欄位 | 必填 | 預設值 | 說明 |
| --- | --- | --- | --- |
| `entry_url` | **是** | 空白 | 程式開啟瀏覽器後前往的網址，填 iNCCU 校園入口網址。留空的話，執行時終端機會要求你貼上。 |
| `default_radio_index` | 否 | `0` | 樣板預填時每題勾選第幾個選項（0 = 第一個）。 |
| `default_comment_text` | 否 | `"無"` | 樣板預填到文字意見欄的內容。 |
| `core_score_min` | 否 | `4` | 核心能力隨機分數下限（1～5）。 |
| `core_score_max` | 否 | `5` | 核心能力隨機分數上限（1～5）。 |
| `submit_delay_min_sec` | 否 | `1.5` | 每份送出後最短等待秒數（最少 1 秒）。 |
| `submit_delay_max_sec` | 否 | `3.0` | 每份送出後最長等待秒數。 |

範例：

```json
{
  "entry_url": "https://i.nccu.edu.tw/",
  "default_radio_index": 0,
  "default_comment_text": "無",
  "core_score_min": 4,
  "core_score_max": 5,
  "submit_delay_min_sec": 1.5,
  "submit_delay_max_sec": 3.0
}
```

> `entry_url` 請填你實際登入用的 iNCCU 網址；網址沒有 `http` 開頭時程式會自動補上 `https://`。

## 3. 執行流程

```powershell
python main.py
```

1. 程式開啟一個**獨立的瀏覽器視窗**（Playwright Chromium；沒有安裝時改用 Edge 或 Chrome），並前往 `entry_url`。
2. **學生自行在該視窗登入 iNCCU。** 程式不處理帳號密碼。
3. 登入後，**自行點進期末教學意見調查的課程列表頁**（列出各課程「期末教學意見」「核心能力」按鈕的那一頁）。程式偵測到這一頁後才會繼續。
4. 程式開啟第一份問卷並預填預設值。請逐題檢查、改成你的真實意見，這份內容會作為樣板套用到其他課程。
5. 在畫面右上角的控制列勾選要處理的項目、設定核心能力分數範圍，按「確認樣板並依序送出」。
6. 完成後在列表頁確認各課程都顯示「已填」，再回終端機按 Enter 關閉瀏覽器。

## 4. 注意事項

- 送出的每份問卷都以你的名義提交，內容由你負責。
- 對某些課程評價不同時，先手動填好那幾門，再執行程式；已填的會被跳過。
- 執行期間不要在該瀏覽器做其他操作，網頁確認彈窗會被自動按「確定」。
