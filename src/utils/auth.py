"""Load per-user e621 credentials, optionally caching decrypted values in Redis."""
from sqlalchemy import select

from models.users import Users
from utils.cache import get_cache_manager
from utils.funcs.credentials import decrypt_credentials

DEFAULT_AUTH_CACHE_TTL = 600
_CACHE_PREFIX = "e621_auth:"


class CredentialsNotLinkedError(Exception):
    """The user has not linked an e621 account."""


class InvalidPassphraseError(Exception):
    """The supplied passphrase could not decrypt the stored credentials."""


async def get_credentials(
    session,
    user_id: int,
    passphrase: str,
    *,
    cache_ttl: int = DEFAULT_AUTH_CACHE_TTL,
    one_time: bool = False,
) -> tuple[str, str]:
    """Return (e621 username, API key).

    By default, decrypted credentials are cached in Redis for 10 minutes.
    Set ``one_time=True`` to consume and delete an existing cached value
    atomically, or to decrypt and return the value without caching it.
    """
    cache = get_cache_manager()
    key = f"{_CACHE_PREFIX}{user_id}"

    if one_time:
        cached = await cache.client.getdel(key)
        if cached is not None:
            import json
            data = json.loads(cached)
            return data["username"], data["api_key"]
    else:
        cached = await cache.get(key)
        if cached is not None:
            return cached["username"], cached["api_key"]

    user = (await session.execute(select(Users).where(Users.user_id == user_id))).scalar_one_or_none()
    if user is None or not all((user.e621_username, user.e621_api_key, user.e621_check, user.e621_salt)):
        raise CredentialsNotLinkedError(f"No e621 account linked for user {user_id}")

    credentials = decrypt_credentials(
        user.e621_username,
        user.e621_api_key,
        user.e621_check,
        user.e621_salt,
        passphrase,
    )
    if credentials is None:
        raise InvalidPassphraseError("The passphrase is invalid or credentials are corrupted")

    if not one_time:
        if cache_ttl <= 0:
            raise ValueError("cache_ttl must be positive")
        await cache.set(
            key,
            {"username": credentials[0], "api_key": credentials[1]},
            ttl=cache_ttl,
        )
    return credentials


async def clear_credentials_cache(user_id: int) -> None:
    """Remove decrypted credentials from Redis, e.g. after unlinking."""
    await get_cache_manager().delete(f"{_CACHE_PREFIX}{user_id}")

async def is_authorized(session, user_id: int):
    user = (await session.execute(select(Users).where(Users.user_id == user_id))).scalar_one_or_none()
    return not (user is None or not all((user.e621_username, user.e621_api_key, user.e621_check, user.e621_salt)))