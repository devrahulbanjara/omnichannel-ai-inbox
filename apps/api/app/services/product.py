import re

from sqlalchemy import String, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.models import Organization, Product, ProductVariant

MAX_CARDS = 5
SPACE_BEFORE_UNIT = r"(?<=[0-9]) (?=[a-z])"


class ProductService:
    """Product queries, always within one organization."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def search(
        self,
        org: Organization,
        query: str,
        max_price: int | None = None,
        in_stock_only: bool = False,
        limit: int = 30,
    ) -> list[tuple[Product, ProductVariant]]:
        """Variants where every word of the query appears in the product's name, category,
        description or the variant's options. Ordered by product name, then price."""

        searchable_text = func.lower(
            func.concat_ws(
                " ",
                Product.name,
                Product.category,
                Product.description,
                cast(ProductVariant.options, String),
            )
        )
        # "30L" and "30 l" both become "30l".
        searchable_text = func.regexp_replace(searchable_text, SPACE_BEFORE_UNIT, "", "g")

        statement = (
            select(Product, ProductVariant)
            .join(ProductVariant, ProductVariant.product_id == Product.id)
            .where(Product.org_id == org.id)
        )

        for word in re.sub(SPACE_BEFORE_UNIT, "", query.lower()).split():
            # autoescape: a "%" or "_" typed by the customer is matched literally
            statement = statement.where(searchable_text.contains(word, autoescape=True))
        if max_price is not None:
            statement = statement.where(ProductVariant.price <= max_price)
        if in_stock_only:
            statement = statement.where(ProductVariant.stock > 0)
        statement = statement.order_by(Product.name, ProductVariant.price).limit(limit)

        result = await self.session.execute(statement)
        return list(result)

    async def cards_for(
        self, org: Organization, text: str, hidden_titles: set[str]
    ) -> list[dict[str, str]]:
        """Photo, name and price of the products named in the text, in the text's order."""
        products = await self.session.scalars(
            select(Product)
            .where(Product.org_id == org.id, Product.image_path.is_not(None))
            .options(selectinload(Product.variants))
        )
        plain_text = " ".join(text.lower().split())
        found = []
        for product in products:
            # Models shorten names: "Everest Hardshell 24 inch" is the Everest Hardshell Suitcase.
            short_name = " ".join(product.name.lower().split()[:2])
            position = plain_text.find(short_name)
            if position >= 0 and product.name not in hidden_titles:
                found.append((position, product))
        found.sort(key=lambda item: item[0])

        cards = []
        for _position, product in found[:MAX_CARDS]:
            cards.append(
                {
                    "title": product.name,
                    "price": self._price_text(product),
                    "image_url": f"{settings.public_url}/static/{product.image_path}",
                }
            )
        return cards

    @staticmethod
    def _price_text(product: Product) -> str:
        prices = []
        for variant in product.variants:
            if variant.stock > 0:
                prices.append(variant.price)
        if not prices:
            return "Out of stock"
        if min(prices) == max(prices):
            return f"Rs {min(prices):,}"
        return f"Rs {min(prices):,} - {max(prices):,}"
