"""Finding the photo of the signed test sheet and handing it on unchanged."""

from dataclasses import replace
from datetime import datetime
from typing import Any

import pytest
from helpers import FIXTURES, deps_at

from redmen_ops.domain.simpro_models import Attachment
from redmen_ops.rules import load_rules
from redmen_ops.watch import test_sheet
from redmen_ops.watch.assemble import assemble_visit
from redmen_ops.watch.test_sheet import TestSheet, find_test_sheet

JPG = b"\xff\xd8\xff" + b"0" * 20


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("test-sheet-20417.jpg", True),
        ("Test Sheet.JPG", True),
        ("TEST_SHEET_dec.png", True),
        ("testsheet.jpg", True),
        ("test book page 4.jpg", True),
        ("panel-before.jpg", False),
        ("contest sheet.jpg", False),
        ("IMG_2041.jpg", False),
    ],
)
def test_the_sheet_is_known_by_its_file_name(name: str, expected: bool) -> None:
    assert load_rules().is_sheet_photo(name) is expected


async def sheet_of(sid: int, photos: dict[str, bytes | None] | None = None) -> TestSheet:
    """The sheet of a made-up visit; `photos` replaces the photos on its job."""
    deps = deps_at("16:00")
    visit = await assemble_visit(sid, deps)
    assert visit is not None
    if photos is not None:
        real: Any = deps.simpro
        names = list(photos)

        class Simpro:
            async def list_attachments(self, order: int) -> list[Attachment]:
                when = datetime.fromisoformat("2026-12-28T10:00:00+11:00")
                return [Attachment(id=str(i), filename=n, date_added=when) for i, n in enumerate(names)]

            async def get_photo(self, order: int, photo: str) -> bytes | None:
                return photos[names[int(photo)]]

            def __getattr__(self, name: str) -> Any:
                return getattr(real, name)

        deps = replace(deps, simpro=Simpro())  # type: ignore[arg-type]
    return await find_test_sheet(visit, deps)


async def test_the_photo_is_carried_byte_for_byte() -> None:
    sheet = await sheet_of(48213)
    assert sheet.found and sheet.problems == ()
    ((name, data),) = sheet.pictures
    assert name == "test-sheet-48213.jpg"
    assert data == (FIXTURES / "photos" / "test-sheet-20417.jpg").read_bytes()


async def test_a_job_with_other_photos_only_has_no_sheet() -> None:
    assert await sheet_of(48220) == TestSheet()
    assert await sheet_of(48217) == TestSheet()  # nothing from site at all


@pytest.mark.parametrize(
    ("name", "data", "problem"),
    [
        ("test sheet.heic", JPG, test_sheet.WRONG_TYPE),
        ("test sheet", JPG, test_sheet.WRONG_TYPE),
        ("test sheet.jpg", None, test_sheet.UNREADABLE),
        ("test sheet.jpg", b"", test_sheet.UNREADABLE),
        ("test sheet.jpg", b"<html>not a picture</html>", test_sheet.UNREADABLE),
        ("test sheet.jpg", b"\xff\xd8\xff" + b"0" * test_sheet.MAX_BYTES, test_sheet.TOO_BIG),
    ],
)
async def test_a_photo_the_hub_cannot_show_is_found_but_not_attached(
    name: str, data: bytes | None, problem: str
) -> None:
    sheet = await sheet_of(48213, {name: data})
    assert sheet == TestSheet(True, (), (problem,))


async def test_several_pages_are_numbered_and_stop_at_what_a_card_holds() -> None:
    two = await sheet_of(48213, {"test sheet a.jpg": JPG, "other.jpg": JPG, "test sheet b.JPG": JPG})
    assert [n for n, _ in two.pictures] == ["test-sheet-48213-1.jpg", "test-sheet-48213-2.jpg"]
    six = await sheet_of(48213, {f"test sheet {i}.jpg": JPG for i in range(6)})
    assert len(six.pictures) == 4 and six.problems == (test_sheet.TOO_MANY,)
    big = b"\xff\xd8\xff" + b"0" * (4 * 1024 * 1024)
    heavy = await sheet_of(48213, {f"test sheet {i}.jpg": big for i in range(3)})
    assert len(heavy.pictures) == 2 and heavy.problems == (test_sheet.TOO_MANY,)
