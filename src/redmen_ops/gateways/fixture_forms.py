"""Phase 1 reader for Redadair Forms: the made-up test forms."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from redmen_ops.domain.forms_models import TestForm
from redmen_ops.fixtures import load_fixture_set


class FixtureForms:
    def __init__(self, directory: Path, anchor: date) -> None:
        records = load_fixture_set(directory, anchor)["test_forms"]
        self._forms = [TestForm.model_validate(r) for r in records]

    async def get_test_form(self, job_id: int, visit_date: date) -> TestForm | None:
        for form in self._forms:
            if form.job_id == job_id and form.visit_date == visit_date:
                return form
        return None
