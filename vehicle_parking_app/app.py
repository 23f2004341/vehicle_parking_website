from flask import Flask
from application.database import db
from application.models import User  # Import User model
from werkzeug.security import generate_password_hash
from application.config import Config  # Import config
app = None

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.debug = True
    db.init_app(app)
    app.app_context().push()
    # Create tables if not exist
    with app.app_context():
        db.create_all()
        # Add admin user if not present
        admin = User.query.filter_by(is_admin=True).first()
        if not admin:
            hashed_admin_pw = generate_password_hash("admin")
            admin_user = User(username="admin", password=hashed_admin_pw, is_admin=True)
            db.session.add(admin_user)
            db.session.commit()
    return app

app = create_app()
from application.controllers import *   # step 2


if __name__ == "__main__":
    app.run()