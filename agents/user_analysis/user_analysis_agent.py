from tools.user.behavior_analysis_tool import analyze_behavior

from tools.user.customer_type_profiling_tool import (
    profile_customer_type
)

from tools.user.preference_profiling_tool import (
    generate_preference_profile
)

from tools.user.profile_update_tool import (
    update_user_profile
)


class UserAnalysisAgent:

    def run(
        self,
        user_id,
        events
    ):

        try:
            # =========================
            # Step 1: Behavior Analysis
            # =========================

            behavior_summary = analyze_behavior(
                events
            )

            # =========================
            # Step 2: Customer Type Profiling
            # =========================

            customer_profile = profile_customer_type(
                behavior_summary
            )

            # =========================
            # Step 3: Preference Profiling
            # TAIDE is used here
            # =========================

            preference_profile = generate_preference_profile(
                behavior_summary,
                customer_profile
            )

            # =========================
            # Step 4: Profile Update
            # =========================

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

                "behavior_summary": behavior_summary.dict(),

                "customer_profile": customer_profile.dict(),

                "preference_profile": preference_profile,

                "update_result": update_result
            }

        except Exception as e:

            return {
                "ok": False,

                "stage": "user_analysis_agent_failed",

                "user_id": user_id,

                "error": str(e)
            }