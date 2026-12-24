import os

from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_cors import CORS
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from werkzeug.exceptions import HTTPException

from app.config import Config
from app.core.errors import ApiError

load_dotenv()

db = SQLAlchemy()
migrate = Migrate()


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    CLIENT_URL = os.environ.get("CLIENT_URL")
    CORS(
        app,
        resources={r"/api/*": {"origins": CLIENT_URL, "supports_credentials": True}},
    )

    db.init_app(app)
    Migrate(app, db)

    from app.routes.admin_routes import admin_bp, divisions_bp, tax_bp
    from app.routes.auth_routes import auth_bp
    from app.routes.claim_routes import claim_bp
    from app.routes.cn_routes import cn_bp
    from app.routes.cn_usage_routes import cn_usage_bp
    from app.routes.import_routes import import_bp
    from app.routes.intake_routes import intake_bp
    from app.routes.promo_routes import promo_bp
    from app.routes.realisasi_routes import realisasi_bp
    from app.routes.rekap_routes import rekap_bp
    from app.routes.status import status_bp

    app.register_blueprint(status_bp, url_prefix="/api")
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(divisions_bp)
    app.register_blueprint(tax_bp)
    app.register_blueprint(promo_bp)
    app.register_blueprint(intake_bp)
    app.register_blueprint(import_bp)
    app.register_blueprint(realisasi_bp)
    app.register_blueprint(claim_bp)
    app.register_blueprint(cn_bp)
    app.register_blueprint(cn_usage_bp)
    app.register_blueprint(rekap_bp)

    @app.errorhandler(ApiError)
    def handle_api_error(error: ApiError):
        err_body = {"code": error.code, "message": error.message}
        if error.details is not None:
            err_body["details"] = error.details
        return jsonify({"error": err_body}), error.http_status

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        payload = {"error": {"code": error.name, "message": error.description}}
        return jsonify(payload), error.code

    return app
