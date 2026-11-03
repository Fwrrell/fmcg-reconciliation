from flask import Blueprint, jsonify

status_bp = Blueprint('status', __name__)

@status_bp.route('/status', methods=['GET'])
def get_status():
    return jsonify({
        "status": "OK",
        "message": "Connection Backend Success!"
    })
