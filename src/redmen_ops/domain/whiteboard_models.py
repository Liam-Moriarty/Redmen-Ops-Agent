"""One technician's row of the Whiteboard list: skills (yes or no per column) and licences with expiry.

PROVISIONAL SHAPE. The real list is a spreadsheet kept by the OSA; this follows its Tech skill-set tab.
Technicians are named by staff id only.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class _Record(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore", frozen=True)


class Licence(_Record):
    name: str = Field(alias="Name")
    expires: date | None = Field(default=None, alias="Expires")


class Qualifications(_Record):
    staff_id: int = Field(alias="StaffID")
    skills: dict[str, bool] = Field(alias="Skills")
    licences: tuple[Licence, ...] = Field(default=(), alias="Licences")
