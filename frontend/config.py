"""
Frontend configuration — single source of truth for backend URL.
"""

import os

BACKEND_URL: str = os.getenv("BACKEND_URL", "http://localhost:8080")
