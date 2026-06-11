from database.cosmetic_db_router import db_router as db
from agents.skin_tracking.skin_insight_agent import SkinInsightAgent


def main():
    user_id = input("請輸入 user_id，預設 user_chat_001：").strip() or "user_chat_001"

    agent = SkinInsightAgent(db)

    result = agent.generate_report(
        user_id=user_id,
        period_days=30,
        user_question="幫我產生一份完整的近期肌膚觀察報告"
    )

    print(result)


if __name__ == "__main__":
    main()