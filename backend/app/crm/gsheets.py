"""Google Sheets append-row sink (uses service account JSON)."""
from __future__ import annotations

import json
import logging
from datetime import datetime

import httpx

from app.config import get_settings
from app.crm.base import CRMSink, CallOutcomePayload

log = logging.getLogger("crm.gsheets")


class GSheetsSink(CRMSink):
    async def push_outcome(self, payload: CallOutcomePayload) -> bool:
        s = get_settings()
        if not s.gsheets_spreadsheet_id or not s.gsheets_sa_json:
            log.warning("gsheets not configured")
            return False
        try:
            from google.oauth2 import service_account  # type: ignore
            from googleapiclient.discovery import build  # type: ignore
        except Exception as e:
            log.error("google-api-python-client not installed: %s", e)
            return False

        creds = service_account.Credentials.from_service_account_info(
            json.loads(s.gsheets_sa_json),
            scopes=["https://www.googleapis.com/auth/spreadsheets"],
        )
        svc = build("sheets", "v4", credentials=creds, cache_discovery=False)
        row = [[
            datetime.utcnow().isoformat(timespec="seconds"),
            payload.contact_name, payload.contact_phone, payload.outcome,
            payload.next_action, f"{payload.duration_s:.0f}s", payload.language,
            payload.summary,
        ]]
        svc.spreadsheets().values().append(
            spreadsheetId=s.gsheets_spreadsheet_id,
            range="Calls!A1",
            valueInputOption="USER_ENTERED",
            body={"values": row},
        ).execute()
        return True
