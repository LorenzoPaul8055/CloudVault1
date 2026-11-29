
import os

from contextlib import asynccontextmanager

from fastapi import (
    FastAPI,
    HTTPException,
    Request,
)

from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database.database import Base, engine

# Register all existing SQLAlchemy models
from app.models.user import User
from app.models.file import File
from app.models.folder import Folder
from app.models.share import FileShare

# Existing CloudVault routes
from app.routes.auth import router as auth_router
from app.routes.files import router as files_router
from app.routes.folders import router as folders_router
from app.routes.shares import router as shares_router
from app.routes.dashboard import router as dashboard_router


# ==========================================
# ENVIRONMENT SETTINGS
# ==========================================

ENVIRONMENT = os.getenv(
    "CLOUDVAULT_ENVIRONMENT",
    "development",
).strip().lower()

IS_PRODUCTION = ENVIRONMENT == "production"


# ==========================================
# APPLICATION LIFESPAN
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    create_tables = os.getenv(
        "CLOUDVAULT_CREATE_TABLES",
        "1",
    ) == "1"

    # Production databases should be
    # managed using reviewed migrations.
    if IS_PRODUCTION and create_tables:
        raise RuntimeError(
            "Production mode must not use automatic "
            "database table creation. "
            "Set CLOUDVAULT_CREATE_TABLES=0 after "
            "establishing Alembic migrations."
        )

    if create_tables:
        Base.metadata.create_all(bind=engine)

    yield


# ==========================================
# CREATE FASTAPI APPLICATION
# ==========================================

def create_app() -> FastAPI:

    # Swagger and OpenAPI remain available
    # in development, but are disabled
    # in production mode.

    app = FastAPI(
        title="CloudVault API",
        description=(
            "Secure Cloud File Storage Platform"
        ),
        version="1.0.0",
        lifespan=lifespan,

        docs_url=(
            None if IS_PRODUCTION else "/docs"
        ),

        redoc_url=(
            None if IS_PRODUCTION else "/redoc"
        ),

        openapi_url=(
            None
            if IS_PRODUCTION
            else "/openapi.json"
        ),
    )

    # ======================================
    # CORS CONFIGURATION
    # ======================================

    if IS_PRODUCTION:
        configured_origins = os.getenv(
            "CLOUDVAULT_ALLOWED_ORIGINS",
            "",
        )

        allowed_origins = [
            origin.strip()
            for origin in configured_origins.split(",")
            if origin.strip()
        ]
    else:
        allowed_origins = [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8090",
            "http://127.0.0.1:8090",
        ]

    app.add_middleware(
        CORSMiddleware,

        allow_origins=allowed_origins,

        allow_credentials=False,

        allow_methods=[
            "GET",
            "POST",
            "PUT",
            "PATCH",
            "DELETE",
            "OPTIONS",
        ],

        allow_headers=[
            "Authorization",
            "Content-Type",
        ],

        expose_headers=[
            "Content-Disposition",
        ],
    )

    # ======================================
    # SECURITY RESPONSE HEADERS
    # ======================================

    @app.middleware("http")
    async def security_headers(
        request: Request,
        call_next,
    ):

        response = await call_next(request)

        response.headers[
            "X-Content-Type-Options"
        ] = "nosniff"

        response.headers[
            "X-Frame-Options"
        ] = "DENY"

        response.headers[
            "Referrer-Policy"
        ] = "no-referrer"

        response.headers[
            "Permissions-Policy"
        ] = (
            "camera=(), microphone=(), "
            "geolocation=()"
        )

        private_prefixes = (
            "/auth",
            "/files",
            "/folders",
            "/shares",
            "/dashboard",
        )

        if request.url.path.startswith(
            private_prefixes
        ):
            response.headers[
                "Cache-Control"
            ] = "no-store"

        return response

    # ======================================
    # EXISTING API ROUTES
    # ======================================

    app.include_router(auth_router)
    app.include_router(files_router)
    app.include_router(folders_router)
    app.include_router(shares_router)
    app.include_router(dashboard_router)

    # ======================================
    # HOME
    # ======================================

    @app.get("/")
    def home():
        return {
            "message": "CloudVault API Running"
        }

    # ======================================
    # HEALTH CHECK
    # ======================================

    @app.get("/health")
    def health():
        return {
            "status": "OK",
            "service": "cloudvault-api",
        }

    # ======================================
    # DATABASE READINESS
    # ======================================

    @app.get("/health/ready")
    def readiness():

        try:
            with engine.connect() as connection:
                connection.execute(
                    text("SELECT 1")
                )

        except SQLAlchemyError:

            raise HTTPException(
                status_code=503,
                detail="Database is not ready",
            )

        return {
            "status": "ready",
            "database": "connected",
        }

    return app


app = create_app()
