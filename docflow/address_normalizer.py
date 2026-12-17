"""Postal code (CEP) lookup and street/neighborhood normalization via ViaCEP."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Optional


OFFLINE_CEP_CACHE: dict[str, dict[str, str]] = {
    "68925000": {
        "cep": "68925-000",
        "logradouro": "Avenida Castro Alves",
        "bairro": "Centro",
        "localidade": "Santana",
        "uf": "AP",
    },
    "68900010": {
        "cep": "68900-010",
        "logradouro": "Avenida FAB",
        "bairro": "Centro",
        "localidade": "Macapa",
        "uf": "AP",
    },
    "80230000": {
        "cep": "80230-000",
        "logradouro": "Avenida Sete de Setembro",
        "bairro": "Reboucas",
        "localidade": "Curitiba",
        "uf": "PR",
    },
}


def fetch_viacep(cep: str, offline_only: bool = False, timeout: float = 5.0) -> Optional[dict[str, str]]:
    """Fetch official address metadata from ViaCEP or deterministic offline cache."""
    digits = re.sub(r"\D", "", cep or "")
    if len(digits) != 8:
        return None
    if digits in OFFLINE_CEP_CACHE:
        return dict(OFFLINE_CEP_CACHE[digits])
    if offline_only:
        return None

    url = f"https://viacep.com.br/ws/{digits}/json/"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "DocFlowToolkit/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("erro"):
                return None
            return {
                "cep": data.get("cep", ""),
                "logradouro": data.get("logradouro", ""),
                "bairro": data.get("bairro", ""),
                "localidade": data.get("localidade", ""),
                "uf": data.get("uf", ""),
            }
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None


def normalize_address(
    raw_street: str,
    house_number: str,
    raw_neighborhood: str,
    cep: str,
    offline_only: bool = False,
) -> dict[str, str]:
    """Standardize street/neighborhood spelling from official CEP lookup while preserving house_number."""
    official = fetch_viacep(cep, offline_only=offline_only)
    if not official:
        return {
            "street": raw_street.strip(),
            "house_number": house_number.strip(),
            "neighborhood": raw_neighborhood.strip(),
            "city": "",
            "state": "",
            "cep": cep.strip(),
            "normalized": "false",
        }

    return {
        "street": official["logradouro"] or raw_street.strip(),
        "house_number": house_number.strip(),
        "neighborhood": official["bairro"] or raw_neighborhood.strip(),
        "city": official["localidade"],
        "state": official["uf"],
        "cep": official["cep"],
        "normalized": "true",
    }
