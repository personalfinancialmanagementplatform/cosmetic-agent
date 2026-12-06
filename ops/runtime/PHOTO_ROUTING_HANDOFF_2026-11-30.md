# 照片路由接線與目前未解除的外部阻塞

> 2026-12-06 現場更新：以下是歷史方案，不能當成目前正式接線。學校nginx已把API交給FastAPI，該正式版本已有app.api.routes.skin_photo的GET/POST /api/skin-photo，不需要Next-only proxy或新增API。請先讀 experiments/skin-vlm/PHOTO_INGRESS_INVENTORY.md；本機Next路徑仍獨立存在。

程式碼保留組員的 hosted API 架構：瀏覽器從 `www.blinkai.tw` 或 `blinkai.tw` 呼叫 `https://api.blinkai.tw/api/skin-photo`。登入 cookie 留在 API 網域；不改成同源網站代理而遺失 API host-only cookie。

預期接線：

```text
www.blinkai.tw → 前端 :3000
api.blinkai.tw/api/skin-photo [OPTIONS / GET / POST] → Next.js :3000 的照片代理
api.blinkai.tw/其他 API → FastAPI :8010
照片代理 → :8010 /api/auth/session 驗證 cookie
照片代理 → SSH loopback :8025 /analyze（只有已驗證的 POST）
```

僅將特定照片路徑送到 Next.js；一般會員／聊天 API 仍送 FastAPI。FastAPI 原始碼未註冊 `/api/skin-photo`。參考 [photo-ingress.example.yml](photo-ingress.example.yml)，將其中特定 path 規則放在 API catch-all 前方；這不是可直接覆蓋 tunnel credentials 的完整設定，也尚未部署。

`PHOTO_ALLOWED_ORIGINS` 是照片代理的 server-only 設定，可填逗號分隔的完整 HTTPS origins。未設定時只允許 `https://www.blinkai.tw`、`https://blinkai.tw` 及既有同源模式；設定值會取代預設跨域清單。不得使用 wildcard、`null`、含路徑／帳密的 URL。OPTIONS 不查登入、不連模型；允許的來源才能取得 credentialed CORS headers。登入 cookie 不會轉送到模型服務。

在受管 Mac 啟動方式中，frontend 繼承 `cosmetic-agent/.env` 的設定。若網站實際位於其他主機／雲端，需在執行照片代理的 server runtime 設定允許來源與 loopback model upstream，不能只改瀏覽器的 NEXT_PUBLIC 變數。

## 本輪觀察

2026-11-30 只送出 **1 筆 OPTIONS** 到公開照片網址，Origin 為 `https://www.blinkai.tw`，預請求 method 為 POST、header 為 content-type；無 cookie、無照片／body、5 秒期限、不追蹤 redirect、不重試。

結果：HTTP **403**，Server 為 cloudflare、Content-Type 為 text/plain；未回傳 Access-Control-Allow-Origin／Methods／Credentials。此證據不能分辨是 Cloudflare edge 規則、Access／WAF 還是 origin 拒絕，不能直接歸因到某一設定。

目前本機沒有 3000／8010 監聽程序，在檢查的使用者與 Homebrew cloudflared 設定位置也沒有可核對的 ingress 設定。故本輪可以修正 repository 中的來源合約，但無法宣稱正式網域已切換或 403 已解除。

## 部署端的必要核對

1. 在實際管理 tunnel／gateway 的主機確認照片 path 的 origin service 與規則先後，保留 cookie／Origin／Host，不把照片或 cookie 寫入 log。
2. 檢查 Cloudflare Access／WAF 是否攔截這個 path 的 OPTIONS；只修精準路徑的必要規則，不關閉整站防護，也不設定任意跨域。
3. 部署已修復的照片代理及允許來源設定，核對 release。這一步需要實際主機／設定位置，不以本機舊資料夾代替。
4. 設定變更完成後才做一次無模型的 OPTIONS 確認：預期 204、ACAO 精準等於請求 Origin、ACAC=true、允許 POST 與 content-type。本輪未反覆探測。
5. 登入、照片 POST 與模型品質是另外的驗收；真實推論仍受使用者 GPU 限制，不自動因 preflight 通過而送出照片。
