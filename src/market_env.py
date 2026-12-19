from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from gym_trading_env.environments import (
    TradingEnv,
    dynamic_feature_last_position_taken,
    dynamic_feature_real_position,
)


POSITIONS = [0.0, 0.5, 1.0]


def _feature(close: np.ndarray) -> np.ndarray:
    return close.astype(np.float32)


class LocalMarket:
    """One-asset adapter around gym_trading_env.TradingEnv.

    Gym-Trading-Env performs all trading, fee and portfolio accounting. This
    class only maps 0/0.5/1.0 targets to the environment's discrete actions and
    limits the market data exposed to the decision maker to the visible past.
    """

    def __init__(
        self,
        csv_path: str | Path,
        *,
        symbol: str,
        initial_cash: float = 10_000.0,
        trading_fees: float = 0.001,
        history_size: int = 30,
        start_date: str | None = None,
    ) -> None:
        frame = pd.read_csv(csv_path, parse_dates=["Date"], index_col="Date")
        frame = frame.sort_index()
        frame = frame.rename(
            columns={"Open": "open", "High": "high", "Low": "low", "Close": "close", "Volume": "volume"}
        )
        frame["close"] = pd.to_numeric(frame["close"], errors="raise")
        frame["feature_close"] = _feature(frame["close"].to_numpy())
        if len(frame) <= history_size:
            raise ValueError(
                f"historical data has {len(frame)} rows; need more than "
                f"history_size ({history_size}) rows"
            )
        self.symbol = symbol
        self.history_size = history_size
        self._start_date = start_date
        self._frame = frame
        self.env = TradingEnv(
            df=frame[["open", "high", "low", "close", "feature_close"]],
            positions=[0.0, 0.5, 1.0],
            windows=history_size,
            trading_fees=trading_fees,
            portfolio_initial_value=initial_cash,
            initial_position=0.0,
            max_episode_duration="max",
            verbose=0,
            name=symbol,
            dynamic_feature_functions=[
                dynamic_feature_last_position_taken,
                dynamic_feature_real_position,
            ],
        )
        self.reset()

    def reset(self) -> dict[str, Any]:
        self.env.reset()
        if self._start_date is not None:
            target = pd.Timestamp(self._start_date)
            eligible = self._frame.index[self._frame.index >= target]
            if len(eligible) == 0:
                raise ValueError(f"start_date {self._start_date!r} is after the available data")
            target_index = int(self._frame.index.get_loc(eligible[0]))
            current = self._index()
            if target_index < current:
                raise ValueError(
                    f"start_date {self._start_date!r} leaves fewer than {self.history_size} warm-up rows"
                )
            # Gym-Trading-Env advances one row per call and nets a zero position
            # with no fees. Warm up flat to the requested historical date so
            # the first decision session cannot see any earlier outcome.
            while self._index() < target_index:
                self.env.step(self.legal_actions().index(0.0))
        self._start_index = int(self.env._idx)
        return self.state()

    def _index(self) -> int:
        return int(self.env._idx)

    def _price(self) -> float:
        return float(self._frame["close"].iloc[self._index()])

    def _distribution(self) -> dict[str, float]:
        raw = self.env._portfolio.get_portfolio_distribution()
        return {key: float(value) for key, value in raw.items()}

    def _value(self) -> float:
        return float(self.env._portfolio.valorisation(self._price()))

    def state(self) -> dict[str, Any]:
        idx = self._index()
        price = self._price()
        distribution = self._distribution()
        cash = distribution["fiat"]
        asset = distribution["asset"]
        return {
            "date": self._frame.index[idx].date().isoformat(),
            "symbol": self.symbol,
            "price": price,
            "position": float(self.env._position),
            "real_position": float(self.env._portfolio.real_position(price)),
            "cash": cash,
            "shares": asset,
            "portfolio_value": self._value(),
            "total_return": self._value() / float(self.env.portfolio_initial_value) - 1.0,
            "trading_fees": float(self.env.trading_fees),
        }

    def visible_history(self, size: int | None = None) -> list[dict[str, Any]]:
        """OHLCV ending at the current decision date, never future rows."""
        count = self.history_size if size is None else size
        idx = self._index()
        left = max(0, idx - count + 1)
        rows = self._frame.iloc[left : idx + 1]
        result: list[dict[str, Any]] = []
        for date, row in rows.iterrows():
            result.append(
                {
                    "date": date.date().isoformat(),
                    "open": float(row["open"]),
                    "high": float(row["high"]),
                    "low": float(row["low"]),
                    "close": float(row["close"]),
                    "volume": float(row["volume"]) if "volume" in row and pd.notna(row["volume"]) else None,
                }
            )
        return result

    def legal_actions(self) -> list[float]:
        return list(POSITIONS)

    def step(self, target_position: float) -> dict[str, Any]:
        legal = self.legal_actions()
        if float(target_position) not in legal:
            raise ValueError(f"invalid target position: {target_position!r}; expected one of {legal}")
        before = self.state()
        action_index = int(np.where(np.isclose(np.asarray(legal), float(target_position)))[0][0])
        observation, reward, terminated, truncated, info = self.env.step(action_index)
        after = self.state()
        return {
            "action_index": action_index,
            "target_position": float(target_position),
            "before": before,
            "after": after,
            "portfolio_return": float(reward),
            "terminated": bool(terminated),
            "truncated": bool(truncated),
            "observation_shape": list(np.asarray(observation).shape),
        }

    @property
    def done(self) -> bool:
        return self._index() >= len(self._frame) - 1

