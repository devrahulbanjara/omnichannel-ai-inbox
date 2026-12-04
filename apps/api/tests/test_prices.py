from app.agent.postprocessing.prices import find_prices, unverified_prices


def test_prices_are_found_in_every_written_form():
    text = "Rs 5,900 or Rs. 4700, NPR 1,05,000, rs 300 and रु ५,९००"

    assert find_prices(text) == {5900, 4700, 105000, 300}


def test_numbers_without_a_currency_are_not_prices():
    assert find_prices("2 bags, 24 inch, 40 L") == set()


def test_price_found_in_a_source_is_verified():
    sources = ["- EVR-24-BLK: color Black, Rs 5,900, 3 in stock"]

    assert unverified_prices("It is Rs 5,900.", sources) == set()


def test_total_the_model_worked_out_is_unverified():
    sources = ["- EVR-24-BLK: color Black, Rs 5,900, 3 in stock"]

    assert unverified_prices("Two of them come to Rs 11,800.", sources) == {11800}
