"""One entry of the list of clients who ask for a report after a visit.

PROVISIONAL SHAPE: Redmen keeps no structured list. An entry covers a whole client, one site or one visit, and
names it by its Simpro number, never by a typed name.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Level = Literal["client", "site", "visit"]
Document = Literal["Test sheet", "Service report"]
When = Literal[
    "Every monthly test",
    "Every 6-month test",
    "Every annual test",
    "Every test",
    "Every visit",
    "This visit only",
]


class ReportRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore", frozen=True)

    id: int = Field(alias="ID")
    level: Level = Field(alias="Level")
    customer_id: int = Field(alias="CustomerID")
    site_id: int | None = Field(default=None, alias="SiteID")
    visit_id: int | None = Field(default=None, alias="VisitID")
    group: str = Field(default="", alias="Group")
    document: Document = Field(alias="Document")
    when: When = Field(alias="When")
    added_on: date = Field(alias="AddedOn")
