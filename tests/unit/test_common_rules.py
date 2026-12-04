from redmen_ops.drafting.common_rules import OLD_HEADER, strip_old_header


def test_a_leading_old_header_line_is_removed() -> None:
    assert strip_old_header(f"{OLD_HEADER}\nTo: [A, B]\nSubject: x") == "To: [A, B]\nSubject: x"


def test_a_text_without_the_old_header_is_unchanged() -> None:
    text = "To: [A, B]\nSubject: x"
    assert strip_old_header(text) == text


def test_only_the_leading_line_is_removed() -> None:
    text = f"To: [A, B]\n{OLD_HEADER}\nSubject: x"
    assert strip_old_header(text) == text


def test_only_one_header_line_is_removed_and_an_empty_text_is_fine() -> None:
    assert strip_old_header(f"{OLD_HEADER}\n{OLD_HEADER}\nTo: [A]") == f"{OLD_HEADER}\nTo: [A]"
    assert strip_old_header("") == ""
    assert strip_old_header(OLD_HEADER) == OLD_HEADER
