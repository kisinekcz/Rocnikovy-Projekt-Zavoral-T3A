from sqlalchemy import Boolean, Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from .database import Base, now_local


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    display_name = Column(String(80), nullable=False, default="Demo user")
    created_at = Column(DateTime, default=now_local, nullable=False)

    imports = relationship("DataImport", back_populates="user", cascade="all, delete-orphan")
    posts = relationship("Post", back_populates="user", cascade="all, delete-orphan")
    reflections = relationship("Reflection", back_populates="user", cascade="all, delete-orphan")


class DataImport(Base):
    __tablename__ = "imports"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    source = Column(String(40), nullable=False, default="demo")
    filename = Column(String(255), nullable=True)
    imported_at = Column(DateTime, default=now_local, nullable=False)
    status = Column(String(30), nullable=False, default="completed")
    record_count = Column(Integer, nullable=False, default=0)

    user = relationship("User", back_populates="imports")


class Post(Base):
    __tablename__ = "posts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    external_id = Column(String(120), nullable=True)
    key = Column(String(40), nullable=True, index=True)     # stable import key: same record -> same key
    text = Column(Text, nullable=True)
    media_type = Column(String(30), nullable=False, default="unknown")
    source = Column(String(40), nullable=False, default="demo")
    created_at = Column(DateTime, nullable=True)           # when the item was seen / posted
    imported_at = Column(DateTime, default=now_local, nullable=False)

    # Attention data from the phone app (0 / empty for demo and plain Instagram exports)
    author = Column(String(120), nullable=True, index=True)
    watch_seconds = Column(Integer, nullable=False, default=0)
    visits = Column(Integer, nullable=False, default=1)
    audio = Column(String(200), nullable=True)
    hashtags = Column(Text, nullable=True)                  # JSON list
    has_description = Column(Boolean, nullable=False, default=True)
    last_seen_at = Column(DateTime, nullable=True)
    screenshot = Column(String(120), nullable=True)

    user = relationship("User", back_populates="posts")
    interactions = relationship("Interaction", back_populates="post", cascade="all, delete-orphan")
    categories = relationship("PostCategory", back_populates="post", cascade="all, delete-orphan")


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(80), unique=True, nullable=False)
    description = Column(String(255), nullable=True)

    posts = relationship("PostCategory", back_populates="category", cascade="all, delete-orphan")


class PostCategory(Base):
    __tablename__ = "post_categories"

    id = Column(Integer, primary_key=True, index=True)
    post_id = Column(Integer, ForeignKey("posts.id"), nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)
    confidence = Column(Integer, nullable=False, default=50)
    origin = Column(String(20), nullable=False, default="rules")  # rules | ai | manual (manual always wins)

    post = relationship("Post", back_populates="categories")
    category = relationship("Category", back_populates="posts")


class Interaction(Base):
    __tablename__ = "interactions"

    id = Column(Integer, primary_key=True, index=True)
    post_id = Column(Integer, ForeignKey("posts.id"), nullable=False, index=True)
    interaction_type = Column(String(40), nullable=False)
    occurred_at = Column(DateTime, nullable=True)

    post = relationship("Post", back_populates="interactions")


class Reflection(Base):
    __tablename__ = "reflections"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    prompt = Column(Text, nullable=False)
    answer = Column(Text, nullable=True)
    created_at = Column(DateTime, default=now_local, nullable=False)

    user = relationship("User", back_populates="reflections")
