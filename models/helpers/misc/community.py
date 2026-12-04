from tortoise import fields
from models import BaseDbModel

class TicketConfig(BaseDbModel):
    class Meta:
        table = "community_ticket_config"
    guild_id = fields.BigIntField(pk=True)
    category_id = fields.BigIntField(null=True)
    support_role_id = fields.BigIntField(null=True)
    log_channel_id = fields.BigIntField(null=True)
    panel_channel_id = fields.BigIntField(null=True)
    panel_message_id = fields.BigIntField(null=True)
    counter = fields.IntField(default=0)
    transcript_enabled = fields.BooleanField(default=True)
    level_role_id = fields.BigIntField(null=True)
    panel_title = fields.CharField(max_length=256, default="🎫 DORAEMON Support")
    panel_description = fields.TextField(default="Click the button below to open a private support ticket.")
    create_button_label = fields.CharField(max_length=80, default="Create Ticket")
    ticket_channel_name = fields.CharField(max_length=100, default="ticket-{number:04d}")
    welcome_title = fields.CharField(max_length=256, default="🎫 Ticket #{number:04d}")
    welcome_message = fields.TextField(default="Hello {user}! Please describe your issue below. A staff member will assist you.")
    close_button_label = fields.CharField(max_length=80, default="Close Ticket")

class Ticket(BaseDbModel):
    class Meta:
        table = "community_tickets"
    id = fields.BigIntField(pk=True)
    guild_id = fields.BigIntField(index=True)
    channel_id = fields.BigIntField(unique=True)
    owner_id = fields.BigIntField(index=True)
    number = fields.IntField()
    status = fields.CharField(max_length=16, default="open")

class LevelProfile(BaseDbModel):
    class Meta:
        table = "community_levels"
        unique_together = (("guild_id", "user_id"),)
    guild_id = fields.BigIntField()
    user_id = fields.BigIntField()
    xp = fields.BigIntField(default=0)
    level = fields.IntField(default=0)
    messages = fields.BigIntField(default=0)
    last_xp_at = fields.DatetimeField(null=True)
