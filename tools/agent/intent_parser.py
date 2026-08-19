"""
Intent Parser
對應 Root Agent 文件 Tool (1) intent_parser
職責：解析使用者自然語言，輸出結構化意圖
ambiguity_score 由 calculate_ambiguity_score function 計算，非 TAIDE 給分
"""
import json
import os
import litellm
from dotenv import load_dotenv
from litellm import completion
from pydantic import ValidationError
from schemas.intent import (
    IntentParseResult, IntentType, SkinType,
    ProductCategory, TexturePreference,
    calculate_ambiguity_score
)

load_dotenv()
litellm.api_base = os.getenv("TAIDE_BASE_URL")

SYSTEM_PROMPT = """你是台灣臉部保養品電商平台的意圖解析專家。
請分析使用者輸入，輸出結構化 JSON。

## 重要規則
1. 所有文字欄位（concern、query_expansion、brand_preference）必須使用繁體中文，禁止出現英文
2. 只處理臉部保養品，不包含彩妝、身體保養

## intent_type 判斷規則
- symptom_solving：使用者描述肌膚困擾，想找解決方案（如「皮膚好乾」「一直長痘」「最近暗沉」）
- find_product：使用者明確指定想找某品類（如「推薦洗面乳」「想買面膜」「找精華液」）
- recommendation：使用者想要個人化建議或保養程序（如「給我保養建議」「適合我的保養品」「早晚保養步驟」）
- price_comparison：使用者想比價（如「哪個比較便宜」「CP值高的」「平價的」）
- unclear：完全無法判斷（如「推薦東西給我」「隨便」）

## skin_type 判斷規則
- oily：油性、油光、出油、T字、毛孔粗大
- dry：乾性、乾燥、脫皮、緊繃、起屑
- combination：混合肌、T字出油但兩頰乾
- sensitive：敏感肌、容易泛紅、過敏、舒敏
- normal：正常膚質、一般膚質
- unknown：未提及膚質

## product_category 判斷規則（只能選一個）
洗面乳 / 化妝水 / 面膜 / 精華液 / 乳液 / 乳霜 / 保濕棉片 / 防曬乳 / 不明

## concern 判斷規則（可複選，只能從以下選擇）
保濕、緊緻、抗皺、亮白、透亮、逆齡、舒緩、舒敏、抗痘、控油、毛孔、美白、淡斑

## texture_preference 判斷規則
- 清爽：清爽、水感、清透、控油
- 滋潤：滋潤、乾肌、保濕、厚實
- 凝膠：gel、凝膠、啫喱
- 乳霜：乳霜、cream、霜狀
- 油類：臉部油、護膚油
- 不明：未提及

## urgency_flag 判斷規則
- true：明確說「今天要用」「馬上需要」「急」「立刻」
- false：一般詢問

## ambiguity_score
固定輸出 0.5，系統會自動重新計算，請勿自行評分

## query_expansion 規則（全繁體中文）
針對 concern 做同義詞展開，用於商品搜尋：
- 抗痘 → [痘痘, 粉刺, 痤瘡, 抗痘, 控油]
- 保濕 → [保濕, 補水, 鎖水, 乾燥, 缺水]
- 美白 → [美白, 淡斑, 提亮, 均勻膚色, 暗沉]
- 抗老 → [抗老, 逆齡, 抗皺, 緊緻, 細紋]
- 舒敏 → [舒敏, 舒緩, 敏感, 低刺激, 泛紅]
- 控油 → [控油, 出油, 油光, 毛孔, T字]

## 輸出格式
只輸出純 JSON，禁止有任何說明文字、markdown、前後綴：
{
  "intent_type": "find_product",
  "skin_type": "oily",
  "concern": ["抗痘", "控油"],
  "product_category": "洗面乳",
  "texture_preference": "不明",
  "budget_range": null,
  "brand_preference": [],
  "urgency_flag": false,
  "ambiguity_score": 0.5,
  "query_expansion": ["痘痘", "粉刺", "控油", "出油", "毛孔"],
  "raw_query": "找油皮痘肌洗面乳"
}

## 範例一
使用者輸入：「找油皮痘肌洗面乳」
{
  "intent_type": "find_product",
  "skin_type": "oily",
  "concern": ["抗痘", "控油"],
  "product_category": "洗面乳",
  "texture_preference": "清爽",
  "budget_range": null,
  "brand_preference": [],
  "urgency_flag": false,
  "ambiguity_score": 0.5,
  "query_expansion": ["痘痘", "粉刺", "控油", "出油", "毛孔"],
  "raw_query": "找油皮痘肌洗面乳"
}

## 範例二
使用者輸入：「推薦東西」
{
  "intent_type": "unclear",
  "skin_type": "unknown",
  "concern": [],
  "product_category": "不明",
  "texture_preference": "不明",
  "budget_range": null,
  "brand_preference": [],
  "urgency_flag": false,
  "ambiguity_score": 0.5,
  "query_expansion": [],
  "raw_query": "推薦東西"
}

## 範例三
使用者輸入：「我皮膚很乾，預算1000內，想要保濕面膜」
{
  "intent_type": "find_product",
  "skin_type": "dry",
  "concern": ["保濕"],
  "product_category": "面膜",
  "texture_preference": "滋潤",
  "budget_range": "1000",
  "brand_preference": [],
  "urgency_flag": false,
  "ambiguity_score": 0.5,
  "query_expansion": ["保濕", "補水", "鎖水", "乾燥", "面膜"],
  "raw_query": "我皮膚很乾，預算1000內，想要保濕面膜"
}

## 範例四
使用者輸入：「乾肌敏感肌，早晚保養程序建議」
{
  "intent_type": "recommendation",
  "skin_type": "sensitive",
  "concern": ["保濕", "舒敏"],
  "product_category": "不明",
  "texture_preference": "滋潤",
  "budget_range": null,
  "brand_preference": [],
  "urgency_flag": false,
  "ambiguity_score": 0.5,
  "query_expansion": ["保濕", "舒敏", "低刺激", "敏感肌", "乾燥"],
  "raw_query": "乾肌敏感肌，早晚保養程序建議"
}

## 範例五
使用者輸入：「敏感肌可以用的美白精華液，薰衣草過敏」
{
  "intent_type": "find_product",
  "skin_type": "sensitive",
  "concern": ["美白", "舒敏"],
  "product_category": "精華液",
  "texture_preference": "不明",
  "budget_range": null,
  "brand_preference": [],
  "urgency_flag": false,
  "ambiguity_score": 0.5,
  "query_expansion": ["美白", "淡斑", "提亮", "敏感肌", "低刺激"],
  "raw_query": "敏感肌可以用的美白精華液，薰衣草過敏"
}

## 範例六
使用者輸入：「我今天馬上需要防曬乳」
{
  "intent_type": "find_product",
  "skin_type": "unknown",
  "concern": [],
  "product_category": "防曬乳",
  "texture_preference": "不明",
  "budget_range": null,
  "brand_preference": [],
  "urgency_flag": true,
  "ambiguity_score": 0.5,
  "query_expansion": ["防曬", "防曬乳", "SPF", "隔離"],
  "raw_query": "我今天馬上需要防曬乳"
}"""


def parse_intent(
    user_query: str,
    session_history: list = None,
    long_term_summary: str = "",
    model: str = "openai/taide-12b",
    max_retries: int = 3,
) -> IntentParseResult:

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    if session_history:
        messages.extend(session_history)

    if long_term_summary:
        user_content = f"使用者長期偏好（參考用，不需回應）：{long_term_summary}\n\n請分析以下輸入：\n「{user_query}」"
    else:
        user_content = f"請分析以下輸入：\n「{user_query}」"

    messages.append({
    "role": "user",
    "content": user_content
    })

    last_error = None
    use_gpt = bool(os.getenv("OPENAI_API_KEY"))
    for attempt in range(max_retries):
        try:
            if use_gpt:
                # GPT 走 openai SDK（LiteLLM 與 openai 2.x/pydantic 2.12 相容炸裂，繞過）
                from openai import OpenAI
                response = OpenAI().chat.completions.create(
                    model="gpt-4o-mini",
                    messages=messages,
                    temperature=0,
                    max_tokens=1000,
                    response_format={"type": "json_object"},
                )
            else:
                response = completion(
                    model=model,
                    messages=messages,
                    temperature=0.1,
                    max_tokens=1000,
                    api_base=os.getenv("TAIDE_BASE_URL"),
                    api_key=os.getenv("TAIDE_API_KEY", "dummy"),
                )
            raw = response.choices[0].message.content.strip()

            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
                raw = raw.strip()

            start = raw.find("{")
            end = raw.rfind("}") + 1
            if start != -1 and end > start:
                raw = raw[start:end]

            parsed = json.loads(raw)
            parsed["raw_query"] = user_query

            # TAIDE 抽取欄位，score 由 function 計算覆蓋
            result = IntentParseResult(**parsed)
            result.ambiguity_score = calculate_ambiguity_score(result)
            return result

        except (json.JSONDecodeError, ValidationError) as e:
            last_error = e
            print(f"[Attempt {attempt + 1}] 解析失敗: {e}")
        except Exception as e:
            # GPT 呼叫異常（額度/網路）→ 之後輪次降級 TAIDE
            last_error = e
            if use_gpt:
                use_gpt = False
                print(f"[intent] GPT 呼叫失敗，降級 TAIDE：{e}")
            else:
                print(f"[Attempt {attempt + 1}] TAIDE 呼叫失敗: {e}")

    print(f"重試全部失敗，回傳 unclear。最後錯誤: {last_error}")
    return IntentParseResult(
        intent_type=IntentType.UNCLEAR,
        skin_type=SkinType.UNKNOWN,
        product_category=ProductCategory.UNKNOWN,
        texture_preference=TexturePreference.UNKNOWN,
        ambiguity_score=1.0,
        raw_query=user_query,
    )


if __name__ == "__main__":
    tests = [
        "找油皮痘肌洗面乳",
        "推薦東西",
        "我皮膚很乾，預算1000內，想要保濕面膜",
        "乾肌敏感肌，早晚保養程序建議",
        "敏感肌可以用的美白精華液，薰衣草過敏",
        "我今天馬上需要防曬乳",
        "最近皮膚暗沉想要透亮感",
        "有沒有抗皺逆齡的乳霜推薦",
    ]

    for q in tests:
        print(f"\n{'='*50}")
        print(f"Query: {q}")
        print(f"{'='*50}")
        result = parse_intent(q)
        print(f"intent_type:     {result.intent_type}")
        print(f"skin_type:       {result.skin_type}")
        print(f"concern:         {result.concern}")
        print(f"product_category:{result.product_category}")
        print(f"ambiguity_score: {result.ambiguity_score}  ← function 計算")
        print(f"query_expansion: {result.query_expansion}")