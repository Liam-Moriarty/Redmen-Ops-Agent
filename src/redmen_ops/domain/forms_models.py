"""The technician's AS 1851 test form from Redadair Forms.

PROVISIONAL SHAPE. We have no access to Redadair Forms and no blank form yet, so these fields are our best
guess from the Simpro asset test record (docs/simpro-structures.md, section 8). They will change when the real
form arrives; keep every reader of this model small so that change stays cheap.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict


class _Record(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore", frozen=True)
    __test__ = False  # the names start with "Test"; keep pytest from collecting them


class TestItem(_Record):
    asset_name: str
    location: str
    service_level: str
    result: Literal["NoTest", "Fail", "Pass"]
    notes: str = ""


class TestForm(_Record):
    job_id: int
    visit_date: date
    technician_name: str
    standard: str
    items: list[TestItem]
