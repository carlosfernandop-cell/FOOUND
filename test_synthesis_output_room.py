"""The reading has room to finish, and a cut off answer is named as one.

On 13 December 2026 the first real account's reading (a CV and four answers)
failed: the model's JSON was cut off at 4096 output tokens on both attempts and
was logged as not_json. These offline tests hold the fix: a ceiling with room,
under the SDK's non streaming limit, and a stop reason the runner can see.
No network, no database, no secrets.
"""
from types import SimpleNamespace

import synthesis_runner as sr


class FakeMessages:
    def __init__(self, stop, tokens, text):
        self.stop, self.tokens, self.text = stop, tokens, text
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=self.text)],
            stop_reason=self.stop,
            usage=SimpleNamespace(output_tokens=self.tokens),
        )


def model_with(stop, tokens=10, text="{}"):
    m = object.__new__(sr.AnthropicModel)   # no SDK, no key
    m.client = SimpleNamespace(messages=FakeMessages(stop, tokens, text))
    return m


def test_the_ceiling_has_room_and_stays_non_streaming():
    assert sr.MODEL_MAX_OUTPUT_TOKENS >= 16000
    # the SDK refuses non streaming calls it expects to take over 10 minutes
    assert sr.MODEL_MAX_OUTPUT_TOKENS * 3600 / 128000 <= 600


def test_the_call_asks_for_the_ceiling_and_records_why_it_stopped():
    m = model_with("end_turn", 812, '{"statements": []}')
    assert m.complete("system", "user") == '{"statements": []}'
    assert m.client.messages.kwargs["max_tokens"] == sr.MODEL_MAX_OUTPUT_TOKENS
    assert m.client.messages.kwargs["model"] == sr.MODEL_ID
    assert m.last_stop == "end_turn" and m.last_output_tokens == 812
    assert sr.cut_off(m) is False


def test_an_answer_stopped_at_the_ceiling_is_cut_off():
    m = model_with("max_tokens", sr.MODEL_MAX_OUTPUT_TOKENS, '{"statements": [{"text": "Le')
    m.complete("system", "user")
    assert sr.cut_off(m) is True


def test_a_client_that_cannot_tell_is_never_called_cut_off():
    class Plain(sr.ModelClient):
        def complete(self, system, user):
            return "{}"

    p = Plain()
    p.complete("s", "u")
    assert sr.cut_off(p) is False
