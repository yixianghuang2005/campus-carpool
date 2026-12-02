<p align="center"><img src="./assets/logo.svg" alt="享車共乘平台標誌" width="160"></p>

# 享車 ShareRide

**共享一程，享受更多。** 以靜宜大學為預設起點，找到方便集合的共乘車班。[開啟享車共乘平台](https://pu-campus-carpool.streamlit.app/)

## 使用方式

- **首頁**　依出發地、目的地或日期搜尋，也可直接查看近期行程。
- **尋找共乘**　使用瀏覽器定位或手動座標，依直線距離、分類、名稱及剩餘座位篩選。選「地圖定位」可查看集合點，點選地圖標記可查看對應行程。
- **行程詳情**　查看出發時間、駕駛、座位及乘客名單，開啟 Google Maps 導航，或點「加入共乘」以暱稱確認報名。
- **發布行程**　先在 OpenStreetMap 點選集合點並填寫路線，再設定時間、暱稱及座位。最後確認預覽才送出。瀏覽器授權定位為選用。
- **手機瀏覽**　底部導覽切換主要頁面；搜尋頁預設顯示清單，可切換地圖。

## 架構

Streamlit 處理互動與 Haversine 距離計算。Python 伺服器透過 HTTPS 將操作送到綁定試算表的 Apps Script。Events 每列一班車，Joins 每列一筆報名，以行程 UUID 關聯。瀏覽器提供的使用者定位只用於距離計算，寫入試算表的是駕駛主動選定的公共集合點。

| 檔案 | 內容 |
| --- | --- |
| app.py | 介面、地圖、分類、距離及 API 呼叫 |
| brand.py、assets/ | 共用行程卡片、品牌標誌、車輛插畫及響應式樣式 |
| gas/Code.gs | 工作表初始化、驗證、行程查詢與寫入 |
| .streamlit/config.toml | 配色 |
| tests/ | 距離與後端報名規則測試 |

## 本機及雲端部署

1. 建立私人 Google 試算表，依課程規範命名。在「擴充功能 → Apps Script」貼入 gas/Code.gs，在專案設定將時區設為 Asia/Taipei。執行 setupSheets 並授權，確認 Events、Joins 已出現。
2. 在自己的電腦執行以下指令產生金鑰。將同一值分別放入 GAS 指令碼屬性 API_TOKEN 與 Streamlit 的 GAS_API_TOKEN。
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
3. 將 GAS 部署為網頁應用程式，以擁有者身分執行，存取者選擇「所有人」。在部署 URL 後加上查詢參數 `?action=ping`，應看到 `{"status":"ok"}`。
4. 建立本機 .streamlit/secrets.toml，填入以下兩個欄位。正式值僅保存在私密設定。
   ```toml
   GAS_WEB_APP_URL = "<部署網址>"
   GAS_API_TOKEN = "<隨機金鑰>"
   ```
5. 使用 Python 3.12 執行：
   ```bash
   python -m venv .venv
   # Windows PowerShell
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   python -m streamlit run app.py
   ```
6. 在 Streamlit Community Cloud 選本儲存庫、main、app.py、Python 3.12，將第 4 步兩個欄位貼入 Secrets，再部署。修改 GAS 後須更新網頁應用程式的部署版本。

## 驗收範例

請在公開版「發布行程」逐筆點選實際地標，選未來日期並使用虛構暱稱。此表為操作腳本。

| 行程 | 集合點 → 目的地 | 分類 | 座位 |
| --- | --- | --- | --- |
| 下課趕火車 | 靜宜大學校門 → 沙鹿車站 | 車站接駁 | 1 |
| 早八一起走 | 沙鹿車站 → 靜宜大學 | 校園通勤 | 3 |
| 週末逛海線 | 靜宜大學校門 → 梧棲漁港 | 假日出遊 | 2 |

以「小禾」預約第一班，用「藍鯨」預約第二班，再用全形或含首尾空白的相同暱稱重試第二班。確認第一班額滿、篩選後消失，第二班拒絕重複報名；重新載入頁面並到試算表核對 3 筆行程與 2 筆報名。無痕視窗另測拒絕定位、手動輸入、距離滑桿、地圖未點選時無法送出與外部導航。評分期間保留尚未出發的行程。

## 為什麼需要兩端檢查？

Streamlit 先檢查剩餘座位與乘客暱稱，能立即提示額滿或重複報名。畫面讀到的是當時的資料，兩位乘客可能同時看到最後一席，也可能有人直接呼叫 API。GAS 因此會先取得鎖定，再讀取最新報名紀錄，確認仍有名額且暱稱未重複才寫入。若只在網頁端檢查，兩筆請求都可能通過，造成超收或重複報名。

## 測試

```bash
python -m unittest discover -s tests
node --test tests/backend.cjs
```

後端測試以記憶體工作表替身執行同一份 GAS 原始碼；實際 Google 授權、地圖互動與公開部署依上面的驗收流程另行確認。
