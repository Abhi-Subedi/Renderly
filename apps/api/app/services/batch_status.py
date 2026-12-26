"""Batch status computation shared by the API and the render worker."""

FINAL_CHILD_STATUSES = ("completed", "partially_completed", "failed", "cancelled")
FINAL_BATCH_STATUSES = ("completed", "partially_completed", "failed", "cancelled")


def compute_batch_status(child_statuses: list[str]) -> str:
    if not child_statuses:
        return "queued"
    if any(s not in FINAL_CHILD_STATUSES for s in child_statuses):
        return "running" if any(s != "queued" for s in child_statuses) else "queued"
    completed = child_statuses.count("completed")
    if completed == len(child_statuses):
        return "completed"
    if completed > 0:
        return "partially_completed"
    if all(s == "cancelled" for s in child_statuses):
        return "cancelled"
    return "failed"
