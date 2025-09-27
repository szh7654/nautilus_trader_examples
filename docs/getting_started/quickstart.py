# %%
from nautilus_trader.backtest.node import BacktestDataConfig
from nautilus_trader.backtest.node import BacktestEngineConfig
from nautilus_trader.backtest.node import BacktestNode
from nautilus_trader.backtest.node import BacktestRunConfig
from nautilus_trader.backtest.node import BacktestVenueConfig
from nautilus_trader.config import ImportableStrategyConfig
from nautilus_trader.config import LoggingConfig
from nautilus_trader.model import Quantity, BarType, Bar
from nautilus_trader.model import QuoteTick
from nautilus_trader.model import TradeTick
from nautilus_trader.persistence.catalog import ParquetDataCatalog
from nautilus_trader.backtest.results import BacktestResult
from nautilus_trader.core.message import Event
from nautilus_trader.indicators import MovingAverageConvergenceDivergence
from nautilus_trader.model import InstrumentId
from nautilus_trader.model import Position
from nautilus_trader.model.enums import OrderSide
from nautilus_trader.model.enums import PositionSide
from nautilus_trader.model.enums import PriceType
from nautilus_trader.model.events import PositionOpened
from nautilus_trader.trading.strategy import Strategy
from nautilus_trader.trading.strategy import StrategyConfig


class MACDConfig(StrategyConfig, frozen=True):
    instrument_id: InstrumentId
    fast_period: int = 12
    slow_period: int = 26
    trade_size: int = 10
    entry_threshold: float = 0.00010


class MACDStrategy(Strategy):
    def __init__(self, config: MACDConfig):
        super().__init__(config=config)
        # Our "trading signal"
        self.macd = MovingAverageConvergenceDivergence(
            fast_period=config.fast_period, slow_period=config.slow_period
        )

        self.trade_size = Quantity.from_int(config.trade_size)

        # Convenience
        self.position: Position | None = None

    def on_start(self):
        bar_type = BarType.from_str("SOLUSDC-PERP.BINANCE-50-VOLUME-LAST-INTERNAL")
        self.subscribe_bars(bar_type)
        self.subscribe_trade_ticks(instrument_id=self.config.instrument_id)

    def on_stop(self):
        self.close_all_positions(self.config.instrument_id)
        self.unsubscribe_trade_ticks(instrument_id=self.config.instrument_id)

    def on_trade_tick(self, tick: TradeTick):
        #self.log.info(str(tick))
        pass

    def on_bar(self, bar: Bar):
        self.log.info(bar.to_dict(bar))
    # self.macd.handle_trade_tick(tick)
    # if not self.macd.initialized:
    #   return
    # self.check_for_entry()
    # self.check_for_exit()

    def on_event(self, event: Event):
        if isinstance(event, PositionOpened):
            self.position = self.cache.position(event.position_id)

    def check_for_entry(self):
        # If MACD line is above our entry threshold, we should be LONG
        if self.macd.value > self.config.entry_threshold:
            if self.position and self.position.side == PositionSide.LONG:
                return  # Already LONG

            order = self.order_factory.market(
                instrument_id=self.config.instrument_id,
                order_side=OrderSide.BUY,
                quantity=self.trade_size,
            )
            self.submit_order(order)
        # If MACD line is below our entry threshold, we should be SHORT
        elif self.macd.value < -self.config.entry_threshold:
            if self.position and self.position.side == PositionSide.SHORT:
                return  # Already SHORT

            order = self.order_factory.market(
                instrument_id=self.config.instrument_id,
                order_side=OrderSide.SELL,
                quantity=self.trade_size,
            )
            self.submit_order(order)

    def check_for_exit(self):
        # If MACD line is above zero then exit if we are SHORT
        if self.macd.value >= 0.0:
            if self.position and self.position.side == PositionSide.SHORT:
                self.close_position(self.position)
        # If MACD line is below zero then exit if we are LONG
        else:
            if self.position and self.position.side == PositionSide.LONG:
                self.close_position(self.position)

    def on_dispose(self):
        pass  # Do nothing else


catalog = ParquetDataCatalog("~/catalog")

instruments = catalog.instruments()
ins = [ins for ins in instruments if 'SOLUSDC-PERP' in str(ins.id)][0]

config = BacktestRunConfig(
    engine=BacktestEngineConfig(
        strategies=[
            ImportableStrategyConfig(
                strategy_path="__main__:MACDStrategy",
                config_path="__main__:MACDConfig",
                config={
                    "instrument_id": ins.id,
                    "fast_period": 12,
                    "slow_period": 26,
                },
            )
        ],
        logging=LoggingConfig(log_level="INFO"),
    ),
    venues=[
        BacktestVenueConfig(
            name="BINANCE",
            oms_type="NETTING",
            account_type="MARGIN",
            base_currency="USDC",
            starting_balances=["1000 USDC"]
        )
    ],
    data=[
        BacktestDataConfig(
            catalog_path=str(catalog.path),
            data_cls=TradeTick,
            instrument_id=ins.id,
            bar_spec="5-MINUTE-LAST",
            start_time='2024-05-01',
            end_time="2024-05-02",
        )
    ],
)

node = BacktestNode(configs=[config])

results: list[BacktestResult] = node.run()

# %%
from dataclasses import asdict

asdict(results[0])
# %%
r = results[0]
from datetime import datetime

datetime.fromtimestamp(r.backtest_end / 1_000_000_000)
# %%

# %% md
# ## 8. Analyze results
# %% md
# Now that the run is complete, we can also directly query for the `BacktestEngine`(s) used internally by the `BacktestNode`
# by using the run configs ID. 
# 
# The engine(s) can provide additional reports and information.
# %%
from nautilus_trader.backtest.engine import BacktestEngine
from nautilus_trader.model import Venue

engine: BacktestEngine = node.get_engine(config.id)

engine.trader.generate_order_fills_report()
# %%
engine.trader.generate_positions_report()
# %%
engine.trader.generate_account_report(Venue("SIM"))
# %%
