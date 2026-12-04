import httpx
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.states import SharedFlow
from utils.auth import (
    CredentialsNotLinkedError,
    InvalidPassphraseError,
    get_credentials,
)
from utils.funcs.db import check_exists
from utils.i18n import get as tr
from utils.shared import shared_data

router = Router()


async def _post_action(username: str, token: str, method: str, post_id: int, *, liked: bool | None = None) -> None:
    endpoint = shared_data.require("cfg")["art_source"]["base_url"].rstrip("/")
    if method == "rate":
        url = f"{endpoint}/posts/{post_id}/votes.json"
        data = {"score": 1 if liked else -1}
    elif method == "favorite":
        url = f"{endpoint}/favorites.json"
        data = {"post_id": post_id}
    else:
        raise ValueError(f"Unsupported post action: {method}")

    async with httpx.AsyncClient(
        headers={"User-Agent": shared_data.require("e621useragent")},
        timeout=30.0,
    ) as client:
        response = await client.post(
            url,
            data=data,
            auth=(username, token),
        )
        response.raise_for_status()


async def _handle_action(callback: CallbackQuery, state: FSMContext, session, action: str, post_id: int, liked: bool | None = None):
    user = await check_exists(session, callback.from_user)
    await state.clear()
    await state.update_data(post_id=post_id, action=action, liked=liked, lang=user.lang)

    try:
        credentials = await get_credentials(session, callback.from_user.id, "")
    except CredentialsNotLinkedError:
        await callback.answer(tr("auth.not_linked", user.lang), show_alert=True)
        return
    except InvalidPassphraseError:
        await state.set_state(SharedFlow.passphrase)
        await callback.answer()
        if callback.message:
            await callback.message.answer(tr("auth.encrypted", user.lang))
        return

    try:
        await _post_action(*credentials, action, post_id, liked=liked)
    except httpx.HTTPError:
        return await callback.answer(tr(f"{action}.api_error", user.lang), show_alert=True)
    return await callback.answer(tr(f"{action}.success", user.lang))


@router.callback_query(F.data.startswith("rate:"))
async def rate_callback(callback: CallbackQuery, state: FSMContext, session):
    parts = (callback.data or "").split(":")
    if len(parts) != 3 or not parts[1].isdigit() or parts[2] not in {"0", "1"}:
        return await callback.answer("Invalid vote button.", show_alert=True)
    return await _handle_action(
        callback, state, session, "rate", int(parts[1]), liked=parts[2] == "1"
    )


@router.callback_query(F.data.startswith("favorite:"))
async def favorite_callback(callback: CallbackQuery, state: FSMContext, session):
    parts = (callback.data or "").split(":")
    if len(parts) != 2 or not parts[1].isdigit():
        return await callback.answer("Invalid favorite button.", show_alert=True)
    return await _handle_action(callback, state, session, "favorite", int(parts[1]))


@router.message(SharedFlow.passphrase)
async def rate_passphrase(message: Message, state: FSMContext, session):
    lang = (await state.get_data()).get("lang")
    passphrase = message.text or ""

    if passphrase == "/cancel":
        await state.clear()
        await message.answer(tr("rate.cancelled", lang))
        return

    data = await state.get_data()
    try:
        await message.delete()
    except Exception:
        pass

    try:
        username, api_key = await get_credentials(
            session, message.from_user.id, passphrase
        )
        await _post_action(
            username, api_key, data["action"], data["post_id"], liked=data.get("liked")
        )
    except InvalidPassphraseError:
        return await message.answer(tr("auth.invalid_passphrase", lang))
    except CredentialsNotLinkedError:
        await state.clear()
        return await message.answer(tr("auth.not_linked", lang))
    except httpx.HTTPError:
        await state.clear()
        return await message.answer(tr("rate.api_error", lang))

    await state.clear()
    await message.answer(tr(f"{data['action']}.success", lang))
