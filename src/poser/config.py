import os

from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
MODEL_NAME = os.environ.get("POSER_MODEL", "claude-sonnet-5")
DB_PATH = os.environ.get("POSER_DB_PATH", "poser.db")
