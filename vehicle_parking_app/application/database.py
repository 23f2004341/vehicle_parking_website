from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

# Helper function to initialize database tables
# Call this from your app initialization

def init_db(app):
    db.init_app(app)
    with app.app_context():
        db.create_all()

