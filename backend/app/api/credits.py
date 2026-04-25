from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional

from ..core.database import get_db
from ..core.config import get_settings
from ..models.schemas import CreditResponse, CreditUpdate
from ..services.credits import get_credit_service

router = APIRouter(prefix="/credits", tags=["credits"])
settings = get_settings()


@router.get("/", response_model=CreditResponse)
def get_credits(db: Session = Depends(get_db)):
    """Get current credit balance"""
    credit_service = get_credit_service()

    # Ensure credit record exists
    credits = credit_service.get_credits(db)
    stats = credit_service.get_stats(db)

    return CreditResponse(
        amount=credits,
        total_inserted=stats['total_inserted'],
        last_updated=stats['last_updated']
    )


@router.post("/add")
def add_credits(
    amount: int = 1,
    db: Session = Depends(get_db)
):
    """Add credits (for testing or admin)"""
    credit_service = get_credit_service()
    new_balance = credit_service.add_credits(db, amount)

    return {
        "message": f"Added {amount} credit(s)",
        "credits": new_balance
    }


@router.post("/use")
def use_credits(
    amount: Optional[int] = None,
    db: Session = Depends(get_db)
):
    """Use credits"""
    amount = amount or settings.CREDIT_COST_PER_SONG
    credit_service = get_credit_service()

    success = credit_service.use_credits(db, amount)

    if success:
        credits = credit_service.get_credits(db)
        return {
            "message": f"Used {amount} credit(s)",
            "credits": credits
        }
    else:
        raise HTTPException(status_code=402, detail="Insufficient credits")


@router.post("/set")
def set_credits(
    amount: int,
    db: Session = Depends(get_db)
):
    """Set credit amount (admin only)"""
    credit_service = get_credit_service()
    new_balance = credit_service.set_credits(db, amount)

    return {
        "message": f"Credits set to {amount}",
        "credits": new_balance
    }


@router.get("/stats")
def get_credit_stats(db: Session = Depends(get_db)):
    """Get credit statistics"""
    credit_service = get_credit_service()
    return credit_service.get_stats(db)


@router.post("/simulate")
def simulate_coin(db: Session = Depends(get_db)):
    """Simulate a coin insertion (for testing)"""
    credit_service = get_credit_service()
    new_balance = credit_service.simulate_coin(db)

    return {
        "message": "Coin simulated",
        "credits": new_balance
    }


@router.get("/can-play")
def can_play(db: Session = Depends(get_db)):
    """Check if user can play a song"""
    credit_service = get_credit_service()
    can_play = credit_service.can_play(db)
    credits = credit_service.get_credits(db)

    return {
        "can_play": can_play,
        "credits": credits,
        "cost": 0 if settings.FREE_PLAY else settings.CREDIT_COST_PER_SONG,
        "free_play": settings.FREE_PLAY
    }
