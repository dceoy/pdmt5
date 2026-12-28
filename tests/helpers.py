"""Shared test helper functions."""

import ctypes
from collections.abc import Callable, Iterable, Mapping
from types import ModuleType
from typing import Any, cast

from pytest_mock import MockerFixture

_METH_VARARGS_KEYWORDS = 0x0001 | 0x0002
_NATIVE_FUNCTION = ctypes.PYFUNCTYPE(
    ctypes.py_object, ctypes.c_void_p, ctypes.py_object, ctypes.c_void_p
)


class _MethodDef(ctypes.Structure):
    """CPython ``PyMethodDef`` layout."""

    _fields_ = (
        ("name", ctypes.c_char_p),
        ("function", _NATIVE_FUNCTION),
        ("flags", ctypes.c_int),
        ("doc", ctypes.c_char_p),
    )


# Native functions hold raw pointers to their definitions, which must outlive them.
_method_definitions: list[_MethodDef] = []


def create_native_function(
    name: str, handler: Callable[[tuple[Any, ...], dict[str, Any] | None], object]
) -> Callable[..., Any]:
    """Create a C-level function that distinguishes absent from empty keywords.

    Python functions cannot observe the difference between ``f(x)`` and
    ``f(x, **{})``, but C extensions receive NULL and an empty dict respectively.

    Args:
        name: Function name.
        handler: Receives the positional arguments and the keywords, which are
            None when the C-level pointer is NULL.
    """

    def native(
        _module: int | None, args: tuple[Any, ...], kwargs: int | None
    ) -> object:
        keywords = (
            None if kwargs is None else ctypes.cast(kwargs, ctypes.py_object).value
        )
        return handler(args, keywords)

    definition = _MethodDef(
        name.encode(), _NATIVE_FUNCTION(native), _METH_VARARGS_KEYWORDS, None
    )
    _method_definitions.append(definition)
    new_function = ctypes.pythonapi.PyCFunction_NewEx
    new_function.argtypes = [
        ctypes.POINTER(_MethodDef),
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    new_function.restype = ctypes.py_object
    return new_function(ctypes.byref(definition), None, None)


def create_mock_mt5_module(
    mocker: MockerFixture,
    *,
    methods: Iterable[str],
    constants: Mapping[str, object] | None = None,
) -> ModuleType:
    """Create a ModuleType-backed MetaTrader5 mock."""
    mock_mt5 = ModuleType("mock_mt5")
    mock_mt5_any = cast("Any", mock_mt5)

    magic_mock = mocker.MagicMock()
    for attr in dir(magic_mock):
        if not attr.startswith("__") or attr == "__call__":
            setattr(mock_mt5_any, attr, getattr(magic_mock, attr))

    for method in methods:
        setattr(mock_mt5_any, method, mocker.MagicMock())

    for name, value in (constants or {}).items():
        setattr(mock_mt5_any, name, value)

    return mock_mt5
