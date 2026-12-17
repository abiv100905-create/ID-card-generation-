
from database import SessionLocal
from models import User
from security import hash_password

db = SessionLocal()

try:
    admin = db.query(User).filter(User.username == "admin").first()

    if admin:
        admin.password_hash = hash_password("Aigonic@2026")
        admin.role = "admin"
        admin.is_active = True
        db.commit()
        print("Admin password reset successfully!")
    else:
        print("Admin account not found!")

finally:
    db.close()
