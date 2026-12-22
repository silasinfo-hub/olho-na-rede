"""Modelos de entrada/saída da API (Pydantic)."""
from typing import Literal

from pydantic import BaseModel, Field


class HostCreate(BaseModel):
    """Dados para cadastrar um host monitorado."""

    name: str = Field(..., min_length=1, examples=["Servidor de arquivos"])
    address: str = Field(..., min_length=1, examples=["192.168.0.10"])
    check_type: Literal["ping", "http"] = "ping"
    device_type: Literal["roteador", "switch", "computador", "servidor", "outro"] = "outro"
