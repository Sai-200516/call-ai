"""HubSpot CRM stub: creates an Engagement (call) on a Contact by phone."""
from __future__ import annotations

import logging

import httpx

from app.config import get_settings
from app.crm.base import CRMSink, CallOutcomePayload

log = logging.getLogger("crm.hubspot")
BASE = "https://api.hubapi.com"


class HubSpotSink(CRMSink):
    async def push_outcome(self, payload: CallOutcomePayload) -> bool:
        s = get_settings()
        token = s.hubspot_token.get_secret_value()
        if not token:
            log.warning("HUBSPOT_TOKEN not set")
            return False
        async with httpx.AsyncClient(timeout=15.0, headers={"Authorization": f"Bearer {token}"}) as cli:
            # Find or create contact by phone.
            r = await cli.post(
                f"{BASE}/crm/v3/objects/contacts/search",
                json={"filterGroups": [{"filters": [
                    {"propertyName": "phone", "operator": "EQ", "value": payload.contact_phone}
                ]}]},
            )
            r.raise_for_status()
            results = r.json().get("results", [])
            if results:
                cid = results[0]["id"]
            else:
                cr = await cli.post(
                    f"{BASE}/crm/v3/objects/contacts",
                    json={"properties": {"phone": payload.contact_phone, "firstname": payload.contact_name}},
                )
                cr.raise_for_status()
                cid = cr.json()["id"]

            # Create a Call engagement.
            er = await cli.post(
                f"{BASE}/crm/v3/objects/calls",
                json={"properties": {
                    "hs_call_title": f"AI cold call — {payload.outcome}",
                    "hs_call_body": f"{payload.summary}\nNext: {payload.next_action}",
                    "hs_call_duration": int(payload.duration_s * 1000),
                    "hs_call_status": "COMPLETED",
                }, "associations": [{
                    "to": {"id": cid}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 194}]
                }]},
            )
            er.raise_for_status()
            return True
