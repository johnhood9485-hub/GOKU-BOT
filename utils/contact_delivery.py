"""Email and WhatsApp Cloud API delivery helpers for DORAEMON team verification."""
from __future__ import annotations

import asyncio
import os
import smtplib
import ssl
from email.message import EmailMessage
from typing import Iterable

import aiohttp


def selected_channels(value: str | None) -> set[str]:
    value = (value or "none").strip().lower()
    if value == "both":
        return {"email", "whatsapp"}
    if value in {"email", "whatsapp"}:
        return {value}
    return set()


def contact_credentials_ready(method: str, purpose: str = "otp") -> bool:
    if method == "email":
        return all(os.getenv(key, "").strip() for key in ("SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM"))
    if method == "whatsapp":
        template_key = "WHATSAPP_NOTICE_TEMPLATE_NAME" if purpose == "notice" else "WHATSAPP_OTP_TEMPLATE_NAME"
        return all(os.getenv(key, "").strip() for key in ("WHATSAPP_ACCESS_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", template_key))
    return False


def _send_email_sync(recipient: str, subject: str, body: str) -> None:
    host = os.getenv("SMTP_HOST", "").strip()
    port = int(os.getenv("SMTP_PORT", "587").strip())
    username = os.getenv("SMTP_USERNAME", "").strip()
    password = os.getenv("SMTP_PASSWORD", "").strip()
    sender = os.getenv("SMTP_FROM", username).strip()
    use_ssl = os.getenv("SMTP_USE_SSL", "false").strip().lower() in {"1", "true", "yes", "on"}
    use_starttls = os.getenv("SMTP_STARTTLS", "true").strip().lower() in {"1", "true", "yes", "on"}

    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    context = ssl.create_default_context()
    if use_ssl:
        with smtplib.SMTP_SSL(host, port, timeout=20, context=context) as server:
            server.login(username, password)
            server.send_message(message)
    else:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.ehlo()
            if use_starttls:
                server.starttls(context=context)
                server.ehlo()
            server.login(username, password)
            server.send_message(message)


async def send_email(recipient: str, subject: str, body: str) -> None:
    if not contact_credentials_ready("email"):
        raise RuntimeError("Email is not configured. Set SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD and SMTP_FROM in bot/.env.")
    try:
        await asyncio.to_thread(_send_email_sync, recipient, subject, body)
    except (OSError, smtplib.SMTPException, ValueError) as exc:
        raise RuntimeError(f"Email delivery failed: {exc}") from exc


async def send_whatsapp_template(recipient: str, template_name: str, parameters: Iterable[str], *, language: str | None = None) -> None:
    if not os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip() or not os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip():
        raise RuntimeError("WhatsApp is not configured. Set WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID in bot/.env.")

    token = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
    phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    api_version = os.getenv("WHATSAPP_API_VERSION", "v27.0").strip()
    language = language or os.getenv("WHATSAPP_TEMPLATE_LANGUAGE", "en_US").strip()
    url = f"https://graph.facebook.com/{api_version}/{phone_number_id}/messages"
    components = [{
        "type": "body",
        "parameters": [{"type": "text", "text": str(value)} for value in parameters],
    }]
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": language},
            "components": components,
        },
    }
    timeout = aiohttp.ClientTimeout(total=20)
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, json=payload, headers=headers) as response:
                result = await response.json(content_type=None)
                if response.status >= 400 or result.get("error"):
                    detail = result.get("error", {}).get("message") or str(result)[:300]
                    raise RuntimeError(f"WhatsApp API returned HTTP {response.status}: {detail}")
    except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
        raise RuntimeError(f"WhatsApp delivery failed: {exc}") from exc


async def send_whatsapp_otp(recipient: str, code: str) -> None:
    template = os.getenv("WHATSAPP_OTP_TEMPLATE_NAME", "").strip()
    if not template:
        raise RuntimeError("Set WHATSAPP_OTP_TEMPLATE_NAME to an approved WhatsApp template with {{1}} in its body.")
    await send_whatsapp_template(recipient, template, [code])


async def send_whatsapp_notice(recipient: str, notice: str) -> None:
    template = os.getenv("WHATSAPP_NOTICE_TEMPLATE_NAME", "").strip()
    if not template:
        raise RuntimeError("Set WHATSAPP_NOTICE_TEMPLATE_NAME to an approved WhatsApp template with {{1}} in its body.")
    await send_whatsapp_template(recipient, template, [notice[:900]])
