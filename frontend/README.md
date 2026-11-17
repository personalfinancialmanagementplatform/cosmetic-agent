# BLINK AI 少女復古介面 V2

這個版本從零重做，保留原本資訊架構與頁面流程，但把視覺改成 2000 年代少女換裝遊戲／復古手帳風格。

## 視覺方向

- 主色：薄荷綠、咖啡色、紫色
- 元素：點點背景、雙層框線、虛線內框、貼紙標籤、星星與愛心、立體亮面按鈕
- 不直接使用參考圖的角色、Logo 或素材，全部以原創 CSS／SVG 元件呈現
- 保留左側導覽、首頁三個主要功能卡、基本資料、每日簽到、膚況報告與三友專區

## 頁面

- `/login`：登入／註冊介面示範
- `/`：Chat 主畫面與 Root Agent 三路分流
- `/profile`：基本資料、膚質、過敏原、消費人格
- `/daily-checkin`：14 天簽到、點數、每日知識、醫師建議
- `/skin-report`：臉部地圖與 14 天摘要
- `/tomods`：三友專區、優惠券、任務
- `/products`：找產品流程
- `/skin-record`：可點選不規則臉部區域的膚況紀錄
- `/skin-consult`：一問一答諮詢介面

## 啟動

```bash
npm install
cp .env.example .env.local
npm run dev
```

瀏覽器開啟：

```text
http://localhost:3000
```

## 後端串接

`.env.local`：

```env
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
NEXT_PUBLIC_USE_MOCK=true
```

開發畫面時先使用 `NEXT_PUBLIC_USE_MOCK=true`。後端 API 完成後改成：

```env
NEXT_PUBLIC_USE_MOCK=false
```

所有 API 入口集中在 `lib/api.ts`：

- `sendRootMessage()`：`POST /api/chat/message`
- `saveProfile()`：`PUT /api/user/profile`
- `submitDailyCheckin()`：`POST /api/checkin`
- `saveSkinRecord()`：`POST /api/skin-records`

### Root Agent request 範例

```json
{
  "message": "我想找適合油肌的保濕產品",
  "session_id": "web-abc123"
}
```

Response：

```json
{
  "route": "product_search",
  "reply": "已整理需求",
  "sessionId": "web-abc123"
}
```

支援 route：

- `product_search`
- `skin_record`
- `skin_consult`
- `clarify`

## Better Auth

首頁 `app/page.tsx` 目前以：

```ts
token: "replace-with-better-auth-token"
```

作為明確替換點。串接 Better Auth 後，將登入 session 的 access token 傳入 `sendRootMessage()` 即可。

## 建議實作順序

1. 先用 Mock 模式確認所有頁面與 RWD。
2. 串接 Better Auth，取得 token 與 user id。
3. 串接 Root Agent 分流 API。
4. 串接 Profile、每日簽到與點數 API。
5. 串接 Skin Record CRUD。
6. 串接商品搜尋、適配分析與推薦結果。
7. 串接 Skin Report 的 5 天／14 天狀態與報告資料。
