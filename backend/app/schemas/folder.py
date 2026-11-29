
from pydantic import BaseModel, Field, field_validator


class FolderName(BaseModel):
    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def validate_folder_name(cls, value: str) -> str:
        value = value.strip()

        if not value or value in {".", ".."}:
            raise ValueError("Enter a valid folder name")

        if any(char in "/\\" or ord(char) < 32 for char in value):
            raise ValueError(
                "Folder names cannot contain slashes or control characters"
            )

        return value


class FolderCreate(FolderName):
    parent_id: int | None = Field(default=None, gt=0)


class FolderRename(FolderName):
    pass


class FolderMove(BaseModel):
    parent_id: int | None = Field(default=None, gt=0)


class FileMove(BaseModel):
    folder_id: int | None = Field(default=None, gt=0)
