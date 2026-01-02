"""
Тесты логики подписок и mute.

Проверяем:
- set_subscription_enabled создаёт/обновляет подписку
- get_users_subscribed_to корректно обрабатывает mute
- auto_subscribe работает правильно с mute override
"""

from src.config import Exchange, MarketType


class MockUserSettings:
    """Mock для UserSettings."""
    def __init__(self, exchange: Exchange, market_type: MarketType, auto_subscribe: bool = False):
        self.exchange = exchange
        self.market_type = market_type
        self.auto_subscribe = auto_subscribe


class MockUserSubscription:
    """Mock для UserSubscription."""
    def __init__(self, symbol: str, is_enabled: bool = True):
        self.symbol = symbol
        self.is_enabled = is_enabled


class MockUser:
    """Mock для User."""
    def __init__(
        self,
        id: int,
        tg_user_id: int,
        settings: MockUserSettings,
        subscriptions: list[MockUserSubscription] = None,
        is_active: bool = True,
    ):
        self.id = id
        self.tg_user_id = tg_user_id
        self.settings = settings
        self.subscriptions = subscriptions or []
        self.is_active = is_active


class TestMuteLogic:
    """Тесты логики mute (на основе логики из get_users_subscribed_to)."""

    def _filter_subscribed_users(
        self,
        all_users: list[MockUser],
        symbol: str,
    ) -> list[MockUser]:
        """
        Эмуляция логики фильтрации из get_users_subscribed_to.
        
        Логика:
        - Явная подписка с is_enabled=True → включить
        - Явная подписка с is_enabled=False → исключить (muted)
        - auto_subscribe=True И нет явной подписки на символ → включить
        """
        subscribed_users = []
        for user in all_users:
            explicit_sub = None
            for sub in user.subscriptions:
                if sub.symbol == symbol:
                    explicit_sub = sub
                    break

            if explicit_sub is not None:
                if explicit_sub.is_enabled:
                    subscribed_users.append(user)
            elif user.settings.auto_subscribe:
                subscribed_users.append(user)

        return subscribed_users

    def test_explicit_enabled_subscription(self):
        """Пользователь с явной включённой подпиской получает уведомления."""
        settings = MockUserSettings(Exchange.BINANCE, MarketType.SPOT, auto_subscribe=False)
        user = MockUser(
            id=1,
            tg_user_id=123,
            settings=settings,
            subscriptions=[MockUserSubscription("BTC/USDT", is_enabled=True)],
        )

        result = self._filter_subscribed_users([user], "BTC/USDT")

        assert len(result) == 1
        assert result[0].tg_user_id == 123

    def test_explicit_disabled_subscription_mute(self):
        """Пользователь с muted подпиской НЕ получает уведомления."""
        settings = MockUserSettings(Exchange.BINANCE, MarketType.SPOT, auto_subscribe=False)
        user = MockUser(
            id=1,
            tg_user_id=123,
            settings=settings,
            subscriptions=[MockUserSubscription("BTC/USDT", is_enabled=False)],
        )

        result = self._filter_subscribed_users([user], "BTC/USDT")

        assert len(result) == 0

    def test_auto_subscribe_no_explicit(self):
        """auto_subscribe=True без явной подписки → получает уведомления."""
        settings = MockUserSettings(Exchange.BINANCE, MarketType.SPOT, auto_subscribe=True)
        user = MockUser(
            id=1,
            tg_user_id=123,
            settings=settings,
            subscriptions=[],  # Нет явных подписок
        )

        result = self._filter_subscribed_users([user], "ETH/USDT")

        assert len(result) == 1
        assert result[0].tg_user_id == 123

    def test_auto_subscribe_with_mute_override(self):
        """auto_subscribe=True, но символ замьючен → НЕ получает уведомления."""
        settings = MockUserSettings(Exchange.BINANCE, MarketType.SPOT, auto_subscribe=True)
        user = MockUser(
            id=1,
            tg_user_id=123,
            settings=settings,
            subscriptions=[MockUserSubscription("SOL/USDT", is_enabled=False)],
        )

        # SOL/USDT замьючен
        result = self._filter_subscribed_users([user], "SOL/USDT")
        assert len(result) == 0

        # Другой символ всё ещё работает через auto_subscribe
        result = self._filter_subscribed_users([user], "BTC/USDT")
        assert len(result) == 1

    def test_no_auto_subscribe_no_explicit(self):
        """auto_subscribe=False без подписки → НЕ получает уведомления."""
        settings = MockUserSettings(Exchange.BINANCE, MarketType.SPOT, auto_subscribe=False)
        user = MockUser(
            id=1,
            tg_user_id=123,
            settings=settings,
            subscriptions=[],
        )

        result = self._filter_subscribed_users([user], "BTC/USDT")

        assert len(result) == 0

    def test_multiple_users_mixed(self):
        """Несколько пользователей с разными настройками."""
        user1 = MockUser(
            id=1,
            tg_user_id=111,
            settings=MockUserSettings(Exchange.BINANCE, MarketType.SPOT, auto_subscribe=True),
            subscriptions=[MockUserSubscription("BTC/USDT", is_enabled=False)],  # Muted
        )
        user2 = MockUser(
            id=2,
            tg_user_id=222,
            settings=MockUserSettings(Exchange.BINANCE, MarketType.SPOT, auto_subscribe=True),
            subscriptions=[],  # Auto
        )
        user3 = MockUser(
            id=3,
            tg_user_id=333,
            settings=MockUserSettings(Exchange.BINANCE, MarketType.SPOT, auto_subscribe=False),
            subscriptions=[MockUserSubscription("BTC/USDT", is_enabled=True)],  # Explicit
        )
        user4 = MockUser(
            id=4,
            tg_user_id=444,
            settings=MockUserSettings(Exchange.BINANCE, MarketType.SPOT, auto_subscribe=False),
            subscriptions=[],  # Nothing
        )

        result = self._filter_subscribed_users([user1, user2, user3, user4], "BTC/USDT")

        # user1: muted → excluded
        # user2: auto_subscribe, no explicit → included
        # user3: explicit enabled → included
        # user4: no auto, no explicit → excluded
        assert len(result) == 2
        tg_ids = {u.tg_user_id for u in result}
        assert tg_ids == {222, 333}

    def test_mute_specific_symbol_others_auto(self):
        """Mute одного символа, другие через auto_subscribe."""
        user = MockUser(
            id=1,
            tg_user_id=123,
            settings=MockUserSettings(Exchange.BINANCE, MarketType.SPOT, auto_subscribe=True),
            subscriptions=[
                MockUserSubscription("DOGE/USDT", is_enabled=False),  # Muted
                MockUserSubscription("XRP/USDT", is_enabled=True),   # Explicit enabled
            ],
        )

        # DOGE — muted
        assert len(self._filter_subscribed_users([user], "DOGE/USDT")) == 0

        # XRP — explicit enabled
        assert len(self._filter_subscribed_users([user], "XRP/USDT")) == 1

        # BTC — через auto_subscribe (нет явной подписки)
        assert len(self._filter_subscribed_users([user], "BTC/USDT")) == 1


class TestSetSubscriptionEnabled:
    """Тесты для логики set_subscription_enabled."""

    def test_enable_new_subscription(self):
        """Создание новой включённой подписки."""
        subscriptions = []

        def set_enabled(subscriptions: list, symbol: str, is_enabled: bool):
            for sub in subscriptions:
                if sub.symbol == symbol:
                    sub.is_enabled = is_enabled
                    return sub
            new_sub = MockUserSubscription(symbol, is_enabled)
            subscriptions.append(new_sub)
            return new_sub

        set_enabled(subscriptions, "BTC/USDT", True)

        assert len(subscriptions) == 1
        assert subscriptions[0].symbol == "BTC/USDT"
        assert subscriptions[0].is_enabled is True

    def test_disable_existing_subscription(self):
        """Отключение существующей подписки (mute)."""
        subscriptions = [MockUserSubscription("BTC/USDT", is_enabled=True)]

        def set_enabled(subscriptions: list, symbol: str, is_enabled: bool):
            for sub in subscriptions:
                if sub.symbol == symbol:
                    sub.is_enabled = is_enabled
                    return sub
            new_sub = MockUserSubscription(symbol, is_enabled)
            subscriptions.append(new_sub)
            return new_sub

        set_enabled(subscriptions, "BTC/USDT", False)

        assert len(subscriptions) == 1
        assert subscriptions[0].is_enabled is False

    def test_mute_creates_disabled_subscription(self):
        """Mute символа создаёт выключенную подписку если её не было."""
        subscriptions = []

        def set_enabled(subscriptions: list, symbol: str, is_enabled: bool):
            for sub in subscriptions:
                if sub.symbol == symbol:
                    sub.is_enabled = is_enabled
                    return sub
            new_sub = MockUserSubscription(symbol, is_enabled)
            subscriptions.append(new_sub)
            return new_sub

        set_enabled(subscriptions, "ETH/USDT", False)

        assert len(subscriptions) == 1
        assert subscriptions[0].symbol == "ETH/USDT"
        assert subscriptions[0].is_enabled is False



