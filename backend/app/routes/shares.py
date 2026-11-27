from app.config import settings
import base64
import binascii
import uuid
from typing import Optional
from pydantic import BaseModel, Field, field_validator
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from app.deps import get_db
from app.storage import DepsDB

router = APIRouter()

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _decode_png_base64(value: str) -> bytes:
    payload = value.strip()
    if payload.startswith("data:"):
        if not payload.startswith("data:image/png;base64,"):
            raise ValueError("png_base64 data URI must use image/png;base64")
        payload = payload.split(",", 1)[1]
    raw_bytes = base64.b64decode(payload, validate=True)
    if not raw_bytes.startswith(_PNG_MAGIC):
        raise ValueError("png_base64 must encode a valid PNG image")
    return raw_bytes


class CreateShareRequest(BaseModel):
    username: str = Field(default="user", max_length=100)
    svg_data: str = Field(..., max_length=2_000_000)
    png_base64: Optional[str] = Field(default="", max_length=5_000_000)
    title: Optional[str] = Field(default="", max_length=200)

    @field_validator("svg_data")
    @classmethod
    def validate_svg_data(cls, svg: str) -> str:
        if "<svg" not in svg.lower():
            raise ValueError("svg_data must contain an <svg> element")
        return svg

    @field_validator("png_base64")
    @classmethod
    def validate_png_base64(cls, png_base64: Optional[str]) -> str:
        if not png_base64:
            return ""
        try:
            _decode_png_base64(png_base64)
        except (ValueError, binascii.Error) as exc:
            raise ValueError(f"Invalid PNG payload: {exc}") from exc
        return png_base64

class Share(BaseModel):
    share_id: str
    page_url: str
    svg_url: str
    png_url: str
    og_url: str
    markdown: str


@router.post("/api/shares", response_model=Share)
@router.post("/api/share", response_model=Share)
async def create_share_endpoint(
    req: CreateShareRequest,
    request: Request,
    db: DepsDB = Depends(get_db),
):
    share_id = f"s_{uuid.uuid4().hex[:8]}"
    await db.create_share(
        username=req.username,
        base64=req.png_base64 or "",
        svg_data=req.svg_data,
        share_id=share_id,
    )



    if settings.app_public_url:
        base_url = settings.app_public_url.rstrip("/")
    else:
        base_url = str(request.base_url).rstrip("/")
      
    page_url = f"{base_url}/s/{share_id}"
    svg_url = f"{base_url}/s/{share_id}/cloud.svg"
    png_url = f"{base_url}/s/{share_id}/cloud.png"
    og_url = png_url

    title = req.title or f"{req.username}'s Tech Stack"
    markdown = f"[![{title}]({svg_url})]({page_url})"

    return Share(
        share_id=share_id,
        page_url=page_url,
        svg_url=svg_url,
        png_url=png_url,
        og_url=og_url,
        markdown=markdown,
    )


@router.get("/s/{share_id}/cloud.svg")
async def share_cloud_svg(share_id: str, db: DepsDB = Depends(get_db)):
    svg_data = await db.fetch_svg(share_id)
    if not svg_data:
        raise HTTPException(status_code=404, detail="Share not found")
    return Response(
        content=svg_data,
        media_type="image/svg+xml",
        headers={
            "Cache-Control": "public, max-age=86400",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
            "Content-Disposition": "inline",
        },
    )


@router.get("/s/{share_id}/cloud.png")
@router.get("/s/{share_id}/og.png")
async def share_cloud_png(share_id: str, db: DepsDB = Depends(get_db)):
    raw_b64 = await db.fetch_png(share_id)
    if not raw_b64:
        raise HTTPException(status_code=404, detail="PNG not available for this share")

    try:
        png_bytes = _decode_png_base64(raw_b64)
        return Response(
            content=png_bytes,
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=86400"},
        )
    except (ValueError, binascii.Error):
        raise HTTPException(status_code=422, detail="Invalid PNG image data")


@router.get("/s/{share_id}", response_class=HTMLResponse)
async def public_share_page(
    share_id: str,
    request: Request,
    db: DepsDB = Depends(get_db),
):
    svg_data = await db.fetch_svg(share_id)
    if not svg_data:
        raise HTTPException(status_code=404, detail="Share not found")

    base_url = settings.app_public_url.rstrip("/") if settings.app_public_url else str(request.base_url).rstrip("/")
    og_url = f"{base_url}/s/{share_id}/cloud.png"
    svg_url = f"{base_url}/s/{share_id}/cloud.svg"

    og_image_tags = ""
    if await db.fetch_png(share_id):
        og_image_tags = (
            f'  <meta property="og:image" content="{og_url}" />\n'
            f'  <meta name="twitter:image" content="{og_url}" />\n'
        )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Tech Stack Cloud — LibCloud</title>
  <meta property="og:title" content="Tech Stack Cloud — LibCloud" />
  <meta property="og:description" content="View this developer's interactive dependency logo cloud." />
{og_image_tags}  <meta name="twitter:card" content="summary_large_image" />
  <style>
    body {{
      margin: 0;
      background: #090d16;
      color: #e2e8f0;
      font-family: system-ui, -apple-system, sans-serif;
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      padding: 24px;
      box-sizing: border-box;
    }}
    .container {{
      max-width: 960px;
      width: 100%;
      text-align: center;
    }}
    .cloud-box {{
      background: #0f172a;
      border: 1px solid #1e293b;
      border-radius: 16px;
      padding: 24px;
      margin: 20px 0;
      box-shadow: 0 10px 40px rgba(0,0,0,0.5);
    }}
    .cloud-box img {{
      max-width: 100%;
      height: auto;
    }}
    a.btn {{
      display: inline-block;
      margin-top: 12px;
      background: #38bdf8;
      color: #0f172a;
      font-weight: 600;
      padding: 10px 20px;
      border-radius: 8px;
      text-decoration: none;
    }}
  </style>
</head>
<body>
  <div class="container">
    <div class="cloud-box">
      <img src="{svg_url}" alt="Logo Cloud" />
    </div>
    <a class="btn" href="/">Generate Your Own Cloud →</a>
  </div>
</body>
</html>"""
    return HTMLResponse(content=html)

