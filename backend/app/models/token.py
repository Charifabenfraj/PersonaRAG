
from pydantic import BaseModel, EmailStr


class TokenUser(BaseModel):
    id: str
    email: EmailStr
    full_name: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    user: TokenUser
