"""Public, stable error contract for unavailable Knowledge Agent dependencies."""


class KnowledgeServiceUnavailable(RuntimeError):
    MESSAGE = "目前無法取得相關肌膚知識，請稍後再試。"
    CODES = frozenset({
        "embedding_unavailable",
        "graph_search_unavailable",
        "knowledge_generation_unavailable",
        "knowledge_unavailable",
    })

    def __init__(self, error_code: str = "knowledge_unavailable") -> None:
        self.error_code = error_code if error_code in self.CODES else "knowledge_unavailable"
        super().__init__(self.error_code)

    def payload(self) -> dict:
        return {
            "status": "degraded",
            "error_code": self.error_code,
            "retryable": True,
            "message": self.MESSAGE,
        }
