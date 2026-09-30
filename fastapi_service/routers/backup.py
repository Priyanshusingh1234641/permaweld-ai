from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai

router = APIRouter()


@router.get("/stats")
def stats():
    from backup_system import get_backup_stats
    return get_backup_stats()


@router.get("/list")
def list_backups_route():
    from backup_system import list_backups
    backups = list_backups()
    for b in backups:
        b["timestamp"] = b["timestamp"].isoformat()
    return {"backups": backups}


@router.post("/run")
def run(backup_type: str = "manual"):
    from backup_system import run_backup
    return run_backup(backup_type)


class RestoreRequest(BaseModel):
    zip_path: str


@router.post("/restore")
def restore(body: RestoreRequest):
    from backup_system import restore_backup
    result = restore_backup(body.zip_path)
    if result.get("status") == "failed":
        raise HTTPException(status_code=400, detail=result.get("error", "Restore failed"))
    return result
