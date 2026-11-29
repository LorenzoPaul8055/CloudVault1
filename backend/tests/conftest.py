
import os

# Disable automatic table creation when
# pytest initializes the FastAPI application.
#
# This environment variable must be set
# before app.main is imported.

os.environ["CLOUDVAULT_CREATE_TABLES"] = "0"
