"""Flask configuration for JobPilot AI MVP"""
import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent / '.env')

class Config:
    # Load secret key from environment or use a default (not for production)
    SECRET_KEY = os.getenv('FLASK_SECRET_KEY', 'dev-secret-key')
    # Folder to store uploaded CVs
    BASE_DIR = Path(__file__).resolve().parent
    UPLOAD_FOLDER = os.getenv('UPLOAD_FOLDER', str(BASE_DIR / 'uploads'))
    # Allowed extensions for CV files
    ALLOWED_EXTENSIONS = {'.pdf', '.docx'}
    # Maximum upload size (e.g., 5 MB)
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    # Database URI placeholder (to be filled later)
    SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL', '')
