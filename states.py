from aiogram.fsm.state import State, StatesGroup


class LangChoose(StatesGroup):
    choose = State()


class DriverReg(StatesGroup):
    name = State()
    phone = State()
    phone2 = State()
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
    phone2 = State()


class OrderForm(StatesGroup):
    from_place = State()
    to_place = State()
    depart = State()
    people = State()


class TripOrder(StatesGroup):
    people = State()


class Profile(StatesGroup):
    name = State()
    phone = State()
    phone2 = State()
    car = State()
