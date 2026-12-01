"""One-shot scheduler entry point for Render Cron or another approved scheduler.

Run with:
    python -m workers.placement_followup_scheduler

Requires RECRU_DATABASE_BACKEND=postgres and DATABASE_URL in production.
This command only enqueues internal outbox events; it never sends messages.
"""
import json
from placement_followups import enqueue_due_followups

def main() -> int:
    result = enqueue_due_followups()
    print(json.dumps({"task": "placement_followup_enqueue", **result}, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
