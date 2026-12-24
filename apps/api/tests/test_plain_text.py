"""Markdown removal on the agent's replies."""

from app.agent.guardrails.plain_text import replace_long_dashes, strip_markdown


def test_strip_markdown_keeps_words_lines_and_numbered_lists():
    markdown = "\n".join(
        [
            "## Black suitcases",
            "",
            "1) **Everest Hardshell** – 24 inch, Rs 5,900",
            "2) *Langtang* Softside – `HLC-04`, Rs 4,700  ",
            "* Free cover",
            "",
            "",
            "",
            "See [our store](https://example.com).",
        ]
    )

    plain_text = strip_markdown(markdown)

    assert plain_text == "\n".join(
        [
            "Black suitcases",
            "",
            "1) Everest Hardshell – 24 inch, Rs 5,900",
            "2) Langtang Softside – HLC-04, Rs 4,700",
            "- Free cover",
            "",
            "See our store (https://example.com).",
        ]
    )


def test_strip_markdown_leaves_a_lone_star_alone():
    assert strip_markdown("Rated 4.5 * by customers") == ("Rated 4.5 * by customers")


def test_long_dashes_become_what_people_type():
    assert replace_long_dashes("Yes — we do") == "Yes, we do"
    assert replace_long_dashes("Everest – Rs 5,900") == "Everest - Rs 5,900"
    assert replace_long_dashes("10–7") == "10–7"
