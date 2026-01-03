"""
Base notification channel protocol.

Defines the interface for notification delivery channels.
"""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class NotificationChannel(Protocol):
    """
    Protocol for notification delivery channels.
    
    Implementations can include:
    - Telegram
    - Email
    - Push notifications
    - Webhooks
    """
    
    async def send(
        self,
        recipient_id: int | str,
        message: str,
        **kwargs: Any,
    ) -> bool:
        """
        Send a message through this channel.
        
        Args:
            recipient_id: Unique identifier of the recipient
            message: Message content (may include formatting)
            **kwargs: Channel-specific options (keyboard, parse_mode, etc.)
            
        Returns:
            True if message was sent successfully
        """
        ...
    
    async def is_available(self) -> bool:
        """
        Check if the channel is available for sending.
        
        Returns:
            True if channel can accept messages
        """
        ...
    
    @property
    def channel_name(self) -> str:
        """Return the name of this channel (e.g., 'telegram', 'email')."""
        ...

