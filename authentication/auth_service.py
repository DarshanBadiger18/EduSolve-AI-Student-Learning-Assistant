import re
import bcrypt
from database import db

def register(name,email,password):
    name=name.strip(); email=email.strip().lower()
    if len(name)<2: return False,"invalid_name"
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email): return False,"invalid_email"
    if len(password)<8: return False,"weak_password"
    try:
        uid=db.create_user(name,email,bcrypt.hashpw(password.encode(),bcrypt.gensalt()))
        return True,uid
    except Exception as exc:
        if "UNIQUE" in str(exc): return False,"duplicate_email"
        return False,"register_failed"

def authenticate(email,password):
    user=db.get_user_by_email(email.strip())
    if not user: return None
    try:
        if bcrypt.checkpw(password.encode(),user["password_hash"]):
            return {"user_id":user["user_id"],"name":user["name"],"email":user["email"],"language":user["language"],"theme":user["theme"],"model":user["model"]}
    except (ValueError,TypeError): pass
    return None
