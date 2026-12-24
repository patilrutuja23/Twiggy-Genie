from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials

from app.agent.genie import run_genie_turn
from app.models.user import User
from app.schemas.commerce import ChatStreamRequest
from app.security.auth import bearer_scheme, get_current_user

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("/stream")
async def chat_stream(
    payload: ChatStreamRequest,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token.",
        )

    history = [{"role": m.role, "content": m.content} for m in payload.history]
    event_stream = run_genie_turn(
        user=current_user,
        token=credentials.credentials,
        message=payload.message,
        history=history,
        explicit_confirmation_id=payload.confirmation_id,
        explicit_high_value_confirmed=payload.high_value_confirmed,
    )
    return StreamingResponse(
        event_stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
