import os
from flask import Flask, jsonify
from flask_cors import CORS
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from app.config import Config
from app.core.errors import ApiError
from dotenv import load_dotenv

load_dotenv()

db = SQLAlchemy()
migrate = Migrate()

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    CLIENT_URL = os.environ.get('CLIENT_URL')
    CORS(
        app,
        resources={r"/api/*": {"origins": CLIENT_URL, "supports_credentials": True}},
    )

    db.init_app(app)
    Migrate(app, db)

    # "import app.models" would shadow the Flask instance above.
    from app import models  # noqa: F401

    from app.routes.auth_routes import auth_bp
    from app.routes.status import status_bp

    app.register_blueprint(status_bp, url_prefix="/api")
    app.register_blueprint(auth_bp)

    @app.errorhandler(ApiError)
    def handle_api_error(error: ApiError):
        payload = {"error": {"code": error.code, "message": error.message}}
        return jsonify(payload), error.http_status

    return app
