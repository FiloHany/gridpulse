"""
Real implementation of IMT5Client, backed by the official `MetaTrader5` package.

Import is deferred (inside __init__, not module-level) so this file can be
imported for type-checking / test-collection purposes even on machines where
the `MetaTrader5` package isn't installed (e.g. non-Windows CI runners).
"""
import logging

from src.infrastructure.mt5_client import (
    IMT5Client, MT5OrderType, OrderSendResult,
    PendingOrderSnapshot, PositionSnapshot, SymbolTick,
)

logger = logging.getLogger(__name__)


class RealMT5Client(IMT5Client):
    def __init__(self, login: int, password: str, server: str, terminal_path: str | None = None):
        try:
            import MetaTrader5 as mt5
        except ImportError as e:
            raise RuntimeError(
                "MetaTrader5 package not available. This client only runs on "
                "Windows alongside a live MT5 terminal installation."
            ) from e
        self._mt5 = mt5
        self._login = login
        self._password = password
        self._server = server
        self._terminal_path = terminal_path

    def connect(self) -> bool:
        kwargs = {"login": self._login, "password": self._password, "server": self._server}
        if self._terminal_path:
            kwargs["path"] = self._terminal_path
        ok = self._mt5.initialize(**kwargs)
        if not ok:
            logger.error("MT5 initialize failed: %s", self._mt5.last_error())
        return ok

    def disconnect(self) -> None:
        self._mt5.shutdown()

    def get_current_price(self, symbol: str) -> float:
        tick = self._mt5.symbol_info_tick(symbol)
        if tick is None:
            raise RuntimeError(f"No tick data for {symbol}: {self._mt5.last_error()}")
        return (tick.bid + tick.ask) / 2.0

    def get_symbol_tick(self, symbol: str):
        tick = self._mt5.symbol_info_tick(symbol)
        if tick is None:
            raise RuntimeError(f"No tick data for {symbol}: {self._mt5.last_error()}")
        info = self._mt5.symbol_info(symbol)
        if info is None:
            raise RuntimeError(f"No symbol info for {symbol}: {self._mt5.last_error()}")
        return SymbolTick(
            bid=float(tick.bid), ask=float(tick.ask), point=float(info.point),
            digits=int(info.digits), trade_stops_level=int(info.trade_stops_level),
        )

    def normalize_price(self, symbol: str, price: float) -> float:
        tick = self.get_symbol_tick(symbol)
        step = 10 ** -tick.digits
        normalized = round(price / step) * step
        return float(f"{normalized:.{tick.digits}f}")

    def place_pending_order(
        self, symbol: str, order_type: MT5OrderType, price: float,
        lot_size: float, magic_number: int, comment: str,
    ) -> OrderSendResult:
        normalized_price = self.normalize_price(symbol, price)
        if order_type == MT5OrderType.BUY_STOP:
            mt5_type = self._mt5.ORDER_TYPE_BUY_STOP
        elif order_type == MT5OrderType.SELL_STOP:
            mt5_type = self._mt5.ORDER_TYPE_SELL_STOP
        elif order_type == MT5OrderType.BUY_LIMIT:
            mt5_type = self._mt5.ORDER_TYPE_BUY_LIMIT
        else:
            mt5_type = self._mt5.ORDER_TYPE_SELL_LIMIT

        request = {
            "action": self._mt5.TRADE_ACTION_PENDING,
            "symbol": symbol,
            "volume": lot_size,
            "type": mt5_type,
            "price": normalized_price,
            "magic": magic_number,
            "comment": comment,
            "type_time": self._mt5.ORDER_TIME_GTC,
            "type_filling": self._mt5.ORDER_FILLING_RETURN,
        }
        result = self._mt5.order_send(request)
        if result is None:
            err = self._mt5.last_error()
            logger.error("order_send returned None: %s", err)
            return OrderSendResult(success=False, ticket=0, error_code=err[0], error_message=str(err))
        success = result.retcode == self._mt5.TRADE_RETCODE_DONE
        if not success:
            logger.error("order_send failed: retcode=%s comment=%s", result.retcode, result.comment)
        return OrderSendResult(
            success=success, ticket=result.order,
            error_code=result.retcode, error_message=result.comment,
        )

    def cancel_pending_order(self, ticket: int) -> bool:
        request = {"action": self._mt5.TRADE_ACTION_REMOVE, "order": ticket}
        result = self._mt5.order_send(request)
        return result is not None and result.retcode == self._mt5.TRADE_RETCODE_DONE

    def close_position(self, ticket: int) -> bool:
        position = self._mt5.positions_get(ticket=ticket)
        if not position:
            logger.warning("close_position: ticket %s not found", ticket)
            return False
        pos = position[0]
        tick = self._mt5.symbol_info_tick(pos.symbol)
        close_type = self._mt5.ORDER_TYPE_SELL if pos.type == self._mt5.ORDER_TYPE_BUY else self._mt5.ORDER_TYPE_BUY
        close_price = tick.bid if close_type == self._mt5.ORDER_TYPE_SELL else tick.ask
        request = {
            "action": self._mt5.TRADE_ACTION_DEAL,
            "symbol": pos.symbol,
            "volume": pos.volume,
            "type": close_type,
            "position": ticket,
            "price": close_price,
            "magic": pos.magic,
        }
        result = self._mt5.order_send(request)
        return result is not None and result.retcode == self._mt5.TRADE_RETCODE_DONE

    def modify_position_stop_loss(self, ticket: int, stop_loss: float) -> bool:
        position = self._mt5.positions_get(ticket=ticket)
        if not position:
            logger.warning("modify_position_stop_loss: ticket %s not found", ticket)
            return False
        pos = position[0]
        self._ensure_symbol_visible(pos.symbol)
        normalized_sl = self.normalize_price(pos.symbol, stop_loss)
        request = {
            "action": self._mt5.TRADE_ACTION_SLTP,
            "position": ticket,
            "symbol": pos.symbol,
            "sl": normalized_sl,
        }
        current_tp = getattr(pos, "price_take_profit", None)
        if current_tp is None:
            current_tp = getattr(pos, "price_tp", None)
        if current_tp is None:
            current_tp = getattr(pos, "tp", None)
        if current_tp is not None and current_tp != 0.0:
            request["tp"] = current_tp
        result = self._mt5.order_send(request)
        if result is None:
            err = self._mt5.last_error()
            logger.error("modify_position_stop_loss returned None: %s", err)
            return False
        if result.retcode != self._mt5.TRADE_RETCODE_DONE:
            logger.error("modify_position_stop_loss failed: retcode=%s comment=%s request=%s", result.retcode, result.comment, request)
            return False
        return True

    def get_open_positions(self, symbol: str, magic_number: int) -> list[PositionSnapshot]:
        positions = self._mt5.positions_get(symbol=symbol) or []
        out = []
        for p in positions:
            if p.magic != magic_number:
                continue
            direction = "BUY" if p.type == self._mt5.ORDER_TYPE_BUY else "SELL"
            stop_loss = float(getattr(p, "price_stoploss", 0.0))
            out.append(PositionSnapshot(
                ticket=p.ticket, symbol=p.symbol, direction=direction,
                open_price=p.price_open, lot_size=p.volume, profit_usd=p.profit,
                stop_loss=stop_loss, magic_number=p.magic, comment=p.comment,
            ))
        return out

    def get_pending_orders(self, symbol: str, magic_number: int) -> list[PendingOrderSnapshot]:
        orders = self._mt5.orders_get(symbol=symbol) or []
        out = []
        for o in orders:
            if o.magic != magic_number:
                continue
            if o.type == self._mt5.ORDER_TYPE_BUY_STOP:
                order_type = MT5OrderType.BUY_STOP
            elif o.type == self._mt5.ORDER_TYPE_SELL_STOP:
                order_type = MT5OrderType.SELL_STOP
            else:
                continue  # ignore non-stop order types, out of scope for this EA
            out.append(PendingOrderSnapshot(
                ticket=o.ticket, symbol=o.symbol, order_type=order_type,
                price=o.price_open, lot_size=o.volume_current,
                magic_number=o.magic, comment=o.comment,
            ))
        return out
