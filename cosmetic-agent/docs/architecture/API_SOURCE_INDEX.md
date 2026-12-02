# 離線 API 與函式入口索引

由 `python scripts/catalog_source_api.py --write` 從 AST 產生，不匯入程式、不讀 .env、不啟動服務。
這是原始碼定義索引；裝飾器不等於正式已掛載路由，include_router 的額外前綴、條件註冊與動態路由仍需核對 ASGI 入口。不得用本表推定無流量或刪除 API。

正式 ASGI：`api.api_server:app`；路由：`app/api/routes/`；服務：`app/services/`；外部客戶端：`app/clients/`；資料庫：`database/postgres/repositories/`；共用生命週期：`core/`。

## HTTP 定義

| Method | Source path | Handler | Module |
|---|---|---|---|
| POST | `/api/admin/costs/pricing` | `upsert_cost_pricing` | [app/api/routes/admin.py:1603](../../app/api/routes/admin.py#L1603) |
| GET | `/api/admin/costs/summary` | `get_cost_summary` | [app/api/routes/admin.py:1544](../../app/api/routes/admin.py#L1544) |
| GET | `/api/admin/daily-contents` | `admin_daily_contents` | [app/api/routes/admin.py:1392](../../app/api/routes/admin.py#L1392) |
| GET | `/api/admin/daily-contents/stats` | `admin_daily_content_stats` | [app/api/routes/admin.py:1435](../../app/api/routes/admin.py#L1435) |
| PATCH | `/api/admin/daily-contents/{content_id}` | `update_admin_daily_content` | [app/api/routes/admin.py:1466](../../app/api/routes/admin.py#L1466) |
| GET | `/api/admin/data-health` | `admin_data_health` | [app/api/routes/admin.py:1159](../../app/api/routes/admin.py#L1159) |
| GET | `/api/admin/gpu` | `admin_gpu` | [app/api/routes/admin.py:1129](../../app/api/routes/admin.py#L1129) |
| GET | `/api/admin/knowledge` | `admin_knowledge` | [app/api/routes/admin.py:1174](../../app/api/routes/admin.py#L1174) |
| GET | `/api/admin/overview` | `admin_overview` | [app/api/routes/admin.py:1087](../../app/api/routes/admin.py#L1087) |
| GET | `/api/admin/product-reviews` | `admin_product_reviews` | [app/api/routes/admin.py:1316](../../app/api/routes/admin.py#L1316) |
| GET | `/api/admin/product-reviews/stats` | `admin_product_review_stats` | [app/api/routes/admin.py:1307](../../app/api/routes/admin.py#L1307) |
| PATCH | `/api/admin/product-reviews/{canonical_key}` | `update_admin_product_review` | [app/api/routes/admin.py:1347](../../app/api/routes/admin.py#L1347) |
| GET | `/api/admin/session` | `admin_session` | [app/api/routes/admin.py:1074](../../app/api/routes/admin.py#L1074) |
| GET | `/api/admin/users` | `admin_users` | [app/api/routes/admin.py:1207](../../app/api/routes/admin.py#L1207) |
| GET | `/api/admin/users/{user_id}` | `admin_user_detail` | [app/api/routes/admin.py:1230](../../app/api/routes/admin.py#L1230) |
| PATCH | `/api/admin/users/{user_id}/status` | `update_user_status` | [app/api/routes/admin.py:1255](../../app/api/routes/admin.py#L1255) |
| GET | `/api/auth/google/callback` | `google_login_callback` | [app/api/routes/oauth.py:807](../../app/api/routes/oauth.py#L807) |
| GET | `/api/auth/google/login` | `google_login` | [app/api/routes/oauth.py:725](../../app/api/routes/oauth.py#L725) |
| POST | `/api/auth/guest-session` | `issue_guest_session` | [app/api/routes/guest_session.py:27](../../app/api/routes/guest_session.py#L27) |
| POST | `/api/auth/identity` | `create_login_identity` | [app/api/routes/auth.py:28](../../app/api/routes/auth.py#L28) |
| GET | `/api/auth/line/callback` | `line_login_callback` | [app/api/routes/oauth.py:194](../../app/api/routes/oauth.py#L194) |
| GET | `/api/auth/line/login` | `line_login` | [app/api/routes/oauth.py:58](../../app/api/routes/oauth.py#L58) |
| POST | `/api/auth/logout` | `logout_auth_session` | [app/api/routes/auth.py:60](../../app/api/routes/auth.py#L60) |
| GET | `/api/auth/onboarding/status` | `get_oauth_onboarding_status` | [app/api/routes/auth.py:182](../../app/api/routes/auth.py#L182) |
| POST | `/api/auth/onboarding/username` | `claim_oauth_username` | [app/api/routes/auth.py:198](../../app/api/routes/auth.py#L198) |
| POST | `/api/auth/password/change` | `change_password` | [app/api/routes/auth.py:345](../../app/api/routes/auth.py#L345) |
| POST | `/api/auth/password/login` | `login_password_account` | [app/api/routes/auth.py:270](../../app/api/routes/auth.py#L270) |
| POST | `/api/auth/password/recovery/confirm` | `confirm_recovery` | [app/api/routes/password_recovery.py:51](../../app/api/routes/password_recovery.py#L51) |
| POST | `/api/auth/password/recovery/request` | `request_recovery` | [app/api/routes/password_recovery.py:34](../../app/api/routes/password_recovery.py#L34) |
| POST | `/api/auth/password/register` | `register_password_account` | [app/api/routes/auth.py:242](../../app/api/routes/auth.py#L242) |
| POST | `/api/auth/password/register/confirm` | `confirm_registration` | [app/api/routes/email_registration.py:69](../../app/api/routes/email_registration.py#L69) |
| POST | `/api/auth/password/register/request` | `request_registration` | [app/api/routes/email_registration.py:52](../../app/api/routes/email_registration.py#L52) |
| POST | `/api/auth/password/reset/confirm` | `confirm_password_reset` | [app/api/routes/auth.py:416](../../app/api/routes/auth.py#L416) |
| POST | `/api/auth/password/reset/request` | `request_password_reset` | [app/api/routes/auth.py:399](../../app/api/routes/auth.py#L399) |
| POST | `/api/auth/password/set` | `set_initial_password` | [app/api/routes/auth.py:324](../../app/api/routes/auth.py#L324) |
| POST | `/api/auth/password/verify` | `verify_current_password` | [app/api/routes/auth.py:379](../../app/api/routes/auth.py#L379) |
| DELETE | `/api/auth/providers/{provider}` | `unlink_oauth_provider` | [app/api/routes/auth.py:78](../../app/api/routes/auth.py#L78) |
| GET | `/api/auth/session` | `get_auth_session` | [app/api/routes/auth.py:46](../../app/api/routes/auth.py#L46) |
| PATCH | `/api/auth/username` | `change_username` | [app/api/routes/auth.py:129](../../app/api/routes/auth.py#L129) |
| GET | `/api/auth/username/availability` | `check_username_availability` | [app/api/routes/auth.py:121](../../app/api/routes/auth.py#L121) |
| GET | `/api/chat/history` | `chat_history` | [app/api/routes/conversations.py:150](../../app/api/routes/conversations.py#L150) |
| GET | `/api/chat/jobs/{request_id}` | `chat_job_status` | [app/api/routes/chat.py:153](../../app/api/routes/chat.py#L153) |
| POST | `/api/chat/message` | `chat_message` | [app/api/routes/chat.py:210](../../app/api/routes/chat.py#L210) |
| POST | `/api/chat/message/stream` | `chat_message_stream` | [app/api/routes/chat.py:326](../../app/api/routes/chat.py#L326) |
| POST | `/api/checkin` | `daily_checkin` | [app/api/routes/daily_checkin.py:36](../../app/api/routes/daily_checkin.py#L36) |
| GET | `/api/checkin/history` | `get_daily_checkin_history` | [app/api/routes/daily_checkin.py:58](../../app/api/routes/daily_checkin.py#L58) |
| GET | `/api/checkin/status` | `get_daily_checkin_status` | [app/api/routes/daily_checkin.py:15](../../app/api/routes/daily_checkin.py#L15) |
| GET | `/api/conversations` | `list_conversations` | [app/api/routes/conversations.py:41](../../app/api/routes/conversations.py#L41) |
| POST | `/api/conversations` | `create_conversation` | [app/api/routes/conversations.py:71](../../app/api/routes/conversations.py#L71) |
| DELETE | `/api/conversations/{conversation_id}` | `delete_conversation` | [app/api/routes/conversations.py:121](../../app/api/routes/conversations.py#L121) |
| PATCH | `/api/conversations/{conversation_id}` | `rename_conversation` | [app/api/routes/conversations.py:98](../../app/api/routes/conversations.py#L98) |
| GET | `/api/daily-contents` | `get_daily_contents` | [app/api/routes/daily_content.py:16](../../app/api/routes/daily_content.py#L16) |
| POST | `/api/knowledge/explain` | `explain_knowledge` | [app/api/routes/knowledge_explorer.py:368](../../app/api/routes/knowledge_explorer.py#L368) |
| GET | `/api/knowledge/explore` | `explore_knowledge` | [app/api/routes/knowledge_explorer.py:327](../../app/api/routes/knowledge_explorer.py#L327) |
| POST | `/api/knowledge/ingredient-suggestions` | `ingredient_suggestions` | [app/api/routes/knowledge_explorer.py:305](../../app/api/routes/knowledge_explorer.py#L305) |
| GET | `/api/knowledge/ingredients/graph` | `ingredient_graph` | [app/api/routes/knowledge_explorer.py:286](../../app/api/routes/knowledge_explorer.py#L286) |
| GET | `/api/knowledge/nodes/{node_id:path}` | `get_knowledge_node` | [app/api/routes/knowledge_explorer.py:342](../../app/api/routes/knowledge_explorer.py#L342) |
| POST | `/api/knowledge/query` | `query_knowledge` | [app/api/routes/knowledge_explorer.py:394](../../app/api/routes/knowledge_explorer.py#L394) |
| GET | `/api/knowledge/search` | `search_knowledge` | [app/api/routes/knowledge_explorer.py:276](../../app/api/routes/knowledge_explorer.py#L276) |
| GET | `/api/knowledge/status` | `knowledge_status` | [app/api/routes/knowledge_explorer.py:265](../../app/api/routes/knowledge_explorer.py#L265) |
| GET | `/api/quiz/latest` | `get_customer_latest_quiz` | [app/api/routes/quiz.py:84](../../app/api/routes/quiz.py#L84) |
| GET | `/api/quiz/questions` | `get_customer_quiz_questions` | [app/api/routes/quiz.py:56](../../app/api/routes/quiz.py#L56) |
| POST | `/api/quiz/submit` | `submit_customer_quiz` | [app/api/routes/quiz.py:60](../../app/api/routes/quiz.py#L60) |
| GET | `/api/skin-records` | `list_skin_records` | [app/api/routes/skin_records.py:74](../../app/api/routes/skin_records.py#L74) |
| POST | `/api/skin-records` | `create_skin_record` | [app/api/routes/skin_records.py:51](../../app/api/routes/skin_records.py#L51) |
| POST | `/api/skin-records/frontend` | `create_skin_record_frontend` | [app/api/routes/skin_records.py:140](../../app/api/routes/skin_records.py#L140) |
| DELETE | `/api/skin-records/{record_id}` | `delete_skin_record` | [app/api/routes/skin_records.py:112](../../app/api/routes/skin_records.py#L112) |
| PATCH | `/api/skin-records/{record_id}` | `patch_skin_record` | [app/api/routes/skin_records.py:95](../../app/api/routes/skin_records.py#L95) |
| GET | `/api/skin-reports/current` | `current_skin_report` | [app/api/routes/skin_records.py:122](../../app/api/routes/skin_records.py#L122) |
| POST | `/api/skin-tracking/message` | `send_message` | [agents/skin_tracking/http_api.py:64](../../agents/skin_tracking/http_api.py#L64) |
| GET | `/api/skin-tracking/records` | `list_records` | [agents/skin_tracking/http_api.py:82](../../agents/skin_tracking/http_api.py#L82) |
| DELETE | `/api/skin-tracking/records/{record_id}` | `delete_record` | [agents/skin_tracking/http_api.py:114](../../agents/skin_tracking/http_api.py#L114) |
| PATCH | `/api/skin-tracking/records/{record_id}` | `update_record` | [agents/skin_tracking/http_api.py:101](../../agents/skin_tracking/http_api.py#L101) |
| GET | `/api/skin-tracking/reports/current` | `current_report` | [agents/skin_tracking/http_api.py:120](../../agents/skin_tracking/http_api.py#L120) |
| GET | `/api/skin-tracking/reports/partner-recommendations` | `partner_recommendations` | [agents/skin_tracking/http_api.py:150](../../agents/skin_tracking/http_api.py#L150) |
| GET | `/api/skin-tracking/reports/recommendations` | `current_recommendations` | [agents/skin_tracking/http_api.py:127](../../agents/skin_tracking/http_api.py#L127) |
| GET | `/api/skin-tracking/sessions/{session_id}` | `get_session` | [agents/skin_tracking/http_api.py:75](../../agents/skin_tracking/http_api.py#L75) |
| DELETE | `/api/user/preferences` | `reset_preferences` | [app/api/routes/recommendation_preferences.py:142](../../app/api/routes/recommendation_preferences.py#L142) |
| GET | `/api/user/preferences` | `get_preferences` | [app/api/routes/recommendation_preferences.py:116](../../app/api/routes/recommendation_preferences.py#L116) |
| PATCH | `/api/user/preferences` | `patch_preferences` | [app/api/routes/recommendation_preferences.py:123](../../app/api/routes/recommendation_preferences.py#L123) |
| PUT | `/api/user/profile` | `save_profile` | [api/profile_api.py:148](../../api/profile_api.py#L148) |
| POST | `/api/v1/chat` | `chat` | [app/api/routes/chat.py:165](../../app/api/routes/chat.py#L165) |
| GET | `/api/v1/health` | `health` | [app/api/routes/health.py:12](../../app/api/routes/health.py#L12) |
| GET | `/api/v1/live` | `liveness_endpoint` | [core/observability.py:967](../../core/observability.py#L967) |
| GET | `/api/v1/profile` | `get_profile` | [api/profile_api.py:194](../../api/profile_api.py#L194) |
| GET | `/api/v1/ready` | `readiness_endpoint` | [core/observability.py:993](../../core/observability.py#L993) |
| POST | `/api/v1/session/clear` | `clear_session` | [app/api/routes/chat.py:596](../../app/api/routes/chat.py#L596) |
| GET | `/api/v1/welcome` | `welcome` | [app/api/routes/welcome.py:20](../../app/api/routes/welcome.py#L20) |
| POST | `/internal/weather-advice` | `weather_advice` | [app/api/routes/weather_advice.py:34](../../app/api/routes/weather_advice.py#L34) |
| GET | `/livez` | `liveness_endpoint` | [core/observability.py:967](../../core/observability.py#L967) |
| GET | `/metrics` | `metrics_endpoint` | [core/observability.py:977](../../core/observability.py#L977) |
| GET | `/readyz` | `readiness_endpoint` | [core/observability.py:993](../../core/observability.py#L993) |

## 模組公開函式與類別

不把所有函式重新匯出成一個巨型模組；保留責任邊界與相容入口，避免循環匯入及額外初始化。

| Module | Public definitions |
|---|---|
| [api/api_server.py](../../api/api_server.py) | `reject_cross_site_session_requests()`、`enforce_api_request_limits()`、`get_agent()`、`get_agent_with_profile()`、`get_store()`、`ProfileForm` |
| [api/profile_api.py](../../api/profile_api.py) | `ProfileForm`、`ProfileForm.validate_name()`、`ProfileForm.normalize_optional_email()`、`ProfileForm.validate_birthday()`、`ProfileForm.validate_optional_date()`、`create_profile_router()` |
| [app/__init__.py](../../app/__init__.py) | — |
| [app/api/__init__.py](../../app/api/__init__.py) | — |
| [app/api/routes/__init__.py](../../app/api/routes/__init__.py) | — |
| [app/api/routes/admin.py](../../app/api/routes/admin.py) | `create_admin_router()` |
| [app/api/routes/auth.py](../../app/api/routes/auth.py) | `create_login_identity()`、`register_session_routes()`、`register_provider_management_routes()`、`register_username_routes()`、`register_onboarding_status_route()`、`register_password_entry_routes()`、`register_password_management_routes()` |
| [app/api/routes/chat.py](../../app/api/routes/chat.py) | `ChatRouteDependencies`、`create_chat_router()` |
| [app/api/routes/conversations.py](../../app/api/routes/conversations.py) | `ConversationCreateRequest`、`ConversationRenameRequest`、`create_conversation_router()` |
| [app/api/routes/daily_checkin.py](../../app/api/routes/daily_checkin.py) | `create_daily_checkin_router()` |
| [app/api/routes/daily_content.py](../../app/api/routes/daily_content.py) | `get_daily_contents()` |
| [app/api/routes/email_registration.py](../../app/api/routes/email_registration.py) | `EmailRegistrationRequestBody`、`EmailRegistrationConfirmBody`、`register_email_registration_routes()` |
| [app/api/routes/guest_session.py](../../app/api/routes/guest_session.py) | `GuestSessionSigner`、`GuestSessionSigner.verify()`、`GuestSessionSigner.issue()`、`create_guest_session_router()` |
| [app/api/routes/health.py](../../app/api/routes/health.py) | `create_health_router()` |
| [app/api/routes/knowledge_explorer.py](../../app/api/routes/knowledge_explorer.py) | `ViewerContext`、`ExplainRequest`、`IngredientSuggestionsRequest`、`KnowledgeQueryRequest`、`create_knowledge_explorer_router()` |
| [app/api/routes/oauth.py](../../app/api/routes/oauth.py) | `OAuthRouteDependencies`、`create_oauth_router()` |
| [app/api/routes/password_recovery.py](../../app/api/routes/password_recovery.py) | `PasswordRecoveryRequestBody`、`PasswordRecoveryConfirmBody`、`register_password_recovery_routes()` |
| [app/api/routes/quiz.py](../../app/api/routes/quiz.py) | `QuizSubmitRequest`、`create_quiz_router()` |
| [app/api/routes/recommendation_preferences.py](../../app/api/routes/recommendation_preferences.py) | `RecommendationPreferencePatch`、`RecommendationPreferencePatch.reject_boolean_budget()`、`RecommendationPreferencePatch.normalize_brands()`、`RecommendationPreferencePatch.no_brand_overlap()`、`create_recommendation_preferences_router()` |
| [app/api/routes/skin_records.py](../../app/api/routes/skin_records.py) | `SkinRecordCreate`、`SkinRecordPatch`、`FrontendSkinRecord`、`create_skin_record_router()` |
| [app/api/routes/weather_advice.py](../../app/api/routes/weather_advice.py) | `WeatherAdviceRequest`、`create_weather_advice_router()` |
| [app/api/routes/welcome.py](../../app/api/routes/welcome.py) | `create_welcome_router()` |
| [app/api/schemas/__init__.py](../../app/api/schemas/__init__.py) | — |
| [app/api/schemas/auth.py](../../app/api/schemas/auth.py) | `PasswordRegisterRequest`、`PasswordLoginRequest`、`SetPasswordRequest`、`ChangePasswordRequest`、`VerifyPasswordRequest`、`ConfirmPasswordResetRequest`、`UsernameClaimRequest`、`ChangeUsernameRequest` |
| [app/clients/__init__.py](../../app/clients/__init__.py) | — |
| [app/clients/chat_completion_client.py](../../app/clients/chat_completion_client.py) | `ChatCompletionError`、`ChatCompletionClient`、`ChatCompletionClient.from_env()`、`ChatCompletionClient.endpoint()`、`ChatCompletionClient.complete()` |
| [app/clients/embedding_client.py](../../app/clients/embedding_client.py) | `EmbeddingServiceError`、`EmbeddingClient`、`EmbeddingClient.from_env()`、`EmbeddingClient.endpoint()`、`EmbeddingClient.embed_query()` |
| [app/clients/knowledge_response_client.py](../../app/clients/knowledge_response_client.py) | `KnowledgeResponseClient`、`KnowledgeResponseClient.from_config()`、`KnowledgeResponseClient.generate()` |
| [app/clients/reranker_client.py](../../app/clients/reranker_client.py) | `RerankerServiceError`、`RerankerClient`、`RerankerClient.from_env()`、`RerankerClient.endpoint()`、`RerankerClient.rerank()` |
| [app/clients/terra_completion_client.py](../../app/clients/terra_completion_client.py) | `TerraCompletionClient`、`TerraCompletionClient.client()`、`TerraCompletionClient.client()`、`TerraCompletionClient.from_env()`、`TerraCompletionClient.complete()` |
| [app/clients/weather_client.py](../../app/clients/weather_client.py) | `WeatherProviderError`、`WeatherObservation`、`AsyncWeatherClient`、`AsyncWeatherClient.aclose()`、`AsyncWeatherClient.metrics()`、`AsyncWeatherClient.get_current()` |
| [app/repositories/curated_overlay_query_repository.py](../../app/repositories/curated_overlay_query_repository.py) | `CuratedOverlayQueryRepository`、`CuratedOverlayQueryRepository.from_paths()`、`CuratedOverlayQueryRepository.plan_summary()`、`CuratedOverlayQueryRepository.search()`、`CuratedOverlayQueryRepository.explore()`、`CuratedOverlayQueryRepository.neighborhood()`、`OverlayFirstCuratedRepository`、`OverlayFirstCuratedRepository.from_paths()`、`OverlayFirstCuratedRepository.curated_search()`、`OverlayFirstCuratedRepository.curated_explore()`、`OverlayFirstCuratedRepository.curated_neighborhood()` |
| [app/repositories/knowledge_explorer_repository.py](../../app/repositories/knowledge_explorer_repository.py) | `include_unreviewed_relations()`、`classify_edge_evidence()`、`serialize_node()`、`serialize_curated_node()`、`KnowledgeExplorerRepository`、`KnowledgeExplorerRepository.close()`、`KnowledgeExplorerRepository.curated_catalog()`、`KnowledgeExplorerRepository.curated_search()`、`KnowledgeExplorerRepository.curated_neighborhood()`、`KnowledgeExplorerRepository.curated_explore()`、`KnowledgeExplorerRepository.search()`、`KnowledgeExplorerRepository.ingredient_graph()`、`KnowledgeExplorerRepository.ingredient_mentions()`、`KnowledgeExplorerRepository.semantic_search()`、`KnowledgeExplorerRepository.neighborhood()` |
| [app/repositories/knowledge_graph_repository.py](../../app/repositories/knowledge_graph_repository.py) | `KnowledgeGraphConfigurationError`、`KnowledgeGraphRepository`、`KnowledgeGraphRepository.from_env()`、`KnowledgeGraphRepository.driver()`、`KnowledgeGraphRepository.session()`、`KnowledgeGraphRepository.verify_connectivity()`、`KnowledgeGraphRepository.close()` |
| [app/repositories/knowledge_seed_repository.py](../../app/repositories/knowledge_seed_repository.py) | `normalize_lookup()`、`KnowledgeSeedRepository`、`KnowledgeSeedRepository.status()`、`KnowledgeSeedRepository.search()`、`KnowledgeSeedRepository.neighborhood()`、`KnowledgeSeedRepository.explore()` |
| [app/repositories/reviewed_cloud_repository.py](../../app/repositories/reviewed_cloud_repository.py) | `lookup_key()`、`is_exact()`、`reviewed_graph()`、`NoRuntimeSeedRepository`、`NoRuntimeSeedRepository.status()`、`NoRuntimeSeedRepository.search()`、`NoRuntimeSeedRepository.neighborhood()`、`NoRuntimeSeedRepository.explore()`、`ReviewedCloudRepository`、`ReviewedCloudRepository.configure_semantic()`、`ReviewedCloudRepository.close()`、`ReviewedCloudRepository.curated_search()`、`ReviewedCloudRepository.search()`、`ReviewedCloudRepository.curated_neighborhood()`、`ReviewedCloudRepository.neighborhood()`、`ReviewedCloudRepository.curated_explore()`、`ReviewedCloudRepository.semantic_search()` |
| [app/schemas/chat.py](../../app/schemas/chat.py) | `normalize_conversation_id()`、`ChatRequest`、`ChatRequest.uid()`、`ChatRequest.cid()` |
| [app/security/__init__.py](../../app/security/__init__.py) | — |
| [app/security/chat_guard.py](../../app/security/chat_guard.py) | `ChatGuardError`、`ChatRateLimitExceeded`、`ChatConcurrentRequest`、`DuplicateChatRequest`、`ChatGuardUnavailable`、`ChatGuardTicket`、`valid_request_id()`、`estimate_tokens()`、`ChatGuard`、`ChatGuard.begin()`、`ChatGuard.check_conversation_create()`、`ChatGuard.finish()`、`GuestSigner`、`GuestSigner.issue()`、`GuestSigner.verify()`、`hash_payload()` |
| [app/security/conversation_limit.py](../../app/security/conversation_limit.py) | `ConversationLimitPolicy`、`ConversationLimitPolicy.from_env()`、`conversation_limit_status()` |
| [app/security/request_guard.py](../../app/security/request_guard.py) | `RateLimitRule`、`RateLimiterUnavailable`、`FixedWindowLimiter`、`FixedWindowLimiter.check()`、`RedisFixedWindowLimiter`、`RedisFixedWindowLimiter.check()` |
| [app/services/chat_job_store.py](../../app/services/chat_job_store.py) | `ChatJobStore`、`ChatJobStore.start()`、`ChatJobStore.complete()`、`ChatJobStore.fail()`、`ChatJobStore.append_event()`、`ChatJobStore.events_after()`、`ChatJobStore.get()`、`RedisChatJobStore`、`RedisChatJobStore.start()`、`RedisChatJobStore.complete()`、`RedisChatJobStore.fail()`、`RedisChatJobStore.append_event()`、`RedisChatJobStore.events_after()`、`RedisChatJobStore.get()`、`create_chat_job_store()` |
| [app/services/cloud_semantic_catalog.py](../../app/services/cloud_semantic_catalog.py) | `CloudSemanticUnavailable`、`CloudSemanticCatalog`、`CloudSemanticCatalog.prewarm()`、`CloudSemanticCatalog.search()` |
| [app/services/conversation_repository.py](../../app/services/conversation_repository.py) | `ConversationRepository`、`ConversationRepository.list()`、`ConversationRepository.count()`、`ConversationRepository.history()` |
| [app/services/conversation_service.py](../../app/services/conversation_service.py) | `ConversationQuotaExceeded`、`ConversationService`、`ConversationService.max_conversations_per_user()`、`ConversationService.list()`、`ConversationService.list_page()`、`ConversationService.conversation_count()`、`ConversationService.quota_enforcement_mode()`、`ConversationService.create_draft()`、`ConversationService.rename()`、`ConversationService.delete()`、`ConversationService.history()` |
| [app/services/daily_checkin_service.py](../../app/services/daily_checkin_service.py) | `DailyCheckinService`、`DailyCheckinService.build_status()`、`DailyCheckinService.check_in()`、`DailyCheckinService.history()` |
| [app/services/knowledge_async_work.py](../../app/services/knowledge_async_work.py) | `run_shielded_worker()`、`KnowledgeReadBusy`、`KnowledgeReadGate`、`KnowledgeReadGate.run()` |
| [app/services/knowledge_categories.py](../../app/services/knowledge_categories.py) | `KnowledgeCategoryMismatch`、`select_category_candidates()` |
| [app/services/knowledge_errors.py](../../app/services/knowledge_errors.py) | `KnowledgeServiceUnavailable`、`KnowledgeServiceUnavailable.payload()` |
| [app/services/knowledge_explorer_service.py](../../app/services/knowledge_explorer_service.py) | `env_enabled()`、`explanation_provider()`、`explanation_model()`、`KnowledgeExplorerService`、`KnowledgeExplorerService.status()`、`KnowledgeExplorerService.search()`、`KnowledgeExplorerService.neighborhood()`、`KnowledgeExplorerService.explore()`、`KnowledgeExplorerService.personalize_graph()`、`KnowledgeExplorerService.explain()` |
| [app/services/knowledge_graph_view.py](../../app/services/knowledge_graph_view.py) | `apply_graph_view()` |
| [app/services/knowledge_history_service.py](../../app/services/knowledge_history_service.py) | `KnowledgeConversationHistory`、`KnowledgeConversationHistory.get()`、`KnowledgeConversationHistory.append()`、`KnowledgeConversationHistory.clear()`、`KnowledgeConversationHistory.last_user_query()` |
| [app/services/knowledge_prompt_builder.py](../../app/services/knowledge_prompt_builder.py) | `KnowledgePromptBuilder`、`KnowledgePromptBuilder.build_evidence()`、`KnowledgePromptBuilder.build_system_prompt()` |
| [app/services/knowledge_query_pipeline.py](../../app/services/knowledge_query_pipeline.py) | `KnowledgeQueryNotResolved`、`KnowledgeQueryUnavailable`、`query_pipeline_enabled()`、`KnowledgeQueryPipeline`、`KnowledgeQueryPipeline.from_env()`、`KnowledgeQueryPipeline.status()`、`KnowledgeQueryPipeline.resolve()`、`KnowledgeQueryPipeline.resolve_async()`、`KnowledgeQueryPipeline.explain()` |
| [app/services/knowledge_retrieval_health.py](../../app/services/knowledge_retrieval_health.py) | `RerankerReadinessCache`、`RerankerReadinessCache.check()`、`check_reranker_ready()` |
| [app/services/knowledge_retrieval_service.py](../../app/services/knowledge_retrieval_service.py) | `KnowledgeRetrievalService`、`KnowledgeRetrievalService.empty_context()`、`KnowledgeRetrievalService.order_collections()`、`KnowledgeRetrievalService.retrieve()` |
| [app/services/product_candidate_guards.py](../../app/services/product_candidate_guards.py) | `positive_amount()`、`brand_matches()`、`full_inci_for_screening()`、`apply_product_hard_guards()`、`recommendation_metadata()` |
| [app/services/product_personalization.py](../../app/services/product_personalization.py) | `number()`、`terms()`、`normalized()`、`source_url()`、`verified_attribute()`、`same_brand()`、`texture_labels()`、`normalize_context()`、`ingredient_evidence()`、`review_evidence()`、`apply_scores()` |
| [app/services/product_review_service.py](../../app/services/product_review_service.py) | `ProductImportError`、`list_product_reviews()`、`product_review_stats()`、`update_product_review()` |
| [app/services/skin_record_service.py](../../app/services/skin_record_service.py) | `SkinRecordService`、`SkinRecordService.create()`、`SkinRecordService.list()`、`SkinRecordService.patch()`、`SkinRecordService.delete()`、`SkinRecordService.eligibility()`、`SkinRecordService.build_current_report()`、`SkinRecordService.create_from_frontend()` |
| [app/services/temporal_freshness.py](../../app/services/temporal_freshness.py) | `FreshnessDecision`、`classify_freshness_query()`、`build_freshness_guard_reply()` |
| [app/services/weather_context_service.py](../../app/services/weather_context_service.py) | `FreshnessContext`、`prepare_freshness_context()`、`build_weather_reply()`、`generate_weather_advice()` |
| [app/services/welcome_service.py](../../app/services/welcome_service.py) | `WelcomeAgent`、`WelcomeAgent.get_welcome()`、`WelcomeService`、`WelcomeService.get_welcome()` |
| [core/__init__.py](../../core/__init__.py) | — |
| [core/admission.py](../../core/admission.py) | `AdmissionFull`、`AdmissionTimeout`、`AdmissionTicket`、`AdmissionTicket.wait()`、`AdmissionTicket.release()`、`ChatAdmissionController`、`ChatAdmissionController.active()`、`ChatAdmissionController.queued()`、`ChatAdmissionController.reserve()`、`RedisChatAdmissionController`、`RedisChatAdmissionController.active()`、`RedisChatAdmissionController.queued()`、`RedisChatAdmissionController.reserve()`、`create_chat_admission_controller()` |
| [core/conversation_state.py](../../core/conversation_state.py) | `ConversationStateStore`、`ConversationStateStore.key()`、`ConversationStateStore.load()`、`ConversationStateStore.save()`、`ConversationStateStore.delete()`、`conversation_state_store_from_env()`、`shared_conversation_state()` |
| [core/knowledge_response_config.py](../../core/knowledge_response_config.py) | `KnowledgeResponseConfig`、`KnowledgeResponseConfig.from_env()` |
| [core/lifespan.py](../../core/lifespan.py) | `register_lifespan()` |
| [core/model_dependencies.py](../../core/model_dependencies.py) | `model_readiness_checks()` |
| [core/observability.py](../../core/observability.py) | `JsonFormatter`、`JsonFormatter.format()`、`configure_logging()`、`hash_identifier()`、`log_event()`、`record_dependency_error()`、`observe_pipeline_stage()`、`set_chat_admission_state()`、`observe_chat_overload()`、`monitor_agent_turn()`、`install_observability()` |
| [core/tracing.py](../../core/tracing.py) | `configure_tracing()`、`record_completed_stage()` |
| [core/usage_tracking.py](../../core/usage_tracking.py) | `record_usage()`、`flush_usage()`、`install_usage_tracking()` |
| [agents/knowledge/__init__.py](../../agents/knowledge/__init__.py) | — |
| [agents/knowledge/knowledge_agent.py](../../agents/knowledge/knowledge_agent.py) | `KnowledgeSubAgent`、`KnowledgeSubAgent.handle_request()`、`run()` |
| [agents/knowledge/knowledge_sub_agent.py](../../agents/knowledge/knowledge_sub_agent.py) | `KnowledgeSubAgent`、`KnowledgeSubAgent.clear_history()`、`KnowledgeSubAgent.handle_request()`、`run()` |
| [agents/product/__init__.py](../../agents/product/__init__.py) | — |
| [agents/product/product_agent.py](../../agents/product/product_agent.py) | `product_stable_key()`、`filter_unseen_products()`、`get_query_embedding()`、`get_driver()`、`clean_ingredient_display()`、`product_search()`、`partner_product_search()`、`product_search_by_brands()`、`find_product_by_identity()`、`run()` |
| [agents/root/orchestrator.py](../../agents/root/orchestrator.py) | `ConversationState`、`ConversationState.add_turn()`、`ConversationState.reset()`、`RootAgentOrchestrator`、`RootAgentOrchestrator.refresh_profile_context()`、`RootAgentOrchestrator.get_welcome()`、`RootAgentOrchestrator.process()` |
| [agents/skin_tracking/bootstrap.py](../../agents/skin_tracking/bootstrap.py) | `initialize_skin_tracking()`、`get_skin_tracking_components()`、`shutdown_skin_tracking()`、`create_skin_tracking_router()` |
| [agents/skin_tracking/composition.py](../../agents/skin_tracking/composition.py) | `SkinTrackingConfigurationError`、`SkinTrackingSettings`、`SkinTrackingSettings.from_env_file()`、`OpenAICompatibleChatModel`、`OpenAICompatibleChatModel.chat()`、`SkinTrackingComponents`、`SkinTrackingComponents.health()`、`SkinTrackingComponents.close()`、`assemble_skin_tracking()`、`build_skin_tracking()`、`build_skin_tracking_from_env()` |
| [agents/skin_tracking/extraction.py](../../agents/skin_tracking/extraction.py) | `SkinExtractionError`、`SkinExtractionConfigurationError`、`SkinExtractionProviderError`、`StabilitySignal`、`ExtractedSkinRecord`、`SkinExtractionResult`、`ConcernSeverityLevel`、`SkinConcernAssessment`、`SeverityInterpretation`、`SkinExtractionProvider`、`SkinExtractionProvider.extract()`、`OpenAISkinExtractor`、`OpenAISkinExtractor.extract()`、`OpenAISkinExtractor.assess_concern()`、`OpenAISkinExtractor.interpret_severity()` |
| [agents/skin_tracking/fastapi_integration.py](../../agents/skin_tracking/fastapi_integration.py) | `resolve_skin_tracking_user_id()`、`install_skin_tracking()` |
| [agents/skin_tracking/http_api.py](../../agents/skin_tracking/http_api.py) | `ChatRequest`、`UpdateRecordRequest`、`create_router()` |
| [agents/skin_tracking/issue_semantics.py](../../agents/skin_tracking/issue_semantics.py) | `infer_explicit_issues()` |
| [agents/skin_tracking/location_semantics.py](../../agents/skin_tracking/location_semantics.py) | `RegionSpec`、`FaceLocation`、`FaceLocation.to_pending_dict()`、`LocationParse`、`LocationParse.recognized()`、`LocationParse.unresolved()`、`LocationParse.needs_laterality()`、`LocationParse.pending()`、`LocationParse.clarification()`、`extract_face_locations()`、`resolve_pending_location()`、`zones_from_action()`、`detail_location_labels()`、`merge_detail_zones()` |
| [agents/skin_tracking/observation_taxonomy.py](../../agents/skin_tracking/observation_taxonomy.py) | `ObservationTag`、`ObservationTag.kind()`、`ObservationTag.clinical_review_required()`、`load_catalog()`、`catalog_by_slug()`、`allowed_detail_zones()`、`validate_tag_slugs()`、`validate_detail_zones()`、`tag_label()`、`extract_observation_metadata()`、`catalog_seed_payload()` |
| [agents/skin_tracking/prompts.py](../../agents/skin_tracking/prompts.py) | — |
| [agents/skin_tracking/service.py](../../agents/skin_tracking/service.py) | `SkinTrackingService`、`SkinTrackingService.send()`、`SkinTrackingService.get_session()`、`SkinRecordService`、`SkinRecordService.list_records()`、`SkinRecordService.update_record()`、`SkinRecordService.delete_record()`、`SkinRecordService.current_report()`、`SkinRecordService.current_recommendations()`、`SkinRecordService.partner_recommendations()` |
| [agents/skin_tracking/session_store.py](../../agents/skin_tracking/session_store.py) | `SessionEntry`、`SkinSessionStore`、`SkinSessionStore.get()`、`SkinSessionStore.put()`、`SkinSessionStore.delete()` |
| [agents/skin_tracking/state.py](../../agents/skin_tracking/state.py) | `SkinSession`、`SkinSession.from_dict()`、`SkinSession.to_dict()` |
| [agents/skin_tracking/tracking_agent.py](../../agents/skin_tracking/tracking_agent.py) | `ChatModel`、`ChatModel.chat()`、`SkinRecordRepository`、`SkinRecordRepository.create()`、`SkinRecordRepository.query()`、`SkinRecordRepository.update()`、`SkinRecordRepository.delete()`、`SkinRecordRepository.check_eligibility()`、`SkinTrackingAgent`、`SkinTrackingAgent.handle()`、`configure()`、`reset_configuration()`、`run()` |
| [tools/__init__.py](../../tools/__init__.py) | — |
| [tools/a2a/product_knowledge_gate.py](../../tools/a2a/product_knowledge_gate.py) | `ProductKnowledgeGate`、`ProductKnowledgeGate.needs_knowledge_agent()` |
| [tools/a2a/productknowledge_orchestrator.py](../../tools/a2a/productknowledge_orchestrator.py) | `run()` |
| [tools/a2a/skin_product_bridge.py](../../tools/a2a/skin_product_bridge.py) | `get_skin_context()` |
| [tools/agent/__init__.py](../../tools/agent/__init__.py) | — |
| [tools/agent/clarification_tool.py](../../tools/agent/clarification_tool.py) | `QuickReply`、`ClarificationResult`、`get_clarification()`、`handle_clarification_reply()` |
| [tools/agent/copywriting_tool.py](../../tools/agent/copywriting_tool.py) | `get_driver()`、`get_regulation_claims()`、`generate_copy()` |
| [tools/agent/dialogue_router.py](../../tools/agent/dialogue_router.py) | `DialogueRoute`、`normalize_dialogue_action()`、`conversation_recall_reply()`、`classify_dialogue_route()` |
| [tools/agent/experience_parser.py](../../tools/agent/experience_parser.py) | `looks_like_experience()`、`parse_product_experience()` |
| [tools/agent/input_guard.py](../../tools/agent/input_guard.py) | `guard_input()` |
| [tools/agent/intent_parser.py](../../tools/agent/intent_parser.py) | `parse_intent()` |
| [tools/agent/product_turn_resolver.py](../../tools/agent/product_turn_resolver.py) | `ProductTurnResolution`、`resolve_product_turn()` |
| [tools/agent/response_composer.py](../../tools/agent/response_composer.py) | `ComposedReply`、`ResponseComposer`、`ResponseComposer.compose()` |
| [tools/agent/tracking/__init__.py](../../tools/agent/tracking/__init__.py) | — |
| [tools/agent/tracking/export_skin_context_tool.py](../../tools/agent/tracking/export_skin_context_tool.py) | `export_skin_context_tool()` |
| [tools/agent/tracking/report_note_display.py](../../tools/agent/tracking/report_note_display.py) | `build_report_display_notes()` |
| [tools/agent/tracking/skin_extract_tool.py](../../tools/agent/tracking/skin_extract_tool.py) | `DraftExtraction`、`merge_extraction()`、`merge_extracted_drafts()`、`extract_skin_drafts_with_metadata()`、`extract_skin_drafts_from_message()` |
| [tools/agent/tracking/skin_record_tool.py](../../tools/agent/tracking/skin_record_tool.py) | `normalize_record_metadata()`、`longest_recent_streak()`、`SkinRecordStore`、`SkinRecordStore.close()`、`SkinRecordStore.verify_connectivity()`、`SkinRecordStore.init_schema()`、`SkinRecordStore.seed_observation_catalog()`、`SkinRecordStore.create()`、`SkinRecordStore.query()`、`SkinRecordStore.update()`、`SkinRecordStore.delete()`、`SkinRecordStore.distinct_dates()`、`SkinRecordStore.check_eligibility()` |
| [tools/agent/tracking/skin_report_tool.py](../../tools/agent/tracking/skin_report_tool.py) | `generate_professional_summary()`、`generate_taide_summary()`、`build_report()`、`render_report_text()` |
| [tools/agent/tracking/skin_save_tool.py](../../tools/agent/tracking/skin_save_tool.py) | `save_skin_record()` |
| [tools/auth/auth_session.py](../../tools/auth/auth_session.py) | `AuthSessionError`、`InvalidSessionError`、`RecentAuthenticationRequiredError`、`create_session_token()`、`hash_session_token()`、`session_cookie_secure()`、`session_cookie_options()`、`AuthSessionService`、`AuthSessionService.create()`、`AuthSessionService.authenticate()`、`AuthSessionService.revoke()`、`AuthSessionService.revoke_all_for_user()`、`create_auth_session_service()` |
| [tools/auth/google_login.py](../../tools/auth/google_login.py) | `GoogleLoginConfigurationError`、`GoogleLoginError`、`create_google_state()`、`build_google_authorization_url()`、`exchange_google_code()`、`get_google_profile()`、`create_blink_user_id_from_google()` |
| [tools/auth/line_login.py](../../tools/auth/line_login.py) | `LineLoginConfigurationError`、`LineLoginError`、`create_line_state()`、`build_line_authorization_url()`、`exchange_line_code()`、`get_line_profile()`、`verify_line_id_token()`、`create_blink_user_id_from_line()` |
| [tools/auth/oauth_onboarding.py](../../tools/auth/oauth_onboarding.py) | `OnboardingTokenError`、`issue_onboarding_token()`、`verify_onboarding_token()`、`build_onboarding_url()`、`onboarding_cookie_secure()`、`onboarding_cookie_samesite()` |
| [tools/auth/password_login.py](../../tools/auth/password_login.py) | `PasswordAuthError`、`AccountNotFoundError`、`InvalidCredentialsError`、`LoginRateLimitedError`、`PasswordValidationError`、`PasswordAlreadySetError`、`PasswordNotSetError`、`UsernameValidationError`、`UsernameAlreadyExistsError`、`UsernameAlreadySetError`、`UsernameChangeCooldownError`、`LastLoginMethodError`、`EmailIdentityConflictError`、`OAuthIdentityAlreadyLinkedError`、`validate_username()`、`validate_password()`、`ensure_username_change_allowed()`、`ensure_oauth_unlink_allowed()`、`create_password_auth_service()` |
| [tools/auth/password_reset.py](../../tools/auth/password_reset.py) | `PasswordResetError`、`PasswordResetNotConfiguredError`、`VerifiedEmailRequiredError`、`PasswordResetRateLimitedError`、`InvalidPasswordResetCodeError`、`PasswordResetService`、`PasswordResetService.request_code()`、`PasswordResetService.consume_code()`、`create_password_reset_service()` |
| [tools/auth/password_reset_mailer.py](../../tools/auth/password_reset_mailer.py) | `IPv4SMTP`、`IPv4SMTPSSL`、`PasswordResetMailError`、`PasswordResetMailer`、`PasswordResetMailer.send_code()`、`RecordedResetMessage`、`RecordingPasswordResetMailer`、`RecordingPasswordResetMailer.send_code()`、`SmtpPasswordResetMailer`、`SmtpPasswordResetMailer.send_code()` |
| [tools/auth/postgres_auth_session.py](../../tools/auth/postgres_auth_session.py) | `PostgresAuthSessionService`、`PostgresAuthSessionService.create()`、`PostgresAuthSessionService.authenticate()`、`PostgresAuthSessionService.revoke()`、`PostgresAuthSessionService.revoke_all_for_user()` |
| [tools/auth/postgres_email_registration.py](../../tools/auth/postgres_email_registration.py) | `EmailRegistrationRequest`、`EmailRegistrationDeliveryError`、`PostgresEmailRegistrationService`、`PostgresEmailRegistrationService.request_code()`、`PostgresEmailRegistrationService.confirm_code()`、`create_postgres_email_registration_service()` |
| [tools/auth/postgres_password_login.py](../../tools/auth/postgres_password_login.py) | `PostgresPasswordAuthService`、`PostgresPasswordAuthService.is_username_available()`、`PostgresPasswordAuthService.get_user_account()`、`PostgresPasswordAuthService.ensure_oauth_user()`、`PostgresPasswordAuthService.link_oauth_identity()`、`PostgresPasswordAuthService.unlink_oauth_identity()`、`PostgresPasswordAuthService.claim_username()`、`PostgresPasswordAuthService.change_username()`、`PostgresPasswordAuthService.register()`、`PostgresPasswordAuthService.login()`、`PostgresPasswordAuthService.set_initial_password()`、`PostgresPasswordAuthService.change_password()`、`PostgresPasswordAuthService.verify_current_password()`、`PostgresPasswordAuthService.reset_password()` |
| [tools/auth/postgres_password_recovery.py](../../tools/auth/postgres_password_recovery.py) | `PasswordRecoveryRequest`、`PasswordRecoveryDeliveryError`、`PostgresPasswordRecoveryService`、`PostgresPasswordRecoveryService.request_code()`、`PostgresPasswordRecoveryService.confirm_code()`、`create_postgres_password_recovery_service()` |
| [tools/data/__init__.py](../../tools/data/__init__.py) | — |
| [tools/data/crawl_product_brief.py](../../tools/data/crawl_product_brief.py) | — |
| [tools/data/cyberbiz_client.py](../../tools/data/cyberbiz_client.py) | `CyberbizClient`、`CyberbizClient.get_products()`、`CyberbizClient.get_product()` |
| [tools/getzep/conversation_memory_service.py](../../tools/getzep/conversation_memory_service.py) | `ConversationMemoryAdapterProtocol`、`ConversationMemoryAdapterProtocol.to_summary()`、`ConversationMemoryAdapterProtocol.get_context_block()`、`ConversationMemoryAdapterProtocol.add_user_message()`、`ConversationMemoryAdapterProtocol.add_assistant_message()`、`ConversationMemoryContext`、`ConversationMemoryService`、`ConversationMemoryService.build_prompt()`、`ConversationMemoryService.begin_turn()`、`ConversationMemoryService.finish_turn()`、`ConversationMemoryService.finish_error_turn()` |
| [tools/getzep/conversation_title_service.py](../../tools/getzep/conversation_title_service.py) | `ConversationTitleService`、`ConversationTitleService.maybe_title_conversation()` |
| [tools/getzep/test_zep_memory.py](../../tools/getzep/test_zep_memory.py) | `test_zep_ingest_sdk()` |
| [tools/getzep/test_zep_memory_adapter.py](../../tools/getzep/test_zep_memory_adapter.py) | `run_smoke_test()` |
| [tools/getzep/zep_connection.py](../../tools/getzep/zep_connection.py) | `get_zep_client()` |
| [tools/getzep/zep_memory_adapter.py](../../tools/getzep/zep_memory_adapter.py) | `ConversationStorageError`、`ZepMemoryAdapter`、`ZepMemoryAdapter.get()`、`ZepMemoryAdapter.set()`、`ZepMemoryAdapter.update_from_intent()`、`ZepMemoryAdapter.save()`、`ZepMemoryAdapter.to_summary()`、`ZepMemoryAdapter.record_product_experience()`、`ZepMemoryAdapter.list_conversations()`、`ZepMemoryAdapter.list_conversations_page()`、`ZepMemoryAdapter.count_conversations()`、`ZepMemoryAdapter.rename_conversation()`、`ZepMemoryAdapter.delete_conversation()`、`ZepMemoryAdapter.touch_conversation()`、`ZepMemoryAdapter.add_user_message()`、`ZepMemoryAdapter.add_assistant_message()`、`ZepMemoryAdapter.add_turn_to_zep()`、`ZepMemoryAdapter.get_context_block()`、`ZepMemoryAdapter.get_history()`、`ZepMemoryAdapter.clear_thread()` |
| [tools/search/__init__.py](../../tools/search/__init__.py) | — |
| [tools/search/graph_search.py](../../tools/search/graph_search.py) | `get_driver()`、`graph_search()`、`format_graph_result()` |
| [tools/search/ingredient_alias_matcher.py](../../tools/search/ingredient_alias_matcher.py) | `IngredientAliasMatcher`、`IngredientAliasMatcher.match()`、`match_single_ingredient()` |
| [tools/search/ingredient_extractor.py](../../tools/search/ingredient_extractor.py) | `TerraIngredientExtractor`、`TerraIngredientExtractor.extract_ingredient()` |
| [tools/search/ingredient_tool.py](../../tools/search/ingredient_tool.py) | `IngredientLookupTool`、`IngredientLookupTool.get_node_data()` |
| [tools/search/knowledge_intent.py](../../tools/search/knowledge_intent.py) | `KnowledgeIntentParser`、`KnowledgeIntentParser.get_ordered_collections()` |
| [tools/search/official_source_search.py](../../tools/search/official_source_search.py) | — |
| [tools/search/product_web_search.py](../../tools/search/product_web_search.py) | `infer_product_detail_fields()`、`build_product_evidence_packet()`、`is_trending_product_query()`、`should_search_named_product()`、`search_named_product()` |
| [tools/search/risk_rule_tool.py](../../tools/search/risk_rule_tool.py) | `RiskRuleTool`、`RiskRuleTool.check_ingredient_risk()` |
| [tools/search/skinconcern_tool.py](../../tools/search/skinconcern_tool.py) | `SkinConcernTool`、`SkinConcernTool.search_concern()` |
| [tools/search/test_multiturn_product_knowledge.py](../../tools/search/test_multiturn_product_knowledge.py) | `run_multiturn_test()` |
| [tools/search/test_product_knowledge_orchestrator.py](../../tools/search/test_product_knowledge_orchestrator.py) | `run_test_suite()` |
| [tools/tests/__init__.py](../../tools/tests/__init__.py) | — |
| [tools/tests/check_fda.py](../../tools/tests/check_fda.py) | — |
| [tools/tests/check_law.py](../../tools/tests/check_law.py) | — |
| [tools/tests/check_pdf.py](../../tools/tests/check_pdf.py) | — |
| [tools/tests/test_intent.py](../../tools/tests/test_intent.py) | `test_router()` |
| [tools/tests/test_knowledge_agent.py](../../tools/tests/test_knowledge_agent.py) | `print_dashboard()`、`run_knowledge_agent_test_suite()` |
| [tools/tests/test_knowledge_intent.py](../../tools/tests/test_knowledge_intent.py) | `run_intent_routing_test()` |
| [tools/user/behavior_analysis_tool.py](../../tools/user/behavior_analysis_tool.py) | `safe_list()`、`unique_list()`、`safe_float()`、`safe_non_negative_float()`、`calculate_rate()`、`should_analyze_event()`、`get_event_weight()`、`get_feedback_reason()`、`add_quiz_signals()`、`analyze_behavior()` |
| [tools/user/customer_type_profiling_tool.py](../../tools/user/customer_type_profiling_tool.py) | `clamp_score()`、`normalize_count()`、`has_price_preference()`、`calculate_confidence()`、`calculate_customer_scores()`、`build_supporting_signals()`、`profile_customer_type()` |
| [tools/user/preference_profiling_tool.py](../../tools/user/preference_profiling_tool.py) | `model_to_dict()`、`normalize_list()`、`normalize_ranking_weights()`、`parse_taide_json()`、`calculate_profile_confidence()`、`validate_preference_profile()`、`build_fallback_profile()`、`generate_preference_profile()` |
| [tools/user/profile_context_bridge.py](../../tools/user/profile_context_bridge.py) | `ProfileRepositoryProtocol`、`ProfileRepositoryProtocol.get_profile()`、`ProfileRepositoryProtocol.save_profile()`、`ProfileSyncResult`、`ProfileSyncResult.changed()`、`normalize_skin_type()`、`skin_type_label()`、`ProfileContextBridge`、`ProfileContextBridge.normalize_profile()`、`ProfileContextBridge.load_profile()`、`ProfileContextBridge.apply_to_memory()`、`ProfileContextBridge.refresh()`、`ProfileContextBridge.build_prompt_context()`、`ProfileContextBridge.sync_explicit_facts()`、`ProfileContextBridge.answer_profile_question()` |
| [tools/user/quiz_analysis_tool.py](../../tools/user/quiz_analysis_tool.py) | `get_quiz_questions()`、`get_question_lookup()`、`validate_selected_answers()`、`calculate_quiz_scores()`、`calculate_quiz_confidence()`、`analyze_quiz_result()`、`build_quiz_behavior_event()`、`build_quiz_result_document()`、`record_quiz_result()`、`get_latest_quiz_result()` |
| [tools/user/user_analysis_context_bridge.py](../../tools/user/user_analysis_context_bridge.py) | `UserAnalysisContextBridge`、`UserAnalysisContextBridge.enabled()`、`UserAnalysisContextBridge.load()`、`UserAnalysisContextBridge.persist_snapshot()`、`UserAnalysisContextBridge.refresh()`、`UserAnalysisContextBridge.record_intent()`、`UserAnalysisContextBridge.record_rank_feedback()`、`UserAnalysisContextBridge.build_prompt_context()` |
| [schemas/__init__.py](../../schemas/__init__.py) | — |
| [schemas/intent.py](../../schemas/intent.py) | `IntentType`、`SkinType`、`ProductCategory`、`SkinConcern`、`TexturePreference`、`IntentParseResult`、`calculate_ambiguity_score()`、`calculate_routing_confidence()`、`calculate_task_completeness()` |
| [schemas/tracking_schema.py](../../schemas/tracking_schema.py) | `Issue`、`Zone`、`TrackIntent`、`RecordStatus`、`StabilitySource`、`RecordDraft`、`RecordDraft.missing_slots()`、`ZoneStats`、`TagStats`、`SkinReport`、`ExportSkinContextInput` |
| [schemas/user_analysis.py](../../schemas/user_analysis.py) | `PreferredPriceRange`、`BehaviorSummary`、`CustomerTypeProfile`、`PreferenceProfile` |
| [database/postgres/__init__.py](../../database/postgres/__init__.py) | — |
| [database/postgres/connection.py](../../database/postgres/connection.py) | `PostgresConfigurationError`、`postgres_connection()`、`check_postgres_connection()`、`postgres_jsonb()` |
| [database/postgres/import_taiwan_lexicon.py](../../database/postgres/import_taiwan_lexicon.py) | `normalize_term()`、`load_dataset()`、`to_row()`、`main()` |
| [database/postgres/repositories/__init__.py](../../database/postgres/repositories/__init__.py) | — |
| [database/postgres/repositories/checkin.py](../../database/postgres/repositories/checkin.py) | `PostgresDailyCheckinCollection`、`PostgresDailyCheckinCollection.find()`、`PostgresDailyCheckinCollection.find_one()`、`PostgresDailyCheckinCollection.insert_one()` |
| [database/postgres/repositories/conversation.py](../../database/postgres/repositories/conversation.py) | `PostgresConversationRepository`、`PostgresConversationRepository.thread_id()`、`PostgresConversationRepository.ensure()`、`PostgresConversationRepository.delete()` |
| [database/postgres/repositories/conversation_message.py](../../database/postgres/repositories/conversation_message.py) | `PostgresConversationMessageRepository`、`PostgresConversationMessageRepository.append()`、`PostgresConversationMessageRepository.history()`、`PostgresConversationMessageRepository.count()` |
| [database/postgres/repositories/daily_content.py](../../database/postgres/repositories/daily_content.py) | `PostgresDailyContentRepository`、`PostgresDailyContentRepository.get_daily_pair()` |
| [database/postgres/repositories/email_registration.py](../../database/postgres/repositories/email_registration.py) | `EmailAlreadyRegisteredError`、`PostgresEmailRegistrationRepository`、`PostgresEmailRegistrationRepository.issue()`、`PostgresEmailRegistrationRepository.consume()`、`PostgresEmailRegistrationRepository.invalidate()` |
| [database/postgres/repositories/identity.py](../../database/postgres/repositories/identity.py) | `PostgresIdentityRepository`、`PostgresIdentityRepository.get_by_user_id()`、`PostgresIdentityRepository.get_by_email()`、`PostgresIdentityRepository.is_username_available()` |
| [database/postgres/repositories/oauth_identity.py](../../database/postgres/repositories/oauth_identity.py) | `PostgresOAuthIdentityRepository`、`PostgresOAuthIdentityRepository.resolve_login()` |
| [database/postgres/repositories/password_auth.py](../../database/postgres/repositories/password_auth.py) | `normalize_username()`、`validate_new_password()`、`normalize_email()`、`PostgresPasswordAuthRepository`、`PostgresPasswordAuthRepository.register()`、`PostgresPasswordAuthRepository.authenticate()`、`PostgresPasswordAuthRepository.set_initial_password()`、`PostgresPasswordAuthRepository.change_password()` |
| [database/postgres/repositories/password_reset.py](../../database/postgres/repositories/password_reset.py) | `PostgresPasswordResetRepository`、`PostgresPasswordResetRepository.issue()`、`PostgresPasswordResetRepository.consume()`、`PostgresPasswordResetRepository.invalidate()` |
| [database/postgres/repositories/profile.py](../../database/postgres/repositories/profile.py) | `ProfileNotFoundError`、`ProfileEmailMismatchError`、`PostgresProfileRepository`、`PostgresProfileRepository.save_profile()`、`PostgresProfileRepository.get_profile()`、`PostgresProfileRepository.update_skin_profile()`、`PostgresProfileRepository.update_customer_type()` |
| [database/postgres/repositories/quiz.py](../../database/postgres/repositories/quiz.py) | `PostgresQuizRepository`、`PostgresQuizRepository.record()`、`PostgresQuizRepository.latest()` |
| [database/postgres/repositories/recommendation_preferences.py](../../database/postgres/repositories/recommendation_preferences.py) | `RecommendationPreferenceUserNotFound`、`RecommendationPreferenceConflict`、`RecommendationPreferenceRepository`、`RecommendationPreferenceRepository.get()`、`RecommendationPreferenceRepository.patch()`、`RecommendationPreferenceRepository.reset()` |
| [database/postgres/repositories/skin_record.py](../../database/postgres/repositories/skin_record.py) | `PostgresSkinRecordStore`、`PostgresSkinRecordStore.close()`、`PostgresSkinRecordStore.verify_connectivity()`、`PostgresSkinRecordStore.init_schema()`、`PostgresSkinRecordStore.create()`、`PostgresSkinRecordStore.query()`、`PostgresSkinRecordStore.update()`、`PostgresSkinRecordStore.delete()`、`PostgresSkinRecordStore.distinct_dates()`、`PostgresSkinRecordStore.check_eligibility()` |

## Next.js 伺服器入口

| Source | Exported methods |
|---|---|
| [frontend/app/api/runtime/route.ts](../../../frontend/app/api/runtime/route.ts) | GET |
| [frontend/app/api/skin-photo/route.ts](../../../frontend/app/api/skin-photo/route.ts) | GET, POST, OPTIONS |
| [frontend/app/api/weather/route.ts](../../../frontend/app/api/weather/route.ts) | GET |
| [frontend/app/member-auth/[...path]/route.ts](../../../frontend/app/member-auth/[...path]/route.ts) | GET, POST, PATCH, DELETE |
