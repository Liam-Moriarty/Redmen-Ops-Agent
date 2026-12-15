"""Scheduling crew: proposes a technician and a day for each new job. No model, no writes.

It checks who is qualified (the Whiteboard list) and who is free, and posts one card per job. Staff book
the visit in Simpro by hand; Redmen Ops never books anything. Once a technician is booked, the job is no
longer waiting and the look stops listing it.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from redadair_hub_agent import CrewJob, CrewResult, step

from redmen_ops.cards import schedule_card, stopped_card
from redmen_ops.clock import SYDNEY
from redmen_ops.crews.common import log_failure
from redmen_ops.deps import Deps, get_deps
from redmen_ops.domain.simpro_models import Job
from redmen_ops.logging_config import get_logger
from redmen_ops.watch.assemble import safe_text
from redmen_ops.watch.availability import Proposal, propose
from redmen_ops.watch.jobs import JobState, job_lines

log = get_logger(__name__)

KEY = "scheduling"
CLAIM = "schedule_proposal"
_REF = re.compile(r"schedule:(\d{1,10})", re.ASCII)
# asked for by the Client notice crew when staff answer "Different date" on a client's reply
_RESCHEDULE = re.compile(r"reschedule:(\d{1,10}):(\d{4}-\d{2}-\d{2})", re.ASCII)
_WHY = "A job waiting for a technician"
_FAILED = "Something went wrong proposing a technician. Nothing was changed."


async def waiting_job_ids(deps: Deps) -> list[int]:
    """Jobs with no real technician booked, at the waiting stage, issued recently (rule 2, confirmed by
    Fernando, 10 Dec 2026), in job-number order."""
    rules = deps.rules.scheduling
    today = deps.clock.now().astimezone(SYDNEY).date()
    oldest = today - timedelta(days=rules.issued_days_back)
    jobs = {job.id: job for job in await deps.simpro.list_jobs()}
    found = []
    for line in await job_lines(deps):
        job = jobs.get(line.job_id)
        if job is None or line.state is not JobState.NOT_SCHEDULED or job.stage != rules.waiting_stage:
            continue
        if job.date_issued is None or not oldest <= job.date_issued <= today:
            continue
        found.append(job.id)
    return sorted(found)


async def find() -> list[dict[str, str]]:
    """One item per waiting job. The very first read gives nothing: the Hub only notes what its first look
    finds, so jobs already waiting when Redmen Ops is connected get their proposal from the second look on."""
    deps = get_deps()
    if deps.ledger.earlier_finds(KEY) == 0:
        return []
    return [{"job": f"schedule:{job_id}", "why": _WHY} for job_id in await waiting_job_ids(deps)]


async def run(job: CrewJob) -> CrewResult:
    match = _REF.fullmatch(job.job) if isinstance(job.job, str) else None
    asked_for: date | None = None
    if match is None:
        again = _RESCHEDULE.fullmatch(job.job) if isinstance(job.job, str) else None
        try:
            asked_for = date.fromisoformat(again.group(2)) if again is not None else None
        except ValueError:
            asked_for = None
        if again is None or asked_for is None:
            return CrewResult("failed", "That is not a job this crew knows.")
        return await _reschedule(job, int(again.group(1)), asked_for)
    job_id = int(match.group(1))
    claimed: Deps | None = None
    try:
        step("Checking who is free")
        deps = get_deps()
        today = deps.clock.now().astimezone(SYDNEY).date()
        record = await deps.simpro.get_job(job_id)
        if record is None:
            stopped_card("That job was not found", "Redmen Ops cannot see a job with that number.", job.job)
            return CrewResult("done", "That job was not found.")
        line = next((entry for entry in await job_lines(deps) if entry.job_id == job_id), None)
        if line is not None and line.state is not JobState.NOT_SCHEDULED:
            return CrewResult("done", "A technician is already booked on this job.")
        if not deps.ledger.claim(job_id, CLAIM):
            return CrewResult("done", "A technician was already proposed for this job.")
        claimed = deps
        proposal = await propose(record, today, deps)
        await _post_proposal(deps, record, proposal)
        claimed = None
        if proposal.day is None:
            return CrewResult("done", nobody_text(proposal), fingerprint=job.job)
        return CrewResult("done", "A technician and a day are proposed.", fingerprint=job.job)
    except Exception as error:
        return _failed(job, job_id, error)
    finally:
        if claimed is not None:  # nothing was posted: let a later look try again
            claimed.ledger.release(job_id, CLAIM)


async def _reschedule(job: CrewJob, job_id: int, asked_for: date) -> CrewResult:
    """The client asked for another date (a staff answer on the reply card): propose again from that date.

    No claim: the job is already booked, and each date the client asks for gets its own proposal."""
    try:
        step("Checking who is free")
        deps = get_deps()
        proposal = await propose_for_new_date(deps, job_id, asked_for)
        if proposal is None:
            stopped_card("That job was not found", "Redmen Ops cannot see a job with that number.", job.job)
            return CrewResult("done", "That job was not found.")
        if proposal.day is None:
            return CrewResult("done", nobody_text(proposal), fingerprint=job.job)
        return CrewResult("done", "A technician and a day are proposed.", fingerprint=job.job)
    except Exception as error:
        return _failed(job, job_id, error)


async def propose_for_new_date(deps: Deps, job_id: int, asked_for: date) -> Proposal | None:
    """Propose again from the date the client asked for and post the card. None when the job is not found.

    Used by the `reschedule:` run and by the Client notice crew's button press (the Hub drops crew requests
    made on a card decision, but posts the cards the press itself makes)."""
    today = deps.clock.now().astimezone(SYDNEY).date()
    record = await deps.simpro.get_job(job_id)
    if record is None:
        return None
    proposal = await propose(record, today, deps, asked_for=asked_for)
    await _post_proposal(deps, record, proposal, asked_for)
    return proposal


async def _post_proposal(deps: Deps, record: Job, proposal: Proposal, asked_for: date | None = None) -> None:
    site = await deps.simpro.get_site(record.site.id)
    site_name = safe_text(site.name if site is not None else record.site.name)
    cleaned = record.model_copy(update={"name": safe_text(record.name)})
    schedule_card(cleaned, site_name, proposal, asked_for=asked_for)


def nobody_text(proposal: Proposal) -> str:
    """What the crew says when it proposes no day."""
    if proposal.nobody_qualifies:
        return "No technician has the skills, certificate or licence for this job."
    if proposal.after_due:
        return "Nobody is free in the days searched from the date asked for."
    return "Nobody is free before the due date."


def _failed(job: CrewJob, job_id: int, error: Exception) -> CrewResult:
    log_failure(log, "scheduling", error)
    try:
        stopped_card(
            "Could not propose a technician",
            "Something went wrong, so nothing was proposed. Schedule this job by hand in Simpro.",
            job.job,
            job_number=job_id,
        )
    except Exception as second:
        log_failure(log, "telling staff about a failure", second)
    return CrewResult("failed", _FAILED)
