
from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    func,
    text,
)

from app.database.database import Base


class FileShare(Base):
    __tablename__ = "file_shares"

    id = Column(Integer, primary_key=True)

    file_id = Column(
        Integer,
        ForeignKey("files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    owner_email = Column(String, nullable=False, index=True)

    share_type = Column(String(10), nullable=False)

    token_hash = Column(String(64), nullable=True, unique=True)

    recipient_email = Column(String, nullable=True, index=True)

    password_hash = Column(String, nullable=True)

    expires_at = Column(DateTime(timezone=True), nullable=False)

    max_downloads = Column(
        Integer,
        nullable=False,
        server_default=text("10"),
    )

    download_count = Column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )

    revoked_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        CheckConstraint(
            "(share_type = 'link' "
            "AND token_hash IS NOT NULL "
            "AND recipient_email IS NULL) "
            "OR (share_type = 'user' "
            "AND token_hash IS NULL "
            "AND recipient_email IS NOT NULL "
            "AND password_hash IS NULL)",
            name="ck_file_shares_type",
        ),
        CheckConstraint(
            "max_downloads BETWEEN 1 AND 1000 "
            "AND download_count >= 0",
            name="ck_file_shares_downloads",
        ),
    )
