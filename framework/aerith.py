
from __future__ import annotations

import discord_vr
import asyncio
import itertools
import logging
import os
import pkgutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks
from loguru import logger

try:
    import aiomysql
except ImportError:
    aiomysql = None

from framework import config as bot_config
from framework.tools.core import block_main_server

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass


class _InterceptHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno
        frame, depth = logging.currentframe(), 2
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1
        logger.patch(lambda r: r.update(name=record.name)).opt(
            depth=depth, exception=record.exc_info
        ).log(level, record.getMessage())


@dataclass(frozen=True, slots=True)
class Palette:
    primary: discord.Color = discord.Color.from_str("#5865F2")
    success: discord.Color = discord.Color.from_str("#57F287")
    warning: discord.Color = discord.Color.from_str("#FEE75C")
    error: discord.Color = discord.Color.from_str("#ED4245")
    info: discord.Color = discord.Color.from_str("#5865F2")
    neutral: discord.Color = discord.Color.from_str("#95A5A6")


def _env_set(name: str, default: str) -> set[str]:
    return {part.strip().lower() for part in os.getenv(name, default).split(",") if part.strip()}


def _build_intents() -> discord.Intents:
    if os.getenv("INTENTS", "default").lower() == "all":
        return discord.Intents.all()
    return discord.Intents.default()


def _install_types() -> app_commands.AppInstallationType:
    values = _env_set("INSTALL_TYPES", "user")
    return app_commands.AppInstallationType(
        guild="guild" in values or "all" in values,
        user="user" in values or "all" in values,
    )


def _command_contexts() -> app_commands.AppCommandContext:
    values = _env_set("COMMAND_CONTEXTS", "guild,dm,private")
    return app_commands.AppCommandContext(
        guild="guild" in values or "all" in values,
        dm_channel="dm" in values or "all" in values,
        private_channel="private" in values or "all" in values,
    )


def _owner_ids() -> set[int]:
    return set(bot_config.SERVER.owner_ids)


def _emoji(kind: str) -> str:
    return getattr(bot_config.EMOJIS, kind, "")


DEFAULT_PALETTE = Palette()


def _styled_embed(
    content: str | None,
    color: discord.Color,
    title: str | None,
) -> discord.Embed:
    return discord.Embed(
        title=title,
        description=content,
        color=color,
    )


def _palette_of(client: Any) -> Palette:
    palette = getattr(client, "palette", None)
    return palette if isinstance(palette, Palette) else DEFAULT_PALETTE


async def _interaction_send(
    self: discord.Interaction,
    content: str | None = None,
    **kwargs: Any,
) -> Any:
    if self.response.is_done():
        return await self.followup.send(content, **kwargs)
    return await self.response.send_message(content, **kwargs)


def _styled_responder(color: str):
    async def responder(
        self: discord.Interaction | discord.Webhook,
        content: str | None = None,
        *,
        title: str | None = None,
        ephemeral: bool = True,
        **kwargs: Any,
    ) -> Any:
        palette = _palette_of(self.client) if isinstance(self, discord.Interaction) else DEFAULT_PALETTE
        icon = _emoji({"success": "approve", "error": "deny", "warning": "warn"}[color])
        body = f"{icon} {content}".strip() if content else icon or None
        embed = _styled_embed(body, getattr(palette, color), title)
        return await self.send(embed=embed, ephemeral=ephemeral, **kwargs)

    responder.__name__ = color
    return responder


def patch_interactions() -> None:
    if getattr(discord.Interaction, "_aerith_patched", False):
        return

    interaction_methods = {
        "send": _interaction_send,
        "approve": _styled_responder("success"),
        "deny": _styled_responder("error"),
        "warn": _styled_responder("warning"),
    }
    for name, method in interaction_methods.items():
        setattr(discord.Interaction, name, method)

    webhook_methods = {
        "approve": _styled_responder("success"),
        "deny": _styled_responder("error"),
        "warn": _styled_responder("warning"),
    }
    for name, method in webhook_methods.items():
        setattr(discord.Webhook, name, method)

    discord.Interaction._aerith_patched = True


patch_interactions()


def _db_settings() -> dict[str, Any] | None:
    database = os.getenv("DB_NAME")
    user = os.getenv("DB_USER")
    if not database or not user:
        return None
    return {
        "host": os.getenv("DB_HOST", "127.0.0.1"),
        "port": int(os.getenv("DB_PORT", 3306)),
        "user": user,
        "password": os.getenv("DB_PASSWORD", ""),
        "db": database,
        "minsize": int(os.getenv("DB_POOL_MIN", 1)),
        "maxsize": int(os.getenv("DB_POOL_MAX", 10)),
        "autocommit": True,
    }


class Database:
    def __init__(self, pool: Any) -> None:
        self.pool = pool

    @classmethod
    async def connect(cls, **settings: Any) -> "Database":
        if aiomysql is None:
            raise RuntimeError("aiomysql is not installed (pip install aiomysql)")
        pool = await aiomysql.create_pool(**settings)
        return cls(pool)

    async def execute(self, query: str, *args: Any) -> int:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(query, args)
                return cursor.rowcount

    async def executemany(self, query: str, args: Iterable[Iterable[Any]]) -> int:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.executemany(query, list(args))
                return cursor.rowcount

    async def fetchone(self, query: str, *args: Any) -> Any:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(query, args)
                return await cursor.fetchone()

    async def fetchall(self, query: str, *args: Any) -> list[Any]:
        async with self.pool.acquire() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(query, args)
                return list(await cursor.fetchall())

    async def close(self) -> None:
        self.pool.close()
        await self.pool.wait_closed()


class Aerith(commands.Bot):
    def __init__(
        self,
        *,
        intents: discord.Intents | None = None,
        plugins_dir: str | Path = "plugins",
        owner_ids: Iterable[int] | None = None,
        palette: Palette | None = None,
        status: discord.Status = discord.Status.online,
        activity: discord.BaseActivity | None = None,
        log_level: str | int = "INFO",
        **kwargs: Any,
    ) -> None:
        self.plugins_dir = Path(plugins_dir)
        self.palette = palette or Palette()
        self.started_at = time.time()
        self._http_session: aiohttp.ClientSession | None = None
        self.db: Database | None = None
        self._reload_lock = asyncio.Lock()
        self._status = status
        self._activity = activity or discord.Game(name=os.getenv("ACTIVITY", ""))

        super().__init__(
            command_prefix=[],
            help_command=None,
            intents=intents or _build_intents(),
            owner_ids=set(owner_ids) if owner_ids is not None else _owner_ids(),
            allowed_contexts=_command_contexts(),
            allowed_installs=_install_types(),
            allowed_mentions=discord.AllowedMentions(
                everyone=True,
                roles=True,
                users=True,
                replied_user=False,
            ),
            **kwargs,
        )

        self._configure_logging(log_level)

    @classmethod
    def from_env(cls, **kwargs: Any) -> "Aerith":
        return cls(
            owner_ids=_owner_ids(),
            plugins_dir=os.getenv("PLUGINS_DIR", "plugins"),
            **kwargs,
        )

    def _configure_logging(self, level: str | int) -> None:
        if getattr(self, "_logging_ready", False):
            return
        logger.remove()
        logger.add(
            sys.stderr,
            level=level,
            format=(
                "<green>{time:HH:mm:ss}</green> "
                "<level>{level: <8}</level> "
                "<cyan>{name}</cyan>: <level>{message}</level>"
            ),
        )
        logging.basicConfig(handlers=[_InterceptHandler()], level=0, force=True)
        self._logging_ready = True

    async def setup_hook(self) -> None:
        self._http_session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=30),
            headers={"User-Agent": f"ZNE-Aerith/{discord.__version__}"},
        )
        await self._connect_database()
        self.tree.interaction_check = block_main_server
        self.tree.error(self._on_app_command_error)
        await self.load_plugins()
        await self._sync_commands()

    async def _connect_database(self) -> None:
        settings = _db_settings()
        if settings is None:
            logger.warning("mysql is not configured (DB_NAME/DB_USER); skipping database")
            return
        try:
            self.db = await Database.connect(**settings)
            logger.info(
                "connected to mysql {}@{}:{}/{}",
                settings["user"],
                settings["host"],
                settings["port"],
                settings["db"],
            )
        except Exception:
            logger.opt(exception=True).error("mysql connection failed")

    async def load_plugins(self) -> None:
        if not self.plugins_dir.is_dir():
            logger.warning("plugins directory {} does not exist", self.plugins_dir)
            return

        package_root = str(self.plugins_dir.resolve())
        for module in pkgutil.walk_packages([package_root], prefix=f"{self.plugins_dir.name}."):
            if module.name.split(".")[-1].startswith("_"):
                continue
            try:
                await self.load_extension(module.name)
                logger.info(f"loaded {module.name}")
            except commands.NoEntryPointError:
                continue
            except commands.ExtensionAlreadyLoaded:
                continue
            except Exception:
                logger.opt(exception=True).error("failed to load {}", module.name)

    async def unload_plugins(self) -> None:
        for name in list(self.extensions):
            try:
                await self.unload_extension(name)
            except Exception:
                logger.opt(exception=True).error("failed to unload {}", name)

    async def reload_plugins(self) -> None:
        async with self._reload_lock:
            await self.unload_plugins()
            await self.load_plugins()

    async def reload_plugin(self, name: str) -> None:
        async with self._reload_lock:
            if name in self.extensions:
                await self.reload_extension(name)
            else:
                await self.load_extension(name)

    async def _sync_commands(self) -> None:
        if os.getenv("SYNC_COMMANDS", "0").lower() not in {"1", "true", "yes"}:
            return
        guild_ids = {int(part) for part in os.getenv("GUILD_IDS", "").split(",") if part.strip()}
        try:
            if guild_ids:
                for guild_id in guild_ids:
                    guild = discord.Object(id=guild_id)
                    self.tree.copy_global_to(guild=guild)
                    synced = await self.tree.sync(guild=guild)
                    logger.info("synced {} commands to guild {}", len(synced), guild_id)
            else:
                synced = await self.tree.sync()
                logger.info("synced {} global commands", len(synced))
        except Exception:
            logger.opt(exception=True).error("command sync failed")

    async def on_ready(self) -> None:
        user = self.user
        logger.info(
            "connected as {} ({}) | guilds={} commands={} latency={:.0f}ms",
            user,
            user.id if user else "?",
            len(self.guilds),
            len(self.tree.get_commands()),
            self.latency * 1000,
        )

    async def _on_app_command_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        if isinstance(error, app_commands.CommandNotFound):
            return
        if isinstance(error, app_commands.CommandOnCooldown):
            await interaction.warn(f"Try again in **{error.retry_after:.1f}s**.")
            return
        if isinstance(error, app_commands.NoPrivateMessage):
            await interaction.deny("This command can't be used in DMs.")
            return
        if isinstance(error, app_commands.TransformerError):
            await interaction.deny(f"Invalid value for **{error.param.name}**: {error}")
            return
        if isinstance(
            error,
            (
                app_commands.MissingPermissions,
                app_commands.BotMissingPermissions,
                app_commands.MissingRole,
                app_commands.CheckFailure,
            ),
        ):
            await interaction.deny("You don't have permission to run that.")
            return

        original = error.original if isinstance(error, app_commands.CommandInvokeError) else error
        command = interaction.command
        logger.opt(exception=original).error(
            "command {} raised",
            command.qualified_name if command else "?",
        )
        await interaction.deny("Something went wrong while running that command.")

    async def on_error(self, event_method: str, /, *args: Any, **kwargs: Any) -> None:
        logger.opt(exception=True).error("unhandled exception in {}", event_method)

    def embed(
        self,
        *,
        title: str | None = None,
        description: str | None = None,
        color: discord.Color | None = None,
        **kwargs: Any,
    ) -> discord.Embed:
        return discord.Embed(
            title=title,
            description=description,
            color=color or self.palette.primary,
            timestamp=discord.utils.utcnow(),
            **kwargs,
        )

    def uptime(self) -> float:
        return time.time() - self.started_at

    def uptime_str(self) -> str:
        seconds = int(self.uptime())
        days, seconds = divmod(seconds, 86400)
        hours, seconds = divmod(seconds, 3600)
        minutes, seconds = divmod(seconds, 60)
        parts = [f"{n}{unit}" for n, unit in ((days, "d"), (hours, "h"), (minutes, "m"), (seconds, "s")) if n]
        return " ".join(parts[:2]) or "0s"

    @property
    def session(self) -> aiohttp.ClientSession:
        if self._http_session is None:
            raise RuntimeError("http session is not ready until setup_hook runs")
        return self._http_session

    async def close(self) -> None:
        logger.info("shutting down")
        if self.db is not None:
            await self.db.close()
            self.db = None
        if self._http_session and not self._http_session.closed:
            await self._http_session.close()
        await super().close()

    def run(self, token: str | None = None, **kwargs: Any) -> None:
        token = token or os.getenv("DISCORD_TOKEN")
        if not token:
            raise RuntimeError("DISCORD_TOKEN is not set")
        super().run(token, log_handler=None, **kwargs)


def create_bot(**kwargs: Any) -> Aerith:
    return Aerith.from_env(**kwargs)
