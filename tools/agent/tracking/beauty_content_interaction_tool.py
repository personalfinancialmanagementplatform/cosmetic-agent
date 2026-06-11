from pathlib import Path
import random
import yaml

from schemas.tracking_schema import BeautyContentInput


CONTENT_PATH = Path("content/beauty_content_library.yaml")


def load_content_library() -> dict:
    """
    讀取藥妝冷知識 YAML。
    這些內容不是 user memory，所以不存 MongoDB。
    """

    if not CONTENT_PATH.exists():
        raise FileNotFoundError(
            f"找不到 {CONTENT_PATH}，請先建立 content/beauty_content_library.yaml"
        )

    with open(CONTENT_PATH, "r", encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


def choose_content(library: dict, condition: str | None) -> tuple[dict, str]:
    """
    根據使用者剛記錄的 condition 挑選小知識。
    如果沒有對應分類，就從 random 隨機抽。
    """

    if condition and condition in library and library[condition]:
        matched_condition = condition
        content_pool = library[condition]
    else:
        matched_condition = "random"
        content_pool = library.get("random", [])

    if not content_pool:
        content_pool = [
            {
                "title": "藥妝冷知識：穩定紀錄也很有價值",
                "content": "不是只有不舒服才需要紀錄。穩定狀態也能幫助你觀察哪些生活情境下，肌膚感受比較平衡。"
            }
        ]
        matched_condition = "fallback"

    selected = random.choice(content_pool)

    return selected, matched_condition


def beauty_content_interaction_tool(db, data: BeautyContentInput) -> dict:
    """
    根據使用者剛紀錄的主觀膚況，回傳一則藥妝冷知識卡片。

    設計原則：
    1. 不問使用者沒有後續用途的問題
    2. 不做診斷
    3. 不推薦商品
    4. 小知識內容從 YAML 管理
    5. 無法判斷 condition 時，從 random pool 隨機推送
    """

    library = load_content_library()

    selected, matched_condition = choose_content(
        library,
        data.related_condition
    )

    return {
        "ok": True,
        "message": "已產生藥妝冷知識",
        "content": {
            "title": selected.get("title"),
            "content": selected.get("content"),
            "matched_condition": matched_condition,
            "source": "yaml_content_library"
        }
    }