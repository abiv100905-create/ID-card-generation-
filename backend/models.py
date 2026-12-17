
from sqlalchemy import (
    Column, Integer, BigInteger, String, Text,
    Boolean, Date, DateTime, ForeignKey, func
)
from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(BigInteger, primary_key=True, index=True)
    username = Column(String(100), unique=True, nullable=False)
    email = Column(String(150), unique=True, nullable=False)
    password_hash = Column(Text, nullable=False)
    role = Column(String(20), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())


class Company(Base):
    __tablename__ = "company"

    id = Column(BigInteger, primary_key=True)
    company_name = Column(String(150), nullable=False)
    address = Column(Text)
    phone = Column(String(20))
    email = Column(String(150))
    logo_path = Column(Text)


class Employee(Base):
    __tablename__ = "employees"

    id = Column(BigInteger, primary_key=True, index=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), unique=True)
    employee_id = Column(String(30), unique=True)
    employee_name = Column(String(150), nullable=False)
    position = Column(String(100))
    department = Column(String(100))
    blood_group = Column(String(10))
    joining_year = Column(Integer)
    joining_date = Column(Date)
    dob = Column(Date)
    phone_number = Column(String(20))
    emergency_number = Column(String(20))
    email = Column(String(150))
    address = Column(Text)
    additional_content = Column(Text)
    photo_path = Column(Text)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now())


class GeneratedIDCard(Base):
    __tablename__ = "generated_id_cards"

    id = Column(BigInteger, primary_key=True)
    employee_id = Column(BigInteger, ForeignKey("employees.id"))
    card_number = Column(String(30), unique=True, nullable=False)
    generated_at = Column(DateTime, server_default=func.now())


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"

    jti = Column(String(100), primary_key=True)
    expires_at = Column(DateTime, nullable=False)
