import os
import logging
import threading
import time
from typing import Optional, Callable

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class GPIOHandler:
    """Handle GPIO interactions for coin acceptor and buttons"""
    
    def __init__(self):
        self._callbacks: list[Callable] = []
        self._gpio = None
        self._initialized = False
        self._coin_count = 0
        self._last_coin_time = 0
        self._coin_lock = threading.Lock()
        
        if settings.GPIO_ENABLED:
            self._init_gpio()
    
    def _init_gpio(self):
        """Initialize GPIO pins"""
        try:
            import RPi.GPIO as GPIO
            self._gpio = GPIO
            
            GPIO.setmode(GPIO.BCM)
            GPIO.setwarnings(False)
            
            # Setup coin acceptor pin
            GPIO.setup(settings.COIN_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)
            GPIO.add_event_detect(
                settings.COIN_PIN,
                GPIO.FALLING,
                callback=self._on_coin_pulse,
                bouncetime=50
            )
            
            # Setup button pin
            GPIO.setup(settings.BUTTON_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)
            GPIO.add_event_detect(
                settings.BUTTON_PIN,
                GPIO.FALLING,
                callback=self._on_button_press,
                bouncetime=200
            )
            
            self._initialized = True
            logger.info(f"GPIO initialized - Coin pin: {settings.COIN_PIN}, Button pin: {settings.BUTTON_PIN}")
            
        except ImportError:
            logger.warning("RPi.GPIO not available. Running in simulation mode.")
        except Exception as e:
            logger.error(f"Error initializing GPIO: {e}")
    
    def _on_coin_pulse(self, channel):
        """Handle coin acceptor pulse"""
        current_time = time.time()
        
        with self._coin_lock:
            # Debounce - ignore pulses within 100ms of each other
            if current_time - self._last_coin_time < 0.1:
                return
            
            self._last_coin_time = current_time
            self._coin_count += 1
            
            # Check if we have enough pulses for a credit
            if self._coin_count >= settings.COINS_PER_CREDIT:
                self._coin_count = 0
                logger.info("Coin credit registered!")
                self._notify_callbacks('coin_inserted')
    
    def _on_button_press(self, channel):
        """Handle physical button press"""
        logger.info("Button pressed!")
        self._notify_callbacks('button_pressed')
    
    def register_callback(self, callback: Callable):
        """Register a callback for GPIO events"""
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
                logger.error(f"Error in GPIO callback: {e}")
    
    def simulate_coin(self):
        """Simulate a coin insertion (for testing)"""
        logger.info("Simulating coin insertion")
        self._notify_callbacks('coin_inserted')
    
    def simulate_button(self):
        """Simulate a button press (for testing)"""
        logger.info("Simulating button press")
        self._notify_callbacks('button_pressed')
    
    def cleanup(self):
        """Clean up GPIO resources"""
        if self._initialized and self._gpio:
            try:
                self._gpio.cleanup()
                logger.info("GPIO cleaned up")
            except Exception as e:
                logger.error(f"Error cleaning up GPIO: {e}")


# Singleton instance
_gpio_handler = None

def get_gpio_handler() -> GPIOHandler:
    global _gpio_handler
    if _gpio_handler is None:
        _gpio_handler = GPIOHandler()
    return _gpio_handler
