"""Apply semantic constraint edits without models, clients, keyword routing or I/O."""

from decimal import Decimal, InvalidOperation

from schemas.intent import (
    IntentParseResult,
    IntentType,
    ProductCategory,
    SkinType,
    TexturePreference,
)

PRODUCT_TYPES = {
    IntentType.FIND_PRODUCT,
    IntentType.RECOMMENDATION,
    IntentType.PRICE_COMPARISON,
}
PRODUCT_FIELDS = (
    "product_category",
    "skin_type",
    "concern",
    "texture_preference",
    "budget_range",
    "brand_preference",
    "excluded_ingredients",
)
CLARIFICATION_ORDER = (
    "skin_type",
    "budget_range",
    "concern",
    "texture_preference",
    "product_category",
    "brand_preference",
    "excluded_ingredients",
)
LIST_FIELDS = {"concern", "brand_preference", "excluded_ingredients"}
EMPTY = {
    "product_category": "不明",
    "skin_type": "unknown",
    "concern": [],
    "texture_preference": "不明",
    "budget_range": None,
    "brand_preference": [],
    "excluded_ingredients": [],
}
LABELS = {
    "product_category": "商品類型",
    "skin_type": "膚質",
    "concern": "想改善的問題",
    "texture_preference": "質地",
    "budget_range": "預算上限（金額）",
    "brand_preference": "品牌",
    "excluded_ingredients": "希望避開的成分",
}


def product_snapshot(intent):
    if intent is None or intent.intent_type not in PRODUCT_TYPES:
        return None
    data = intent.model_dump(mode="json")
    return {field: data[field] for field in PRODUCT_FIELDS} | {
        "cleared_fields": list(intent.cleared_product_fields),
        "pending_fields": list(intent.pending_product_fields),
    }


def _validated_value(field, values):
    if field in LIST_FIELDS:
        if not values or any(not value.strip() for value in values):
            raise ValueError("Empty list update")
        return list(dict.fromkeys(value.strip() for value in values))
    if len(values) != 1:
        raise ValueError("Scalar update needs one value")
    value = values[0].strip()
    if field == "budget_range":
        # A target amount, never a direction, range, delta or guessed ceiling.
        try:
            amount = Decimal(value)
        except InvalidOperation as error:
            raise ValueError("Invalid budget") from error
        if not amount.is_finite() or amount <= 0 or amount > 1_000_000:
            raise ValueError("Invalid budget")
        return format(amount.normalize(), "f")
    enums = {
        "product_category": ProductCategory,
        "skin_type": SkinType,
        "texture_preference": TexturePreference,
    }
    result = enums[field](value).value
    if result == EMPTY[field]:
        raise ValueError("Unknown is a clarification, not a set operation")
    return result


def apply_product_update(previous, parsed):
    """One transaction for all supplied fields; unresolved fields block retrieval only.

    Completed edits remain in the candidate while we ask for missing information.
    The caller saves it only after the complete contract has been validated.
    """
    turn = parsed.product_turn
    if (
        turn is None
        or turn.mode not in {"new_search", "refine"}
        or parsed.intent_type not in PRODUCT_TYPES
    ):
        raise ValueError("Missing product edit contract")
    if turn.mode == "refine" and (
        previous is None or previous.intent_type not in PRODUCT_TYPES
    ):
        raise ValueError("No product state to refine")
    if turn.mode == "refine":
        data = previous.model_dump(mode="json")
    else:
        data = IntentParseResult(
            intent_type=parsed.intent_type, raw_query=parsed.raw_query
        ).model_dump(mode="json")
    pending = set(data["pending_product_fields"])
    cleared = set(data["cleared_product_fields"])
    specified = set(data["specified_product_fields"])
    touched = set()
    for edit in turn.edits:
        field, operation, values = edit.field, edit.operation, edit.values
        if field in touched:
            # Conflicting operations for a field must not become last-write-wins.
            raise ValueError("Duplicate constraint edit")
        touched.add(field)
        specified.add(field)
        if operation in {"clear", "clarify"}:
            if values:
                raise ValueError("Clear/clarify cannot carry invented values")
            if operation == "clear":
                data[field] = (
                    EMPTY[field].copy()
                    if isinstance(EMPTY[field], list)
                    else EMPTY[field]
                )
                cleared.add(field)
                pending.discard(field)
            else:
                pending.add(field)
            continue
        value = _validated_value(field, values)
        if operation == "set":
            data[field] = value
        elif field in LIST_FIELDS and operation == "add":
            data[field] = list(dict.fromkeys([*data[field], *value]))
        elif field in LIST_FIELDS and operation == "remove":
            data[field] = [item for item in data[field] if item not in value]
        else:
            raise ValueError("Unsupported operation for field")
        pending.discard(field)
        if data[field] in (None, "", []):
            cleared.add(field)
        else:
            cleared.discard(field)
    # Unspecified category is a guided search, not a question the user must answer.
    # The existing product agent can search across facial-care categories.
    if data["product_category"] == "不明" or "product_category" in pending:
        data["product_category"] = "不明"
        pending.discard("product_category")
        for field in ("skin_type", "budget_range"):
            if data[field] == EMPTY[field] and field not in cleared:
                pending.add(field)
        if (
            not data["concern"]
            and data["texture_preference"] == "不明"
            and "concern" not in cleared
        ):
            pending.add("concern")
    data.update(
        intent_type=parsed.intent_type.value,
        raw_query=parsed.raw_query,
        product_turn=turn.model_dump(mode="json"),
        managed_product_constraints=True,
        pending_product_fields=sorted(pending),
        cleared_product_fields=sorted(cleared),
        specified_product_fields=sorted(specified),
    )
    # Do not recycle previous query expansion containing a removed brand/budget.
    data["query_expansion"] = list(
        dict.fromkeys(
            [
                *(
                    ["臉部保養"]
                    if data["product_category"] == "不明"
                    else [data["product_category"]]
                ),
                *data["concern"],
                *data["brand_preference"],
                *(
                    []
                    if data["texture_preference"] == "不明"
                    else [data["texture_preference"]]
                ),
            ]
        )
    )
    return IntentParseResult(**data)


def missing_constraints_reply(fields):
    questions = {
        "product_category": "不用先選商品類型，我會依你的膚況、需求與預算幫你挑選。",
        "skin_type": "不用先選乳液或乳霜，我會幫你挑。你的膚質偏乾、偏油，還是混合肌？不確定也沒關係。",
        "concern": "除了已說明的條件，這次最想改善哪個膚況問題？",
        "texture_preference": "你希望擦起來清爽、水感，還是比較滋潤？",
        "budget_range": "單品預算上限大約多少元？沒有預算限制也可以直接說。",
        "brand_preference": "有想選的品牌嗎？沒有品牌限制也可以直接說。",
        "excluded_ingredients": "有需要避開的成分嗎？也可以說目前沒有特別排除。",
    }
    pending = [field for field in CLARIFICATION_ORDER if field in fields]
    if not pending:
        return "我會保留上一輪條件。這次想調整哪些地方？可以一次說明價格、品牌、質地或商品類型。"
    return questions[pending[0]]


def constraint_quick_replies(fields):
    """Offer answers for the first missing field; never submit a fabricated value."""
    choices = {
        "skin_type": [
            ("偏乾", "我是乾性肌"),
            ("偏油", "我是油性肌"),
            ("混合肌", "我是混合肌"),
            ("敏感肌", "我是敏感肌"),
            ("不確定", "我不確定自己的膚質，先依其他需求推薦"),
        ],
        "texture_preference": [("清爽", "我想要清爽質地"), ("滋潤", "我想要滋潤質地")],
        "budget_range": [
            ("500 元內", "單品預算500元以內"),
            ("1,000 元內", "單品預算1000元以內"),
            ("不限制預算", "這次不限制預算"),
        ],
    }
    field = next((field for field in CLARIFICATION_ORDER if field in fields), None)
    return [{"label": label, "value": value} for label, value in choices.get(field, [])]


def constraint_summary(intent):
    if not intent or not intent.managed_product_constraints:
        return ""
    snapshot = product_snapshot(intent)
    parts = []
    skins = {
        "oily": "油性",
        "dry": "乾性",
        "combination": "混合性",
        "sensitive": "敏感",
        "normal": "中性",
    }
    for field in PRODUCT_FIELDS:
        if field in intent.pending_product_fields:
            parts.append(LABELS[field] + "待確認")
            continue
        value = snapshot[field]
        if field == "product_category" and value == "不明":
            parts.append("商品類型：依需求挑選")
            continue
        if field in intent.cleared_product_fields:
            parts.append(LABELS[field] + "：已取消此條件")
        elif value not in (None, "", [], "不明", "unknown"):
            if field == "skin_type":
                value = skins.get(value, value)
            elif field == "budget_range":
                value = str(value) + " 元以內"
            elif isinstance(value, list):
                value = "、".join(value)
            parts.append(LABELS[field] + "：" + str(value))
    return "這次依照：" + "；".join(parts) + "。" if parts else ""


def current_preferences(intent, saved):
    result = dict(saved or {})
    if intent.managed_product_constraints:
        result.update(
            budget_max=intent.budget_range,
            preferred_textures=[]
            if intent.texture_preference.value == "不明"
            else [intent.texture_preference.value],
            preferred_effects=list(intent.concern),
            skin_history_concerns=list(intent.concern),
            preferred_brands=list(intent.brand_preference),
        )
    return result
