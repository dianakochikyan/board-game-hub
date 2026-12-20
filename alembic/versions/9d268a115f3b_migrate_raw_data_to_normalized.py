"""migrate_raw_data_to_normalized

Revision ID: data_migration_01
Revises: 
Create Date: 2026-12-20

"""
from datetime import datetime
from alembic import op
import sqlalchemy as sa
from sqlalchemy.orm import Session
from app.models import (
    Role, User, UserPhone, DeliveryAddress,
    Genre, Publisher, Game, PaymentMethod,
    OrderStatus, Order, OrderItem
)

revision = '9d268a115f3b'
down_revision = 'd5aca9750627'
branch_labels = None
depends_on = None

RAW_DATA = [
    {
        "OrderID": 101,
        "OrderDate": "01.12.2026",
        "Customer": "Смирнов Алексей",
        "CustomerPhone": "+7-918-111-22-33; +7-988-444-55-66",
        "CustomerEmail": "smirnov@mail.ru",
        "DeliveryAddress": "г. Сочи, ул. Навагинская, 12, кв. 45",
        "PaymentMethod": "Карта",
        "Products": "Каркассон (арт. BG-01); Манчкин (арт. BG-02)",
        "Genres": "Стратегия; Карточная",
        "Publishers": "Hobby World; Hobby World",
        "Prices": "1990; 1490",
        "Quantities": "1; 2",
        "Status": "Доставлен"
    },
    {
        "OrderID": 102,
        "OrderDate": "02.12.2026",
        "Customer": "Козлова Мария",
        "CustomerPhone": "+7-918-222-33-44",
        "CustomerEmail": "kozlova@yandex.ru",
        "DeliveryAddress": "г. Сочи, Курортный пр-т, 50, кв. 10",
        "PaymentMethod": "СБП",
        "Products": "Билет на поезд: Европа (арт. BG-03)",
        "Genres": "Семейная",
        "Publishers": "Hobby World",
        "Prices": "3990",
        "Quantities": "1",
        "Status": "Оплачен"
    },
    {
        "OrderID": 103,
        "OrderDate": "03.12.2026",
        "Customer": "Смирнов Алексей",
        "CustomerPhone": "+7-918-111-22-33; +7-988-444-55-66",
        "CustomerEmail": "smirnov@mail.ru",
        "DeliveryAddress": "г. Сочи, ул. Навагинская, 12, кв. 45",
        "PaymentMethod": "Карта",
        "Products": "Колонизаторы (арт. BG-04); Манчкин (арт. BG-02); Имаджинариум (арт. BG-05)",
        "Genres": "Стратегия; Карточная; Вечериночная",
        "Publishers": "Hobby World; Hobby World; Cosmodrome Games",
        "Prices": "3490; 1490; 2290",
        "Quantities": "1; 1; 1",
        "Status": "Доставлен"
    },
    {
        "OrderID": 104,
        "OrderDate": "04.12.2026",
        "Customer": "Волков Дмитрий",
        "CustomerPhone": "+7-918-555-66-77",
        "CustomerEmail": "volkov@gmail.com",
        "DeliveryAddress": "г. Сочи, ул. Донская, 28, кв. 8",
        "PaymentMethod": "Наличные",
        "Products": "Дюна: Империя (арт. BG-06); Каркассон (арт. BG-01)",
        "Genres": "Стратегия; Стратегия",
        "Publishers": "Лавка Игр; Hobby World",
        "Prices": "5490; 1990",
        "Quantities": "1; 1",
        "Status": "В обработке"
    },
    {
        "OrderID": 105,
        "OrderDate": "05.12.2026",
        "Customer": "Козлова Мария",
        "CustomerPhone": "+7-918-222-33-44",
        "CustomerEmail": "kozlova@yandex.ru",
        "DeliveryAddress": "г. Сочи, ул. Роз, 31, офис 4",
        "PaymentMethod": "Карта",
        "Products": "Бункер (арт. BG-07)",
        "Genres": "Вечериночная",
        "Publishers": "Экономикус",
        "Prices": "2490",
        "Quantities": "2",
        "Status": "Ожидает оплаты"
    }
]


def get_or_create(session, model, **kwargs):
    instance = session.query(model).filter_by(**kwargs).first()
    if not instance:
        instance = model(**kwargs)
        session.add(instance)
        session.flush()
    return instance


def upgrade() -> None:
    bind = op.get_bind()
    session = Session(bind=bind)

    role_customer = get_or_create(session, Role, name="Покупатель")
    role_manager = get_or_create(session, Role, name="Менеджер")
    role_admin = get_or_create(session, Role, name="Администратор")

    if not session.query(User).filter_by(email="admin@boardgamehub.ru").first():
        session.add(User(role_id=role_admin.id, full_name="Администратор Системы", email="admin@boardgamehub.ru", password_hash="12345"))
    if not session.query(User).filter_by(email="manager@boardgamehub.ru").first():
        session.add(User(role_id=role_manager.id, full_name="Менеджер Магазина", email="manager@boardgamehub.ru", password_hash="12345"))
    session.flush()

    for row in RAW_DATA:
        user = session.query(User).filter_by(email=row["CustomerEmail"]).first()
        if not user:
            user = User(
                role_id=role_customer.id,
                full_name=row["Customer"],
                email=row["CustomerEmail"],
                password_hash="12345"
            )
            session.add(user)
            session.flush()

        phones = [p.strip() for p in row["CustomerPhone"].split(";")]
        for ph in phones:
            if not session.query(UserPhone).filter_by(phone=ph).first():
                session.add(UserPhone(user_id=user.id, phone=ph))

        address = get_or_create(session, DeliveryAddress, user_id=user.id, address=row["DeliveryAddress"])

        payment = get_or_create(session, PaymentMethod, name=row["PaymentMethod"])
        status = get_or_create(session, OrderStatus, name=row["Status"])

        order = session.query(Order).filter_by(id=row["OrderID"]).first()
        if not order:
            order = Order(
                id=row["OrderID"],
                user_id=user.id,
                address_id=address.id,
                payment_method_id=payment.id,
                status_id=status.id,
                created_at=datetime.strptime(row["OrderDate"], "%d.%m.%Y")
            )
            session.add(order)
            session.flush()

        products_raw = [p.strip() for p in row["Products"].split(";")]
        genres_raw = [g.strip() for g in row["Genres"].split(";")]
        publishers_raw = [pub.strip() for pub in row["Publishers"].split(";")]
        prices_raw = [float(pr.strip()) for pr in row["Prices"].split(";")]
        quantities_raw = [int(q.strip()) for q in row["Quantities"].split(";")]

        for prod_str, genre_name, pub_name, price, qty in zip(products_raw, genres_raw, publishers_raw, prices_raw, quantities_raw):
            
            title_part, article_part = prod_str.split("(арт.")
            title = title_part.strip()
            article = article_part.replace(")", "").strip()

            genre = get_or_create(session, Genre, name=genre_name)
            publisher = get_or_create(session, Publisher, name=pub_name)

            game = session.query(Game).filter_by(article=article).first()
            if not game:
                game = Game(
                    article=article,
                    title=title,
                    genre_id=genre.id,
                    publisher_id=publisher.id,
                    price=price,
                    stock_quantity=15,
                    description=f"Настольная игра «{title}» от издательства {pub_name}."
                )
                session.add(game)
                session.flush()

            session.add(OrderItem(
                order_id=order.id,
                game_id=game.id,
                quantity=qty,
                price_at_order=price
            ))

    session.commit()


def downgrade() -> None:
    op.execute("TRUNCATE TABLE order_items, orders, cart_items, games, publishers, genres, delivery_addresses, user_phones, users, roles, payment_methods, order_statuses RESTART IDENTITY CASCADE;")
