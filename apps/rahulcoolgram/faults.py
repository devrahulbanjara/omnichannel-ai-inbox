"""Failure switches: make RahulCoolGram behave like a real platform on a bad day."""

from pydantic import BaseModel, Field


class Faults(BaseModel):
    outage_sends: int = Field(0, ge=0, description="Next N store messages get 503")
    busy_sends: int = Field(0, ge=0, description="Next N store messages get 429, Retry-After: 2")
    lost_answers: int = Field(0, ge=0, description="Next N are saved, but the answer is 504")
    duplicate_webhooks: bool = Field(False, description="Send every event twice")

    def use(self, name: str) -> bool:
        """True if this fault is active now. Uses up one."""
        remaining = getattr(self, name)
        if remaining == 0:
            return False
        setattr(self, name, remaining - 1)
        return True


faults = Faults()


def set_faults(new: Faults) -> None:
    for name in Faults.model_fields:
        setattr(faults, name, getattr(new, name))
