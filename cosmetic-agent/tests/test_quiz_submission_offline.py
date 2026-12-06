"""Actual route/service/repository with transactional SQL doubles; no database."""
import copy
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from app.api.routes.quiz import create_quiz_router
from database.postgres.repositories import quiz as repository
from database.postgres.repositories.profile import postgres_profile_repository
from database.postgres.repositories import profile as profile_repository
from tools.user.quiz_analysis_tool import QUIZ_QUESTIONS, record_quiz_result


class QuizSubmissionTests(unittest.TestCase):
    def setUp(self):
        self.rows, self.answers, self.events = {}, [], []
        self.profiles = {}
        self.fail_profile = False
        self.fail_answer = self.lose_ack = False
        self.owner, self.key = str(uuid4()), str(uuid4())
        self.payload = dict(user_id=self.owner, request_id=self.key, selected_answers={
            q["question_id"]: q["answers"][0]["answer_id"] for q in QUIZ_QUESTIONS})
        self.guest = False
        for name, value in (("postgres_connection", self.transaction), ("postgres_jsonb", lambda v: v)):
            mock = patch.object(repository, name, value)
            mock.start()
            self.addCleanup(mock.stop)
        mirror = patch.object(postgres_profile_repository, "update_customer_type", return_value={})
        self.mirror = mirror.start()
        self.addCleanup(mirror.stop)
        def auth(_):
            if self.guest:
                raise HTTPException(401)
            return {"user_id": self.owner}
        app = FastAPI()
        app.include_router(create_quiz_router(require_auth_session=auth,
            get_questions=lambda: QUIZ_QUESTIONS, record_result=record_quiz_result,
            get_latest_result=lambda **_: None))
        self.client = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)

    @contextmanager
    def transaction(self):
        before = copy.deepcopy((self.rows, self.answers, self.events, self.profiles))
        try:
            yield self
        except BaseException:
            self.rows, self.answers, self.events, self.profiles = before
            raise
        if self.lose_ack:
            self.lose_ack = False
            raise TimeoutError("commit response lost")

    def execute(self, sql, args):
        if "INSERT INTO quiz_attempts" in sql:
            self.assertIn("ON CONFLICT (id) DO NOTHING", sql)
            key, owner, version, data = args
            inserted = key not in self.rows
            if inserted:
                self.rows[key] = {"owner": owner, "result_data": copy.deepcopy(data)}
            return SimpleNamespace(fetchone=lambda: {"id": key} if inserted else None)
        if "SELECT result_data FROM quiz_attempts" in sql:
            key, owner = args
            row = self.rows.get(key)
            return SimpleNamespace(fetchone=lambda: row if row and row["owner"] == owner else None)
        if "INSERT INTO quiz_answers" in sql:
            if self.fail_answer:
                raise RuntimeError("answer failed")
            self.answers.append(args)
            return None
        if "INSERT INTO audit_events" in sql:
            self.events.append(args)
            return None
        if "FROM users" in sql:
            return SimpleNamespace(fetchone=lambda: {"exists": 1})
        if "INSERT INTO user_profiles" in sql:
            if self.fail_profile:
                raise RuntimeError("profile failed")
            owner, patch_data = args
            self.profiles.setdefault(owner, {}).update(patch_data)
            return None
        raise AssertionError("Unexpected SQL")

    def post(self, **changes):
        return self.client.post("/api/quiz/submit", json={**self.payload, **changes})

    def test_same_submission_returns_original_result_answers_and_event(self):
        first, second = self.post(), self.post()
        self.assertEqual((first.status_code, second.status_code), (200, 200))
        for field in ("quiz_result_id", "event_id", "primary_type", "scores", "request_id"):
            self.assertEqual(first.json()[field], second.json()[field])
        self.assertTrue(second.json()["replayed"])
        self.assertNotIn("_submission", second.json())
        self.assertEqual((len(self.rows), len(self.answers), len(self.events)), (1, len(QUIZ_QUESTIONS), 1))
        self.assertEqual(self.mirror.call_count, 1)

    def test_lost_commit_ack_then_manual_retry_does_not_insert_again(self):
        self.lose_ack = True
        self.assertEqual(self.post().status_code, 500)
        result = self.post()
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json()["replayed"])
        self.assertEqual((len(self.rows), len(self.events)), (1, 1))

    def test_failed_answer_rolls_back_whole_attempt_before_retry(self):
        self.fail_answer = True
        self.assertEqual(self.post().status_code, 500)
        self.assertEqual((len(self.rows), len(self.answers), len(self.events)), (0, 0, 0))
        self.fail_answer = False
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(len(self.events), 1)

    def test_different_answers_with_same_key_are_conflict(self):
        self.assertEqual(self.post().status_code, 200)
        changed = dict(self.payload["selected_answers"])
        changed[QUIZ_QUESTIONS[0]["question_id"]] = QUIZ_QUESTIONS[0]["answers"][1]["answer_id"]
        self.assertEqual(self.post(selected_answers=changed).status_code, 409)
        self.assertEqual(self.post(session_id="different").status_code, 409)
        self.assertEqual(len(self.rows), 1)

    def test_reordered_answers_replay_but_new_attempt_and_other_owner_are_distinct(self):
        first = self.post().json()["quiz_result_id"]
        reordered = dict(reversed(list(self.payload["selected_answers"].items())))
        self.assertEqual(self.post(selected_answers=reordered).json()["quiz_result_id"], first)
        self.assertNotEqual(self.post(request_id=str(uuid4())).json()["quiz_result_id"], first)
        self.owner = str(uuid4())
        self.assertNotEqual(self.post(user_id=self.owner).json()["quiz_result_id"], first)
        self.assertEqual(len(self.rows), 3)

    def test_bad_request_key_and_switched_account_do_not_write(self):
        self.assertEqual(self.post(request_id="bad").status_code, 422)
        self.assertEqual(self.post(user_id=str(uuid4())).status_code, 403)
        self.assertEqual(len(self.rows), 0)

    def test_unkeyed_clients_keep_existing_behavior(self):
        first, second = self.post(request_id=None), self.post(request_id=None)
        self.assertEqual((first.status_code, second.status_code), (200, 200))
        self.assertNotEqual(first.json()["quiz_result_id"], second.json()["quiz_result_id"])

    def test_guest_result_stays_session_only_without_sql_or_profile(self):
        self.guest = True
        response = self.post(user_id="guest-" + str(uuid4()))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["persisted"])
        self.assertEqual(len(self.rows), 0)
        self.mirror.assert_not_called()

    def test_replay_of_old_attempt_does_not_overwrite_newer_profile(self):
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(self.post(request_id=str(uuid4())).status_code, 200)
        self.mirror.reset_mock()
        self.assertEqual(self.post().status_code, 200)
        self.mirror.assert_not_called()

    def use_real_profile_writer(self):
        self.mirror.side_effect = lambda **kwargs: profile_repository.PostgresProfileRepository.update_customer_type(
            postgres_profile_repository, **kwargs)
        jsonb = patch.object(profile_repository, "postgres_jsonb", lambda value: value)
        jsonb.start()
        self.addCleanup(jsonb.stop)
        extra_connection = patch.object(profile_repository, "postgres_connection", side_effect=AssertionError("second connection forbidden"))
        extra_connection.start()
        self.addCleanup(extra_connection.stop)

    def test_atomic_profile_failure_rolls_back_attempt_answers_and_event(self):
        self.use_real_profile_writer()
        self.fail_profile = True
        self.assertEqual(self.post().status_code, 500)
        self.assertEqual((len(self.rows), len(self.answers), len(self.events), len(self.profiles)), (0, 0, 0, 0))
        self.fail_profile = False
        result = self.post()
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json()["profile_synced"])
        self.assertEqual(next(iter(self.profiles.values()))["customerType"], result.json()["primary_type"])
        self.assertEqual(len(self.events), 1)

    def test_atomic_profile_survives_lost_ack_without_a_second_connection(self):
        self.use_real_profile_writer()
        self.lose_ack = True
        self.assertEqual(self.post().status_code, 500)
        result = self.post()
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json()["replayed"])
        self.assertEqual(next(iter(self.profiles.values()))["customerType"], result.json()["primary_type"])
        self.assertEqual(self.mirror.call_count, 1)

    def test_atomic_profile_old_replay_preserves_later_personality(self):
        self.use_real_profile_writer()
        self.assertEqual(self.post().status_code, 200)
        changed = {q["question_id"]: q["answers"][-1]["answer_id"] for q in QUIZ_QUESTIONS}
        latest = self.post(request_id=str(uuid4()), selected_answers=changed)
        self.assertEqual(latest.status_code, 200)
        expected = copy.deepcopy(self.profiles)
        self.assertTrue(self.post().json()["replayed"])
        self.assertEqual(self.profiles, expected)
        self.assertEqual(self.mirror.call_count, 2)


if __name__ == "__main__":
    unittest.main()
