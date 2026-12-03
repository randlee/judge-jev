"""The shared atm_bd task.close hook, dev/fix handler (fixture for REQ-JEV-0231; not atm-bd's code)."""

PASS_THROUGH = "pass-through"
NOT_APPLICABLE = "not-applicable"
NOT_REPRODUCIBLE = "not-reproducible"


def run(req, bead, profile, inbox):
    if bead.role in ("dev", "fix"):
        return task_close(req, bead, profile, inbox)
    return NOT_APPLICABLE


def task_close(req, bead, profile, inbox):
    match req.task_op.outcome:
        case "completed":
            evidence = req.fix_evidence()
            if isinstance(evidence, Refusal):
                return refused(evidence)
            if evidence == NOT_REPRODUCIBLE:
                return refused(
                    Refusal(
                        "FIX_EVIDENCE",
                        "a bug that will not reproduce closes as refused",
                    )
                )
            failed = profile.verify_dev_evidence(req, bead)
            if failed is not None:
                return refused(failed)
            if bead.status != "closed":
                return refused(
                    Refusal("BEAD_NOT_CLOSED", f"run `bd close {bead.id}` first")
                )
            if not inbox.clear(req.agent):
                return refused(
                    Refusal(
                        "INBOX_NOT_CLEAR", "read and clear your inbox, then close again"
                    )
                )
            return PASS_THROUGH
        case "refused" | "cancelled":
            if bead.claimed_by == req.agent:
                return refused(
                    Refusal(
                        "BEAD_STILL_CLAIMED", f"run `bd update {bead.id} --status open`"
                    )
                )
            return PASS_THROUGH


def refused(refusal):
    return {"answer": "refused", "error": refusal.code, "fix": refusal.fix}


class Refusal:
    def __init__(self, code, fix=""):
        self.code, self.fix = code, fix
