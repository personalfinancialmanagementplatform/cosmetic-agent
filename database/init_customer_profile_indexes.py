from typing import Any, Dict, List

from pymongo import ASCENDING, DESCENDING
from pymongo.errors import OperationFailure

from database.cosmetic_db_router import db_router as db


# =========================================================
# Index Definitions
# =========================================================

INDEX_DEFINITIONS: Dict[str, List[Dict[str, Any]]] = {
    # =====================================================
    # Behavior Events
    # =====================================================

    "user_behavior_events": [
        {
            "keys": [
                ("event_id", ASCENDING)
            ],
            "kwargs": {
                "name": "uq_behavior_event_id",
                "unique": True,
                "sparse": True
            }
        },
        {
            "keys": [
                ("user_id", ASCENDING),
                ("occurred_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_behavior_user_occurred_at"
            }
        },
        {
            "keys": [
                ("user_id", ASCENDING),
                ("event_type", ASCENDING),
                ("occurred_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_behavior_user_type_time"
            }
        },
        {
            "keys": [
                ("user_id", ASCENDING),
                ("event_source", ASCENDING),
                ("occurred_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_behavior_user_source_time"
            }
        },
        {
            "keys": [
                ("session_id", ASCENDING),
                ("occurred_at", ASCENDING)
            ],
            "kwargs": {
                "name": "idx_behavior_session_time",
                "sparse": True
            }
        },
        {
            "keys": [
                ("recommendation_id", ASCENDING),
                ("occurred_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_behavior_recommendation_time",
                "sparse": True
            }
        },
        {
            "keys": [
                ("product_ids", ASCENDING),
                ("occurred_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_behavior_product_time",
                "sparse": True
            }
        },

        # 可選：若未來會定期刪除原始事件，
        # 可以加入 expires_at TTL index。
        #
        # 注意：
        # 只有文件包含 expires_at 時才會自動到期。
        #
        # {
        #     "keys": [
        #         ("expires_at", ASCENDING)
        #     ],
        #     "kwargs": {
        #         "name": "ttl_behavior_events",
        #         "expireAfterSeconds": 0
        #     }
        # }
    ],

    # =====================================================
    # Behavior Summaries
    # 每位使用者只保留一份目前摘要
    # =====================================================

    "behavior_summaries": [
        {
            "keys": [
                ("user_id", ASCENDING)
            ],
            "kwargs": {
                "name": "uq_behavior_summary_user",
                "unique": True
            }
        },
        {
            "keys": [
                ("updated_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_behavior_summary_updated_at"
            }
        }
    ],

    # =====================================================
    # Customer Type Profiles
    # 每位使用者只保留一份目前人格分析
    # =====================================================

    "customer_type_profiles": [
        {
            "keys": [
                ("user_id", ASCENDING)
            ],
            "kwargs": {
                "name": "uq_customer_type_user",
                "unique": True
            }
        },
        {
            "keys": [
                ("primary_type", ASCENDING),
                ("updated_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_customer_primary_type"
            }
        },
        {
            "keys": [
                ("confidence", DESCENDING),
                ("updated_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_customer_confidence"
            }
        }
    ],

    # =====================================================
    # User Preference Profiles
    # 每位使用者只保留一份目前偏好分析
    # =====================================================

    "user_preference_profiles": [
        {
            "keys": [
                ("user_id", ASCENDING)
            ],
            "kwargs": {
                "name": "uq_preference_profile_user",
                "unique": True
            }
        },
        {
            "keys": [
                ("updated_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_preference_profile_updated_at"
            }
        },
        {
            "keys": [
                ("profile.preference_tags", ASCENDING)
            ],
            "kwargs": {
                "name": "idx_preference_tags",
                "sparse": True
            }
        },
        {
            "keys": [
                (
                    "profile.presentation_strategy."
                    "recommendation_style",
                    ASCENDING
                ),
                ("updated_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_preference_recommendation_style",
                "sparse": True
            }
        }
    ],

    # =====================================================
    # Recommendation Feedback
    # =====================================================

    "recommendation_feedback": [
        {
            "keys": [
                ("user_id", ASCENDING),
                ("created_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_feedback_user_created_at"
            }
        },
        {
            "keys": [
                ("recommendation_id", ASCENDING),
                ("created_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_feedback_recommendation_time"
            }
        },
        {
            "keys": [
                ("user_id", ASCENDING),
                ("feedback_type", ASCENDING),
                ("created_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_feedback_user_type_time"
            }
        },
        {
            "keys": [
                ("product_ids", ASCENDING),
                ("created_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_feedback_product_time",
                "sparse": True
            }
        }
    ],

    # =====================================================
    # Quiz Results
    # 保留歷次測驗結果，不設定 user_id unique
    # =====================================================

    "user_quiz_results": [
        {
            "keys": [
                ("quiz_result_id", ASCENDING)
            ],
            "kwargs": {
                "name": "uq_quiz_result_id",
                "unique": True,
                "sparse": True
            }
        },
        {
            "keys": [
                ("user_id", ASCENDING),
                ("completed_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_quiz_user_completed_at"
            }
        },
        {
            "keys": [
                ("user_id", ASCENDING),
                ("quiz_version", ASCENDING),
                ("completed_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_quiz_user_version_time"
            }
        },
        {
            "keys": [
                ("primary_type", ASCENDING),
                ("completed_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_quiz_primary_type"
            }
        }
    ],

    # =====================================================
    # Profile History
    # 保留每次分析快照
    # =====================================================

    "user_profile_history": [
        {
            "keys": [
                ("user_id", ASCENDING),
                ("created_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_profile_history_user_time"
            }
        },
        {
            "keys": [
                (
                    "customer_type_profile.primary_type",
                    ASCENDING
                ),
                ("created_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_profile_history_primary_type",
                "sparse": True
            }
        }
    ],

    # =====================================================
    # Context Snapshots
    # 若其他 Agent 仍有使用，可以保留
    # =====================================================

    "user_context_snapshots": [
        {
            "keys": [
                ("user_id", ASCENDING),
                ("created_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_context_snapshot_user_time"
            }
        }
    ],

    # =====================================================
    # Tracking History
    # 若膚況紀錄或其他功能仍使用，可以保留
    # =====================================================

    "tracking_history": [
        {
            "keys": [
                ("user_id", ASCENDING),
                ("created_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_tracking_history_user_time"
            }
        }
    ],

    # =====================================================
    # Agent Memory
    # 若目前仍使用 MongoDB 儲存 Agent 記憶，可保留
    # =====================================================

    "agent_memory": [
        {
            "keys": [
                ("user_id", ASCENDING),
                ("updated_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_agent_memory_user_updated_at"
            }
        },
        {
            "keys": [
                ("user_id", ASCENDING),
                ("agent_name", ASCENDING),
                ("updated_at", DESCENDING)
            ],
            "kwargs": {
                "name": "idx_agent_memory_user_agent",
                "sparse": True
            }
        }
    ]
}


# =========================================================
# Index Creation Helpers
# =========================================================

def create_collection_indexes(
    collection_name: str,
    index_definitions: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """
    建立單一 collection 的所有索引。

    回傳每個索引的建立結果。
    """

    collection = db[
        collection_name
    ]

    results = []

    for definition in index_definitions:

        keys = definition[
            "keys"
        ]

        kwargs = definition.get(
            "kwargs",
            {}
        )

        index_name = kwargs.get(
            "name",
            str(keys)
        )

        try:

            created_name = (
                collection.create_index(
                    keys,
                    **kwargs
                )
            )

            results.append(
                {
                    "collection": (
                        collection_name
                    ),
                    "index": (
                        created_name
                    ),
                    "ok": True,
                    "error": None
                }
            )

            print(
                "✅ "
                f"{collection_name}: "
                f"{created_name}"
            )

        except OperationFailure as error:

            results.append(
                {
                    "collection": (
                        collection_name
                    ),
                    "index": (
                        index_name
                    ),
                    "ok": False,
                    "error": str(error)
                }
            )

            print(
                "❌ "
                f"{collection_name}: "
                f"{index_name} 建立失敗："
                f"{error}"
            )

        except Exception as error:

            results.append(
                {
                    "collection": (
                        collection_name
                    ),
                    "index": (
                        index_name
                    ),
                    "ok": False,
                    "error": str(error)
                }
            )

            print(
                "❌ "
                f"{collection_name}: "
                f"{index_name} 發生錯誤："
                f"{error}"
            )

    return results


# =========================================================
# Main Initialization
# =========================================================

def init_user_analysis_indexes() -> Dict[str, Any]:
    """
    初始化 User Analysis Agent 所需的 MongoDB indexes。

    包含：

    - user_behavior_events
    - behavior_summaries
    - customer_type_profiles
    - user_preference_profiles
    - recommendation_feedback
    - user_quiz_results
    - user_profile_history

    並保留目前其他模組可能仍使用的：

    - user_context_snapshots
    - tracking_history
    - agent_memory
    """

    all_results = []

    for (
        collection_name,
        definitions
    ) in INDEX_DEFINITIONS.items():

        collection_results = (
            create_collection_indexes(
                collection_name=(
                    collection_name
                ),
                index_definitions=(
                    definitions
                )
            )
        )

        all_results.extend(
            collection_results
        )

    success_count = sum(
        1
        for result in all_results
        if result["ok"]
    )

    failure_count = (
        len(all_results)
        - success_count
    )

    summary = {
        "ok": failure_count == 0,
        "total_indexes": len(
            all_results
        ),
        "success_count": (
            success_count
        ),
        "failure_count": (
            failure_count
        ),
        "results": all_results
    }

    print()
    print(
        "====================================="
    )
    print(
        "User Analysis indexes initialized"
    )
    print(
        f"成功：{success_count}"
    )
    print(
        f"失敗：{failure_count}"
    )
    print(
        "====================================="
    )

    return summary


# =========================================================
# Backward-Compatible Function Name
# =========================================================

def init_customer_profile_indexes() -> Dict[str, Any]:
    """
    保留舊函式名稱，避免原本的啟動程式失效。

    實際會初始化完整的 User Analysis indexes。
    """

    return init_user_analysis_indexes()


# =========================================================
# Script Entry Point
# =========================================================

if __name__ == "__main__":

    result = (
        init_user_analysis_indexes()
    )

    if not result["ok"]:
        raise SystemExit(1)