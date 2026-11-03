import os
from flask import Flask
from flask_cors import CORS
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from app.config import Config
from dotenv import load_dotenv

load_dotenv()

db = SQLAlchemy()
migrate = Migrate()

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    CLIENT_URL = os.environ.get('CLIENT_URL')
    CORS(app, resources={r"/api/*": {"origins": CLIENT_URL}})

    db.init_app(app)
    Migrate(app, db)

    with app.app_context():
        from app.models.user import AppUser, Division, UserDivision, AuthSession

    from app.routes.status import status_bp
    app.register_blueprint(status_bp, url_prefix="/api")

    return app
