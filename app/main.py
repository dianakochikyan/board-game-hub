from fastapi import FastAPI, Request, Depends, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy.orm import Session
from typing import Optional

from app.database import SessionLocal
from app.models import (
    Role, User, UserPhone, DeliveryAddress, Genre, Publisher,
    Game, PaymentMethod, OrderStatus, Order, OrderItem, CartItem
)

app = FastAPI()
app.add_middleware(SessionMiddleware, secret_key="boardgamehub-secret-key")
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_current_user(request: Request, db: Session):
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return db.query(User).filter(User.id == user_id).first()

@app.get("/", response_class=HTMLResponse)
def index(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    games = db.query(Game).order_by(Game.title.asc()).all()
    genres = db.query(Genre).all()
    publishers = db.query(Publisher).all()
    error = request.session.pop("error", None)
    success = request.session.pop("success", None)
    return templates.TemplateResponse(request, "index.html", {
        "request": request,
        "user": user,
        "games": games,
        "genres": genres,
        "publishers": publishers,
        "error": error,
        "success": success
    })

@app.get("/catalog/filter", response_class=HTMLResponse)
def catalog_filter(
    request: Request,
    search: str = "",
    genre_id: str = "",
    publisher_id: str = "",
    sort: str = "title_asc",
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    query = db.query(Game)

    if search != "":
        query = query.filter(Game.title.ilike(f"%{search}%"))
    if genre_id != "" and genre_id.isdigit():
        query = query.filter(Game.genre_id == int(genre_id))
    if publisher_id != "" and publisher_id.isdigit():
        query = query.filter(Game.publisher_id == int(publisher_id))

    if sort == "price_asc":
        query = query.order_by(Game.price.asc())
    elif sort == "price_desc":
        query = query.order_by(Game.price.desc())
    else:
        query = query.order_by(Game.title.asc())

    games = query.all()
    return templates.TemplateResponse(request, "partials/catalog_list.html", {
        "request": request,
        "user": user,
        "games": games
    })

@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    return templates.TemplateResponse(request, "login.html", {"request": request, "user": user})

@app.post("/login")
def login(request: Request, email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == email, User.password_hash == password).first()
    if not user:
        return templates.TemplateResponse(request, "login.html", {
            "request": request,
            "user": None,
            "error": "Неверный email или пароль"
        })
    request.session["user_id"] = user.id
    return RedirectResponse(url="/", status_code=303)

@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    return templates.TemplateResponse(request, "register.html", {"request": request, "user": user})

@app.post("/register")
def register(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    address: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):
    existing_email = db.query(User).filter(User.email == email).first()
    if existing_email:
        return templates.TemplateResponse(request, "register.html", {
            "request": request,
            "user": None,
            "error": "Пользователь с таким email уже существует"
        })

    existing_phone = db.query(UserPhone).filter(UserPhone.phone == phone).first()
    if existing_phone:
        return templates.TemplateResponse(request, "register.html", {
            "request": request,
            "user": None,
            "error": "Этот номер телефона уже зарегистрирован"
        })

    role = db.query(Role).filter(Role.name == "Покупатель").first()
    new_user = User(role_id=role.id, full_name=full_name, email=email, password_hash=password)
    db.add(new_user)
    db.flush()

    new_phone = UserPhone(user_id=new_user.id, phone=phone)
    new_addr = DeliveryAddress(user_id=new_user.id, address=address)
    db.add(new_phone)
    db.add(new_addr)
    db.commit()

    request.session["user_id"] = new_user.id
    return RedirectResponse(url="/", status_code=303)

@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/", status_code=303)

@app.get("/cart", response_class=HTMLResponse)
def cart_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    cart_items = db.query(CartItem).filter(CartItem.user_id == user.id).all()
    total = 0
    for item in cart_items:
        total = total + (item.game.price * item.quantity)

    addresses = db.query(DeliveryAddress).filter(DeliveryAddress.user_id == user.id).all()
    payment_methods = db.query(PaymentMethod).all()
    error = request.session.pop("error", None)

    return templates.TemplateResponse(request, "cart.html", {
        "request": request,
        "user": user,
        "cart_items": cart_items,
        "total": total,
        "addresses": addresses,
        "payment_methods": payment_methods,
        "error": error
    })

@app.post("/cart/add/{game_id}")
def add_to_cart(request: Request, game_id: int, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    game = db.query(Game).filter(Game.id == game_id).first()
    if not game or game.stock_quantity < 1:
        request.session["error"] = "Товар закончился на складе"
        return RedirectResponse(url="/", status_code=303)

    cart_item = db.query(CartItem).filter(CartItem.user_id == user.id, CartItem.game_id == game_id).first()
    if cart_item:
        if cart_item.quantity + 1 > game.stock_quantity:
            request.session["error"] = f"Нельзя добавить больше {game.stock_quantity} шт."
            return RedirectResponse(url="/", status_code=303)
        cart_item.quantity = cart_item.quantity + 1
    else:
        new_item = CartItem(user_id=user.id, game_id=game_id, quantity=1)
        db.add(new_item)

    db.commit()
    request.session["success"] = f"Игра «{game.title}» добавлена в корзину"
    return RedirectResponse(url="/", status_code=303)

@app.post("/cart/update/{item_id}", response_class=HTMLResponse)
def update_cart_item(request: Request, item_id: int, action: str, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    item = db.query(CartItem).filter(CartItem.id == item_id, CartItem.user_id == user.id).first()
    if item:
        if action == "inc":
            if item.quantity < item.game.stock_quantity:
                item.quantity = item.quantity + 1
        elif action == "dec":
            item.quantity = item.quantity - 1
            if item.quantity <= 0:
                db.delete(item)
        db.commit()

    cart_items = db.query(CartItem).filter(CartItem.user_id == user.id).all()
    total = 0
    for c_item in cart_items:
        total = total + (c_item.game.price * c_item.quantity)

    addresses = db.query(DeliveryAddress).filter(DeliveryAddress.user_id == user.id).all()
    payment_methods = db.query(PaymentMethod).all()

    return templates.TemplateResponse(request, "partials/cart_content.html", {
        "request": request,
        "user": user,
        "cart_items": cart_items,
        "total": total,
        "addresses": addresses,
        "payment_methods": payment_methods
    })

@app.post("/cart/remove/{item_id}", response_class=HTMLResponse)
def remove_cart_item(request: Request, item_id: int, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    item = db.query(CartItem).filter(CartItem.id == item_id, CartItem.user_id == user.id).first()
    if item:
        db.delete(item)
        db.commit()

    cart_items = db.query(CartItem).filter(CartItem.user_id == user.id).all()
    total = 0
    for c_item in cart_items:
        total = total + (c_item.game.price * c_item.quantity)

    addresses = db.query(DeliveryAddress).filter(DeliveryAddress.user_id == user.id).all()
    payment_methods = db.query(PaymentMethod).all()

    return templates.TemplateResponse(request, "partials/cart_content.html", {
        "request": request,
        "user": user,
        "cart_items": cart_items,
        "total": total,
        "addresses": addresses,
        "payment_methods": payment_methods
    })

@app.post("/orders/create")
def create_order(
    request: Request,
    address_id: Optional[int] = Form(None),
    new_address: str = Form(""),
    payment_method_id: int = Form(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    cart_items = db.query(CartItem).filter(CartItem.user_id == user.id).all()
    if len(cart_items) == 0:
        request.session["error"] = "Невозможно оформить пустую корзину"
        return RedirectResponse(url="/cart", status_code=303)

    if new_address.strip() != "":
        addr = DeliveryAddress(user_id=user.id, address=new_address.strip())
        db.add(addr)
        db.flush()
        final_address_id = addr.id
    elif address_id:
        final_address_id = address_id
    else:
        request.session["error"] = "Укажите адрес доставки"
        return RedirectResponse(url="/cart", status_code=303)

    for item in cart_items:
        if item.quantity > item.game.stock_quantity:
            request.session["error"] = f"Недостаточно товара «{item.game.title}» на складе"
            return RedirectResponse(url="/cart", status_code=303)

    status = db.query(OrderStatus).filter(OrderStatus.name == "Ожидает оплаты").first()
    if not status:
        status = db.query(OrderStatus).first()

    order = Order(
        user_id=user.id,
        address_id=final_address_id,
        payment_method_id=payment_method_id,
        status_id=status.id
    )
    db.add(order)
    db.flush()

    for item in cart_items:
        order_item = OrderItem(
            order_id=order.id,
            game_id=item.game_id,
            quantity=item.quantity,
            price_at_order=item.game.price
        )
        db.add(order_item)
        item.game.stock_quantity = item.game.stock_quantity - item.quantity
        db.delete(item)

    db.commit()
    request.session["success"] = f"Заказ №{order.id} успешно оформлен!"
    return RedirectResponse(url="/orders", status_code=303)

@app.get("/orders", response_class=HTMLResponse)
def orders_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    orders = db.query(Order).filter(Order.user_id == user.id).order_by(Order.id.desc()).all()
    error = request.session.pop("error", None)
    success = request.session.pop("success", None)
    return templates.TemplateResponse(request, "orders.html", {
        "request": request,
        "user": user,
        "orders": orders,
        "error": error,
        "success": success
    })


@app.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user or user.role.name not in ["Менеджер", "Администратор"]:
        request.session["error"] = "Недостаточно прав доступа"
        return RedirectResponse(url="/", status_code=303)

    orders = db.query(Order).order_by(Order.id.desc()).all()
    statuses = db.query(OrderStatus).all()
    games = db.query(Game).order_by(Game.id.asc()).all()
    genres = db.query(Genre).all()
    publishers = db.query(Publisher).all()
    error = request.session.pop("error", None)
    success = request.session.pop("success", None)

    return templates.TemplateResponse(request, "admin.html", {
        "request": request,
        "user": user,
        "orders": orders,
        "statuses": statuses,
        "games": games,
        "genres": genres,
        "publishers": publishers,
        "error": error,
        "success": success
    })

@app.post("/admin/orders/{order_id}/status")
def change_order_status(request: Request, order_id: int, status_id: int = Form(...), db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user or user.role.name not in ["Менеджер", "Администратор"]:
        return RedirectResponse(url="/", status_code=303)

    order = db.query(Order).filter(Order.id == order_id).first()
    if order:
        order.status_id = status_id
        db.commit()
        request.session["success"] = f"Статус заказа №{order.id} обновлён"
    return RedirectResponse(url="/admin", status_code=303)

@app.post("/admin/games/add")
def add_game(
    request: Request,
    article: str = Form(...),
    title: str = Form(...),
    genre_id: int = Form(...),
    publisher_id: int = Form(...),
    price: float = Form(...),
    stock_quantity: int = Form(...),
    description: str = Form(""),
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    if not user or user.role.name != "Администратор":
        return RedirectResponse(url="/", status_code=303)

    existing_game = db.query(Game).filter(Game.article == article).first()
    if existing_game:
        request.session["error"] = f"Игра с артикулом {article} уже существует"
        return RedirectResponse(url="/admin", status_code=303)

    if price <= 0 or stock_quantity < 0:
        request.session["error"] = "Цена должна быть больше 0, а остаток не может быть отрицательным"
        return RedirectResponse(url="/admin", status_code=303)

    new_game = Game(
        article=article,
        title=title,
        genre_id=genre_id,
        publisher_id=publisher_id,
        price=price,
        stock_quantity=stock_quantity,
        description=description
    )
    db.add(new_game)
    db.commit()
    request.session["success"] = f"Игра «{title}» добавлена в каталог"
    return RedirectResponse(url="/admin", status_code=303)

@app.post("/admin/games/{game_id}/edit")
def edit_game(
    request: Request,
    game_id: int,
    title: str = Form(...),
    price: float = Form(...),
    stock_quantity: int = Form(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    if not user or user.role.name not in ["Менеджер", "Администратор"]:
        return RedirectResponse(url="/", status_code=303)

    game = db.query(Game).filter(Game.id == game_id).first()
    if game and price > 0 and stock_quantity >= 0:
        game.title = title
        game.price = price
        game.stock_quantity = stock_quantity
        db.commit()
        request.session["success"] = f"Данные игры «{title}» обновлены"
    else:
        request.session["error"] = "Некорректная цена или остаток товара"
    return RedirectResponse(url="/admin", status_code=303)

@app.post("/orders/{order_id}/delete")
def delete_my_order(request: Request, order_id: int, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    order = db.query(Order).filter(Order.id == order_id, Order.user_id == user.id).first()
    if not order:
        request.session["error"] = "Заказ не найден"
        return RedirectResponse(url="/orders", status_code=303)

    for item in order.items:
        item.game.stock_quantity = item.game.stock_quantity + item.quantity
        db.delete(item)

    db.delete(order)
    db.commit()
    request.session["success"] = f"Заказ №{order_id} удалён"
    return RedirectResponse(url="/orders", status_code=303)

@app.post("/admin/orders/{order_id}/delete")
def admin_delete_order(request: Request, order_id: int, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user or user.role.name not in ["Менеджер", "Администратор"]:
        return RedirectResponse(url="/", status_code=303)

    order = db.query(Order).filter(Order.id == order_id).first()
    if order:
        for item in order.items:
            item.game.stock_quantity = item.game.stock_quantity + item.quantity
            db.delete(item)
        db.delete(order)
        db.commit()
        request.session["success"] = f"Заказ №{order_id} удалён"
    return RedirectResponse(url="/admin", status_code=303)
