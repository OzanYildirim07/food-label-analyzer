from pydantic import BaseModel, Field


class HealthResponse(BaseModel):

    status: str = Field(..., examples=["ok"])
    app_name: str = Field(..., description="Merkezi yapılandırmadan gelen uygulama adı")
    version: str = Field(..., description="API sürümü")
    environment: str = Field(..., description="Çalışma ortamı")


class ApiInfoResponse(BaseModel):

    app_name: str
    tagline: str
    version: str
    api_prefix: str
    implemented_stage: str
    planned_endpoints: list[str]
