
from sqlalchemy import Column, ForeignKey, Integer, String
from app.database.database import Base


class File(Base):
    __tablename__ = "files"

    id = Column(Integer, primary_key=True, index=True)

    filename = Column(String, nullable=False)

    filepath = Column(String, nullable=False)

    owner_email = Column(String, nullable=False)

    folder_id = Column(
        Integer,
        ForeignKey("folders.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
