from database.cosmetic_db_router import db_router as db
from agents.skin_tracking.skin_dialogue_manager import SkinDialogueManager


def select_product_context(manager: SkinDialogueManager, user_id: str) -> dict:
    text = input("\n目前有正在觀察的產品嗎？可以輸入產品名，或輸入「沒有」跳過：").strip()

    parsed = manager.parse_product_observation_intent(text)

    if parsed["intent"] == "no_product":
        return {
            "product_id": None,
            "product_name": None,
            "tracking_session_id": None
        }

    if parsed["should_show_product_picker"]:
        candidates = manager.get_product_candidates(user_id)

        print("\n我找到幾個可能的商品，你可以選一個：")
        for idx, item in enumerate(candidates, start=1):
            print(f"{idx}. {item['product_name']}｜{item['reason']}")

        choice = input("請輸入編號，或直接 Enter 跳過：").strip()

        if not choice:
            return {
                "product_id": None,
                "product_name": None,
                "tracking_session_id": None
            }

        try:
            selected = candidates[int(choice) - 1]
        except Exception:
            print("選項不正確，這次先不綁定商品。")
            return {
                "product_id": None,
                "product_name": None,
                "tracking_session_id": None
            }

        return manager.create_product_tracking(user_id, selected)

    product_name = parsed["product_query"]

    product = {
        "product_id": f"user_product_{abs(hash(product_name)) % 100000}",
        "product_name": product_name
    }

    return manager.create_product_tracking(user_id, product)


def main():
    print("美肌顧問 Skin Tracking Agent 測試")
    print("你可以自然描述膚況；如果資訊不夠明確，Agent 會先追問，不會硬寫入。")
    print("如果句子裡有商品需求，會標記給 Product Analysis Agent。")
    print("輸入 exit 可結束\n")

    user_id = input("請輸入 user_id，預設 user_chat_001：").strip() or "user_chat_001"

    manager = SkinDialogueManager(db)

    product_context = select_product_context(manager, user_id)

    if product_context.get("product_name"):
        print(f"\n好，這次會先把「{product_context['product_name']}」放進觀察脈絡。")
    else:
        print("\n好，這次先不綁定特定商品。")

    print("\n你可以開始描述，例如：")
    print("最近天氣熱，臉很黏又一直長閉鎖性粉刺，想換洗面乳")
    print("大概這一週開始，主要是額頭跟下巴比較多")
    print("擦完A醇第三天臉頰有點乾，鼻翼也有點泛紅\n")

    while True:
        message = input("你：").strip()

        if message.lower() in ["exit", "quit", "q"]:
            print("結束測試")
            break

        if not message:
            continue

        result = manager.handle_message(
            user_id=user_id,
            message=message,
            product_context=product_context
        )

        print("\nAgent：")
        print(result["response"])

        routing_hints = result.get("routing_hints", {})
        if routing_hints.get("secondary_intents"):
            print("\n[Root Agent routing hint]")
            print(routing_hints)

        print()


if __name__ == "__main__":
    main()