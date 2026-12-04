"""Small local fixture with a polling gate and independent write and settlement."""

import argparse
import json


class Worker:
    def __init__(self):
        self.sequence = 0
        self.index = {}
        self.acknowledged = set()

    def tick(self, event_id, credential_usable, fail_write):
        self.sequence += 1
        if not credential_usable:
            return "paused"
        if fail_write:
            return "retry"
        self.index[event_id] = "indexed"
        self.acknowledged.add(event_id)
        return "acknowledged"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=("success", "recover"))
    scenario = parser.parse_args().scenario
    worker = Worker()
    ticks = [(True, False)]
    if scenario == "recover":
        ticks = [(False, False), (True, True), (True, False)]

    for credential_usable, fail_write in ticks:
        outcome = worker.tick("event-local", credential_usable, fail_write)
        print(json.dumps({"outcome": outcome, "settled": "event-local" in worker.acknowledged}))


if __name__ == "__main__":
    main()
