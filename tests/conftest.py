"""Shared fixtures for the agent test suite."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock


def make_text_block(text: str):
    block = MagicMock()
    block.type = "text"
    block.text = text
    return block


def make_tool_use_block(tool_name: str, tool_input: dict, tool_id: str = "tu_001"):
    block = MagicMock()
    block.type = "tool_use"
    block.name = tool_name
    block.input = tool_input
    block.id = tool_id
    return block


def make_response(stop_reason: str, content: list):
    resp = MagicMock()
    resp.stop_reason = stop_reason
    resp.content = content
    return resp


def make_mock_client(response_sequence: list):
    """Return an AsyncAnthropic-like mock that yields responses in order."""
    client = MagicMock()
    client.messages = MagicMock()
    client.messages.create = AsyncMock(side_effect=response_sequence)
    return client


@pytest.fixture
def mock_client_factory():
    return make_mock_client


@pytest.fixture
def tool_use_response():
    """Single tool_use response followed by end_turn."""
    def _factory(tool_name, tool_input, tool_id="tu_001", final_text="Done."):
        tool_resp = make_response("tool_use", [make_tool_use_block(tool_name, tool_input, tool_id)])
        end_resp = make_response("end_turn", [make_text_block(final_text)])
        return [tool_resp, end_resp]
    return _factory


@pytest.fixture(autouse=True)
def _reset_mock_records():
    """Returns and disputes created by one test must not leak into the next."""
    from src.agent.tools import mock_data
    mock_data.reset()
    yield
    mock_data.reset()
