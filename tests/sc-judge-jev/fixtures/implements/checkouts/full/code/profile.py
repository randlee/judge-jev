"""PhaseProfile: the one method a plugin supplies to the dev/fix close handler (fixture for REQ-JEV-0231)."""

from typing import Protocol


class PhaseProfile(Protocol):
    def verify_dev_evidence(self, req, bead):
        """None when the evidence verifies, else the refusal."""
