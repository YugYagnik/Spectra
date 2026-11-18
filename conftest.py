"""
Root conftest.py — makes the project root importable by pytest so that
``from src.xxx import ...`` works without manual PYTHONPATH setup.
"""
import sys
import os

# Ensure the workspace root is on sys.path when pytest discovers tests.
sys.path.insert(0, os.path.dirname(__file__))
