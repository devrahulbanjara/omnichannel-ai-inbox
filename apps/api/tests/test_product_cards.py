"""Code adds photo, name and price of the products the AI names."""

from tests.test_agent_reply import post_customer_message
from tests.test_jobs import sujans_last_message


def titles_of(cards: list[dict]) -> list[str]:
    titles = []
    for card in cards:
        titles.append(card["title"])
    return titles


def test_named_products_get_a_card_with_the_price_of_the_database(client, llm, rahulcoolgram):
    llm.answer = "1) City Laptop Backpack\n2) Annapurna  Travel Backpack"
    post_customer_message(client, "backpacks?")

    [cards] = rahulcoolgram.cards
    assert titles_of(cards) == ["City Laptop Backpack", "Annapurna Travel Backpack"]
    assert cards[0]["price"] == "Rs 2,600"
    assert cards[1]["price"] == "Rs 3,200 - 3,800"
    assert sujans_last_message(client)["cards"] == cards


def test_card_picture_can_be_loaded_without_login(client, llm, rahulcoolgram):
    llm.answer = "The Everest Hardshell 24 inch is nice."
    post_customer_message(client, "suitcase?")

    client.cookies.clear()
    path = rahulcoolgram.cards[0][0]["image_url"].removeprefix("http://localhost:8000")
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/svg")


def test_card_is_not_repeated_until_the_customer_asks_for_photos(client, llm, rahulcoolgram):
    llm.answer = "The Trekker Duffel Bag fits."
    post_customer_message(client, "bag for a trek?")
    post_customer_message(client, "is it good in rain?")
    post_customer_message(client, "photo pathaunu na")

    counts = []
    for cards in rahulcoolgram.cards:
        counts.append(len(cards))
    assert counts == [1, 0, 1]


def test_reply_without_a_product_has_no_card(client, llm, rahulcoolgram):
    llm.answer = "We are open from 10 am."
    post_customer_message(client, "when are you open?")

    assert rahulcoolgram.cards == [[]]
