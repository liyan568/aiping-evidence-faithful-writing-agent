import json
import unittest
from unittest.mock import patch

from core import (
    build_user_prompt,
    call_editor_model,
    extract_json_object,
    mechanical_checks,
    parse_model_output,
    run_editor,
)


class CoreTests(unittest.TestCase):
    def test_extract_json_from_code_fence(self):
        text = chr(96) * 3 + "json\n{\"status\":\"ok\",\"revised_text\":\"示例\"}\n" + chr(96) * 3
        obj, err = extract_json_object(text)
        self.assertEqual(err, "")
        self.assertEqual(obj["status"], "ok")

    def test_parse_valid_and_normalize(self):
        raw = json.dumps(
            {
                "status": "ok",
                "revised_text": "A 组为 1.24 g/L（95% CI 1.05–1.43）。",
                "summary": "删除了空泛防御。",
                "changes": ["压缩堆叠 hedge"],
                "preserved_boundaries": "保留设计边界",
                "uncertainties": [],
                "checklist": {"facts_preserved": True},
            },
            ensure_ascii=False,
        )
        result = parse_model_output(raw)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["changes"][0]["summary"], "压缩堆叠 hedge")
        self.assertEqual(result["preserved_boundaries"][0]["text"], "保留设计边界")

    def test_parse_invalid_fallback(self):
        result = parse_model_output("模型返回了一段非 JSON 文本")
        self.assertEqual(result["status"], "partial")
        self.assertIn("非 JSON", result["revised_text"])
        self.assertTrue(result["uncertainties"])

    def test_mechanical_checks(self):
        evidence = "A组 1.24 g/L，95% CI 1.05–1.43；B组 0.91 g/L；P=0.008；P=0.21。锁定：放大验证为非随机设计。"
        original = "A组 1.24 g/L，95% CI 1.05–1.43；B组 0.91 g/L；P=0.008；P=0.21。放大验证为非随机设计。"
        revised = "A组为 1.24 g/L（95% CI 1.05–1.43），B组为 0.91 g/L；P=0.008；P=0.21。放大验证为非随机设计。"
        checks = mechanical_checks(evidence, original, revised, locked_text="放大验证为非随机设计。")
        self.assertTrue(checks["numeric_ok"])
        self.assertTrue(checks["locked_ok"])

    def test_mechanical_checks_detects_missing_and_new(self):
        checks = mechanical_checks("证据有 0.21", "原稿有 0.21 和 95%", "修订后为 0.99", locked_text="")
        self.assertIn("0.21", checks["missing_numbers"])
        self.assertIn("0.99", checks["new_numbers"])
        self.assertIn("95%", checks["missing_numbers"])

    def test_missing_inputs(self):
        result = run_editor("", "正文", completion_fn=lambda s, u: "{}")
        self.assertEqual(result["status"], "needs_input")
        self.assertIn("needs_input", result["status"])

    def test_call_editor_model_with_mock_response(self):
        class FakeResponse:
            status_code = 200
            text = ""

            def json(self):
                return {"choices": [{"message": {"content": "{\"status\":\"ok\",\"revised_text\":\"正文\"}"}}]}

        with patch("core.requests.post", return_value=FakeResponse()) as mocked:
            text = call_editor_model(
                api_key="test-key",
                model="DeepSeek-V3.2",
                system_prompt="sys",
                user_prompt="user",
                base_url="https://aiping.cn/api/v1",
                timeout=10,
                max_tokens=1000,
            )
        self.assertIn("revised_text", text)
        args, kwargs = mocked.call_args
        self.assertEqual(args[0], "https://aiping.cn/api/v1/chat/completions")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-key")
        self.assertEqual(kwargs["json"]["model"], "DeepSeek-V3.2")
        self.assertEqual(kwargs["json"]["messages"][0]["role"], "system")

    def test_run_editor_with_stub(self):
        evidence = "A组 1.24 g/L；B组 0.91 g/L。放大验证为非随机设计。"
        manuscript = "A组 1.24 g/L，B组 0.91 g/L。放大验证为非随机设计。"
        stub_payload = {
            "status": "ok",
            "revised_text": "A组为 1.24 g/L，B组为 0.91 g/L。放大验证为非随机设计。",
            "summary": "测试通过。",
            "changes": [],
            "preserved_boundaries": [{"boundary_type": "B1", "text": "放大验证为非随机设计。", "why_preserved": "设计边界"}],
            "uncertainties": [],
            "checklist": {"facts_preserved": True, "numbers_preserved": True},
        }
        called = {}

        def fake_completion(system, user):
            called["system"] = system
            called["user"] = user
            return json.dumps(stub_payload, ensure_ascii=False)

        result = run_editor(
            evidence=evidence,
            manuscript=manuscript,
            scope="保持中文",
            locked_text="放大验证为非随机设计。",
            system_prompt="sys",
            completion_fn=fake_completion,
        )
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["mechanical_checks"]["numeric_ok"])
        self.assertTrue(result["mechanical_checks"]["locked_ok"])
        self.assertIn("evidence_record", called["user"])
        self.assertIn("manuscript", called["user"])


if __name__ == "__main__":
    unittest.main()
