#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Phase 6.1 - Email notification service.
Primary transport: Resend API. Fallback: SMTP via smtplib.
Requires RESEND_API_KEY, or SMTP_HOST + SMTP_PORT + SMTP_USER + SMTP_PASSWORD.
"""

import os
import smtplib
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime, timezone
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
EMAIL_FROM = os.getenv("EMAIL_FROM", "asie@yourdomain.com")


def send_email(
    recipient: str,
    subject: str,
    body_html: str,
    customer_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Send an action-required email to an account manager.
    Tries Resend first; falls back to SMTP when RESEND_API_KEY is absent.

    Args:
        recipient: Target email address.
        subject: Email subject line.
        body_html: Pre-rendered HTML body.
        customer_context: Optional dict with customer_id, customer_name, risk_score.

    Returns:
        { success (bool), message_id (str|None), timestamp (str), error (str|None) }
    """
    timestamp = datetime.now(timezone.utc).isoformat()

    if RESEND_API_KEY:
        return _send_via_resend(recipient, subject, body_html, timestamp)
    if SMTP_HOST:
        return _send_via_smtp(recipient, subject, body_html, timestamp)

    logger.error("No email transport configured. Set RESEND_API_KEY or SMTP_HOST.")
    return {
        "success": False,
        "message_id": None,
        "timestamp": timestamp,
        "error": "No email transport configured. Set RESEND_API_KEY or SMTP_HOST.",
    }


def _send_via_resend(
    recipient: str, subject: str, body_html: str, timestamp: str
) -> Dict[str, Any]:
    try:
        import resend  # type: ignore
        resend.api_key = RESEND_API_KEY
        # Use Resend onboarding sender when EMAIL_FROM domain is unverified
        sender = EMAIL_FROM if EMAIL_FROM and not EMAIL_FROM.endswith("yourdomain.com") else "onboarding@resend.dev"
        response = resend.Emails.send(
            {
                "from": sender,
                "to": [recipient],
                "subject": subject,
                "html": body_html,
            }
        )
        # resend v2 SDK returns an object with an `id` attribute on success
        message_id = getattr(response, "id", None) or (response.get("id") if isinstance(response, dict) else None) or f"resend_{timestamp}"
        logger.info("Email sent via Resend: id=%s to=%s from=%s", message_id, recipient, sender)
        return {"success": True, "message_id": message_id, "timestamp": timestamp, "error": None}
    except Exception as exc:
        logger.error("Resend send failed: %s", exc)
        return {"success": False, "message_id": None, "timestamp": timestamp, "error": f"Resend error: {exc}"}


def _send_via_smtp(
    recipient: str, subject: str, body_html: str, timestamp: str
) -> Dict[str, Any]:
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = SMTP_USER or EMAIL_FROM
        msg["To"] = recipient
        msg.attach(MIMEText(body_html, "html", "utf-8"))

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.ehlo()
            server.starttls()
            if SMTP_USER and SMTP_PASSWORD:
                server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(msg["From"], [recipient], msg.as_string())

        message_id = f"smtp_{timestamp}"
        logger.info("Email sent via SMTP: id=%s to=%s", message_id, recipient)
        return {"success": True, "message_id": message_id, "timestamp": timestamp, "error": None}
    except Exception as exc:
        logger.error("SMTP send failed: %s", exc)
        return {"success": False, "message_id": None, "timestamp": timestamp, "error": str(exc)}
