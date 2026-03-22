"""
FastAPI Контрольная работа №2
"""

from fastapi import FastAPI, HTTPException, Response, Cookie, Form, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List
import uuid
import time
from datetime import datetime
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
import uvicorn
import logging

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Конфигурация
SECRET_KEY = "development-secret-key-change-me-12345"
serializer = URLSafeTimedSerializer(SECRET_KEY)

# Инициализация приложения
app = FastAPI(
    title="FastAPI Control Work #2",
    description="Решение контрольной работы №2",
    version="1.0.0"
)

# ============ МОДЕЛИ ДАННЫХ ============

class UserCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    age: Optional[int] = Field(None, gt=0, le=150)
    is_subscribed: Optional[bool] = False

class Product(BaseModel):
    product_id: int
    name: str
    category: str
    price: float

class SessionData:
    def __init__(self, user_id: str, username: str):
        self.user_id = user_id
        self.username = username
        self.last_activity = time.time()
        self.created_at = time.time()

# ============ ХРАНИЛИЩА ДАННЫХ ============

USERS_DB = {
    "user123": {"password": "password123", "full_name": "Иван Петров", "email": "ivan@example.com"},
    "alice": {"password": "alice123", "full_name": "Алиса Иванова", "email": "alice@example.com"}
}

PRODUCTS_DB = {
    123: Product(product_id=123, name="Smartphone", category="Electronics", price=599.99),
    456: Product(product_id=456, name="Phone Case", category="Accessories", price=19.99),
    789: Product(product_id=789, name="Iphone", category="Electronics", price=1299.99),
    101: Product(product_id=101, name="Headphones", category="Accessories", price=99.99),
    202: Product(product_id=202, name="Smartwatch", category="Electronics", price=299.99)
}

SESSIONS = {}

# ============ ЗАДАНИЕ 3.1 ============

@app.post("/create_user", response_model=UserCreate, status_code=201, tags=["Users"])
async def create_user(user: UserCreate):
    """Создание нового пользователя"""
    logger.info(f"Creating user: {user.name}, email: {user.email}")
    return user

# ============ ЗАДАНИЕ 3.2 ============

@app.get("/product/{product_id}", response_model=Product, tags=["Products"])
async def get_product(product_id: int):
    """Получение продукта по ID"""
    if product_id not in PRODUCTS_DB:
        raise HTTPException(status_code=404, detail="Product not found")
    return PRODUCTS_DB[product_id]

@app.get("/products/search", response_model=List[Product], tags=["Products"])
async def search_products(keyword: str, category: Optional[str] = None, limit: int = 10):
    """Поиск продуктов"""
    results = []
    for product in PRODUCTS_DB.values():
        if keyword.lower() in product.name.lower():
            if category is None or product.category.lower() == category.lower():
                results.append(product)
    return results[:limit]

# ============ ЗАДАНИЕ 5.1, 5.2, 5.3 ============

@app.post("/login", tags=["Auth"])
async def login(username: str = Form(...), password: str = Form(...), response: Response = None):
    """Вход в систему"""
    if username not in USERS_DB or USERS_DB[username]["password"] != password:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    user_id = str(uuid.uuid4())
    current_time = int(time.time())
    
    # Создание токена
    token_data = f"{user_id}.{current_time}"
    session_token = serializer.dumps(token_data)
    
    # Сохранение сессии
    SESSIONS[session_token] = SessionData(user_id, username)
    
    # Установка cookie
    response.set_cookie(
        key="session_token",
        value=session_token,
        httponly=True,
        max_age=300,
        secure=False,
        samesite="lax"
    )
    
    logger.info(f"User '{username}' logged in")
    return {"message": "Login successful", "user_id": user_id, "username": username}

@app.get("/profile", tags=["Auth"])
async def get_profile(response: Response, session_token: Optional[str] = Cookie(None)):
    """Получение профиля с проверкой сессии"""
    if not session_token:
        raise HTTPException(status_code=401, detail={"message": "Session expired"})
    
    try:
        token_data = serializer.loads(session_token)
        user_id, timestamp = token_data.split('.')
        timestamp = int(timestamp)
        
        current_time = int(time.time())
        if current_time - timestamp > 300:
            raise HTTPException(status_code=401, detail={"message": "Session expired"})
        
        session = SESSIONS.get(session_token)
        if not session or session.user_id != user_id:
            raise HTTPException(status_code=401, detail={"message": "Invalid session"})
        
        time_since = current_time - session.last_activity
        if 180 <= time_since < 300:
            session.last_activity = current_time
            new_token_data = f"{user_id}.{current_time}"
            new_token = serializer.dumps(new_token_data)
            
            response.set_cookie(
                key="session_token",
                value=new_token,
                httponly=True,
                max_age=300,
                secure=False
            )
            
            SESSIONS[new_token] = session
            del SESSIONS[session_token]
        
        return {
            "user_id": user_id,
            "username": session.username,
            "message": "Profile accessed successfully"
        }
        
    except Exception as e:
        raise HTTPException(status_code=401, detail={"message": "Invalid session"})

@app.get("/user", tags=["Auth"])
async def get_user(session_token: Optional[str] = Cookie(None)):
    """Упрощенная версия профиля"""
    if not session_token or session_token not in SESSIONS:
        raise HTTPException(status_code=401, detail="Unauthorized")
    session = SESSIONS[session_token]
    return {"username": session.username, "message": f"Welcome {session.username}"}

@app.post("/logout", tags=["Auth"])
async def logout(response: Response, session_token: Optional[str] = Cookie(None)):
    """Выход из системы"""
    if session_token and session_token in SESSIONS:
        del SESSIONS[session_token]
    response.delete_cookie("session_token")
    return {"message": "Logout successful"}

# ============ ЗАДАНИЕ 5.4 ============

@app.get("/headers", tags=["Headers"])
async def get_headers(user_agent: str = Header(...), accept_language: str = Header(...)):
    """Возвращает заголовки"""
    return {"User-Agent": user_agent, "Accept-Language": accept_language}

@app.get("/info", tags=["Headers"])
async def get_info(response: Response, user_agent: str = Header(...), accept_language: str = Header(...)):
    """Возвращает информацию с X-Server-Time"""
    response.headers["X-Server-Time"] = datetime.utcnow().isoformat()
    return {
        "message": "Добро пожаловать! Ваши заголовки успешно обработаны.",
        "headers": {"User-Agent": user_agent, "Accept-Language": accept_language}
    }

# ============ ОТЛАДКА ============

@app.get("/debug/health", tags=["Debug"])
async def health_check():
    """Проверка здоровья"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "version": "1.0.0",
        "active_sessions": len(SESSIONS),
        "products_count": len(PRODUCTS_DB)
    }

# ============ ЗАПУСК ============

if __name__ == "__main__":
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)