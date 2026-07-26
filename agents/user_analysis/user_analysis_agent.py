from tools.user.behavior_analysis_tool import (
    analyze_behavior
)

from tools.user.customer_type_profiling_tool import (
    profile_customer_type
)

from tools.user.preference_profiling_tool import (
    generate_preference_profile
)

from tools.user.profile_update_tool import (
    update_user_profile
)


def model_to_dict(value):

    if isinstance(value, dict):
        return value

    if hasattr(value, "model_dump"):
        return value.model_dump()

    if hasattr(value, "dict"):
        return value.dict()

    return value


class UserAnalysisAgent:

    def run(
        self,
        user_id,
        events
    ):

        try:
            if not user_id:
                raise ValueError(
                    "user_id 不可為空"
                )

            if not isinstance(events, list):
                raise ValueError(
                    "events 必須是 list"
                )

            behavior_summary = analyze_behavior(
                events
            )

            customer_profile = profile_customer_type(
                behavior_summary
            )

            preference_profile = (
                generate_preference_profile(
                    behavior_summary,
                    customer_profile
                )
            )

            update_result = update_user_profile(
                user_id,
                behavior_summary,
                customer_profile,
                preference_profile
            )

            return {
                "ok": True,
                "stage": "completed",
                "user_id": user_id,

                "behavior_summary": model_to_dict(
                    behavior_summary
                ),

                "customer_profile": model_to_dict(
                    customer_profile
                ),

                "preference_profile": model_to_dict(
                    preference_profile
                ),

                "update_result": update_result
            }

        except Exception as error:

            return {
                "ok": False,
                "stage": (
                    "user_analysis_agent_failed"
                ),
                "user_id": user_id,
                "error": str(error)
            }