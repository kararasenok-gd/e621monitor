from sqlalchemy import Column, Integer, String, LargeBinary

from utils.database import Base


class Users(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, unique=True)
    lang = Column(String(3), nullable=False, default="en")
    e621_username = Column(LargeBinary, nullable=True)
    e621_api_key = Column(LargeBinary, nullable=True)
    e621_check = Column(LargeBinary, nullable=True)
    e621_salt = Column(LargeBinary, nullable=True)
