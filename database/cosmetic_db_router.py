from database.db_connect import db_instance


class CosmeticAIDBRouter:
    """
    讓 tools 維持 db["collection"] 寫法，
    但實際依照 collection 自動導到不同 database。
    """

    def __init__(self):
        self.client = db_instance.client

        self.business_db = self.client["business_db"]
        self.knowledge_db = self.client["knowledge_db"]
        self.domain_db = self.client["domain_db"]
        self.memory_db = self.client["memory_db"]

        self.collection_db_map = {
            # business_db
            "products": self.business_db,
            "inventory": self.business_db,
            "promotions": self.business_db,
            "orders": self.business_db,
            "users": self.business_db,

            # knowledge_db
            "sources": self.knowledge_db,
            "raw_documents": self.knowledge_db,
            "knowledge_documents": self.knowledge_db,
            "knowledge_chunks": self.knowledge_db,
            "faq_entries": self.knowledge_db,
            "embeddings": self.knowledge_db,

            # domain_db
            "ingredients": self.domain_db,
            "skin_concerns": self.domain_db,
            "risk_rules": self.domain_db,
            "compliance_rules": self.domain_db,

            # memory_db
            "skin_logs": self.memory_db,
            "skin_timeline_summaries": self.memory_db,
            "skin_tracking_checkins": self.memory_db,
            "tracking_history": self.memory_db,
            "product_usage_sessions": self.memory_db,
            "customer_profiles": self.memory_db,
            "user_skin_profiles": self.memory_db,
            "user_preferences": self.memory_db,
            "recommendation_history": self.memory_db,
            "agent_memory": self.memory_db,
            "skin_context_snapshots": self.memory_db,
        }

    def __getitem__(self, collection_name):
        target_db = self.collection_db_map.get(
            collection_name,
            self.memory_db
        )

        return target_db[collection_name]


db_router = CosmeticAIDBRouter()