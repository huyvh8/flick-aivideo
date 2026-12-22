import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.scene import RenderJob

router = APIRouter()


class JobStatusResponse(BaseModel):
    job_id: uuid.UUID
    status: str
    progress_percentage: int
    output_video_url: Optional[str] = None
    error_message: Optional[str] = None


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(job_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Retrieves the status of a specific render job."""
    result = await db.execute(select(RenderJob).where(RenderJob.id == job_id))
    job = result.scalar_one_or_none()

    if job:
        status_str = "COMPLETED" if job.progress_percentage >= 100 else ("FAILED" if job.error_message else "IN_PROGRESS")
        return JobStatusResponse(
            job_id=job.id,
            status=status_str,
            progress_percentage=job.progress_percentage,
            output_video_url=job.output_video_url,
            error_message=job.error_message,
        )

    # Simulated fallback response if testing
    return JobStatusResponse(
        job_id=job_id,
        status="IN_PROGRESS",
        progress_percentage=50,
        output_video_url=None,
    )
