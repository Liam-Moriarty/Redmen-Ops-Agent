"""The photo of the test sheet the technician signed: found on the job by its name and carried to the card
as it is. Nothing here reads what is on it, keeps it or logs it."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath

from redmen_ops.deps import Deps
from redmen_ops.domain.visit import Visit

__test__ = False  # the name starts with "test": pytest must not collect it

MAX_PICTURES = 4  # a Hub card holds 5 files, and one is the email
MAX_BYTES = 5 * 1024 * 1024  # one file on a Hub card
MAX_TOTAL_BYTES = 9 * 1024 * 1024  # every file of one answer together is 10 MB, the email included

_STARTS: dict[str, tuple[bytes, ...]] = {
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".pdf": (b"%PDF-",),
}

UNREADABLE = "A photo of the test sheet could not be opened. Attach it from Simpro."
WRONG_TYPE = "A photo of the test sheet is a type the Hub cannot show. Attach it from Simpro."
TOO_BIG = "A photo of the test sheet is too big for this card. Attach it from Simpro."
TOO_MANY = "There are more photos of the test sheet than this card can hold. Attach the rest from Simpro."


@dataclass(frozen=True)
class TestSheet:
    __test__ = False

    found: bool = False  # the job has a photo named as the test sheet, whether or not it can be shown
    pictures: tuple[tuple[str, bytes], ...] = ()
    problems: tuple[str, ...] = ()


def _problem_of(name: str, data: bytes | None) -> str | None:
    starts = _STARTS.get(PurePath(name).suffix.lower())
    if starts is None:
        return WRONG_TYPE
    if not data:
        return UNREADABLE
    if len(data) > MAX_BYTES:
        return TOO_BIG
    return None if data.startswith(starts) else UNREADABLE


async def find_test_sheet(visit: Visit, deps: Deps) -> TestSheet:
    if visit.work_order is None:
        return TestSheet()
    order = visit.work_order.id
    named = [a for a in await deps.simpro.list_attachments(order) if deps.rules.is_sheet_photo(a.filename)]
    pictures: list[tuple[str, bytes]] = []
    problems: list[str] = []
    total = 0
    for number, photo in enumerate(named, start=1):
        if len(pictures) == MAX_PICTURES:
            problems.append(TOO_MANY)
            break
        data = await deps.simpro.get_photo(order, photo.id)
        problem = _problem_of(photo.filename, data)
        if problem is None and data is not None and total + len(data) > MAX_TOTAL_BYTES:
            problem = TOO_MANY
        if problem is not None or data is None:
            problems.append(problem or UNREADABLE)
            continue
        total += len(data)
        # a plain name of our own: the Hub refuses two files with one name, and a name may hold anything
        count = f"-{number}" if len(named) > 1 else ""
        suffix = PurePath(photo.filename).suffix.lower()
        pictures.append((f"test-sheet-{visit.schedule.id}{count}{suffix}", data))
    return TestSheet(bool(named), tuple(pictures), tuple(dict.fromkeys(problems)))
