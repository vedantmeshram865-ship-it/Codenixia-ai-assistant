"""Run with:  python -m unittest discover -s tests -v   (or pytest)"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import automation, database as db, knowledge, llm


class TempEnv(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        tmp = Path(self.tmp.name)
        patches = [
            mock.patch.object(db, "DB_PATH", tmp / "t.db"),
            mock.patch.object(db, "DATA_DIR", tmp),
            mock.patch.object(automation, "CSV_LOG_PATH", tmp / "leads.csv"),
            mock.patch.object(automation, "DATA_DIR", tmp),
            mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "OPENAI_API_KEY": "", "SMTP_HOST": "",
                                          "SMTP_USER": "", "SMTP_PASSWORD": "", "ADMIN_EMAIL": ""}),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        db.init_db()


class TestValidation(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(automation.validate_lead("Asha Patil", "asha@example.com", "+91 98765 43210"), [])

    def test_invalid(self):
        errs = automation.validate_lead("A", "bad-email", "12")
        self.assertEqual(len(errs), 3)

    def test_phone_optional(self):
        self.assertEqual(automation.validate_lead("Asha", "a@b.co", ""), [])


class TestScoring(unittest.TestCase):
    def test_hot(self):
        s, c = automation.score_lead({"phone": "9876543210", "interest": "Custom AI Chatbot",
                                      "message": "I want to enroll and join the demo asap", "source": "chatbot"})
        self.assertEqual(c, "Hot")
        self.assertLessEqual(s, 100)

    def test_cold(self):
        s, c = automation.score_lead({"phone": "", "interest": "Just exploring", "message": ""})
        self.assertEqual(c, "Cold")


class TestKnowledge(unittest.TestCase):
    def test_retrieve(self):
        self.assertEqual(knowledge.retrieve("tell me about the internship")[0]["title"].split()[0], "AI")

    def test_intent(self):
        self.assertTrue(knowledge.detect_lead_intent("How do I enroll?"))
        self.assertFalse(knowledge.detect_lead_intent("What is Python?"))

    def test_fallback_unknown(self):
        self.assertIn("not sure", knowledge.fallback_answer("zzzz qqqq"))


class TestLLM(TempEnv):
    def test_no_key_falls_back(self):
        text, provider = llm.chat_reply("What courses do you offer?", [])
        self.assertEqual(provider, "knowledge-base")
        self.assertTrue(text)

    def test_gemini_success_and_model_fallback(self):
        ok = mock.Mock(status_code=200)
        ok.raise_for_status = lambda: None
        ok.json.return_value = {"candidates": [{"content": {"parts": [{"text": "Hello from Gemini"}]}}]}
        missing = mock.Mock(status_code=404)
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}), \
             mock.patch("src.llm.requests.post", side_effect=[missing, ok]) as post:
            text, provider = llm.chat_reply("hi", [{"role": "assistant", "content": "greeting"}])
        self.assertEqual((text, provider), ("Hello from Gemini", "gemini"))
        self.assertEqual(post.call_count, 2)
        # leading assistant turn must be dropped
        sent = post.call_args.kwargs["json"]["contents"]
        self.assertEqual(sent[0]["role"], "user")

    def test_gemini_error_falls_back(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}), \
             mock.patch("src.llm.requests.post", side_effect=Exception("boom")):
            text, provider = llm.chat_reply("fees?", [])
        self.assertIn("knowledge-base", provider)
        self.assertTrue(text)

    def test_openai_success(self):
        ok = mock.Mock(status_code=200)
        ok.raise_for_status = lambda: None
        ok.json.return_value = {"choices": [{"message": {"content": "Hi from OpenAI"}}]}
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "k"}), mock.patch("src.llm.requests.post", return_value=ok):
            self.assertEqual(llm.chat_reply("hi", []), ("Hi from OpenAI", "openai"))


class TestWorkflow(TempEnv):
    def lead(self):
        return {"name": "Asha Patil", "email": "asha@example.com", "phone": "9876543210",
                "interest": "AI / LLM / Automation Internship", "message": "I want to enroll", "source": "form"}

    def test_full_workflow_no_smtp(self):
        res = automation.process_new_lead(self.lead())
        self.assertGreater(res["lead_id"], 0)
        statuses = {s: st for s, st, _ in res["steps"]}
        self.assertEqual(statuses["Save lead to SQLite"], "success")
        self.assertEqual(statuses["Append to CSV log"], "success")
        self.assertEqual(statuses["Email notifications"], "skipped")
        self.assertEqual(len(db.get_leads()), 1)
        self.assertTrue(automation.CSV_LOG_PATH.exists())
        self.assertGreaterEqual(len(db.get_automation_logs()), 4)
        self.assertIn("Asha", db.get_leads().iloc[0]["auto_reply"])

    def test_workflow_with_smtp(self):
        env = {"SMTP_HOST": "h", "SMTP_USER": "u@x.com", "SMTP_PASSWORD": "p", "ADMIN_EMAIL": "admin@x.com"}
        with mock.patch.dict(os.environ, env), mock.patch("src.automation.send_email") as send:
            res = automation.process_new_lead(self.lead())
        self.assertEqual(send.call_count, 2)
        self.assertTrue(all(st == "success" for _, st, _ in res["steps"]))

    def test_smtp_failure_does_not_crash(self):
        env = {"SMTP_HOST": "h", "SMTP_USER": "u@x.com", "SMTP_PASSWORD": "p", "ADMIN_EMAIL": "admin@x.com"}
        with mock.patch.dict(os.environ, env), mock.patch("src.automation.send_email", side_effect=OSError("down")):
            res = automation.process_new_lead(self.lead())
        self.assertIn("failed", [st for _, st, _ in res["steps"]])
        self.assertEqual(len(db.get_leads()), 1)

    def test_status_update_chat_and_stats(self):
        res = automation.process_new_lead(self.lead())
        db.update_lead_fields(res["lead_id"], status="Contacted")
        self.assertEqual(db.get_leads().iloc[0]["status"], "Contacted")
        db.add_chat_log("s1", "q", "a", "knowledge-base", True)
        stats = db.get_stats()
        self.assertEqual(stats["total_leads"], 1)
        self.assertEqual(stats["chat_lead_intents"], 1)
        self.assertTrue(db.email_exists("ASHA@example.com"))


if __name__ == "__main__":
    unittest.main()
