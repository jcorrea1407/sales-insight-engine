#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Phase 6.1 - Slack notification service.
Posts Block Kit action-required messages via SLACK_WEBHOOK_URL (Incoming Webhook)
or SLACK_BOT_TOKEN + chat.postMessage as a fallback.
"""

import os
import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List

import httpx

logger = logging.getLogger(__name__)

SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL", "")
SLACK_BOT_TOKEN = os.getenv("SLACK_BOT_TOKEN", "")
SLACK_DEFAULT_CHANNEL = os.getenv("SLACK_DEFAULT_CHANNEL", "#sales-alerts")

_RISK_COLOR = {
    "critical": "#dc2626",
    "high":     "#ea580c",
    "medium":   "#ca8a04",
    "low":      "#16a34a",
}

_RISK_LABEL = {
    "critical": ":red_circle: CRITICAL",
    "high":     ":large_orange_circle: HIGH",
    "medium":   ":large_yellow_circle: MEDIUM",
    "low":      ":large_green_circle: LOW",
}


def _risk_tier(risk_score: Optional[int]) -> str:
    if risk_score is None:
        return "medium"
    if risk_score >= 80:
        return "critical"
    if risk_score >= 60:
        return "high"
    if risk_score >= 40:
        return "medium"
    return "low"


def _build_blocks(message: str, ctx: Dict[str, Any]) -> List[Dict]:
    risk_score = ctx.get("risk_score")
    customer_name = ctx.get("customer_name", "Unknown Customer")
    acv = ctx.get("acv")
    account_manager = ctx.get("account_manager", "")
    tier = _risk_tier(risk_score)

    acv_text = f"${acv:,}" if acv else "N/A"
    risk_text = f"{_RISK_LABEL[tier]} ({risk_score}/100)" if risk_score is not None else "N/A"
    am_field = f"\n*Account Manager:* {account_manager}" if account_manager else ""
    sent_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    return [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"ACTION REQUIRED: {customer_name}",
                "emoji": False,
            },
        },
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Churn Risk:*\n{risk_text}"},
                {"type": "mrkdwn", "text": f"*Annual Contract Value:*\n{acv_text}{am_field}"},
            ],
        },
        {"type": "divider"},
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*Recommended Action:*\n{message}"},
        },
        {
            "type": "context",
            "elements": [
                {"type": "mrkdwn", "text": f"Sent by ASIE | {sent_at}"}
            ],
        },
    ]


def send_slack_message(
    message: str,
    customer_context: Optional[Dict[str, Any]] = None,
    channel: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Post an action-required Block Kit message to Slack.
    Uses SLACK_WEBHOOK_URL (preferred) or SLACK_BOT_TOKEN + channel.

    Args:
        message: Action brief text for the message body.
        customer_context: Optional dict with customer_name, risk_score, acv, account_manager.
        channel: Override target channel or DM (e.g. '#sales-alerts' or '@john').

    Returns:
        { success (bool), message_id (str|None), timestamp (str), error (str|None) }
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    ctx = customer_context or {}
    blocks = _build_blocks(message, ctx)

    if SLACK_WEBHOOK_URL:
        return _post_via_webhook(blocks, message, timestamp)
    if SLACK_BOT_TOKEN:
        target = channel or SLACK_DEFAULT_CHANNEL
        return _post_via_bot_token(blocks, message, target, timestamp)

    logger.error("No Slack transport configured. Set SLACK_WEBHOOK_URL or SLACK_BOT_TOKEN.")
    return {
        "success": False,
        "message_id": None,
        "timestamp": timestamp,
        "error": "No Slack transport configured. Set SLACK_WEBHOOK_URL or SLACK_BOT_TOKEN.",
    }


def _post_via_webhook(blocks: List[Dict], fallback_text: str, timestamp: str) -> Dict[str, Any]:
    payload = {"text": fallback_text, "blocks": blocks}
    try:
        response = httpx.post(
            SLACK_WEBHOOK_URL,
            content=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            timeout=10.0,
        )
        response.raise_for_status()
        message_id = f"slack_webhook_{timestamp}"
        logger.info("Slack message sent via webhook: id=%s", message_id)
        return {"success": True, "message_id": message_id, "timestamp": timestamp, "error": None}
    except Exception as exc:
        logger.error("Slack webhook post failed: %s", exc)
        return {"success": False, "message_id": None, "timestamp": timestamp, "error": str(exc)}


def _post_via_bot_token(
    blocks: List[Dict], fallback_text: str, channel: str, timestamp: str
) -> Dict[str, Any]:
    payload = {"channel": channel, "text": fallback_text, "blocks": blocks}
    try:
        response = httpx.post(
            "https://slack.com/api/chat.postMessage",
            content=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {SLACK_BOT_TOKEN}",
            },
            timeout=10.0,
        )
        data = response.json()
        if not data.get("ok"):
            raise ValueError(data.get("error", "unknown Slack API error"))
        message_id = data.get("ts", f"slack_bot_{timestamp}")
        logger.info("Slack message sent via bot token: id=%s channel=%s", message_id, channel)
        return {"success": True, "message_id": message_id, "timestamp": timestamp, "error": None}
    except Exception as exc:
        logger.error("Slack bot token post failed: %s", exc)
        return {"success": False, "message_id": None, "timestamp": timestamp, "error": str(exc)}
