from aiogram.fsm.state import State, StatesGroup


class SharedFlow(StatesGroup):
    """FSM states shared by multiple routers/flows."""

    passphrase = State()
