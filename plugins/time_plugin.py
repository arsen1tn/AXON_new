"""Plugin example: NAME is the command, run(arg) returns the answer."""
from datetime import datetime

NAME = "время"

def run(arg):
    return datetime.now().strftime("Сейчас %H:%M, %d.%m.%Y")
