"""
Root conftest.py — ensures the project root is on sys.path so
all `backend.*` and `frontend.*` imports resolve correctly during tests.
"""
import sys
import os

# Add the workspace root to sys.path
sys.path.insert(0, os.path.dirname(__file__))
