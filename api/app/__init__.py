from pathlib import Path

from dotenv import load_dotenv

# api/.env is optional; variables already in the environment win
load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
