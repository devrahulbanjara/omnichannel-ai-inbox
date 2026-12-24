from datetime import timedelta

from app.channels.base import ChannelAdapter
from app.channels.http import post_message
from app.core.config import settings


class RahulChatAdapter(ChannelAdapter):
    """Like WhatsApp: customers are phone numbers, and replies are free for 24 hours."""

    reply_window = timedelta(hours=24)

    async def send(self, external_user_id, text, idempotency_key, buttons, cards, template) -> str:
        response = await post_message(
            "RahulChat",
            f"{settings.rahulcoolgram_url}/rahulchat/v1/send",
            {
                "to": external_user_id,
                "body": text,
                "template": template,
                "actions": buttons,
                "products": cards,
            },
            {
                "Authorization": f"Bearer {settings.rahulcoolgram_api_key}",
                "Idempotency-Key": idempotency_key,
            },
        )
        return response.json()["messages"][0]["id"]
