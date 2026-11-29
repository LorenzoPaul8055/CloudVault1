
from sqlalchemy import Column, ForeignKey, Index, Integer, String
from app.database.database import Base


class Folder(Base):
    __tablename__ = "folders"

    id = Column(Integer, primary_key=True)

    name = Column(String(100), nullable=False)

    owner_email = Column(String, nullable=False)

    parent_id = Column(
        Integer,
        ForeignKey("folders.id", ondelete="RESTRICT"),
        nullable=True,
    )

    __table_args__ = (
        Index(
            "uq_folders_owner_parent_name",
            "owner_email",
            "parent_id",
            "name",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
    )
