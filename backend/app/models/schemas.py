"""API request and response schemas."""

from typing import Literal, Optional

from pydantic import BaseModel, Field

DetailLevel = Literal["low", "medium", "high", "ultra"]
RampPreset = Literal["standard", "detailed", "blocks", "minimal"]


class RootResponse(BaseModel):
    """Response payload for the root endpoint."""

    name: str
    version: str
    status: str = "running"
    phase: str = "v1.0 - Production Ready"
    docs_url: Optional[str] = "/docs"


class HealthResponse(BaseModel):
    """Response payload for the health check endpoint."""

    status: str = "ok"
    service: str
    version: str
    environment: str


class ConvertMetadata(BaseModel):
    """Metadata describing the source image, settings, and rendered ASCII output."""

    filename: Optional[str] = None
    source_format: str
    source_width: int
    source_height: int
    exif_orientation_applied: bool = False
    ascii_width: int
    ascii_height: int
    character_count: int
    png_width: int
    png_height: int
    font_name: str
    font_size: int
    char_aspect_ratio: float
    ramp_name: str
    ramp_length: int
    detail_level: DetailLevel
    inverted: bool
    background_color: str
    foreground_color: str
    line_spacing: float
    letter_spacing: int
    padding: int
    brightness: float
    contrast: float
    sharpness: float
    processing_time_ms: float


class ConvertResponse(BaseModel):
    """Structured response payload for POST /api/convert."""

    status: str = Field(default="success")
    ascii_art: str
    image_base64: str
    image_data_url: str
    image_format: str = Field(default="png")
    metadata: ConvertMetadata


class ExportPngRequest(BaseModel):
    """Request payload for rendering an already-generated ASCII portrait at export scale."""

    ascii_art: str = Field(..., min_length=1, max_length=250_000)
    filename: Optional[str] = Field(default=None, max_length=180)
    scale: int = Field(default=1, ge=1, le=3)
    font_size: int = Field(default=14, ge=6, le=28)
    line_spacing: float = Field(default=1.0, ge=0.8, le=2.0)
    letter_spacing: int = Field(default=0, ge=0, le=12)
    padding: int = Field(default=24, ge=0, le=120)
    background_color: str = Field(default="#0b1120")
    foreground_color: str = Field(default="#e2e8f0")


class ShareStatusResponse(BaseModel):
    """Reports whether cloud sharing is configured without leaking secrets."""

    configured: bool
    max_share_size_mb: int


class ShareCreateRequest(BaseModel):
    """Request payload to publicly share only the generated ASCII PNG artwork."""

    image_base64: str = Field(..., min_length=16, max_length=20_000_000)
    ascii_art: Optional[str] = Field(default=None, max_length=250_000)
    original_filename: Optional[str] = Field(default=None, max_length=160)
    title: Optional[str] = Field(default=None, max_length=120)
    metadata: Optional[dict] = Field(default=None)


class ShareCreateResponse(BaseModel):
    """Response returned once after creating a public share (includes delete_token)."""

    share_id: str
    share_path: str
    share_url: str
    image_url: str
    delete_token: str
    original_filename: Optional[str] = None
    title: Optional[str] = None
    png_width: int
    png_height: int
    file_size_bytes: int
    created_at: str


class PublicShareResponse(BaseModel):
    """Publicly viewable shared ASCII portrait record (never exposes delete_token_hash)."""

    share_id: str
    image_url: str
    ascii_art: Optional[str] = None
    original_filename: Optional[str] = None
    title: Optional[str] = None
    png_width: int
    png_height: int
    file_size_bytes: int
    metadata: dict = Field(default_factory=dict)
    created_at: str


class ShareDeleteResponse(BaseModel):
    """Confirmation returned after authorized share deletion."""

    status: str = "deleted"
    share_id: str
    storage_cleaned: bool = True
