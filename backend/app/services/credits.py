import os
import logging
import threading
import time
from typing import Optional, Callable
from datetime import datetime

from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..models.models import Credit, PlayHistory, Song

logger = logging.getLogger(__name__)
settings = get_settings()


class CreditService:
    def __init__(self):
        self._lock = threading.Lock()
        self._callbacks: list[Callable] = []
        self._gpio_handler = None

        # Initialize GPIO if enabled and on Raspberry Pi
        if settings.GPIO_ENABLED:
            self._init_gpio()

    def _init_gpio(self):
        """Initialize GPIO for coin acceptor"""
        try:
            import RPi.GPIO as GPIO

            GPIO.setmode(GPIO.BCM)
            GPIO.setup(settings.COIN_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)
            GPIO.add_event_detect(
                settings.COIN_PIN,
                GPIO.FALLING,
                callback=self._coin_inserted,
                bouncetime=200
            )

            logger.info(f"GPIO initialized on pin {settings.COIN_PIN}")

        except ImportError:
            logger.warning("RPi.GPIO not available. Running in simulation mode.")
        except Exception as e:
            logger.error(f"Error initializing GPIO: {e}")

    def _coin_inserted(self, channel):
        """Callback when coin is inserted"""
        logger.info("Coin inserted!")
        # This will be called from GPIO interrupt
        # We need to handle this carefully with the database
        # For now, just notify that a coin was inserted
        self._notify_callbacks('coin_inserted')

    def get_credits(self, db: Session) -> int:
        """Get current credit balance"""
        credit = db.query(Credit).first()
        if not credit:
            credit = Credit(amount=0, total_inserted=0)
            db.add(credit)
            db.commit()
        return credit.amount

    def add_credits(self, db: Session, amount: int = 1) -> int:
        """Add credits (e.g., when coin inserted)"""
        with self._lock:
            credit = db.query(Credit).first()
            if not credit:
                credit = Credit(amount=0, total_inserted=0)
                db.add(credit)

            credit.amount += amount
            credit.total_inserted += amount
            credit.last_updated = datetime.now()
            db.commit()

            logger.info(f"Added {amount} credit(s). Total: {credit.amount}")
            self._notify_callbacks('credits_changed', credit.amount)

            return credit.amount

    def use_credits(self, db: Session, amount: int = None) -> bool:
        """Use credits to play a song"""
        if settings.FREE_PLAY:
            return True

        amount = amount or settings.CREDIT_COST_PER_SONG

        with self._lock:
            credit = db.query(Credit).first()
            if not credit:
                return False

            if credit.amount < amount:
                logger.warning(f"Not enough credits. Have: {credit.amount}, Need: {amount}")
                return False

            credit.amount -= amount
            credit.last_updated = datetime.now()
            db.commit()

            logger.info(f"Used {amount} credit(s). Remaining: {credit.amount}")
            self._notify_callbacks('credits_changed', credit.amount)

            return True

    def set_credits(self, db: Session, amount: int) -> int:
        """Set credit amount (admin function)"""
        with self._lock:
            credit = db.query(Credit).first()
            if not credit:
                credit = Credit(amount=0, total_inserted=0)
                db.add(credit)

            credit.amount = max(0, amount)
            credit.last_updated = datetime.now()
            db.commit()

            logger.info(f"Credits set to {credit.amount}")
            self._notify_callbacks('credits_changed', credit.amount)

            return credit.amount

    def can_play(self, db: Session) -> bool:
        """Check if user can play a song"""
        if settings.FREE_PLAY:
            return True

        credits = self.get_credits(db)
        return credits >= settings.CREDIT_COST_PER_SONG

    def get_stats(self, db: Session) -> dict:
        """Get credit statistics"""
        credit = db.query(Credit).first()
        if not credit:
            return {
                'credits': 0,
                'total_inserted': 0,
                'last_updated': None
            }

        return {
            'credits': credit.amount,
            'total_inserted': credit.total_inserted,
            'last_updated': credit.last_updated.isoformat() if credit.last_updated else None
        }

    def record_play(self, db: Session, song_id: int, source: str = "local", credits_used: int = None):
        """Record a song play in history"""
        if credits_used is None:
            credits_used = 0 if settings.FREE_PLAY else settings.CREDIT_COST_PER_SONG

        history = PlayHistory(
            song_id=song_id,
            source=source,
            credits_used=credits_used
        )
        db.add(history)

        # Update play count
        song = db.query(Song).filter(Song.id == song_id).first()
        if song:
            song.play_count += 1

        db.commit()
        logger.info(f"Recorded play: song_id={song_id}, source={source}")

    def get_play_history(self, db: Session, limit: int = 50) -> list:
        """Get play history"""
        from app.models.models import PlayHistory

        history = db.query(PlayHistory).order_by(
            PlayHistory.played_at.desc()
        ).limit(limit).all()

        return history

    def register_callback(self, callback: Callable):
        """Register a callback for credit events"""
        self._callbacks.append(callback)

    def unregister_callback(self, callback: Callable):
        """Unregister a callback"""
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def _notify_callbacks(self, event: str, data=None):
        """Notify all registered callbacks"""
        for callback in self._callbacks:
            try:
                callback(event, data)
            except Exception as e:
                logger.error(f"Error in credit callback: {e}")

    def simulate_coin(self, db: Session) -> int:
        """Simulate a coin insertion (for testing)"""
        logger.info("Simulating coin insertion")
        return self.add_credits(db, settings.COINS_PER_CREDIT)

    def cleanup(self):
        """Clean up GPIO resources"""
        if settings.GPIO_ENABLED:
            try:
                import RPi.GPIO as GPIO
                GPIO.cleanup()
                logger.info("GPIO cleaned up")
            except:
                pass


# Singleton instance
_credit_service = None

def get_credit_service() -> CreditService:
    global _credit_service
    if _credit_service is None:
        _credit_service = CreditService()
    return _credit_service
