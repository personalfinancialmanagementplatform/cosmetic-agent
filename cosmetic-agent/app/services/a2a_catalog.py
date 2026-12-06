"""Canonical BLINK A2A Agent Card catalogue."""

from __future__ import annotations

from typing import Any

from app.services.agent_harness import DEFAULT_HARNESS


AGENT_SKILLS: tuple[dict[str, Any], ...] = (
    {
        "id": "beauty_consultation_orchestration",
        "name": "美妝諮詢任務編排",
        "description": "將膚質、部位、預算與禁忌成分整理為結構化任務並分派。",
        "tags": ["orchestration", "beauty", "clarification"],
    },
    {
        "id": "product_recommendation",
        "name": "商品搜尋與推薦",
        "description": "依偏好、預算及硬性禁忌條件搜尋並排序美妝商品。",
        "tags": ["product", "recommendation", "constraints"],
    },
    {
        "id": "ingredient_risk_check",
        "name": "成分與法規風險檢查",
        "description": "以結構化風險旗標、衝突成分與證據節點補強推薦安全性。",
        "tags": ["ingredient", "risk", "evidence"],
    },
    {
        "id": "skin_photo_observation",
        "name": "照片膚況觀察",
        "description": "整理可見膚況與照片品質；僅供觀察，不提供醫療診斷。",
        "tags": ["vision", "skin", "non-diagnostic"],
    },
    {
        "id": "skin_tracking_context",
        "name": "個人膚況時序摘要",
        "description": "讀取或寫入經使用者確認的膚況紀錄，提供一致版本摘要。",
        "tags": ["skin", "tracking", "memory"],
    },
    {
        "id": "beauty_knowledge_query",
        "name": "美妝知識查詢",
        "description": "查詢可追溯的成分、膚況與法規知識，回傳證據識別碼。",
        "tags": ["knowledge", "graphrag", "evidence"],
    },
)


def build_agent_card(*, service_url: str, version: str = "1.0.0") -> dict[str, Any]:
    policy = DEFAULT_HARNESS.policy
    normalized_url = service_url.rstrip("/")
    return {
        "name": "BLINK AI Beauty Companion Root Agent",
        "description": (
            "智慧美妝諮詢、商品推薦、成分風險檢查、非診斷膚況觀察與個人膚況追蹤"
        ),
        "url": normalized_url,
        "version": version,
        "capabilities": {
            "streaming": True,
            "pushNotifications": False,
        },
        "defaultInputModes": ["application/json", "text/plain", "image/jpeg", "image/png"],
        "defaultOutputModes": ["application/json", "text/plain"],
        "securitySchemes": {
            "sessionCookie": {
                "type": "apiKey",
                "in": "cookie",
                "name": "blink_session",
                "description": "BLINK 登入工作階段；公開 Agent Card 本身不需登入。",
            }
        },
        "security": [{"sessionCookie": []}],
        "skills": [dict(skill) for skill in AGENT_SKILLS],
        "metadata": {
            "framework": "BLINK Harness + MCP minimum permissions + A2A",
            "medicalDiagnosis": False,
            "imageConfidenceThreshold": policy.image_confidence_threshold,
            "maxAgentHandoffs": policy.max_handoffs,
            "globalTimeoutSeconds": policy.timeout_seconds,
            "budgetScope": "root-turn",
            "maxManagedCalls": policy.max_handoffs,
            "deadlineMode": "cooperative",
            "lateResultPolicy": "preserve-and-degrade",
        },
    }
