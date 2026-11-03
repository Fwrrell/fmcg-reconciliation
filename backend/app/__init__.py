from flask import Flask
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from app.config import Config

import os

db = SQLAlchemy()

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    CORS(app, resources={r"/api/*": {"origins": os.environ.get('CLIENT_URL')}})

    db.init_app(app)

    from app.routes.status import status_bp
    app.register_blueprint(status_bp, url_prefix='/api')

    return app
