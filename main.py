# with token,oauthlogin and html frontend
from fastapi import (
    FastAPI,
    HTTPException,
    Depends,
    Request,
    status
)

from fastapi.security import (
    OAuth2PasswordBearer,
    OAuth2PasswordRequestForm
)

from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from pydantic import BaseModel, ConfigDict
from typing import Optional

from jose import jwt, JWTError
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import (
    VerifyMismatchError,
    VerificationError
)

from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Float
)

from sqlalchemy.orm import (
    declarative_base,
    sessionmaker,
    Session
)

import os


# ==========================================
# 1. FASTAPI APPLICATION
# ==========================================

app = FastAPI(title="Mini E-commerce API")

templates = Jinja2Templates(directory="templates")


# ==========================================
# 2. SQLITE DATABASE CONFIGURATION
# ==========================================

DATABASE_URL = "sqlite:///./ecommerce.db"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()


# ==========================================
# 3. DATABASE MODELS
# ==========================================

class UserDB(Base):

    __tablename__ = "users"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    username = Column(
        String,
        unique=True,
        index=True,
        nullable=False
    )

    hashed_password = Column(
        String,
        nullable=False
    )


class ProductDB(Base):

    __tablename__ = "products"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    name = Column(
        String,
        nullable=False
    )

    price = Column(
        Float,
        nullable=False
    )

    stock = Column(
        Integer,
        nullable=False
    )


# Create tables automatically

Base.metadata.create_all(bind=engine)


# ==========================================
# 4. DATABASE DEPENDENCY
# ==========================================

def get_db():

    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()


# ==========================================
# 5. AUTHENTICATION CONFIGURATION
# ==========================================

SECRET_KEY = os.getenv(
    "SECRET_KEY",
    "development-secret-key-change-before-production"
)

ALGORITHM = "HS256"

ACCESS_TOKEN_EXPIRE_MINUTES = 30

pwd_context = PasswordHasher()

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="login"
)


# ==========================================
# 6. PASSWORD VERIFICATION
# ==========================================

def verify_password(password, hashed_password):

    try:

        return pwd_context.verify(
            hashed_password,
            password
        )

    except (
        VerifyMismatchError,
        VerificationError
    ):
        return False


def authenticate_user(
    username,
    password,
    db: Session
):

    user = db.query(UserDB).filter(
        UserDB.username == username
    ).first()

    if not user:
        return False

    if not verify_password(
        password,
        user.hashed_password
    ):
        return False

    if pwd_context.check_needs_rehash(
        user.hashed_password
    ):

        user.hashed_password = pwd_context.hash(
            password
        )

        db.commit()

    return user


# ==========================================
# 7. CREATE JWT TOKEN
# ==========================================

def create_access_token(data: dict):

    to_encode = data.copy()

    expire = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    to_encode.update({
        "exp": expire
    })

    encoded_jwt = jwt.encode(
        to_encode,
        SECRET_KEY,
        algorithm=ALGORITHM
    )

    return encoded_jwt


# ==========================================
# 8. VERIFY JWT TOKEN
# ==========================================

def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"}
    )

    try:

        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        username = payload.get("sub")

        if username is None:
            raise credentials_exception

    except JWTError:
        raise credentials_exception

    user = db.query(UserDB).filter(
        UserDB.username == username
    ).first()

    if user is None:
        raise credentials_exception

    return user


# ==========================================
# 9. CREATE DEFAULT ADMIN
# ==========================================

@app.on_event("startup")
def create_admin():

    db = SessionLocal()

    try:

        admin = db.query(UserDB).filter(
            UserDB.username == "admin"
        ).first()

        if not admin:

            admin = UserDB(
                username="admin",
                hashed_password=pwd_context.hash(
                    os.getenv(
                        "ADMIN_PASSWORD",
                        "ChangeMe123!"
                    )
                )
            )

            db.add(admin)
            db.commit()

    finally:
        db.close()


# ==========================================
# 10. LOGIN API
# ==========================================

@app.post("/login")
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):

    user = authenticate_user(
        form_data.username,
        form_data.password,
        db
    )

    if not user:

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password"
        )

    access_token = create_access_token(
        data={"sub": user.username}
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


# ==========================================
# 11. HTML LOGIN PAGE
# ==========================================

@app.get("/", response_class=HTMLResponse)
def login_page(request: Request):

    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={}
    )


# ==========================================
# 12. HTML DASHBOARD PAGE
# ==========================================

@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request):

    return templates.TemplateResponse(
        request=request,
        name="products.html",
        context={}
    )


# ==========================================
# 13. PYDANTIC MODELS
# ==========================================

class Product(BaseModel):

    name: str
    price: float
    stock: int


class ProductPatch(BaseModel):

    name: Optional[str] = None
    price: Optional[float] = None
    stock: Optional[int] = None


class ProductResponse(Product):

    id: int

    model_config = ConfigDict(from_attributes=True)


# ==========================================
# 14. GET ALL PRODUCTS
# ==========================================

@app.get(
    "/products",
    response_model=list[ProductResponse]
)
def get_products(
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    return db.query(ProductDB).all()


# ==========================================
# 15. GET PRODUCT BY ID
# ==========================================

@app.get(
    "/products/{product_id}",
    response_model=ProductResponse
)
def get_product(
    product_id: int,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    product = db.query(ProductDB).filter(
        ProductDB.id == product_id
    ).first()

    if not product:

        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    return product


# ==========================================
# 16. CREATE PRODUCT
# ==========================================

@app.post(
    "/products",
    status_code=201,
    response_model=ProductResponse
)
def create_product(
    product: Product,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    new_product = ProductDB(
        name=product.name,
        price=product.price,
        stock=product.stock
    )

    db.add(new_product)

    db.commit()

    db.refresh(new_product)

    return new_product


# ==========================================
# 17. UPDATE PRODUCT (PUT)
# ==========================================

@app.put(
    "/products/{product_id}",
    response_model=ProductResponse
)
def update_product(
    product_id: int,
    updated_product: Product,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    product = db.query(ProductDB).filter(
        ProductDB.id == product_id
    ).first()

    if not product:

        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    product.name = updated_product.name
    product.price = updated_product.price
    product.stock = updated_product.stock

    db.commit()

    db.refresh(product)

    return product


# ==========================================
# 18. PARTIAL UPDATE (PATCH)
# ==========================================

@app.patch(
    "/products/{product_id}",
    response_model=ProductResponse
)
def patch_product(
    product_id: int,
    updated_data: ProductPatch,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    product = db.query(ProductDB).filter(
        ProductDB.id == product_id
    ).first()

    if not product:

        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    update_fields = updated_data.model_dump(
        exclude_unset=True
    )

    for key, value in update_fields.items():

        setattr(product, key, value)

    db.commit()

    db.refresh(product)

    return product


# ==========================================
# 19. DELETE PRODUCT
# ==========================================

@app.delete("/products/{product_id}")
def delete_product(
    product_id: int,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    product = db.query(ProductDB).filter(
        ProductDB.id == product_id
    ).first()

    if not product:

        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    db.delete(product)

    db.commit()

    return {
        "message": "Product deleted successfully"
    }


# ==========================================
# 20. HEALTH CHECK
# ==========================================

@app.get("/health")
def health_check():

    return {
        "status": "running",
        "application": "Mini E-commerce API",
        "database": "SQLite"
    }
