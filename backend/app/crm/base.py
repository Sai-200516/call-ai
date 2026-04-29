"""CRM sink ABC."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class CallOutcomePayload:
    contact_name: str
    contact_phone: str
    outcome: str
    summary: str
    next_action: str
    duration_s: float
    language: str


class CRMSink(ABC):
    @abstractmethod
    async def push_outcome(self, payload: CallOutcomePayload) -> bool: ...


def get_sink(backend: str) -> CRMSink | None:
    backend = (backend or "none").lower()
    if backend == "none":
        return None
    if backend == "gsheets":
        from app.crm.gsheets import GSheetsSink

        return GSheetsSink()
    if backend == "hubspot":
        from app.crm.hubspot import HubSpotSink

        return HubSpotSink()
    if backend == "zoho":
        from app.crm.zoho import ZohoSink

        return ZohoSink()
    return None
