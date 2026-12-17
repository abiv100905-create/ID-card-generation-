"""Provision the one administrator from backend/.env; never expose this via the web API."""
import os
from pathlib import Path
from dotenv import load_dotenv
from database import SessionLocal
from models import User
from security import hash_password

load_dotenv(Path(__file__).resolve().parent / ".env", override=True)
username = os.getenv("ADMIN_USERNAME")
password = os.getenv("ADMIN_PASSWORD")
email = os.getenv("ADMIN_EMAIL")
if not username or not password or len(password) < 12 or not email:
    raise SystemExit("Set ADMIN_USERNAME, ADMIN_PASSWORD (12+ chars), and ADMIN_EMAIL in backend/.env first.")

db = SessionLocal()
try:
    admin = db.query(User).filter(User.username == username).first()
    if admin is None:
        admin = User(username=username, email=email, password_hash=hash_password(password), role="admin", is_active=True)
        db.add(admin)
    else:
        admin.email = email
        admin.password_hash = hash_password(password)
        admin.role = "admin"
        admin.is_active = True
    for other in db.query(User).filter(User.role == "admin", User.username != username).all():
        other.is_active = False
    db.commit()
    print(f"Authorized administrator '{username}' provisioned. Other admin accounts were disabled.")
finally:
    db.close()
