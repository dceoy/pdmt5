"""Tests for MetaTrader5 client wrapper."""

from __future__ import annotations

from datetime import UTC, datetime
from types import ModuleType
from typing import TYPE_CHECKING, Any

import pytest
from pydantic import SecretStr

from pdmt5.mt5 import Mt5Client, Mt5RuntimeError
from tests.helpers import create_native_function

pytestmark = pytest.mark.usefixtures("mock_metatrader5_import")

if TYPE_CHECKING:
    from unittest.mock import Mock

    from pytest_mock import MockerFixture


@pytest.fixture
def mock_metatrader5_import(mocker: MockerFixture) -> Mock:
    """Mock MetaTrader5 import globally for all tests."""
    mock_mt5 = mocker.Mock()
    mock_mt5.last_error.return_value = (1001, "Test error")
    mock_mt5.RES_S_OK = 1
    mocker.patch("pdmt5.mt5.importlib.import_module", return_value=mock_mt5)
    return mock_mt5


class TestMt5Client:
    """Test cases for Mt5Client class."""

    @pytest.fixture
    def mock_mt5(self, mock_metatrader5_import: Mock) -> Mock:
        """Create a mock MetaTrader5 module."""
        return mock_metatrader5_import

    @pytest.fixture
    def client(self, mock_mt5: Mock) -> Mt5Client:  # ruff: ignore[unused-method-parameter]
        """Create Mt5Client instance with mocked MT5 module."""
        return Mt5Client()

    @pytest.fixture
    def initialized_client(self, mock_mt5: Mock) -> Mt5Client:
        """Create an initialized Mt5Client instance."""
        mock_mt5.initialize.return_value = True
        client = Mt5Client()
        client.initialize()
        return client

    def test_initialization(self, client: Mt5Client, mock_mt5: Mock) -> None:
        """Test client initialization."""
        assert client._is_initialized is False  # type: ignore[reportPrivateUsage]
        assert client.mt5 is mock_mt5

    def test_context_manager(self, client: Mt5Client, mock_mt5: Mock) -> None:
        """Test context manager functionality."""
        mock_mt5.initialize.return_value = True

        with client as ctx_client:
            assert ctx_client is client
            assert client._is_initialized is True  # type: ignore[reportPrivateUsage]
            mock_mt5.initialize.assert_called_once()

        mock_mt5.shutdown.assert_called_once()
        assert client._is_initialized is False  # type: ignore[reportPrivateUsage]

    def test_context_manager_raises_on_initialize_failure(
        self, client: Mt5Client, mock_mt5: Mock
    ) -> None:
        """Test context manager raises Mt5RuntimeError when initialization fails."""
        mock_mt5.initialize.return_value = False

        with pytest.raises(Mt5RuntimeError, match=r"MT5 initialize failed"), client:
            pass

        mock_mt5.shutdown.assert_not_called()

    def test_initialize_if_needed_raises_on_failure(
        self, client: Mt5Client, mock_mt5: Mock
    ) -> None:
        """Test methods raise Mt5RuntimeError when auto-initialization fails."""
        mock_mt5.initialize.return_value = False

        with pytest.raises(Mt5RuntimeError, match=r"MT5 initialize failed"):
            client.symbols_total()

        mock_mt5.symbols_total.assert_not_called()

    def test_initialize_success(self, client: Mt5Client, mock_mt5: Mock) -> None:
        """Test successful initialization."""
        mock_mt5.initialize.return_value = True

        result = client.initialize()

        assert result is True
        assert client._is_initialized is True  # type: ignore[reportPrivateUsage]
        mock_mt5.initialize.assert_called_once_with()

    @pytest.mark.parametrize(
        ("path", "password_input"),
        [
            ("/path/to/mt5.exe", "secret"),
            ("/path/to/mt5.exe", SecretStr("secret")),
            (None, "secret"),
            (None, SecretStr("secret")),
        ],
        ids=[
            "with-path-str-password",
            "with-path-secretstr-password",
            "without-path-str-password",
            "without-path-secretstr-password",
        ],
    )
    def test_initialize_with_password_types(
        self,
        client: Mt5Client,
        mock_mt5: Mock,
        path: str | None,
        password_input: str | SecretStr,
    ) -> None:
        """Test initialization unwraps passwords of different types before MT5 calls."""
        mock_mt5.initialize.return_value = True

        if path:
            result = client.initialize(
                path=path,
                login=12345,
                password=password_input,
                server="Demo",
                timeout=60000,
            )
        else:
            result = client.initialize(
                login=12345,
                password=password_input,
                server="Demo",
                timeout=60000,
            )

        assert result is True
        if path:
            mock_mt5.initialize.assert_called_once_with(
                path,
                login=12345,
                password="secret",
                server="Demo",
                timeout=60000,
            )
        else:
            mock_mt5.initialize.assert_called_once_with(
                login=12345,
                password="secret",
                server="Demo",
                timeout=60000,
            )

    def test_initialize_failure(self, client: Mt5Client, mock_mt5: Mock) -> None:
        """Test initialization failure."""
        mock_mt5.initialize.return_value = False

        result = client.initialize()

        assert result is False
        assert client._is_initialized is False  # type: ignore[reportPrivateUsage]

    def test_shutdown(self, initialized_client: Mt5Client, mock_mt5: Mock) -> None:
        """Test shutdown functionality."""
        initialized_client.shutdown()

        mock_mt5.shutdown.assert_called_once()
        assert initialized_client._is_initialized is False  # type: ignore[reportPrivateUsage]

    def test_last_error(self, client: Mt5Client, mock_mt5: Mock) -> None:
        """Test last_error method."""
        mock_mt5.last_error.return_value = (1001, "Test error")
        error = client.last_error()

        assert error == (1001, "Test error")
        # last_error is called twice: once by the method, once by the decorator
        assert mock_mt5.last_error.call_count == 2

    def test_initialize_if_needed_calls_initialize(
        self, client: Mt5Client, mock_mt5: Mock
    ) -> None:
        """Test _initialize_if_needed calls initialize when not initialized."""
        mock_mt5.initialize.return_value = True

        assert client._is_initialized is False  # type: ignore[reportPrivateUsage]
        client._initialize_if_needed()  # type: ignore[reportPrivateUsage]

        mock_mt5.initialize.assert_called_once()
        assert client._is_initialized is True  # type: ignore[reportPrivateUsage]

    @pytest.mark.parametrize(
        ("password_input", "timeout"),
        [
            ("secret", 60000),
            (SecretStr("secret"), 60000),
            ("secret", None),
            (SecretStr("secret"), None),
        ],
        ids=[
            "str-password-with-timeout",
            "secretstr-password-with-timeout",
            "str-password-without-timeout",
            "secretstr-password-without-timeout",
        ],
    )
    def test_login_with_password_types(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        password_input: str | SecretStr,
        timeout: int | None,
    ) -> None:
        """Test login unwraps passwords of different types before MT5 calls."""
        mock_mt5.login.return_value = True

        if timeout:
            result = initialized_client.login(
                login=12345,
                password=password_input,
                server="Demo",
                timeout=timeout,
            )
        else:
            result = initialized_client.login(
                login=12345, password=password_input, server="Demo"
            )

        assert result is True
        if timeout:
            mock_mt5.login.assert_called_once_with(
                12345, password="secret", server="Demo", timeout=timeout
            )
        else:
            mock_mt5.login.assert_called_once_with(
                12345, password="secret", server="Demo"
            )

    def test_login_failure(self, initialized_client: Mt5Client, mock_mt5: Mock) -> None:
        """Test login failure."""
        mock_mt5.login.return_value = False

        result = initialized_client.login(12345, "secret", "Demo")

        assert result is False

    def test_login_raises_when_terminal_startup_fails(
        self, client: Mt5Client, mock_mt5: Mock
    ) -> None:
        """Test login raises and never dispatches when terminal startup fails."""
        mock_mt5.initialize.return_value = False

        with pytest.raises(Mt5RuntimeError, match=r"MT5 initialize failed"):
            client.login(12345, "secret", "Demo")

        mock_mt5.login.assert_not_called()

    def test_version(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
    ) -> None:
        """Test version method."""
        mock_mt5.version.return_value = (500, 3815, "01 Dec 2023")
        result = initialized_client.version()
        assert result == (500, 3815, "01 Dec 2023")
        mock_mt5.version.assert_called_once()

    def test_version_none_response_raises(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
    ) -> None:
        """Test version method raises Mt5RuntimeError on None response."""
        mock_mt5.version.return_value = None

        with pytest.raises(Mt5RuntimeError, match=r"^MT5 version returned None"):
            initialized_client.version()

    @pytest.mark.parametrize(
        ("method_name", "return_value"),
        [
            ("symbols_total", 100),
            ("orders_total", 5),
            ("positions_total", 3),
        ],
    )
    def test_totals_methods(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        method_name: str,
        return_value: int,
    ) -> None:
        """Test simple total-returning methods."""
        getattr(mock_mt5, method_name).return_value = return_value

        result = getattr(initialized_client, method_name)()

        assert result == return_value
        getattr(mock_mt5, method_name).assert_called_once()

    def test_symbols_get(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        mocker: MockerFixture,
    ) -> None:
        """Test symbols_get method."""
        mock_symbol = mocker.MagicMock()
        mock_symbol._asdict.return_value = {"name": "EURUSD"}
        mock_mt5.symbols_get.return_value = (mock_symbol,)

        result = initialized_client.symbols_get("*USD*")

        assert result is not None
        assert len(result) == 1
        mock_mt5.symbols_get.assert_called_once_with(group="*USD*")

    def test_symbols_get_empty(
        self, initialized_client: Mt5Client, mock_mt5: Mock
    ) -> None:
        """Test symbols_get with empty result."""
        mock_mt5.symbols_get.return_value = None

        with pytest.raises(Mt5RuntimeError) as exc_info:
            initialized_client.symbols_get()

        assert "MT5 symbols_get returned None" in str(exc_info.value)

    @pytest.mark.parametrize("method_name", ["symbol_info", "symbol_info_tick"])
    def test_symbol_info_methods(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        mocker: MockerFixture,
        method_name: str,
    ) -> None:
        """Test symbol_info and symbol_info_tick methods."""
        mock_result = mocker.MagicMock()
        getattr(mock_mt5, method_name).return_value = mock_result

        result = getattr(initialized_client, method_name)("EURUSD")

        assert result is mock_result
        getattr(mock_mt5, method_name).assert_called_once_with("EURUSD")

    @pytest.mark.parametrize(
        "enable", [True, False], ids=["enable-true", "enable-false"]
    )
    def test_symbol_select(
        self, initialized_client: Mt5Client, mock_mt5: Mock, enable: bool
    ) -> None:
        """Test symbol_select with explicit enable flag."""
        mock_mt5.symbol_select.return_value = True

        result = initialized_client.symbol_select("EURUSD", enable)

        assert result is True
        mock_mt5.symbol_select.assert_called_once_with("EURUSD", enable)

    def test_symbol_select_default(
        self, initialized_client: Mt5Client, mock_mt5: Mock
    ) -> None:
        """Test symbol_select defaults to enable=True."""
        mock_mt5.symbol_select.return_value = True

        result = initialized_client.symbol_select("EURUSD")

        assert result is True
        mock_mt5.symbol_select.assert_called_once_with("EURUSD", True)  # ruff: ignore[boolean-positional-value-in-call]

    def test_symbol_select_pass_through_false(
        self, initialized_client: Mt5Client, mock_mt5: Mock
    ) -> None:
        """Test symbol_select returns False without raising on MT5-side failure."""
        mock_mt5.symbol_select.return_value = False

        assert initialized_client.symbol_select("EURUSD") is False

    @pytest.mark.parametrize("method_name", ["market_book_add", "market_book_release"])
    def test_market_book_actions(
        self, initialized_client: Mt5Client, mock_mt5: Mock, method_name: str
    ) -> None:
        """Test market_book add/release methods."""
        getattr(mock_mt5, method_name).return_value = True

        result = getattr(initialized_client, method_name)("EURUSD")

        assert result is True
        getattr(mock_mt5, method_name).assert_called_once_with("EURUSD")

    def test_market_book_get(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        mocker: MockerFixture,
    ) -> None:
        """Test market_book_get method."""
        mock_book = mocker.MagicMock()
        mock_mt5.market_book_get.return_value = (mock_book,)

        result = initialized_client.market_book_get("EURUSD")

        assert result is not None
        assert len(result) == 1
        mock_mt5.market_book_get.assert_called_once_with("EURUSD")

    @pytest.mark.parametrize(
        ("method_name", "args"),
        [
            ("copy_rates_from", ("EURUSD", 1, datetime(2023, 1, 1, tzinfo=UTC), 100)),
            ("copy_rates_from_pos", ("EURUSD", 1, 0, 100)),
            (
                "copy_rates_range",
                (
                    "EURUSD",
                    1,
                    datetime(2023, 1, 1, tzinfo=UTC),
                    datetime(2023, 1, 31, tzinfo=UTC),
                ),
            ),
            ("copy_ticks_from", ("EURUSD", datetime(2023, 1, 1, tzinfo=UTC), 1000, 0)),
            (
                "copy_ticks_range",
                (
                    "EURUSD",
                    datetime(2023, 1, 1, tzinfo=UTC),
                    datetime(2023, 1, 31, tzinfo=UTC),
                    0,
                ),
            ),
        ],
    )
    def test_copy_methods(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        mocker: MockerFixture,
        method_name: str,
        args: tuple[Any, ...],
    ) -> None:
        """Test copy_rates and copy_ticks methods."""
        mock_result = mocker.MagicMock()
        getattr(mock_mt5, method_name).return_value = mock_result

        result = getattr(initialized_client, method_name)(*args)

        assert result is mock_result
        getattr(mock_mt5, method_name).assert_called_once_with(*args)

    @pytest.mark.parametrize("method_name", ["orders_get", "positions_get"])
    def test_orders_positions_get(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        mocker: MockerFixture,
        method_name: str,
    ) -> None:
        """Test orders_get and positions_get methods."""
        mock_item = mocker.MagicMock()
        getattr(mock_mt5, method_name).return_value = (mock_item,)

        result = getattr(initialized_client, method_name)(symbol="EURUSD")

        assert result is not None
        assert len(result) == 1
        getattr(mock_mt5, method_name).assert_called_once_with(symbol="EURUSD")

    @pytest.mark.parametrize(
        ("method_name", "args", "expected"),
        [
            ("order_calc_margin", (0, "EURUSD", 1.0, 1.1234), 1000.0),
            ("order_calc_profit", (0, "EURUSD", 1.0, 1.1234, 1.1334), 100.0),
        ],
    )
    def test_calc_methods(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        method_name: str,
        args: tuple[Any, ...],
        expected: float,
    ) -> None:
        """Test order_calc_margin and order_calc_profit methods."""
        getattr(mock_mt5, method_name).return_value = expected

        result = getattr(initialized_client, method_name)(*args)

        assert result == pytest.approx(expected)
        getattr(mock_mt5, method_name).assert_called_once_with(*args)

    @pytest.mark.parametrize("method_name", ["order_check", "order_send"])
    def test_order_request_methods(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        mocker: MockerFixture,
        method_name: str,
    ) -> None:
        """Test order_check and order_send methods."""
        request = {"action": 1, "symbol": "EURUSD", "volume": 0.1}
        mock_result = mocker.MagicMock()
        getattr(mock_mt5, method_name).return_value = mock_result

        result = getattr(initialized_client, method_name)(request)

        assert result is mock_result
        getattr(mock_mt5, method_name).assert_called_once_with(request)

    @pytest.mark.parametrize("method_name", ["account_info", "terminal_info"])
    def test_info_methods(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        mocker: MockerFixture,
        method_name: str,
    ) -> None:
        """Test account_info and terminal_info methods."""
        mock_result = mocker.MagicMock()
        getattr(mock_mt5, method_name).return_value = mock_result

        result = getattr(initialized_client, method_name)()

        assert result is mock_result
        getattr(mock_mt5, method_name).assert_called_once()

    @pytest.mark.parametrize(
        ("method_name", "expected"),
        [
            ("history_orders_total", 10),
            ("history_deals_total", 20),
        ],
    )
    def test_history_totals(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        method_name: str,
        expected: int,
    ) -> None:
        """Test history_orders_total and history_deals_total methods."""
        date_from = datetime(2023, 1, 1, tzinfo=UTC)
        date_to = datetime(2023, 1, 31, tzinfo=UTC)
        getattr(mock_mt5, method_name).return_value = expected

        result = getattr(initialized_client, method_name)(date_from, date_to)

        assert result == expected
        getattr(mock_mt5, method_name).assert_called_once_with(date_from, date_to)

    @pytest.mark.parametrize("method_name", ["history_orders_get", "history_deals_get"])
    def test_history_get_by_date(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        mocker: MockerFixture,
        method_name: str,
    ) -> None:
        """Test history_orders_get and history_deals_get with date range."""
        date_from = datetime(2023, 1, 1, tzinfo=UTC)
        date_to = datetime(2023, 1, 31, tzinfo=UTC)
        mock_item = mocker.MagicMock()
        getattr(mock_mt5, method_name).return_value = (mock_item,)

        result = getattr(initialized_client, method_name)(date_from, date_to)

        assert result is not None
        assert len(result) == 1
        getattr(mock_mt5, method_name).assert_called_once_with(date_from, date_to)

    @pytest.mark.parametrize(
        ("method_name", "kwargs"),
        [
            ("history_orders_get", {"ticket": 12345}),
            ("history_orders_get", {"position": 54321}),
            ("history_deals_get", {"ticket": 12345}),
            ("history_deals_get", {"position": 54321}),
        ],
        ids=[
            "orders-by-ticket",
            "orders-by-position",
            "deals-by-ticket",
            "deals-by-position",
        ],
    )
    def test_history_get_by_id(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        mocker: MockerFixture,
        method_name: str,
        kwargs: dict[str, int],
    ) -> None:
        """Test ID filters for history_orders_get and history_deals_get."""
        mock_item = mocker.MagicMock()
        getattr(mock_mt5, method_name).return_value = (mock_item,)

        result = getattr(initialized_client, method_name)(**kwargs)

        assert result is not None
        assert len(result) == 1
        getattr(mock_mt5, method_name).assert_called_once_with(**kwargs)

    @pytest.mark.parametrize("method_name", ["history_orders_get", "history_deals_get"])
    @pytest.mark.parametrize(
        "kwargs",
        [
            pytest.param({}, id="no-dates"),
            pytest.param(
                {"date_from": datetime(2023, 1, 1, tzinfo=UTC)},
                id="date_from-only",
            ),
            pytest.param(
                {"date_to": datetime(2023, 1, 31, tzinfo=UTC)},
                id="date_to-only",
            ),
            pytest.param({"group": "*USD*"}, id="group-without-dates"),
        ],
    )
    def test_history_get_missing_dates(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        method_name: str,
        kwargs: dict[str, Any],
    ) -> None:
        """Test history getters reject calls without a full date range."""
        with pytest.raises(
            ValueError,
            match=r"Both date_from and date_to must be provided",
        ):
            getattr(initialized_client, method_name)(**kwargs)

        getattr(mock_mt5, method_name).assert_not_called()

    @pytest.mark.parametrize(
        ("method_name", "args", "mt5_return_value"),
        [
            ("symbols_total", [], 0),
            ("orders_total", [], 0),
            ("positions_total", [], 0),
            ("symbols_get", [], None),
            ("symbol_info", ["EURUSD"], None),
            ("account_info", [], None),
            ("terminal_info", [], None),
        ],
        ids=[
            "symbols_total",
            "orders_total",
            "positions_total",
            "symbols_get",
            "symbol_info",
            "account_info",
            "terminal_info",
        ],
    )
    def test_method_not_initialized(
        self,
        client: Mt5Client,
        mock_mt5: Mock,
        mocker: MockerFixture,
        method_name: str,
        args: list[Any],
        mt5_return_value: int | None,
    ) -> None:
        """Test that methods auto-initialize before delegating to the MT5 module."""
        mock_mt5.initialize.return_value = True
        safe_val = mocker.MagicMock() if mt5_return_value is None else mt5_return_value
        getattr(mock_mt5, method_name).return_value = safe_val

        getattr(client, method_name)(*args)

        mock_mt5.initialize.assert_called_once()
        getattr(mock_mt5, method_name).assert_called_once_with(*args)

    def test_error_handling_with_context(
        self, initialized_client: Mt5Client, mock_mt5: Mock
    ) -> None:
        """Test error handling with context information."""
        mock_mt5.symbol_info.return_value = None

        with pytest.raises(Mt5RuntimeError) as exc_info:
            initialized_client.symbol_info("EURUSD")

        error_msg = str(exc_info.value)
        assert "MT5 symbol_info returned None" in error_msg

    def test_default_mt5_import(self, mock_metatrader5_import: MockerFixture) -> None:
        """Test default MetaTrader5 module import."""
        client = Mt5Client()

        assert client.mt5 is mock_metatrader5_import

    def test_multiple_initializations(self, client: Mt5Client, mock_mt5: Mock) -> None:
        """Test that multiple initializations work correctly."""
        mock_mt5.initialize.return_value = True

        # First initialization
        result1 = client.initialize()
        assert result1 is True
        assert mock_mt5.initialize.call_count == 1

        # Second initialization should call initialize again
        result2 = client.initialize()
        assert result2 is True
        assert mock_mt5.initialize.call_count == 2  # Called again

    def test_shutdown_when_not_initialized(
        self, client: Mt5Client, mock_mt5: Mock
    ) -> None:
        """Test shutdown when not initialized still calls mt5.shutdown."""
        client.shutdown()

        mock_mt5.shutdown.assert_called_once()

    @pytest.mark.parametrize("method_name", ["account_info", "terminal_info"])
    def test_info_methods_raise_on_none(
        self, initialized_client: Mt5Client, mock_mt5: Mock, method_name: str
    ) -> None:
        """Test that info methods raise Mt5RuntimeError when MT5 returns None."""
        getattr(mock_mt5, method_name).return_value = None
        with pytest.raises(Mt5RuntimeError):
            getattr(initialized_client, method_name)()

    @pytest.mark.parametrize(
        ("method_name", "args"),
        [
            ("symbols_total", ()),
            ("orders_total", ()),
            ("positions_total", ()),
            (
                "history_orders_total",
                (
                    datetime(2023, 1, 1, tzinfo=UTC),
                    datetime(2023, 1, 31, tzinfo=UTC),
                ),
            ),
            (
                "history_deals_total",
                (
                    datetime(2023, 1, 1, tzinfo=UTC),
                    datetime(2023, 1, 31, tzinfo=UTC),
                ),
            ),
        ],
    )
    def test_total_methods_raise_on_none(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        method_name: str,
        args: tuple[Any, ...],
    ) -> None:
        """Test that total methods raise Mt5RuntimeError when MT5 returns None."""
        getattr(mock_mt5, method_name).return_value = None
        with pytest.raises(Mt5RuntimeError, match=rf"MT5 {method_name} returned None"):
            getattr(initialized_client, method_name)(*args)

    @pytest.mark.parametrize("method_name", ["market_book_add", "market_book_release"])
    def test_market_book_add_release_pass_through_false(
        self, initialized_client: Mt5Client, mock_mt5: Mock, method_name: str
    ) -> None:
        """Test that market_book_add/release return False without raising."""
        getattr(mock_mt5, method_name).return_value = False
        assert getattr(initialized_client, method_name)("EURUSD") is False

    def test_market_book_get_raises_on_none(
        self, initialized_client: Mt5Client, mock_mt5: Mock
    ) -> None:
        """Test that market_book_get raises Mt5RuntimeError on None."""
        mock_mt5.market_book_get.return_value = None
        with pytest.raises(Mt5RuntimeError):
            initialized_client.market_book_get("EURUSD")

    @pytest.mark.parametrize(
        ("method_name", "args"),
        [
            ("order_calc_margin", (0, "EURUSD", 1.0, 1.1234)),
            ("order_calc_profit", (0, "EURUSD", 1.0, 1.1234, 1.1334)),
            ("order_check", ({"action": 1, "symbol": "EURUSD", "volume": 0.1},)),
            ("order_send", ({"action": 1, "symbol": "EURUSD", "volume": 0.1},)),
        ],
    )
    def test_calc_and_trading_methods_raise_on_none(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        method_name: str,
        args: tuple[Any, ...],
    ) -> None:
        """Test that calc and trading methods raise Mt5RuntimeError on None."""
        getattr(mock_mt5, method_name).return_value = None
        with pytest.raises(Mt5RuntimeError):
            getattr(initialized_client, method_name)(*args)

    @pytest.mark.parametrize(
        ("method_name", "args"),
        [
            ("copy_rates_from", ("EURUSD", 1, datetime(2023, 1, 1, tzinfo=UTC), 100)),
            ("copy_rates_from_pos", ("EURUSD", 1, 0, 100)),
            (
                "copy_rates_range",
                (
                    "EURUSD",
                    1,
                    datetime(2023, 1, 1, tzinfo=UTC),
                    datetime(2023, 1, 31, tzinfo=UTC),
                ),
            ),
            ("copy_ticks_from", ("EURUSD", datetime(2023, 1, 1, tzinfo=UTC), 1000, 0)),
            (
                "copy_ticks_range",
                (
                    "EURUSD",
                    datetime(2023, 1, 1, tzinfo=UTC),
                    datetime(2023, 1, 31, tzinfo=UTC),
                    0,
                ),
            ),
        ],
    )
    def test_copy_methods_raise_on_none(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        method_name: str,
        args: tuple[Any, ...],
    ) -> None:
        """Test that copy data methods raise Mt5RuntimeError on None."""
        getattr(mock_mt5, method_name).return_value = None
        with pytest.raises(Mt5RuntimeError):
            getattr(initialized_client, method_name)(*args)

    @pytest.mark.parametrize("method_name", ["orders_get", "positions_get"])
    def test_get_methods_empty_results(
        self, initialized_client: Mt5Client, mock_mt5: Mock, method_name: str
    ) -> None:
        """Test get methods raise on None and return empty tuple on empty result."""
        getattr(mock_mt5, method_name).return_value = None
        with pytest.raises(Mt5RuntimeError):
            getattr(initialized_client, method_name)()

        getattr(mock_mt5, method_name).return_value = ()
        result = getattr(initialized_client, method_name)()
        assert result == ()

    @pytest.mark.parametrize("method_name", ["history_orders_get", "history_deals_get"])
    def test_history_get_methods_empty_results(
        self, initialized_client: Mt5Client, mock_mt5: Mock, method_name: str
    ) -> None:
        """Test history get methods raise on None and return empty tuple otherwise."""
        date_from = datetime(2023, 1, 1, tzinfo=UTC)
        date_to = datetime(2023, 1, 31, tzinfo=UTC)

        getattr(mock_mt5, method_name).return_value = None
        with pytest.raises(Mt5RuntimeError):
            getattr(initialized_client, method_name)(date_from, date_to)

        getattr(mock_mt5, method_name).return_value = ()
        result = getattr(initialized_client, method_name)(date_from, date_to)
        assert result == ()

    def test_symbol_select_failure(
        self, initialized_client: Mt5Client, mock_mt5: Mock
    ) -> None:
        """Test symbol_select failure."""
        mock_mt5.symbol_select.return_value = None
        with pytest.raises(Mt5RuntimeError):
            initialized_client.symbol_select("EURUSD")

    @pytest.mark.parametrize("method_name", ["history_orders_get", "history_deals_get"])
    def test_history_get_with_group(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        mocker: MockerFixture,
        method_name: str,
    ) -> None:
        """Test history_orders_get and history_deals_get with group parameter."""
        date_from = datetime(2023, 1, 1, tzinfo=UTC)
        date_to = datetime(2023, 1, 31, tzinfo=UTC)
        mock_item = mocker.MagicMock()
        getattr(mock_mt5, method_name).return_value = (mock_item,)

        result = getattr(initialized_client, method_name)(
            date_from, date_to, group="*USD*"
        )

        assert result is not None
        assert len(result) == 1
        getattr(mock_mt5, method_name).assert_called_once_with(
            date_from, date_to, group="*USD*"
        )

    @pytest.mark.parametrize(
        ("method_name", "kwargs"),
        [
            pytest.param("orders_get", {"group": "*USD*"}, id="orders-group"),
            pytest.param("orders_get", {"ticket": 12345}, id="orders-ticket"),
            pytest.param("positions_get", {"group": "*USD*"}, id="positions-group"),
            pytest.param("positions_get", {"ticket": 12345}, id="positions-ticket"),
        ],
    )
    def test_get_methods_with_parameters(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        mocker: MockerFixture,
        method_name: str,
        kwargs: dict[str, Any],
    ) -> None:
        """Test orders_get and positions_get with method_name x kwargs cases."""
        mock_item = mocker.MagicMock()
        getattr(mock_mt5, method_name).return_value = (mock_item,)

        result = getattr(initialized_client, method_name)(**kwargs)
        assert result is not None
        getattr(mock_mt5, method_name).assert_called_with(**kwargs)

    @pytest.mark.parametrize("method_name", ["orders_get", "positions_get"])
    @pytest.mark.parametrize(
        "kwargs",
        [
            pytest.param({"symbol": "EURUSD", "group": "*USD*"}, id="symbol-group"),
            pytest.param({"symbol": "EURUSD", "ticket": 12345}, id="symbol-ticket"),
            pytest.param({"group": "*USD*", "ticket": 12345}, id="group-ticket"),
        ],
    )
    def test_get_methods_conflicting_filters(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        method_name: str,
        kwargs: dict[str, Any],
    ) -> None:
        """Test orders_get and positions_get reject combined filters."""
        with pytest.raises(ValueError, match=r"Mutually exclusive filters provided"):
            getattr(initialized_client, method_name)(**kwargs)

        getattr(mock_mt5, method_name).assert_not_called()

    @pytest.mark.parametrize("method_name", ["history_orders_get", "history_deals_get"])
    @pytest.mark.parametrize(
        "kwargs",
        [
            pytest.param({"ticket": 12345, "position": 54321}, id="ticket-position"),
            pytest.param(
                {
                    "ticket": 12345,
                    "date_from": datetime(2023, 1, 1, tzinfo=UTC),
                    "date_to": datetime(2023, 1, 31, tzinfo=UTC),
                },
                id="ticket-dates",
            ),
            pytest.param({"position": 54321, "group": "*USD*"}, id="position-group"),
        ],
    )
    def test_history_get_conflicting_filters(
        self,
        initialized_client: Mt5Client,
        mock_mt5: Mock,
        method_name: str,
        kwargs: dict[str, Any],
    ) -> None:
        """Test history getters reject ticket/position combined with others."""
        with pytest.raises(ValueError, match=r"Mutually exclusive filters provided"):
            getattr(initialized_client, method_name)(**kwargs)

        getattr(mock_mt5, method_name).assert_not_called()

    def test_empty_market_book_get(
        self, initialized_client: Mt5Client, mock_mt5: Mock
    ) -> None:
        """Test market_book_get with empty result."""
        mock_mt5.market_book_get.return_value = ()

        # Empty tuple is not None, so should not raise error
        result = initialized_client.market_book_get("EURUSD")
        assert result == ()

    def test_copy_rates_from_empty_result(
        self, initialized_client: Mt5Client, mock_mt5: Mock
    ) -> None:
        """Test copy_rates_from with empty result."""
        mock_mt5.copy_rates_from.return_value = []

        # Empty list is not None, so should not raise error
        result = initialized_client.copy_rates_from("EURUSD", 1, datetime.now(UTC), 100)
        assert result == []


_DATE_FROM = datetime(2023, 1, 1, tzinfo=UTC)
_DATE_TO = datetime(2023, 1, 31, tzinfo=UTC)
_ORDER_OPERATIONS = ("order_check", "order_send")
_POSITIONAL_CALLS: list[tuple[str, tuple[Any, ...]]] = [
    ("version", ()),
    ("account_info", ()),
    ("terminal_info", ()),
    ("symbols_total", ()),
    ("symbols_get", ()),
    ("symbol_info", ("EURUSD",)),
    ("symbol_info_tick", ("EURUSD",)),
    ("symbol_select", ("EURUSD", True)),
    ("market_book_add", ("EURUSD",)),
    ("market_book_get", ("EURUSD",)),
    ("market_book_release", ("EURUSD",)),
    ("copy_rates_from", ("EURUSD", 1, _DATE_FROM, 10)),
    ("copy_rates_from_pos", ("EURUSD", 1, 0, 10)),
    ("copy_rates_range", ("EURUSD", 1, _DATE_FROM, _DATE_TO)),
    ("copy_ticks_from", ("EURUSD", _DATE_FROM, 10, 1)),
    ("copy_ticks_range", ("EURUSD", _DATE_FROM, _DATE_TO, 1)),
    ("orders_total", ()),
    ("orders_get", ()),
    ("order_calc_margin", (0, "EURUSD", 0.1, 1.1)),
    ("order_calc_profit", (0, "EURUSD", 0.1, 1.1, 1.2)),
    ("positions_total", ()),
    ("positions_get", ()),
    ("history_orders_total", (_DATE_FROM, _DATE_TO)),
    ("history_orders_get", (_DATE_FROM, _DATE_TO)),
    ("history_deals_total", (_DATE_FROM, _DATE_TO)),
    ("history_deals_get", (_DATE_FROM, _DATE_TO)),
]


class TestNativeCallForm:
    """Test how MT5 calls arrive at the C extension boundary."""

    @pytest.fixture
    def native_mt5(self) -> ModuleType:
        """Create an MT5 module checking arguments like MetaTrader5 5.0.6231.

        Its order functions reject a positional request if the C-level keywords
        pointer is non-NULL, and read keywords without one as the request itself.
        """
        module: Any = ModuleType("MetaTrader5")
        module.RES_S_OK = 1
        module.status = (1, "Success")
        module.last_error = lambda: module.status
        module.initialize = lambda: True
        module.calls = []

        def add_function(name: str) -> None:
            def handle(
                args: tuple[Any, ...], keywords: dict[str, Any] | None
            ) -> str | None:
                module.calls.append((name, args, keywords))
                if name in _ORDER_OPERATIONS and args and keywords is not None:
                    module.status = (-2, "Unnamed arguments not allowed")
                    return None
                module.status = (1, "Success")
                return name

            setattr(module, name, create_native_function(name, handle))

        for name in (*_ORDER_OPERATIONS, *dict(_POSITIONAL_CALLS)):
            add_function(name)
        return module

    @pytest.mark.parametrize("operation", _ORDER_OPERATIONS)
    def test_native_order_functions_reject_empty_keywords(
        self, native_mt5: ModuleType, operation: str
    ) -> None:
        """Test that the fake boundary reproduces the C extension's rejection."""
        request = {"action": 1}
        keywords: dict[str, Any] = {}

        assert getattr(native_mt5, operation)(request, **keywords) is None

        assert native_mt5.last_error() == (-2, "Unnamed arguments not allowed")
        assert native_mt5.calls == [(operation, (request,), {})]

    @pytest.mark.parametrize("operation", _ORDER_OPERATIONS)
    def test_order_request_is_passed_unchanged(
        self, native_mt5: ModuleType, operation: str
    ) -> None:
        """Test that the request is the only argument, without any keywords."""
        request = {"action": 1, "symbol": "EURUSD", "volume": 0.1}
        expected = request.copy()

        response = getattr(Mt5Client(mt5=native_mt5), operation)(request)

        assert response == operation
        assert native_mt5.calls == [(operation, (expected,), None)]
        assert native_mt5.calls[0][1][0] is request

    @pytest.mark.parametrize(
        ("operation", "args"),
        _POSITIONAL_CALLS,
    )
    def test_calls_without_keywords_are_positional_only(
        self, native_mt5: ModuleType, operation: str, args: tuple[Any, ...]
    ) -> None:
        """Test that no keywords dict is passed when no keyword is given."""
        getattr(Mt5Client(mt5=native_mt5), operation)(*args)

        assert native_mt5.calls == [(operation, args, None)]

    @pytest.mark.parametrize(
        ("operation", "args", "keywords"),
        [
            pytest.param("symbols_get", (), {"group": "*USD*"}, id="symbols-group"),
            pytest.param("orders_get", (), {"ticket": 1}, id="orders-ticket"),
            pytest.param("positions_get", (), {"symbol": "EURUSD"}, id="positions"),
            pytest.param("history_orders_get", (), {"ticket": 1}, id="orders-history"),
            pytest.param("history_deals_get", (), {"position": 1}, id="deals-history"),
            pytest.param(
                "history_orders_get",
                (_DATE_FROM, _DATE_TO),
                {"group": "*USD*"},
                id="orders-history-mixed",
            ),
            pytest.param(
                "history_deals_get",
                (_DATE_FROM, _DATE_TO),
                {"group": "*USD*"},
                id="deals-history-mixed",
            ),
        ],
    )
    def test_given_keywords_are_preserved(
        self,
        native_mt5: ModuleType,
        operation: str,
        args: tuple[Any, ...],
        keywords: dict[str, Any],
    ) -> None:
        """Test keyword-only calls and mixed positional and keyword calls."""
        getattr(Mt5Client(mt5=native_mt5), operation)(*args, **keywords)

        assert native_mt5.calls == [(operation, args, keywords)]
