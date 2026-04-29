"""Zoho CRM stub: creates a Call activity. Configure ZOHO_TOKEN with an
OAuth access token (refresh handled out of band for v0)."""
from __future__ import annotations

import logging

import httpx

from app.config import get_settings
from app.crm.base import CRMSink, CallOutcomePayload

log = logging.getLogger("crm.zoho")
BASE = "https://www.zohoapis.com/crm/v6"


class ZohoSink(CRMSink):
    async def push_outcome(self, payload: CallOutcomePayload) -> bool:
        s = get_settings()
        token = s.zoho_token.get_secret_value()
        if not token:
            log.warning("ZOHO_TOKEN not set")
            return False
        body = {"data": [{
            "Subject": f"AI cold call — {payload.outcome}",
            "Call_Type": "Outbound",
            "Call_Result": payload.outcome,
            "Description": f"{payload.summary}\nNext: {payload.next_action}",
            "Call_Duration": f"{int(payload.duration_s // 60)}:{int(payload.duration_s % 60):02d}",
        }]}
        async with httpx.AsyncClient(
            timeout=15.0, headers={"Authorization": f"Zoho-oauthtoken {token}"}
        ) as cli:
            r = await cli.post(f"{BASE}/Calls", json=body)
            r.raise_for_status()
            return True
