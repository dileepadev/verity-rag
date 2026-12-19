from collections.abc import Sequence
from pathlib import Path

from openai.types.chat import ChatCompletionMessageParam

from verity_rag.config import VerificationConfig
from verity_rag.llm import Completion, Usage
from verity_rag.verification.verifier import verify

REPO_ROOT = Path(__file__).resolve().parents[3]
CONFIG = VerificationConfig(
    enabled=True, role="small", prompt=Path("src/verity_rag/verification/prompts/verify_v1.md")
)


class FakeClient:
    def __init__(self, text: str) -> None:
        self.text = text
        self.prompts: list[str] = []

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion:
        self.prompts.append(str(messages[0]["content"]))
        return Completion(role, "small-model", self.text, "stop", Usage(10, 5), cached=False)


def test_each_pair_gets_the_verifiers_decision() -> None:
    client = FakeClient('```json\n{"P1": "supported", "P2": "maybe"}\n```')

    checked = verify(client, CONFIG, "q", "Ten days [S1][S2].", "[S1] Act\ntext", REPO_ROOT)

    assert checked.checks == ["supported", None]  # "maybe" is not a decision
    assert 'P2: "Ten days" cites S2' in client.prompts[0]
    assert "[S1] Act\ntext" in client.prompts[0]
    assert checked.unsupported_share == 0.0


def test_no_citations_means_no_call_and_nothing_unsupported() -> None:
    client = FakeClient("{}")

    checked = verify(client, CONFIG, "q", "Ten days.", "", REPO_ROOT)

    assert (checked.pairs, checked.unsupported_share, client.prompts) == ([], 0.0, [])


def test_an_unreadable_reply_is_an_error_not_an_abstention() -> None:
    checked = verify(FakeClient("no idea"), CONFIG, "q", "Ten days [S1].", "", REPO_ROOT)

    assert checked.error == "no JSON object in the verifier reply"
    assert (checked.checks, checked.unsupported_share) == ([None], 0.0)
