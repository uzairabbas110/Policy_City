"""Exceptions shared by the whole backend.

Each error carries the HTTP status code the API answers with.  They live in
their own module so that ``integrations.py`` and ``simulation.py`` can both use
them without importing each other (no circular imports).
"""
from __future__ import annotations


class SimulationError(Exception):
    """Base class; ``status_code`` is used by the FastAPI exception handler."""

    status_code = 400


class DatasetUnavailableError(SimulationError):
    """dataset/citizens.csv does not exist."""

    status_code = 503


class DatasetFormatError(SimulationError):
    """dataset/citizens.csv exists but is invalid."""

    status_code = 503


class CitizenNotFoundError(SimulationError):
    status_code = 404


class FareMismatchError(SimulationError):
    """old_fare of a policy request differs from the city's current fare."""

    status_code = 409


class InvalidRequestError(SimulationError):
    """A well-formed request that contains an unusable value (e.g. an unknown transport label)."""

    status_code = 422


class ModelOutputError(SimulationError):
    """A Member 1 / Member 2 module returned an unusable value or crashed."""

    status_code = 502
