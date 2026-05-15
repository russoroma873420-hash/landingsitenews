from aiogram.fsm.state import State, StatesGroup


class MainStates(StatesGroup):
    main_menu = State()


class AuditStates(StatesGroup):
    waiting_for_text = State()
    reviewing_audit = State()


class EvaluateStates(StatesGroup):
    waiting_for_product = State()


class CopywriteStates(StatesGroup):
    waiting_for_product = State()
    viewing_result = State()
