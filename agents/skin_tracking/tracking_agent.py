from schemas.tracking_schema import (
    FaceMapRecordInput,
    TimelineInput,
    CustomerTypeAnalysisInput,
    PreferenceProfilingInput,
    ExportUserContextInput
)

from tools.agent.tracking.face_map_record_tool import face_map_record_tool
from tools.agent.tracking.timeline_visualization_tool import timeline_visualization_tool
from tools.agent.tracking.customer_type_analysis_tool import customer_type_analysis_tool
from tools.agent.tracking.preference_profiling_tool import preference_profiling_tool
from tools.agent.tracking.export_user_context_tool import export_user_context_tool


def tracking_agent(db, state: dict) -> dict:
    intent = state.get("intent")

    if intent == "record_skin":
        record_result = face_map_record_tool(
            db,
            FaceMapRecordInput(**state["face_map_input"])
        )

        timeline_result = timeline_visualization_tool(
            db,
            TimelineInput(
                user_id=state["user_id"],
                period_days=14
            )
        )

        return {
            "ok": True,
            "intent": intent,
            "record_result": record_result,
            "timeline_result": timeline_result
        }

    if intent == "take_quiz":
        customer_type_result = customer_type_analysis_tool(
            db,
            CustomerTypeAnalysisInput(
                user_id=state["user_id"],
                quiz_answers=state.get("quiz_answers", []),
                behavior_signals=state.get("behavior_signals", {})
            )
        )

        preference_result = preference_profiling_tool(
            db,
            PreferenceProfilingInput(
                user_id=state["user_id"],
                customer_type=customer_type_result["customer_type"],
                interaction_signals=state.get("interaction_signals", {})
            )
        )

        return {
            "ok": True,
            "intent": intent,
            "customer_type_result": customer_type_result,
            "preference_result": preference_result
        }

    if intent == "export_user_context":
        context_result = export_user_context_tool(
            db,
            ExportUserContextInput(
                user_id=state["user_id"],
                purpose=state.get("purpose", "product_recommendation"),
                period_days=state.get("period_days", 30)
            )
        )

        return {
            "ok": True,
            "intent": intent,
            "next_agent": "product_analysis_agent",
            "context_result": context_result
        }

    return {
        "ok": False,
        "message": f"unknown tracking intent: {intent}"
    }s