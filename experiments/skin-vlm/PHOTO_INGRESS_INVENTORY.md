# 照片入口盤點與完整部署檔案

2026-12-06。可存取範圍已實際盤點；完整照片來源已放到學校獨立新目錄。沒有切換／reload／重啟、健康或照片請求、GPU命令、功能測試或重跑已通過測試。

## 重要更正：正式入口已具備 FastAPI 照片代理

目前學校cloudflared PID146270的最近收到設定紀錄（2026-12-05T13:10:17Z、version3）列出api.blinkai.tw、staging-api.blinkai.tw、staging.blinkai.tw，皆到127.0.0.1:80。nginx啟用 `/etc/nginx/sites-enabled/blink-api`，指向sites-available/blink-api；default_server的location /代理到127.0.0.1:8010。

8010的FastAPI PID204579工作目錄是 `/mnt/goodagents/blink-ai/cosmetic-agent`，入口api.api_server:app。實際api_server.py第873–874行匯入並註冊app.api.routes.skin_photo；該檔有GET/POST `/api/skin-photo`，POST先驗證會員，再呼叫模型analyze，預設PHOTO_MODEL_BASE_URL是loopback8025。

因此正式照片路徑已有FastAPI代理，**不應新增重複API，也不應套用舊的Next-only nginx路由範例**。沒有從正在運行的Python讀到該設定的環境值（dotenv後載入不保證反映/proc），所以8025是已核對程式預設與現有模型listener，不是假稱完成HTTP端到端驗收。設定檔與啟動中程序不等於已驗證所有edge規則／所有請求；Cloudflare當下管理面仍需擁有者核對。

## 入口清單及維護涵蓋範圍

| 入口 | 已查到的路徑 | 維護含義 |
| --- | --- | --- |
| 本機照片頁 | Next3000 /api/skin-photo → 本機SSH8025 → 學校8025 | 本機目前只有一個SSH程序99336，8002/8025同master。將來只處理8025，不能退出整條SSH。 |
| 正式API | Cloudflare → nginx80 → FastAPI8010 /api/skin-photo → loopback模型 | 關Mac SSH不會阻擋正式入口。已備好nginx照片路徑精準維護候選，未套用。 |
| 兩個staging網域 | 同一cloudflared與nginx default_server | 必須同時列入；不能只封api.blinkai.tw一個hostname就認為完整。 |
| 直接8010 | 容器內或其他SSH轉送可直接呼叫FastAPI照片路由 | 會繞過nginx維護，需要呼叫端盤點／停止送新請求。 |
| 其他SSH8025 | 本次快照有5條server-side SSH連線（含此次稽核），全顯示校方NAT地址 | 不能由地址識別組員或知道每條forward，需連線持有人確認。 |
| Notebook／手動／驗證腳本 | 容器loopback8025/analyze；validate_phone_external支援private-api及website | 本次沒看到該驗證腳本在執行，但不代表之後不會送照片。 |
| 健康讀取 | 網頁GET、status-production、train_app_cycle4/app_cycle4_admission | 健康讀取不等於照片推論；排空TCP時仍須區分，這次沒有執行它們。 |

學校8025在讀取當下只有LISTEN，不能當成已封鎖新請求。已掃描已知cron/systemd/nginx路徑；沒有找到照片自動恢復關聯。Mac三個LaunchAgents/Daemons目錄沒有匹配照片/SSH/cloudflared啟動項；一個無關VPN plist無法解析已記錄。這是有限配置盤點，不是所有使用者、自動化、Kubernetes、Notebook或其他電腦皆無呼叫的證明。未讀使用者Notebook內容或私人命令歷史。

## 完整部署檔已準備並放到學校

新目錄：`/mnt/goodagents/blink-runtime/src/photo-maintenance-ready-20261206-9bf43c83ece8`。

- `control/`：既有controller及相鄰lifecycle/bootstrap/helper，系統Python入口。
- `source/`：8個完整來源資產，包含photo_service/admission、既有模型核心、投影修補、下載驗證模組，以及原公開暖機圖與授權。
- `reference/`：既有鎖定檔與使用說明。沒有安裝套件或重驗安裝／CPU情境。
- 17檔逐項SHA256傳輸後讀回一致；另保存manifest及staging receipt。沒有覆寫原source、修改active/identity/maintenance、變更env、模型參數或設定自動啟動。

公開圖片與授權從學校single-warm-v4複用並比對SHA256，授權檔內圖片雜湊也一致。核心程式比對原CPU驗收綁定的兩個雜湊；這是新部署包完整性核對，不重跑功能測試，也沒有使用私人照片。

本機完整包：photo-deployment-complete.zip。此包已不缺公開圖片／授權，但仍不是自動執行授權；ingress模板保持false，未偽造全部入口封鎖或排空。

## 已準備的入口維護候選

本機nginx-original.conf保存當下原文，nginx-photo-maintenance.candidate.conf只在同一server加 `/api/skin-photo`及尾斜線路徑回503，其餘路由保持原樣。nginx-candidate.json保留原文／候選SHA與範圍。

沒有套用、上傳到/etc或執行nginx -t/reload；以後使用前需確認原設定未被別人改動，再做一次必要語法檢查。這只是傳輸阻擋，非完整維護UI，瀏覽器未必能讀到跨域錯誤body。它不阻擋直接8010／8025，也不代表已送出的推論停止；回退不能覆蓋期間別人的新設定。

## 集中交接：缺的不是更多套件

1. **其他SSH／Notebook使用者**：回覆誰仍在使用、是否轉送8025或8010、是否會直接送照片或自動重連；維護時需停止這些來源。不需要提供密碼。共享root及校方NAT使本輪無法代替本人確認。
2. **Cloudflare管理者**：核對目前3個網域仍指向本次學校tunnel／80，是否另有origin、replica或照片規則。可提供路由資訊，不要提供token。既有BLINK帳號沒有zone/tunnel可見性；學校收到的設定已縮小問題，不再要求對方從零找主機。
3. **校方／NFS管理者（有其他控制主機時才需要）**：確認是否另有主機控制相同NFS目錄；若有才協調跨主機鎖。現有同client7項通過，不重跑，也不能充作跨主機證據。

本次學校root權限足以唯讀盤點與獨立目錄準備，沒有遇到新的OS權限拒絕。nginx修改/reload不是「權限不足」，而是本次明確未授權切換；不能混為管理員阻擋。

在上列其他呼叫端未確認前，all_callers_accounted_for維持false，不進bootstrap/stop/start。來源與依賴準備已完成；剩的是入口協調與另行授權的維護窗口。
