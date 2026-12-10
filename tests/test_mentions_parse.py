import pytest

from app.utils.mentions import extract_mentions


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("hi @Alice and @bob_1", ["alice", "bob_1"]),
        ("@al", []),
        ("mail a@b.com", []),
        ("mail someone@example.com today", []),
        ("@@x_y_z", []),
        ("`@inline` and ```\n@block\n``` @real", ["real"]),
        ("```python\n@decorator_x\n```", []),
        (None, []),
        ("", []),
        ("@alice @ALICE", ["alice"]),
        ("(@carol).", ["carol"]),
        ("@" + "a" * 26, []),
        ("@" + "a" * 25, ["a" * 25]),
        ("first line\n@dave_x: hello", ["dave_x"]),
    ],
)
def test_extract_mentions(text, expected):
    assert extract_mentions(text) == expected


def test_extract_mentions_caps_at_ten():
    text = " ".join(f"@user{i:02d}" for i in range(12))
    assert extract_mentions(text) == [f"user{i:02d}" for i in range(10)]
