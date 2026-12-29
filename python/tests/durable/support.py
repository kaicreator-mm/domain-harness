"""Ephemeral policy and declarations. No external service or training."""

import os
import time

from domain_harness.codec import DurableRebindManifest, accepted, rejected


class Policy:
    def __init__(self):
        self.denied = set()
        self.clock = int(time.time() * 1000)
        self.owner = {
            "id": "worker",
            "hostId": "here",
            "processId": os.getpid(),
            "incarnationNonce": "first",
        }
        self.continuity = True
        self.stopped = False

    def currentOwner(self):
        return dict(next(self.owners) if hasattr(self, "owners") else self.owner)

    def trustedNow(self):
        return accepted({"wallMs": self.clock, "sourceId": "test"})

    def authorize(self, req):
        return (
            rejected("SCOPE_DENIED") if req["action"] in self.denied else accepted(True)
        )

    def confirmContinuity(self, identity):
        return accepted(True) if self.continuity else rejected("RESTORE_UNPROVEN")

    def confirmFormerStopped(self, previous):
        return accepted(True) if self.stopped else rejected("OWNER_BUSY")

    def confirmExclusiveMaintenance(self, identity):
        return accepted(True)

    def verifyCurrentness(self, subject):
        return accepted(True)


def options(path, declarations=None):
    return {
        "path": str(path),
        "namespace": "test-app",
        "storeId": "store-1",
        "policy": Policy(),
        "declarations": declarations or DurableRebindManifest.declare(lambda r: None),
    }
