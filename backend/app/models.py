from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from .database import Base
import datetime

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    savings_percentage = Column(Float, default=10.0)
    total_savings = Column(Float, default=0.0)
    savings_threshold = Column(Float, default=100.0)

    transactions = relationship("Transaction", back_populates="owner")
    transfers = relationship("InvestmentTransfer", back_populates="owner")

class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    transaction_id = Column(String, index=True)
    description = Column(String)
    amount = Column(Float)
    deduction_amount = Column(Float)
    category = Column(String, default="Bilinmiyor")
    insight = Column(String, default="")
    status = Column(String, default="pending") # pending, completed
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)
    
    user_id = Column(Integer, ForeignKey("users.id"))
    owner = relationship("User", back_populates="transactions")

class InvestmentTransfer(Base):
    __tablename__ = "investment_transfers"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    amount = Column(Float, nullable=False)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)

    owner = relationship("User", back_populates="transfers")
