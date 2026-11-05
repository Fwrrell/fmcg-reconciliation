import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY')
    if not SECRET_KEY:
        raise ValueError("No SECRET_KEY, check .env file")
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL')
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    JWT_ACCESS_TOKEN_EXPIRES = 900  #15 menit

    REFRESH_IDLE_TTL = 3600
    REFRESH_ABSOLUTE_TTL = 43200

    COOKIE_SECURE = os.environ.get('APP_ENV') == 'production'
    COOKIE_SAMESITE = 'Lax'

    # The "__Secure-" prefix is only accepted over HTTPS.
    REFRESH_COOKIE_NAME = '__Secure-rt' if COOKIE_SECURE else 'rt'
