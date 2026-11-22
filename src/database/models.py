from datetime import datetime
from decimal import Decimal
from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    func,
    Integer,
    ForeignKeyConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    # Юзер
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)

    # Привязка Telegram
    tg_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, nullable=True)
    tg_link_code: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
                DateTime(timezone=True), server_default=func.now(), nullable=False)

    tracked_items: Mapped[list["UserItem"]] = relationship(
                    back_populates="user", cascade="all, delete-orphan")


class Item(Base):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    item_name: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
                DateTime(timezone=True), server_default=func.now(), nullable=False)

    users_tracking: Mapped[list["UserItem"]] = relationship(
                    back_populates="item", cascade="all, delete-orphan")
    
    prices: Mapped[list["PriceHistory"]] = relationship(
            back_populates="item", cascade="all, delete-orphan")
    next_price_check_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)


class UserItem(Base):
    __tablename__ = "user_items"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), primary_key=True)

    target_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    last_notified_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
                DateTime(timezone=True), server_default=func.now(), nullable=False)
    
    user: Mapped["User"] = relationship(back_populates="tracked_items")
    item: Mapped["Item"] = relationship(back_populates="users_tracking")


class PriceHistory(Base):
    __tablename__ = "price_history"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(
            ForeignKey("items.id", ondelete="CASCADE"), nullable=False)
    
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    item_url: Mapped[str] = mapped_column(String(512), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)

    item: Mapped["Item"] = relationship(back_populates="prices")

    __table_args__ = (
        Index("idx_price_history_item_date", "item_id", "recorded_at"),
    )


class UserItemMarket(Base):
    __tablename__ = "user_item_markets"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(32), primary_key=True)

    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "item_id"],
            ["user_items.user_id", "user_items.item_id"],
            ondelete="CASCADE",
        ),
    )
