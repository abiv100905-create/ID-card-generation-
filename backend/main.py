from datetime import date, datetime, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
from threading import RLock

from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

import models
from database import Base, engine, get_db, SessionLocal
from security import hash_password, verify_password, create_access_token, decode_access_token

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
Base.metadata.create_all(bind=engine)

# Additive migration for databases created by earlier versions of the application.
with engine.begin() as connection:
    columns = {column["name"] for column in inspect(engine).get_columns("employees")}
    for name, sql_type in (("department", "VARCHAR(100)"), ("blood_group", "VARCHAR(10)"), ("email", "VARCHAR(150)"), ("joining_date", "DATE"), ("emergency_number", "VARCHAR(20)")):
        if name not in columns:
            connection.execute(text(f"ALTER TABLE employees ADD COLUMN {name} {sql_type}"))

app = FastAPI(title="AIGONIC Employee ID Generator")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False,
                   allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["*"])
bearer = HTTPBearer(auto_error=False)
excel_lock = RLock()
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")


class LoginData(BaseModel):
    username: str
    password: str


class EmployeeAccount(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=12, max_length=128)


class EmployeeDetails(BaseModel):
    employee_name: str = Field(min_length=1, max_length=150)
    position: str = Field(min_length=1, max_length=100)
    department: str = Field(min_length=1, max_length=100)
    joining_date: date
    dob: date
    blood_group: str = Field(min_length=1, max_length=10)
    phone_number: str = Field(min_length=5, max_length=20)
    emergency_number: str = Field(min_length=5, max_length=20)
    email: EmailStr
    address: str = Field(min_length=1, max_length=1000)


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_db)):
    try:
        if credentials is None:
            raise ValueError("Missing token")
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if payload.get("jti") and db.query(models.RevokedToken).filter(models.RevokedToken.jti == payload["jti"]).first():
        raise HTTPException(status_code=401, detail="Signed out")
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Account not found or inactive")
    return user


def require_role(role):
    def checker(user=Depends(get_current_user)):
        if user.role != role or (role == "admin" and user.username != ADMIN_USERNAME):
            raise HTTPException(status_code=403, detail="Access denied")
        return user
    return checker


def employee_record(emp):
    if not emp:
        return None
    return {"employee_id": emp.employee_id, "employee_name": emp.employee_name, "position": emp.position,
            "department": emp.department or "", "joining_date": emp.joining_date.isoformat() if getattr(emp, "joining_date", None) else (f"{emp.joining_year}-01-01" if emp.joining_year else ""),
            "joining_year": emp.joining_year, "dob": emp.dob.isoformat() if emp.dob else "", "blood_group": emp.blood_group or "",
            "phone_number": emp.phone_number or "", "emergency_number": emp.emergency_number or "", "email": emp.email or "", "address": emp.address or "",
            "photo_path": emp.photo_path or "", "created_at": emp.created_at.isoformat() if emp.created_at else "",
            "user_id": emp.user_id}


def sync_workbook(db):
    """Write a consistent workbook snapshot while serializing concurrent submissions."""
    with excel_lock:
        employees = db.query(models.Employee).order_by(models.Employee.id).all()
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Employee Details"
        headers = ["Employee ID", "Employee Name", "Designation", "Department", "DOB", "Blood Group", "Joining Date", "Phone", "Emergency Number", "Email", "Address", "Photo File Path", "Registration Date"]
        sheet.append(headers)
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="17345C")
            cell.alignment = Alignment(vertical="center")
        for emp in employees:
            sheet.append([emp.employee_id, emp.employee_name, emp.position, emp.department or "", emp.dob.isoformat() if emp.dob else "",
                          emp.blood_group or "", employee_record(emp)["joining_date"], emp.phone_number or "", emp.emergency_number or "", emp.email or "", emp.address or "",
                          emp.photo_path or "", emp.created_at.isoformat() if emp.created_at else ""])
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for col, width in enumerate((18, 26, 22, 20, 14, 14, 16, 18, 21, 30, 38, 42, 24), 1):
            sheet.column_dimensions[chr(64 + col)].width = width
        temp = BASE_DIR / "employees.tmp.xlsx"
        workbook.save(temp)
        temp.replace(BASE_DIR / "employees.xlsx")


@app.on_event("startup")
def initialize_workbook():
    with SessionLocal() as db:
        sync_workbook(db)


def validate_photo(data: bytes, content_type: str | None):
    if not data or len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Photo is required and must be 5 MB or smaller")
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    raise HTTPException(status_code=400, detail="Upload a valid JPG, JPEG, or PNG photo")


@app.get("/")
def home():
    return {"message": "AIGONIC Employee ID Generator API is running"}


@app.post("/api/login")
def login(data: LoginData, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.username == data.username).first()
    # There is one permitted admin identity, configured out of band. Admins cannot self-register.
    if not user or not verify_password(data.password, user.password_hash) or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    if user.role == "admin" and user.username != ADMIN_USERNAME:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    token = create_access_token({"sub": str(user.id), "role": user.role, "jti": secrets.token_urlsafe(24)})
    return {"access_token": token, "token_type": "bearer", "role": user.role, "username": user.username}


@app.post("/api/logout")
def logout(credentials: HTTPAuthorizationCredentials = Depends(bearer), user=Depends(get_current_user), db: Session = Depends(get_db)):
    payload = decode_access_token(credentials.credentials)
    if payload.get("jti"):
        expires = datetime.fromtimestamp(payload["exp"], tz=timezone.utc).replace(tzinfo=None)
        db.add(models.RevokedToken(jti=payload["jti"], expires_at=expires))
        db.commit()
    return {"message": "Signed out"}


@app.post("/api/admin/create-employee-account")
def create_employee_account(data: EmployeeAccount, admin=Depends(require_role("admin")), db: Session = Depends(get_db)):
    existing = db.query(models.User).filter((models.User.username == data.username) | (models.User.email == data.email)).first()
    if existing:
        raise HTTPException(status_code=400, detail="Username or email already exists")
    db.add(models.User(username=data.username, email=str(data.email), password_hash=hash_password(data.password), role="employee", is_active=True))
    db.commit()
    return {"message": "Employee account created", "username": data.username}


@app.get("/api/employee/my-id")
def my_id(user=Depends(require_role("employee")), db: Session = Depends(get_db)):
    emp = db.query(models.Employee).filter(models.Employee.user_id == user.id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="ID card not generated")
    return employee_record(emp)


@app.post("/api/employee/generate-id")
@app.put("/api/employee/my-id")
async def save_employee_details(details: str = Form(...), photo: UploadFile | None = File(None), user=Depends(require_role("employee")), db: Session = Depends(get_db)):
    try:
        data = EmployeeDetails(**json.loads(details))
    except Exception as error:
        raise HTTPException(status_code=422, detail="Please complete all required employee details") from error
    emp = db.query(models.Employee).filter(models.Employee.user_id == user.id).first()
    if not emp and not photo:
        raise HTTPException(status_code=400, detail="Upload a photograph before generating your ID card")
    old_photo = emp.photo_path if emp else None
    photo_path = old_photo
    if photo and photo.filename:
        content = await photo.read()
        suffix = validate_photo(content, photo.content_type)
        filename = f"{user.id}-{secrets.token_hex(12)}{suffix}"
        (UPLOAD_DIR / filename).write_bytes(content)
        photo_path = filename
    if not emp:
        emp = models.Employee(user_id=user.id)
        db.add(emp)
    emp.employee_name = data.employee_name.strip()
    emp.position = data.position.strip()
    emp.department = data.department.strip()
    emp.joining_year = data.joining_date.year
    emp.joining_date = data.joining_date
    emp.dob = data.dob
    emp.blood_group = data.blood_group.strip()
    emp.phone_number = data.phone_number.strip()
    emp.emergency_number = data.emergency_number.strip()
    emp.email = str(data.email)
    emp.address = data.address.strip()
    emp.photo_path = photo_path
    emp.updated_at = datetime.now(timezone.utc)
    if not emp.employee_id:
        # Flush after required profile fields are present because employee_name is NOT NULL.
        db.flush()
        emp.employee_id = f"AIG-{emp.id:06d}"
    card = db.query(models.GeneratedIDCard).filter(models.GeneratedIDCard.employee_id == emp.id).first()
    if not card:
        db.add(models.GeneratedIDCard(employee_id=emp.id, card_number=emp.employee_id))
    try:
        db.commit()
        db.refresh(emp)
        sync_workbook(db)
    except Exception as error:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not save employee record") from error
    if old_photo and old_photo != photo_path:
        (UPLOAD_DIR / old_photo).unlink(missing_ok=True)
    return employee_record(emp)


@app.get("/api/photos/{filename}")
def get_photo(filename: str, user=Depends(get_current_user), db: Session = Depends(get_db)):
    if not re.fullmatch(r"\d+-[a-f0-9]+\.(jpg|png)", filename):
        raise HTTPException(status_code=404, detail="Photo not found")
    emp = db.query(models.Employee).filter(models.Employee.photo_path == filename).first()
    if not emp or (user.role != "admin" and emp.user_id != user.id):
        raise HTTPException(status_code=404, detail="Photo not found")
    path = UPLOAD_DIR / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Photo not found")
    return FileResponse(path)


@app.delete("/api/employee/my-photo")
def delete_my_photo(user=Depends(require_role("employee")), db: Session = Depends(get_db)):
    emp = db.query(models.Employee).filter(models.Employee.user_id == user.id).first()
    if not emp or not emp.photo_path:
        raise HTTPException(status_code=404, detail="No saved photo found")
    photo = emp.photo_path
    emp.photo_path = None
    db.commit()
    (UPLOAD_DIR / photo).unlink(missing_ok=True)
    return {"message": "Saved photo removed. Upload a new photo to regenerate your ID card."}


@app.get("/api/admin/employees")
def all_employees(search: str = Query(""), department: str = Query(""), admin=Depends(require_role("admin")), db: Session = Depends(get_db)):
    query = db.query(models.Employee)
    if search:
        query = query.filter((models.Employee.employee_name.ilike(f"%{search}%")) | (models.Employee.employee_id.ilike(f"%{search}%")))
    if department:
        query = query.filter(models.Employee.department == department)
    return [employee_record(emp) for emp in query.order_by(models.Employee.created_at.desc()).all()]


@app.get("/api/admin/stats")
def admin_stats(admin=Depends(require_role("admin")), db: Session = Depends(get_db)):
    employees = db.query(models.Employee).all()
    return {"total_employees": len(employees), "generated_cards": db.query(models.GeneratedIDCard).count(),
            "active_employees": len([emp for emp in employees if emp.user_id]),
            "recent_employees": len([emp for emp in employees if emp.created_at and (datetime.now(timezone.utc).replace(tzinfo=None) - emp.created_at).days < 30]),
            "departments": sorted({emp.department for emp in employees if emp.department})}


@app.put("/api/admin/employees/{employee_id}")
def admin_edit_employee(employee_id: str, data: EmployeeDetails, admin=Depends(require_role("admin")), db: Session = Depends(get_db)):
    emp = db.query(models.Employee).filter(models.Employee.employee_id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    emp.employee_name, emp.position, emp.department = data.employee_name, data.position, data.department
    emp.dob, emp.blood_group, emp.phone_number, emp.emergency_number, emp.email, emp.address = data.dob, data.blood_group, data.phone_number, data.emergency_number, str(data.email), data.address
    emp.joining_year, emp.updated_at = data.joining_date.year, datetime.now(timezone.utc)
    emp.joining_date = data.joining_date
    db.commit()
    sync_workbook(db)
    return employee_record(emp)


@app.delete("/api/admin/employees/{employee_id}")
def admin_delete_employee(employee_id: str, admin=Depends(require_role("admin")), db: Session = Depends(get_db)):
    emp = db.query(models.Employee).filter(models.Employee.employee_id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    user = db.query(models.User).filter(models.User.id == emp.user_id).first()
    photo = emp.photo_path
    db.query(models.GeneratedIDCard).filter(models.GeneratedIDCard.employee_id == emp.id).delete(synchronize_session=False)
    db.delete(emp)
    if user:
        db.delete(user)
    db.commit()
    if photo:
        (UPLOAD_DIR / photo).unlink(missing_ok=True)
    sync_workbook(db)
    return {"message": "Employee and account deleted"}


@app.get("/api/admin/export-excel")
def export_excel(admin=Depends(require_role("admin")), db: Session = Depends(get_db)):
    sync_workbook(db)
    path = BASE_DIR / "employees.xlsx"
    return FileResponse(path, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        filename="AIGONIC_Employees.xlsx")


@app.get("/api/admin/profile")
def admin_profile(admin=Depends(require_role("admin"))):
    return {"username": admin.username, "email": admin.email, "created_at": admin.created_at.isoformat() if admin.created_at else ""}


@app.put("/api/admin/profile/password")
def change_admin_password(data: PasswordChange, admin=Depends(require_role("admin")), db: Session = Depends(get_db)):
    if not verify_password(data.current_password, admin.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    admin.password_hash = hash_password(data.new_password)
    db.commit()
    return {"message": "Password updated. Sign in again with your new password."}
