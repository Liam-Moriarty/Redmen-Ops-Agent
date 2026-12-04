"""Job board crew: shows the jobs and where each is up to. No model, no writes.

Three cards: the job board (every job on one card, replaced each time), the jobs waiting for a technician,
and one job. The first two are made by themselves at the start of the day; all three can be asked for. A job
issued today with no technician booked gets its own card by itself, as soon as the look sees it.
"""

from __future__ import annotations

import re

from redadair_hub_agent import CrewJob, CrewResult, step

from redmen_ops.cards import job_board_card, job_card, jobs_to_schedule_card, stopped_card
from redmen_ops.clock import SYDNEY
from redmen_ops.crews.common import log_failure
from redmen_ops.deps import get_deps
from redmen_ops.logging_config import get_logger
from redmen_ops.watch.jobs import JobState, job_lines

log = get_logger(__name__)

KEY = "job-board"
BOARD = "board"
TO_SCHEDULE = "to_schedule"
JOB = "job"
NEW_JOB = "new_job"
_REF = re.compile(r"(board|to_schedule):(\d{4}-\d{2}-\d{2})|(job|new_job):(\d{1,10})", re.ASCII)
_NEW_JOB_WHY = "A new job with no technician booked"
_FAILED = "Something went wrong reading the jobs. Nothing was changed."
_START_OF_DAY = "Start of the day"


async def find() -> list[dict[str, str]]:
    """The two morning cards, once the day has started. The very first read of this look gives nothing: the
    Hub only notes what its first look finds, and the morning cards should appear on the first day too."""
    deps = get_deps()
    now = deps.clock.now().astimezone(SYDNEY)
    if deps.ledger.earlier_finds(KEY) == 0:
        return []
    # a job issued today that still has no technician is new: it gets its own card at any time of day
    items = [
        {"job": f"{NEW_JOB}:{line.job_id}", "why": _NEW_JOB_WHY}
        for line in await job_lines(deps)
        if line.state is JobState.NOT_SCHEDULED and line.issued == now.date()
    ]
    if now.time() >= deps.rules.day_start:
        day = now.date().isoformat()
        items.append({"job": f"{TO_SCHEDULE}:{day}", "why": _START_OF_DAY})
        items.append({"job": f"{BOARD}:{day}", "why": _START_OF_DAY})
    return items


async def run(job: CrewJob) -> CrewResult:
    match = _REF.fullmatch(job.job) if isinstance(job.job, str) else None
    if match is None:
        return CrewResult("failed", "That is not something this crew knows.")
    what = match.group(1) or match.group(3)
    try:
        step("Reading the jobs")
        deps = get_deps()
        today = deps.clock.now().astimezone(SYDNEY).date()  # the day in the reference is never trusted
        lines = await job_lines(deps)
        if what == BOARD:
            job_board_card(lines, today)
            return CrewResult("done", "The job board is up to date.", fingerprint=job.job)
        if what == TO_SCHEDULE:
            waiting = [line for line in lines if line.state is JobState.NOT_SCHEDULED]
            jobs_to_schedule_card(waiting, today)
            return CrewResult(
                "done", f"{len(waiting)} jobs are waiting for a technician.", fingerprint=job.job
            )
        wanted = int(match.group(4))
        line = next((entry for entry in lines if entry.job_id == wanted), None)
        if line is None:
            stopped_card("That job was not found", "Redmen Ops cannot see a job with that number.", job.job)
            return CrewResult("done", "That job was not found.")
        job_card(line, new=what == NEW_JOB)
        return CrewResult("done", "The card for this job is up to date.", fingerprint=job.job)
    except Exception as error:
        log_failure(log, "job board", error)
        try:
            stopped_card("Could not read the jobs", "Something went wrong. Ask Redmen Ops again.", job.job)
        except Exception as second:
            log_failure(log, "telling staff about a failure", second)
        return CrewResult("failed", _FAILED)
