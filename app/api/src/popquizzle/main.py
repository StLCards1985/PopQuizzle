from datetime import datetime, timedelta
import hashlib
import hmac
from io import BytesIO
import os
from pathlib import Path
import secrets
from typing import Generator, Literal
from urllib.parse import urlsplit
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.staticfiles import StaticFiles
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.datavalidation import DataValidation
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, String, create_engine, func
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, declarative_base, sessionmaker
from starlette.concurrency import run_in_threadpool

DATABASE_URL = os.environ.get("POPQUIZZLE_DATABASE_URL", os.environ.get("QUIZLY_DATABASE_URL"))
if DATABASE_URL is None:
    PROJECT_ROOT = Path(__file__).resolve().parents[4]
    DATABASE_URL = URL.create("sqlite", database=str(PROJECT_ROOT / "quizly.db"))
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()
COOKIE_NAME = "quizly_session"
SESSION_DURATION = timedelta(hours=12)
LOCK_DURATION = timedelta(minutes=15)
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_EXPANDED_BYTES = 25 * 1024 * 1024
MAX_IMPORT_ROWS = 1000
MAX_QUIZ_QUESTIONS = 15
IMPORT_HEADERS = (
    "Topic", "Question", "Choice A", "Choice B", "Choice C", "Choice D",
    "Correct answer", "First name", "Last name", "Initials", "Difficulty",
)
Difficulty = Literal["Easy", "Moderate", "Hard"]
secure_cookies_setting = os.environ.get("POPQUIZZLE_SECURE_COOKIES", os.environ.get("QUIZLY_SECURE_COOKIES", "true")).lower()
if secure_cookies_setting not in ("true", "false"):
    raise RuntimeError("POPQUIZZLE_SECURE_COOKIES (or legacy QUIZLY_SECURE_COOKIES) must be true or false.")
SECURE_COOKIES = secure_cookies_setting == "true"


class QuestionRecord(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True)
    category = Column(String, nullable=False, index=True)
    text = Column(String, nullable=False)
    options = Column(String, nullable=False)
    correct_answer = Column(String, nullable=False)
    author_name = Column(String, nullable=True)
    active = Column(Boolean, default=True, nullable=False)
    status = Column(String, default="approved", nullable=False)
    difficulty = Column(String, default="Easy", nullable=False)


class QuizResultRecord(Base):
    __tablename__ = "quiz_results"

    id = Column(Integer, primary_key=True)
    category = Column(String, nullable=False)
    score = Column(Integer, nullable=False)
    total = Column(Integer, nullable=False)
    completed_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    participant_name = Column(String, nullable=True)
    difficulty = Column(String, nullable=True)


class AdminRecord(Base):
    __tablename__ = "admins"

    id = Column(Integer, primary_key=True)
    username = Column(String(32), unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False)
    failed_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime, nullable=True)


Index("one_owner", AdminRecord.role, unique=True, sqlite_where=AdminRecord.role == "owner")


class AdminSessionRecord(Base):
    __tablename__ = "admin_sessions"

    token_hash = Column(String(64), primary_key=True)
    admin_id = Column(Integer, ForeignKey("admins.id"), nullable=False)
    csrf_token = Column(String, nullable=False)
    expires_at = Column(DateTime, nullable=False)


class IdentityInput(BaseModel):
    first_name: str | None = Field(default=None, max_length=80)
    last_name: str | None = Field(default=None, max_length=80)
    initials: str | None = Field(default=None, max_length=20)

    @field_validator("first_name", "last_name", "initials", mode="before")
    @classmethod
    def strip_identity_fields(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @model_validator(mode="after")
    def require_full_name_or_initials(self):
        has_first = self.first_name is not None
        has_last = self.last_name is not None
        has_initials = self.initials is not None
        if has_first and has_last and not has_initials:
            return self
        if has_initials and not has_first and not has_last:
            return self
        raise ValueError("Enter both a first and last name, or enter initials.")


class QuestionResponse(BaseModel):
    id: int
    category: str
    text: str
    options: list[str]
    correct_answer: str
    difficulty: Difficulty


class QuestionInput(BaseModel):
    category: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=500)
    options: list[str] = Field(min_length=2, max_length=6)
    correct_answer: str = Field(min_length=1)
    difficulty: Difficulty = "Easy"

    @field_validator("category", "text", "correct_answer")
    @classmethod
    def strip_question_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be blank.")
        return value

    @field_validator("options")
    @classmethod
    def validate_options(cls, options: list[str]) -> list[str]:
        options = [option.strip() for option in options]
        if any(not option or "|" in option or len(option) > 200 for option in options):
            raise ValueError("Answer choices must be nonempty, at most 200 characters, and cannot contain |.")
        if len(set(options)) != len(options):
            raise ValueError("Answer choices must be distinct.")
        return options

    @model_validator(mode="after")
    def validate_correct_answer(self):
        if self.correct_answer not in self.options:
            raise ValueError("The correct answer must be one of the options.")
        return self


class QuestionCreate(QuestionInput, IdentityInput):
    pass


class AdminQuestionResponse(QuestionResponse):
    author_name: str | None
    status: Literal["pending", "approved", "rejected"]


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9._-]+$")
    password: str = Field(min_length=12, max_length=128)

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        return value.lower()


class LoginInput(BaseModel):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)


class AdminResponse(BaseModel):
    id: int
    username: str
    role: Literal["owner", "admin"]


class SessionResponse(BaseModel):
    username: str
    role: Literal["owner", "admin"]
    csrf_token: str


class ImportPreviewRow(BaseModel):
    row: int
    category: str
    text: str
    options: list[str]
    correct_answer: str
    author_name: str
    difficulty: Difficulty


class ImportRowError(BaseModel):
    row: int
    message: str


class ImportPreview(BaseModel):
    rows: list[ImportPreviewRow]
    errors: list[ImportRowError]


class ImportResult(BaseModel):
    imported: int


class QuizSubmission(BaseModel):
    category: str = Field(min_length=1)
    answers: dict[int, str]
    question_ids: list[int] | None = Field(default=None, min_length=1, max_length=MAX_QUIZ_QUESTIONS)
    difficulty: Difficulty | None = None


class QuizResultResponse(BaseModel):
    id: int
    category: str
    score: int
    total: int
    completed_at: datetime
    participant_name: str | None = None
    difficulty: Difficulty | None = None


app = FastAPI(title="PopQuizzle API", version="1.0.0", docs_url=None, redoc_url=None, openapi_url=None)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    salt, expected = stored_hash.split(":", 1)
    actual = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return hmac.compare_digest(actual, bytes.fromhex(expected))


dummy_password_hash = hash_password(secrets.token_urlsafe(32))


def require_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if not origin:
        raise HTTPException(status_code=403, detail="A same-origin request is required.")
    parsed = urlsplit(origin)
    allowed_schemes = ("https",) if SECURE_COOKIES else ("http", "https")
    if (
        parsed.scheme not in allowed_schemes
        or parsed.netloc.lower() != request.headers.get("host", "").lower()
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise HTTPException(status_code=403, detail="A same-origin request is required.")


def require_session(
    request: Request, db: Session = Depends(get_db)
) -> tuple[AdminRecord, AdminSessionRecord]:
    token = request.cookies.get(COOKIE_NAME, "")
    if len(token) != 43:
        raise HTTPException(status_code=401, detail="Administrator login required.")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    session = db.get(AdminSessionRecord, token_hash)
    if session is None or session.expires_at <= datetime.utcnow():
        raise HTTPException(status_code=401, detail="Administrator login required.")
    admin = db.get(AdminRecord, session.admin_id)
    if admin is None or admin.role not in ("owner", "admin"):
        raise HTTPException(status_code=401, detail="Administrator login required.")
    return admin, session


def require_csrf(
    request: Request,
    csrf_token: str = Header(default="", alias="X-CSRF-Token"),
    auth: tuple[AdminRecord, AdminSessionRecord] = Depends(require_session),
) -> AdminRecord:
    require_origin(request)
    if not hmac.compare_digest(csrf_token.encode("utf-8"), auth[1].csrf_token.encode("utf-8")):
        raise HTTPException(status_code=403, detail="Invalid CSRF token.")
    return auth[0]


def require_owner(admin: AdminRecord = Depends(require_csrf)) -> AdminRecord:
    if admin.role != "owner":
        raise HTTPException(status_code=403, detail="Only the owner can add administrators.")
    return admin


def require_owner_read(auth: tuple[AdminRecord, AdminSessionRecord] = Depends(require_session)) -> AdminRecord:
    if auth[0].role != "owner":
        raise HTTPException(status_code=403, detail="Only the owner can view administrators.")
    return auth[0]


def serialize_question(question: QuestionRecord) -> QuestionResponse:
    return QuestionResponse(
        id=question.id,
        category=question.category,
        text=question.text,
        options=question.options.split("|"),
        correct_answer=question.correct_answer,
        difficulty=question.difficulty,
    )


def serialize_admin_question(question: QuestionRecord) -> AdminQuestionResponse:
    return AdminQuestionResponse(
        **serialize_question(question).model_dump(),
        author_name=question.author_name,
        status=question.status,
    )


def identity_name(identity: IdentityInput) -> str:
    if identity.initials:
        return identity.initials
    return f"{identity.first_name} {identity.last_name}"


def parse_import_workbook(data: bytes) -> tuple[list[QuestionCreate], ImportPreview]:
    questions: list[QuestionCreate] = []
    preview = ImportPreview(rows=[], errors=[])
    try:
        with ZipFile(BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > 200 or sum(member.file_size for member in members) > MAX_EXPANDED_BYTES:
                raise HTTPException(status_code=413, detail="Workbook contents exceed the allowed size.")
            if len({member.filename for member in members}) != len(members):
                raise HTTPException(status_code=422, detail="The workbook contains duplicate archive entries.")
            if any(member.flag_bits & 1 for member in members):
                raise HTTPException(status_code=422, detail="Encrypted workbooks are not supported.")
            if any(member.filename.lower().endswith("vbaproject.bin") for member in members):
                raise HTTPException(status_code=422, detail="Macro-enabled workbooks are not supported.")
        workbook = load_workbook(BytesIO(data), read_only=True, data_only=False, keep_links=False)
        try:
            if "Questions" not in workbook.sheetnames:
                raise HTTPException(status_code=422, detail="The workbook must contain the Questions sheet from the template.")
            sheet = workbook["Questions"]
            if sheet.max_row is None or sheet.max_column is None:
                raise HTTPException(status_code=422, detail="The workbook has invalid worksheet dimensions.")
            if sheet.max_row > MAX_IMPORT_ROWS + 1:
                raise HTTPException(status_code=422, detail=f"Use at most {MAX_IMPORT_ROWS} question rows, including blank rows.")
            if sheet.max_column > len(IMPORT_HEADERS):
                raise HTTPException(status_code=422, detail="The Questions sheet has unexpected columns. Use the template.")
            sheet.reset_dimensions()
            rows = sheet.iter_rows(min_row=1, max_col=len(IMPORT_HEADERS))
            header = next(rows, ())
            if tuple(cell.value for cell in header) != IMPORT_HEADERS:
                raise HTTPException(status_code=422, detail="The Questions sheet headers must match the current template, including Difficulty. Download a new template.")
            for row_number, cells in enumerate(rows, start=2):
                if row_number > MAX_IMPORT_ROWS + 1:
                    raise HTTPException(status_code=422, detail=f"Use at most {MAX_IMPORT_ROWS} question rows, including blank rows.")
                values = [cell.value for cell in cells]
                if all(value is None or (isinstance(value, str) and not value.strip()) for value in values):
                    continue
                if any(cell.data_type in ("f", "e") for cell in cells):
                    preview.errors.append(ImportRowError(row=row_number, message="Formulas and spreadsheet errors are not supported. Enter text values."))
                    continue
                if any(value is not None and not isinstance(value, str) for value in values):
                    preview.errors.append(ImportRowError(row=row_number, message="Every filled cell must contain text. Format numeric values as text."))
                    continue
                try:
                    question = QuestionCreate(
                        category=values[0], text=values[1], options=values[2:6],
                        correct_answer=values[6], first_name=values[7],
                        last_name=values[8], initials=values[9], difficulty=values[10],
                    )
                except ValidationError as exc:
                    details = "; ".join(error["msg"] for error in exc.errors(include_url=False))
                    preview.errors.append(ImportRowError(row=row_number, message=details))
                    continue
                questions.append(question)
                preview.rows.append(ImportPreviewRow(
                    row=row_number, category=question.category, text=question.text,
                    options=question.options, correct_answer=question.correct_answer,
                    author_name=identity_name(question), difficulty=question.difficulty,
                ))
            if not questions and not preview.errors:
                preview.errors.append(ImportRowError(row=2, message="Add at least one question."))
        finally:
            workbook.close()
    except (BadZipFile, DefusedXmlException, ParseError, InvalidFileException, KeyError, EOFError, OSError, ValueError, NotImplementedError) as exc:
        raise HTTPException(status_code=422, detail="Invalid or unreadable Excel workbook. Use the provided .xlsx template.") from exc
    return questions, preview


async def read_import_workbook(request: Request) -> bytes:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != XLSX_MIME:
        raise HTTPException(status_code=415, detail="Upload an Excel .xlsx workbook.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_IMPORT_BYTES:
            raise HTTPException(status_code=413, detail="Workbook exceeds the 5 MB upload limit.")
        data.extend(chunk)
    if not data:
        raise HTTPException(status_code=422, detail="The workbook is empty.")
    return bytes(data)


def seed_questions(db: Session) -> None:
    if db.query(QuestionRecord).count() > 0:
        return

    questions = [
        ("Science", "What is the chemical symbol for gold?", ["Ag", "Au", "Gd", "Go"], "Au"),
        ("Science", "Which planet is known as the Red Planet?", ["Venus", "Jupiter", "Mars", "Mercury"], "Mars"),
        ("Science", "What process do plants use to convert sunlight into energy?", ["Respiration", "Photosynthesis", "Fermentation", "Transpiration"], "Photosynthesis"),
        ("History", "The ancient city of Rome was founded on how many hills?", ["Five", "Seven", "Nine", "Twelve"], "Seven"),
        ("History", "Who was the first person to walk on the Moon?", ["Buzz Aldrin", "Neil Armstrong", "Yuri Gagarin", "Michael Collins"], "Neil Armstrong"),
        ("History", "The Renaissance began in which country?", ["France", "Greece", "Italy", "Spain"], "Italy"),
        ("Technology", "What does CPU stand for?", ["Central Processing Unit", "Computer Personal Utility", "Core Program User", "Central Program Utility"], "Central Processing Unit"),
        ("Technology", "Which language is primarily used to style web pages?", ["HTML", "Python", "CSS", "SQL"], "CSS"),
        ("Technology", "What does URL stand for?", ["Universal Resource Locator", "Uniform Resource Locator", "Unified Routing Link", "User Reference Line"], "Uniform Resource Locator"),
        ("Geography", "What is the largest ocean on Earth?", ["Atlantic Ocean", "Indian Ocean", "Arctic Ocean", "Pacific Ocean"], "Pacific Ocean"),
        ("Geography", "Which country is home to the city of Kyoto?", ["China", "South Korea", "Japan", "Thailand"], "Japan"),
        ("Geography", "What is the capital city of Canada?", ["Toronto", "Vancouver", "Ottawa", "Montreal"], "Ottawa"),
    ]
    db.add_all(
        [
            QuestionRecord(category=category, text=text, options="|".join(options), correct_answer=answer)
            for category, text, options, answer in questions
        ]
    )
    db.commit()


def initialize_database() -> None:
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        for table, column, definition in (
            ("questions", "author_name", "VARCHAR"),
            ("questions", "status", "VARCHAR NOT NULL DEFAULT 'approved'"),
            ("questions", "difficulty", "VARCHAR NOT NULL DEFAULT 'Easy'"),
            ("quiz_results", "participant_name", "VARCHAR"),
            ("quiz_results", "difficulty", "VARCHAR"),
        ):
            existing_columns = {
                row[1] for row in connection.exec_driver_sql(f"PRAGMA table_info({table})")
            }
            if column not in existing_columns:
                connection.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    db = SessionLocal()
    try:
        seed_questions(db)
    finally:
        db.close()


@app.on_event("startup")
def startup() -> None:
    initialize_database()


@app.get("/docs", include_in_schema=False)
def protected_docs(auth: tuple[AdminRecord, AdminSessionRecord] = Depends(require_session)):
    return get_swagger_ui_html(openapi_url="/openapi.json", title="PopQuizzle API docs")


@app.get("/redoc", include_in_schema=False)
def protected_redoc(auth: tuple[AdminRecord, AdminSessionRecord] = Depends(require_session)):
    return get_redoc_html(openapi_url="/openapi.json", title="PopQuizzle API docs")


@app.get("/openapi.json", include_in_schema=False)
def protected_openapi(auth: tuple[AdminRecord, AdminSessionRecord] = Depends(require_session)):
    return app.openapi()


@app.post("/api/auth/login", response_model=SessionResponse)
def login(payload: LoginInput, request: Request, response: Response, db: Session = Depends(get_db)):
    require_origin(request)
    admin = db.query(AdminRecord).filter(AdminRecord.username == payload.username.lower()).first()
    valid_password = verify_password(payload.password, admin.password_hash if admin else dummy_password_hash)
    now = datetime.utcnow()
    if admin is None or (admin.locked_until and admin.locked_until > now):
        raise HTTPException(status_code=401, detail="Invalid credentials or account temporarily locked.")
    if not valid_password:
        admin.failed_attempts += 1
        if admin.failed_attempts >= 5:
            admin.locked_until = now + LOCK_DURATION
            admin.failed_attempts = 0
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid credentials or account temporarily locked.")
    admin.failed_attempts = 0
    admin.locked_until = None
    db.query(AdminSessionRecord).filter(AdminSessionRecord.expires_at <= now).delete(synchronize_session=False)
    token = secrets.token_urlsafe(32)
    session = AdminSessionRecord(
        token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
        admin_id=admin.id,
        csrf_token=secrets.token_urlsafe(32),
        expires_at=now + SESSION_DURATION,
    )
    db.add(session)
    db.commit()
    response.set_cookie(
        COOKIE_NAME, token, max_age=int(SESSION_DURATION.total_seconds()),
        httponly=True, secure=SECURE_COOKIES, samesite="strict", path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    return SessionResponse(username=admin.username, role=admin.role, csrf_token=session.csrf_token)


@app.get("/api/auth/me", response_model=SessionResponse)
def current_admin(response: Response, auth: tuple[AdminRecord, AdminSessionRecord] = Depends(require_session)):
    response.headers["Cache-Control"] = "no-store"
    return SessionResponse(username=auth[0].username, role=auth[0].role, csrf_token=auth[1].csrf_token)


@app.post("/api/auth/logout", status_code=204)
def logout(
    response: Response,
    admin: AdminRecord = Depends(require_csrf),
    auth: tuple[AdminRecord, AdminSessionRecord] = Depends(require_session),
    db: Session = Depends(get_db),
):
    db.delete(auth[1])
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/", secure=SECURE_COOKIES, httponly=True, samesite="strict")


@app.get("/api/admin/users", response_model=list[AdminResponse])
def list_admins(owner: AdminRecord = Depends(require_owner_read), db: Session = Depends(get_db)):
    return [AdminResponse(id=admin.id, username=admin.username, role=admin.role) for admin in db.query(AdminRecord).order_by(AdminRecord.username).all()]


@app.post("/api/admin/users", response_model=AdminResponse, status_code=201)
def create_admin(payload: Credentials, owner: AdminRecord = Depends(require_owner), db: Session = Depends(get_db)):
    admin = AdminRecord(username=payload.username, password_hash=hash_password(payload.password), role="admin")
    db.add(admin)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="That username is already in use.")
    db.refresh(admin)
    return AdminResponse(id=admin.id, username=admin.username, role=admin.role)


@app.get("/api/admin/import-template")
def download_import_template(auth: tuple[AdminRecord, AdminSessionRecord] = Depends(require_session)):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Questions"
    sheet.append(IMPORT_HEADERS)
    sheet.freeze_panes = "A2"
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for column, width in zip("ABCDEFGHIJK", (22, 42, 20, 20, 20, 20, 22, 18, 18, 15, 16)):
        sheet.column_dimensions[column].width = width
    difficulty_choices = DataValidation(type="list", formula1='"Easy,Moderate,Hard"', allow_blank=False)
    sheet.add_data_validation(difficulty_choices)
    difficulty_choices.add(f"K2:K{MAX_IMPORT_ROWS + 1}")
    instructions = workbook.create_sheet("Instructions")
    for line in (
        "Enter one question per row on the Questions sheet. Do not change the header row.",
        "Fill in all four distinct answer choices. Correct answer must exactly match one choice.",
        "For each question, enter both first and last name OR initials, not both.",
        "Enter Easy, Moderate, or Hard in the Difficulty column for every question.",
        "Enter text values, not formulas. Leave unused rows empty.",
        "Maximum: 1,000 question rows and a 5 MB .xlsx file. Imports are approved immediately.",
    ):
        instructions.append((line,))
    instructions.column_dimensions["A"].width = 95
    output = BytesIO()
    workbook.save(output)
    workbook.close()
    return Response(
        content=output.getvalue(), media_type=XLSX_MIME,
        headers={"Content-Disposition": 'attachment; filename="popquizzle-question-template.xlsx"', "Cache-Control": "no-store"},
    )


@app.post(
    "/api/admin/import/preview", response_model=ImportPreview,
    openapi_extra={"requestBody": {"required": True, "content": {XLSX_MIME: {"schema": {"type": "string", "format": "binary"}}}}},
)
async def preview_import(request: Request, admin: AdminRecord = Depends(require_csrf)):
    data = await read_import_workbook(request)
    _, preview = await run_in_threadpool(parse_import_workbook, data)
    return preview


@app.post(
    "/api/admin/import", response_model=ImportResult, status_code=201,
    openapi_extra={"requestBody": {"required": True, "content": {XLSX_MIME: {"schema": {"type": "string", "format": "binary"}}}}},
)
async def import_questions(
    request: Request, admin: AdminRecord = Depends(require_csrf), db: Session = Depends(get_db),
):
    data = await read_import_workbook(request)
    questions, preview = await run_in_threadpool(parse_import_workbook, data)
    if preview.errors:
        raise HTTPException(status_code=422, detail="No questions imported. Fix the errors shown in the preview.")
    db.add_all([
        QuestionRecord(
            category=question.category, text=question.text, options="|".join(question.options),
            correct_answer=question.correct_answer, author_name=identity_name(question), status="approved",
            difficulty=question.difficulty,
        )
        for question in questions
    ])
    db.commit()
    return ImportResult(imported=len(questions))


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/categories", response_model=list[str])
def get_categories(db: Session = Depends(get_db)) -> list[str]:
    return [row[0] for row in db.query(QuestionRecord.category).filter(QuestionRecord.active.is_(True), QuestionRecord.status == "approved").distinct().order_by(QuestionRecord.category).all()]


@app.get("/api/questions", response_model=list[QuestionResponse])
def get_questions(
    response: Response,
    category: str | None = Query(default=None),
    difficulty: Difficulty | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[QuestionResponse]:
    query = db.query(QuestionRecord).filter(QuestionRecord.active.is_(True), QuestionRecord.status == "approved")
    if category:
        query = query.filter(QuestionRecord.category == category)
    if difficulty:
        query = query.filter(QuestionRecord.difficulty == difficulty)
    questions = query.order_by(func.random()).limit(MAX_QUIZ_QUESTIONS).all()
    if not questions:
        raise HTTPException(status_code=404, detail="No approved questions found for this topic and difficulty.")
    response.headers["Cache-Control"] = "no-store"
    return [serialize_question(question) for question in questions]


@app.post("/api/questions", response_model=QuestionResponse, status_code=201)
def create_question(payload: QuestionCreate, db: Session = Depends(get_db)) -> QuestionResponse:
    question = QuestionRecord(
        category=payload.category,
        text=payload.text,
        options="|".join(payload.options),
        correct_answer=payload.correct_answer,
        author_name=identity_name(payload),
        status="pending",
        difficulty=payload.difficulty,
    )
    db.add(question)
    db.commit()
    db.refresh(question)
    return serialize_question(question)


@app.delete("/api/questions/{question_id}", status_code=204)
def delete_question(question_id: int, admin: AdminRecord = Depends(require_csrf), db: Session = Depends(get_db)) -> None:
    question = db.get(QuestionRecord, question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="Question not found.")
    question.active = False
    db.commit()


@app.put("/api/questions/{question_id}", response_model=QuestionResponse)
def update_question(
    question_id: int, payload: QuestionInput, admin: AdminRecord = Depends(require_csrf), db: Session = Depends(get_db)
) -> QuestionResponse:
    question = db.get(QuestionRecord, question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="Question not found.")
    question.category = payload.category
    question.text = payload.text
    question.options = "|".join(payload.options)
    question.correct_answer = payload.correct_answer
    if "difficulty" in payload.model_fields_set:
        question.difficulty = payload.difficulty
    db.commit()
    db.refresh(question)
    return serialize_question(question)


@app.get("/api/admin/questions", response_model=list[AdminQuestionResponse])
def list_admin_questions(
    status: Literal["pending", "approved", "rejected"] = "pending",
    auth: tuple[AdminRecord, AdminSessionRecord] = Depends(require_session),
    db: Session = Depends(get_db),
) -> list[AdminQuestionResponse]:
    questions = db.query(QuestionRecord).filter(QuestionRecord.active.is_(True), QuestionRecord.status == status).order_by(QuestionRecord.id).all()
    return [serialize_admin_question(question) for question in questions]


@app.post("/api/admin/questions/{question_id}/{decision}", response_model=AdminQuestionResponse)
def review_question(
    question_id: int, decision: Literal["approve", "reject"],
    admin: AdminRecord = Depends(require_csrf), db: Session = Depends(get_db),
) -> AdminQuestionResponse:
    question = db.get(QuestionRecord, question_id)
    if question is None or not question.active:
        raise HTTPException(status_code=404, detail="Question not found.")
    if question.status != "pending":
        raise HTTPException(status_code=409, detail="Only pending questions can be reviewed.")
    question.status = "approved" if decision == "approve" else "rejected"
    db.commit()
    db.refresh(question)
    return serialize_admin_question(question)


@app.post("/api/quiz/submit", response_model=QuizResultResponse)
def submit_quiz(payload: QuizSubmission, db: Session = Depends(get_db)) -> QuizResultResponse:
    query = db.query(QuestionRecord).filter(QuestionRecord.active.is_(True), QuestionRecord.status == "approved")
    if payload.category != "All topics":
        query = query.filter(QuestionRecord.category == payload.category)
    if payload.difficulty is not None:
        query = query.filter(QuestionRecord.difficulty == payload.difficulty)
    if payload.question_ids is not None:
        if len(set(payload.question_ids)) != len(payload.question_ids):
            raise HTTPException(status_code=422, detail="Question IDs must be unique.")
        query = query.filter(QuestionRecord.id.in_(payload.question_ids))
    questions = query.limit(MAX_QUIZ_QUESTIONS + 1).all()
    if not questions:
        raise HTTPException(status_code=404, detail="Quiz category not found.")
    if len(questions) > MAX_QUIZ_QUESTIONS:
        raise HTTPException(status_code=422, detail="Submit the IDs of at most 15 quiz questions.")
    question_map = {question.id: question for question in questions}
    if payload.question_ids is not None and set(payload.question_ids) != set(question_map):
        raise HTTPException(status_code=422, detail="A quiz question is no longer available.")
    if set(payload.answers) - set(question_map):
        raise HTTPException(status_code=422, detail="Submission contains an invalid question.")
    score = sum(
        1 for question_id, answer in payload.answers.items()
        if question_map[question_id].correct_answer == answer
    )
    result = QuizResultRecord(category=payload.category, difficulty=payload.difficulty, score=score, total=len(questions))
    db.add(result)
    db.commit()
    db.refresh(result)
    return result


@app.get("/api/quiz/history", response_model=list[QuizResultResponse])
def get_history(db: Session = Depends(get_db)) -> list[QuizResultResponse]:
    return db.query(QuizResultRecord).order_by(QuizResultRecord.completed_at.desc()).limit(20).all()


@app.patch("/api/quiz/{quiz_id}/identity", response_model=QuizResultResponse)
def set_quiz_identity(
    quiz_id: int, payload: IdentityInput, db: Session = Depends(get_db)
) -> QuizResultResponse:
    result = db.get(QuizResultRecord, quiz_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Quiz result not found.")
    result.participant_name = identity_name(payload)
    db.commit()
    db.refresh(result)
    return result


@app.get("/api/quiz/{quiz_id}", response_model=QuizResultResponse)
def get_quiz_result(quiz_id: int, db: Session = Depends(get_db)) -> QuizResultResponse:
    result = db.get(QuizResultRecord, quiz_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Quiz result not found.")
    return result


static_dir = os.environ.get("POPQUIZZLE_STATIC_DIR", os.environ.get("QUIZLY_STATIC_DIR"))
if static_dir:
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="web")

