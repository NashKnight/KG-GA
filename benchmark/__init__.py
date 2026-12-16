"""Shared GA experiment paths and configurations."""
from pathlib import Path

BASE = Path(__file__).resolve().parent
WORK = BASE / 'work'
ARMS = ('graph', 'plain')
