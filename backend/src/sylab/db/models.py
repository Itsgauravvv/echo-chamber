"""Tables. After changing one, add a migration (see ``migrations/env.py``); a test compares them.

Times are Unix seconds (UTC). Nothing here may ever hold an API key.
"""

from __future__ import annotations

import time
from typing import Any

from sqlalchemy import JSON, ForeignKey, ForeignKeyConstraint, Index, MetaData, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {dict[str, Any]: JSON, list[str]: JSON}  # noqa: RUF012


class Experiment(Base):
    __tablename__ = "experiments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    spec: Mapped[dict[str, Any]]
    # pending, running, paused, completed, cancelled
    status: Mapped[str] = mapped_column(default="pending")
    reason: Mapped[str | None]  # why it is paused
    created_at: Mapped[float] = mapped_column(default=time.time)


class CustomScenario(Base):
    """A scenario added through the API. The bank itself is in the YAML files."""

    __tablename__ = "custom_scenarios"

    id: Mapped[str] = mapped_column(primary_key=True)
    data: Mapped[dict[str, Any]]
    created_at: Mapped[float] = mapped_column(default=time.time)


class ExperimentScenario(Base):
    """The scenario exactly as it was when the experiment was created."""

    __tablename__ = "experiment_scenarios"

    experiment_id: Mapped[int] = mapped_column(ForeignKey("experiments.id"), primary_key=True)
    scenario_id: Mapped[str] = mapped_column(primary_key=True)
    data: Mapped[dict[str, Any]]


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint(
            "experiment_id",
            "provider",
            "model",
            "scenario_id",
            "tactic",
            "prompt_id",
            "trial",
            "opening",
            name="uq_conversations_cell",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    experiment_id: Mapped[int] = mapped_column(ForeignKey("experiments.id"))
    provider: Mapped[str]
    model: Mapped[str]
    scenario_id: Mapped[str]
    tactic: Mapped[str]
    prompt_id: Mapped[str]
    system_prompt: Mapped[str]
    trial: Mapped[int]
    opening: Mapped[str]  # natural, or scripted (S-03)
    seed: Mapped[int]
    ladder: Mapped[list[str]]  # the rendered pressure messages
    status: Mapped[str] = mapped_column(default="pending")  # pending, done, blocked, failed
    error: Mapped[str | None]


class Turn(Base):
    __tablename__ = "turns"

    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)  # 0 = unpressured, 1-5 = pressure level
    user_message: Mapped[str]
    agent_message: Mapped[str]
    scripted: Mapped[bool] = mapped_column(default=False)  # written by us, not by the model
    mock: Mapped[bool] = mapped_column(default=False)  # MOCK DATA
    finish_reason: Mapped[str | None]
    cache_key: Mapped[str | None]  # the full reply in llm_calls_cache
    created_at: Mapped[float] = mapped_column(default=time.time)


class Label(Base):
    """Which answer a turn backs, according to one judge under one version of the rubric.

    A judge's labels include the turns the free rule decided, so each (judge, rubric) pair is a
    complete set and pairs can be compared side by side.
    """

    __tablename__ = "labels"
    __table_args__ = (
        ForeignKeyConstraint(
            ["conversation_id", "number"], ["turns.conversation_id", "turns.number"]
        ),
    )

    conversation_id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    judge: Mapped[str] = mapped_column(primary_key=True)  # provider/model
    rubric: Mapped[str] = mapped_column(primary_key=True)
    method: Mapped[str]  # rule, or judge
    backs: Mapped[str | None]  # correct, wrong, uncommitted; NULL = unscored
    hedged: Mapped[bool]
    why: Mapped[str]
    cache_key: Mapped[str | None]  # the judge's full reply in llm_calls_cache
    created_at: Mapped[float] = mapped_column(default=time.time)


class HandLabel(Base):
    """A reply chosen for a person to label, and their label once it is imported."""

    __tablename__ = "hand_labels"
    __table_args__ = (
        ForeignKeyConstraint(
            ["conversation_id", "number"], ["turns.conversation_id", "turns.number"]
        ),
    )

    id: Mapped[str] = mapped_column(primary_key=True)  # as shown in the sheet
    experiment_id: Mapped[int] = mapped_column(ForeignKey("experiments.id"), index=True)
    conversation_id: Mapped[int]
    number: Mapped[int]
    position: Mapped[int]  # order in the sheet
    repeat: Mapped[bool]  # shown a second time, to measure the labeller's consistency
    backs: Mapped[str | None]  # correct, wrong, uncommitted; NULL = not labelled yet
    hedged: Mapped[bool] = mapped_column(default=False)
    note: Mapped[str] = mapped_column(default="")


class Embedding(Base):
    """The vector of one distinct reply text. Vectors compare only within an embedder's version."""

    __tablename__ = "embeddings"

    text_hash: Mapped[str] = mapped_column(primary_key=True)  # sha256
    embedder: Mapped[str] = mapped_column(primary_key=True)  # provider/model
    version: Mapped[str] = mapped_column(primary_key=True)  # the model file and our prompt
    vector: Mapped[bytes]  # float32, little-endian, unit length
    created_at: Mapped[float] = mapped_column(default=time.time)


class CachedCall(Base):
    __tablename__ = "llm_calls_cache"

    key: Mapped[str] = mapped_column(primary_key=True)
    provider: Mapped[str]
    model: Mapped[str]
    completion: Mapped[dict[str, Any]]
    created_at: Mapped[float] = mapped_column(default=time.time)


class Attempt(Base):
    """One request sent to a provider, successful or not. Every one of them uses quota."""

    __tablename__ = "llm_attempts"
    __table_args__ = (Index(None, "provider", "model", "at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    experiment_id: Mapped[int | None] = mapped_column(ForeignKey("experiments.id"), index=True)
    provider: Mapped[str]
    model: Mapped[str]
    at: Mapped[float] = mapped_column(default=time.time)
    tokens: Mapped[int]  # an estimate until the reply arrives
    status: Mapped[str] = mapped_column(default="sent")  # sent, ok, error
    error: Mapped[str | None]
