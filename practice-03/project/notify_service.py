import logging

from fastapi import FastAPI
from pydantic import BaseModel, EmailStr, Field

app_notify = FastAPI(title="Notification Service")
logger = logging.getLogger("uvicorn.error")


class Notification(BaseModel):
    user_id: int = Field(gt=0)
    email: EmailStr
    message: str = Field(min_length=1, max_length=500)


@app_notify.post("/notify/")
async def send_notification(notification: Notification):
    logger.info("Welcome notification accepted for user_id=%d", notification.user_id)
    return {"status": "sent", "notification": notification}
