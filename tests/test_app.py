from fastapi.testclient import TestClient
from app.main import app, get_current_user
from app.database import SessionLocal
from app.models import Game, CartItem

client = TestClient(app)

def test_unit_cart_total_calculation():
    game1 = Game(article="T-01", title="Игра 1", price=1500, stock_quantity=5)
    game2 = Game(article="T-02", title="Игра 2", price=2000, stock_quantity=3)
    items = [
        CartItem(game=game1, quantity=2),
        CartItem(game=game2, quantity=1)
    ]

    total = 0
    for item in items:
        total = total + (item.game.price * item.quantity)

    assert total == 5000

def test_unit_get_current_user_empty_session():
    class DummyRequest:
        session = {}

    db = SessionLocal()
    user = get_current_user(DummyRequest(), db)
    db.close()

    assert user is None

def test_blackbox_main_page():
    response = client.get("/")
    assert response.status_code == 200
    assert "BoardGameHub" in response.text

def test_blackbox_login_invalid():
    response = client.post("/login", data={"email": "wrong@mail.ru", "password": "000"})
    assert response.status_code == 200
    assert "Неверный email или пароль" in response.text

def test_blackbox_admin_access_denied():
    response = client.get("/admin", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
