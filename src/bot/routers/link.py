from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.enums import ChatType
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import update

from models.users import Users
from utils.funcs.credentials import encrypt_credentials
from utils.funcs.db import check_exists
from utils.i18n import get as tr

router = Router()


class LinkFlow(StatesGroup):
    username = State()
    api_key = State()
    passphrase = State()


class UnlinkFlow(StatesGroup):
    confirm = State()


def _confirm_keyboard(action: str):
    keyboard = InlineKeyboardBuilder()
    keyboard.button(text="✅ " + tr("link.yes"), callback_data=f"{action}:yes")
    keyboard.button(text="❌ " + tr("link.cancel"), callback_data=f"{action}:no")
    keyboard.adjust(2)
    return keyboard.as_markup()


@router.message(Command("link"))
async def link_start(message: Message, state: FSMContext, session):
    if message.chat.type != ChatType.PRIVATE:
        return await message.answer(tr("link.private_only"))
    user = await check_exists(session, message.from_user)
    if all((user.e621_username, user.e621_api_key, user.e621_check, user.e621_salt)):
        return await message.answer(tr("link.already_linked", user.lang))
    await state.clear()
    await state.update_data(lang=user.lang)
    await state.set_state(LinkFlow.username)
    await message.answer(tr("link.ask_username", user.lang))


@router.message(LinkFlow.username)
async def link_username(message: Message, state: FSMContext):
    if message.chat.type != ChatType.PRIVATE:
        return
    if message.text == "/cancel":
        lang = (await state.get_data()).get("lang")
        await state.clear()
        return await message.answer(tr("link.cancelled", lang))
    lang = (await state.get_data()).get("lang")
    username = (message.text or "").strip()
    if not username or username.startswith("/"):
        return await message.answer(tr("link.invalid_username", lang))
    await state.update_data(username=username)
    await state.set_state(LinkFlow.api_key)
    # This translation intentionally contains Telegram HTML links.
    await message.answer(tr("link.ask_api_key", lang, html_escape=False), disable_web_page_preview=True)


@router.message(LinkFlow.api_key)
async def link_api_key(message: Message, state: FSMContext):
    if message.chat.type != ChatType.PRIVATE:
        return
    if message.text == "/cancel":
        lang = (await state.get_data()).get("lang")
        await state.clear()
        return await message.answer(tr("link.cancelled", lang))
    lang = (await state.get_data()).get("lang")
    api_key = (message.text or "").strip()
    if not api_key or api_key.startswith("/"):
        return await message.answer(tr("link.invalid_api_key", lang))
    await state.update_data(api_key=api_key)
    await state.set_state(LinkFlow.passphrase)
    try:
        await message.delete()
    except Exception:
        pass
    await message.answer(tr("link.ask_passphrase", lang))


@router.message(LinkFlow.passphrase)
async def link_passphrase(message: Message, state: FSMContext, session):
    if message.chat.type != ChatType.PRIVATE:
        return
    if message.text == "/cancel":
        lang = (await state.get_data()).get("lang")
        await state.clear()
        return await message.answer(tr("link.cancelled", lang))
    lang = (await state.get_data()).get("lang")
    passphrase = message.text or ""
    if len(passphrase) < 8:
        return await message.answer(tr("link.short_passphrase", lang))

    try:
        await message.delete()
    except Exception:
        pass

    data = await state.get_data()
    encrypted = encrypt_credentials(data["username"], data["api_key"], passphrase)
    await session.execute(
        update(Users).where(Users.user_id == message.from_user.id).values(
            e621_username=encrypted[0], e621_api_key=encrypted[1],
            e621_check=encrypted[2], e621_salt=encrypted[3],
        )
    )
    await session.commit()
    await state.clear()
    user = await check_exists(session, message.from_user)
    await message.answer(tr("link.success", user.lang))


@router.message(Command("unlink"))
async def unlink_start(message: Message, state: FSMContext, session):
    user = await check_exists(session, message.from_user)
    if not all((user.e621_username, user.e621_api_key, user.e621_check, user.e621_salt)):
        return await message.answer(tr("unlink.not_linked", user.lang))
    await state.clear()
    await state.set_state(UnlinkFlow.confirm)
    keyboard = InlineKeyboardBuilder()
    keyboard.button(text="✅ " + tr("unlink.confirm_yes", user.lang), callback_data="unlink:yes")
    keyboard.button(text="❌ " + tr("unlink.confirm_cancel", user.lang), callback_data="unlink:no")
    keyboard.adjust(2)
    await message.answer(tr("unlink.confirm", user.lang), reply_markup=keyboard.as_markup())


@router.callback_query(F.data.startswith("unlink:"), UnlinkFlow.confirm)
async def unlink_confirm(callback: CallbackQuery, state: FSMContext, session):
    user = await check_exists(session, callback.from_user)
    if callback.data == "unlink:yes":
        await session.execute(update(Users).where(Users.user_id == callback.from_user.id).values(
            e621_username=None, e621_api_key=None, e621_check=None, e621_salt=None,
        ))
        await session.commit()
        response = tr("unlink.success", user.lang)
    else:
        response = tr("unlink.cancelled", user.lang)
    await state.clear()
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(response)


@router.message(Command("cancel"))
async def cancel_flow(message: Message, state: FSMContext):
    lang = (await state.get_data()).get("lang")
    await state.clear()
    await message.answer(tr("link.cancelled", lang))
