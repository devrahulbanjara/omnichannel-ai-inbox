from datetime import datetime

from app.channels.base import ChannelAdapter
from app.channels.rahulchat import RahulChatAdapter
from app.channels.rahulcoolgram import RahulCoolGramAdapter
from app.models.base import utc_now
from app.models.enums import ChannelType

ADAPTERS: dict[str, ChannelAdapter] = {
    ChannelType.RAHULCOOLGRAM: RahulCoolGramAdapter(),
    ChannelType.RAHULCHAT: RahulChatAdapter(),
}


def reply_window_is_open(channel_type: str, last_customer_message_at: datetime | None) -> bool:
    """False if the channel accepts only a template now."""
    window = ADAPTERS[channel_type].reply_window
    if window is None:
        return True
    return last_customer_message_at is not None and utc_now() - last_customer_message_at < window
