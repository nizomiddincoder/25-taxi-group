from aiogram.fsm.state import State, StatesGroup


class DriverReg(StatesGroup):
    name = State()
    phone = State()
    car = State()


class TripForm(StatesGroup):
    from_place = State()
    to_place = State()
    depart = State()
    seats = State()
    note = State()


class ClientReg(StatesGroup):
    name = State()
    phone = State()


class OrderForm(StatesGroup):
    from_place = State()
    to_place = State()
    depart = State()
    people = State()


class TripOrder(StatesGroup):
    people = State()

