import unittest

from ai_researcher import _parse_llm_json_response


class LlmJsonResponseTests(unittest.TestCase):
    def test_accepts_unescaped_newlines_inside_string_values(self):
        response = '{"script":"첫 문장\n둘째 문장","title":"테스트"}'

        parsed = _parse_llm_json_response(response, "Gemini")

        self.assertEqual(parsed["script"], "첫 문장\n둘째 문장")
        self.assertEqual(parsed["title"], "테스트")

    def test_rejects_non_object_response(self):
        with self.assertRaisesRegex(ValueError, "JSON 객체"):
            _parse_llm_json_response('["not", "an", "object"]', "Gemini")


if __name__ == "__main__":
    unittest.main()
