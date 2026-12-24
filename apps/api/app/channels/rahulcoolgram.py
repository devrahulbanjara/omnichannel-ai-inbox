from app.channels.base import ChannelAdapter
from app.channels.http import post_message
from app.core.config import settings


class RahulCoolGramAdapter(ChannelAdapter):
    async def send(self, external_user_id, text, idempotency_key, buttons, cards, template) -> str:
        response = await post_message(
            "RahulCoolGram",
            f"{settings.rahulcoolgram_url}/api/store/messages",
            {"customer_id": external_user_id, "text": text, "buttons": buttons, "cards": cards},
            {
                "X-RahulCoolGram-Key": settings.rahulcoolgram_api_key,
                "Idempotency-Key": idempotency_key,
            },
        )
        return response.json()["message_id"]
