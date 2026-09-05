from flask import Flask, jsonify
from config import Config
from database import close_db, check_db_connection
from routes import api_bp

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # Register DB teardown handler
    app.teardown_appcontext(close_db)

    # Register API blueprint for CRUD and business endpoints
    app.register_blueprint(api_bp)

    @app.route("/health", methods=["GET"])
    def health_check():
        db_ok, db_err = check_db_connection()
        response_data = {
            "status": "healthy" if db_ok else "unhealthy",
            "service": Config.SERVICE_NAME,
            "database": "connected" if db_ok else f"disconnected: {db_err}",
            "tables_owned": ["CAR_PRODUCTION", "PRODUCTION_SECTION", "SECTION_PROGRESS"]
        }
        status_code = 200 if db_ok else 503
        return jsonify(response_data), status_code

    return app

app = create_app()

if __name__ == "__main__":
    app.run(port=Config.PORT, debug=Config.DEBUG)
