
from database import SessionLocal
from models import User
from security import hash_password

db = SessionLocal()

try:
    admin = db.query(User).filter(User.username == "admin").first()

    if admin:
        print("Admin account already exists!")

    else:
        admin = User(
            username="admin",
            email="admin@aigonic.com",
            password_hash=hash_password("ChangeThis@123"),
            role="admin",
            is_active=True
        )

        db.add(admin)
        db.commit()

        print("Admin account created successfully!")
        print("Username: admin")
        print("Password: ChangeThis@123")
        print("Please change this password before production use.")

except Exception as e:
    db.rollback()
    print("Error:", e)

finally:
    db.close()
