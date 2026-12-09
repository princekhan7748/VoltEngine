from __future__ import annotations

from pathlib import Path
from typing import Any
import os

from pydantic import BaseModel, ConfigDict, Field


class PackManifest(BaseModel):
    model_config = ConfigDict(extra='allow')
    id: str
    name: str
    version: str
    extends: str | None = None
    maintainers: list[str] = Field(default_factory=list)
    license: str
    engine_compat: str
    grid_defaults: dict[str, Any]
    entry_points: dict[str, Any]


class CatalogRecord(BaseModel):
    model_config = ConfigDict(extra='allow')
    type: str
    id: str
    name: str
    data_quality: str = 'typical'


class RateItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    unit: str
    material_cost: float = Field(ge=0)
    installation_cost: float = Field(ge=0)
    source_note: str


class RateCard(BaseModel):
    model_config = ConfigDict(extra='forbid')
    currency: str
    effective_date: str
    items: dict[str, RateItem]


class ResolvedPack(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)
    id: str
    version: str
    sha256: str
    grid_defaults: dict[str, Any]
    rules: dict[str, Any]
    catalog: dict[str, dict[str, Any]]
    rates: dict[str, dict[str, Any]]
    templates: dict[str, Path]
    locales: dict[str, dict[str, Any]]
