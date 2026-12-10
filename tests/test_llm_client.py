import json
import socket
import unittest
from urllib.error import HTTPError
from io import BytesIO

from src.llm_client import LLMAPIError, LLMClient, LLMTimeoutError


def api_response(content):
    return json.dumps({"choices": [{"message": {"content": content}}]}).encode()


class LLMClientTest(unittest.TestCase):
    def client(self, transport):
        return LLMClient(model="test-model", base_url="https://llm.example/v1",
                         api_key="test-secret", timeout=3, transport=transport)

    def test_decodes_json_and_sends_configured_messages(self):
        seen = []

        def transport(request, timeout):
            seen.append((request, timeout))
            return api_response('{"verdict":"warranted"}')

        result = self.client(transport).complete_json(system_prompt="rules", user_prompt="claim")
        self.assertEqual(result, {"verdict": "warranted"})
        request, timeout = seen[0]
        self.assertEqual(timeout, 3)
        self.assertEqual(request.get_header("Authorization"), "Bearer test-secret")
        self.assertEqual(json.loads(request.data)["messages"][1]["content"], "claim")

    def test_keeps_timeout_api_and_model_json_errors_distinct(self):
        with self.assertRaises(LLMTimeoutError):
            self.client(lambda request, timeout: (_ for _ in ()).throw(socket.timeout())).complete_json(
                system_prompt="s", user_prompt="u")

        def forbidden(request, timeout):
            raise HTTPError(request.full_url, 401, "unauthorized", {}, BytesIO(b"secret body"))

        with self.assertRaises(LLMAPIError) as error:
            self.client(forbidden).complete_json(system_prompt="s", user_prompt="u")
        self.assertNotIn("secret body", str(error.exception))

        with self.assertRaises(json.JSONDecodeError):
            self.client(lambda request, timeout: api_response("not json")).complete_json(
                system_prompt="s", user_prompt="u")


if __name__ == "__main__":
    unittest.main()
