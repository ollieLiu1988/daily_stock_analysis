"""Offline checks for completed US sessions and Feishu Card 2.0."""
from types import SimpleNamespace
import json

import pandas as pd
import pytest

from src.services.feishu_card_builder import build_feishu_cards_v2
from src.services.report_viewmodel import build_dashboard_viewmodel
from src.stock_analyzer import StockTrendAnalyzer


def snapshot(prices):
    days = pd.bdate_range("2024-01-02", periods=len(prices)).date.tolist()
    frame = pd.DataFrame({"date": days, "close": prices})
    return StockTrendAnalyzer().closing_signals(frame, days)


@pytest.mark.parametrize("last,signal,word", [(120, 1, "金叉"), (80, -1, "死叉")])
def test_cross_and_card(last, signal, word):
    data = snapshot([100] * 200 + [last])
    assert data["averages"][200] == pytest.approx(100 + (last - 100) / 200)
    for item in data["signals"].values():
        assert item["event"] == signal
        assert item["date"] == data["date"]
    result = SimpleNamespace(code="NVDA", name="NVIDIA", closing_signals=data)
    cards = build_feishu_cards_v2(build_dashboard_viewmodel([result], report_language="zh"))
    text = json.dumps(cards, ensure_ascii=False)
    assert "MA50/MA200" in text and word + " " + data["date"] in text
    later = snapshot([100] * 200 + [last, last])
    assert later["signals"]["MA20/MA60"]["date"] == data["date"]


def test_gap_and_minimum_history():
    data = snapshot([100] * 210 + [None] + [101] * 20)
    assert data["averages"][20] == 101
    assert data["averages"][60] is None
    assert data["signals"]["MA20/MA60"] is None
    assert snapshot([100] * 200)["signals"]["MA50/MA200"]["comparable"] is False
    assert snapshot([100] * 201)["signals"]["MA50/MA200"]["event"] is None
    assert snapshot([100] * 250 + [None]) == {}


def test_pipeline_excludes_intraday_bar():
    from datetime import datetime, timezone

    from src.core.pipeline import StockAnalysisPipeline
    from src.core.trading_calendar import get_exchange_sessions_in_range
    from src.storage import StockDaily

    pipeline = StockAnalysisPipeline.__new__(StockAnalysisPipeline)
    pipeline.trend_analyzer = StockTrendAnalyzer()

    def daily_rows(code, start, end):
        assert end.isoformat() == "2025-01-03"
        return [StockDaily(code=code, date=d, close=101.0)
                for d in get_exchange_sessions_in_range("us", start, end)]

    pipeline.db = SimpleNamespace(get_data_range=daily_rows)
    data = pipeline._us_closing_signals("NVDA", datetime(2025, 1, 6, 16, tzinfo=timezone.utc))
    assert data["date"] == "2025-01-03"
    assert data["averages"][200] == 101
