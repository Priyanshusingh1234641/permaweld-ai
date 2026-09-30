from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai

router = APIRouter()


class GenerateContentRequest(BaseModel):
    topic: str
    num_slides: int = 8


@router.post("/generate-content")
async def generate_content(body: GenerateContentRequest):
    from presentation_maker import generate_ppt_content
    content = await run_in_threadpool(generate_ppt_content, body.topic, body.num_slides)
    return content


class BuildRequest(BaseModel):
    content: dict


@router.post("/build")
async def build(body: BuildRequest):
    from presentation_maker import build_presentation
    pptx_bytes = await run_in_threadpool(build_presentation, body.content)
    title = str(body.content.get("title", "Presentation")).replace(" ", "_")
    return Response(
        content=pptx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": f'attachment; filename="{title}.pptx"'},
    )
