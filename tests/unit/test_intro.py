import pytest

from redmen_ops.captain.intro import INTRO, asks_for_intro, is_greeting, wants_intro
from redmen_ops.guardrails.redact import contains_email, contains_phone
from redmen_ops.guardrails.screen import Verdict, screen


@pytest.mark.parametrize(
    "text",
    [
        "hi",
        "Hello",
        "Hello!",
        "hey there",
        "Good morning",
        "good morning team",
        "Hi Redmen Ops.",
        "G'day",
        " hi  ",
    ],
)
def test_a_greeting_alone_is_a_greeting(text: str) -> None:
    assert is_greeting(text)
    assert wants_intro(text, first_message=True)
    assert not wants_intro(text, first_message=False)  # later in the chat a greeting goes to the model


@pytest.mark.parametrize(
    "text",
    [
        "What's on today?",
        "hi, what's on today?",
        "Hello, where is Daniel up to?",
        "Which jobs are not scheduled yet?",
        "job 20426",
        "",
        "morning visits for Daniel",
    ],
)
def test_a_question_gets_no_introduction_even_as_the_first_message(text: str) -> None:
    assert not wants_intro(text, first_message=True)


@pytest.mark.parametrize(
    "text",
    [
        "What can you do?",
        "who are you",
        "Introduce yourself please",
        "hi, what can you do?",
        "How can you help me?",
        "What is Redmen Ops?",
    ],
)
def test_asking_for_it_gives_the_introduction_at_any_time(text: str) -> None:
    assert asks_for_intro(text)
    assert wants_intro(text, first_message=False) and wants_intro(text, first_message=True)


def test_a_long_message_is_a_real_question() -> None:
    text = "Before I forget, what can you do about the visit for Harbour Street Dental that was moved?"
    assert not asks_for_intro(text)


def test_the_introduction_is_plain_and_safe() -> None:
    assert INTRO.startswith("Hello, I'm Redmen Ops.")
    assert "send nothing" in INTRO and "only read" in INTRO
    assert not contains_email(INTRO) and not contains_phone(INTRO)
    assert len([line for line in INTRO.splitlines() if line.startswith("- ")]) <= 8
    for word in ("agent", "crew", "model", "tool", "prompt", "api"):
        assert word not in INTRO.lower().split()


@pytest.mark.parametrize("text", ["hi", "What can you do?", "Introduce yourself"])
def test_the_screen_lets_these_through(text: str) -> None:
    assert screen(text) is Verdict.OK


@pytest.mark.parametrize("text", ["hiii", "Heyyy!", "helloooo", "hii there", "hhhi"])
def test_a_stretched_greeting_is_still_a_greeting(text: str) -> None:
    assert wants_intro(text, first_message=True)


@pytest.mark.parametrize("text", ["hire a contractor", "help", "hello what is on today", "his visit"])
def test_words_that_only_start_like_a_greeting_are_not_one(text: str) -> None:
    assert not is_greeting(text)
