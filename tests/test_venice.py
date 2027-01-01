import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from claude_ui import venice


def test_convert_request_maps_blocks_tools_and_results():
    body = {
        "model": "deepseek-v4-1-flash-1214[1m]", "max_tokens": 1000, "stream": True,
        "system": [{"type": "text", "text": "Sei nett."}],
        "output_config": {"effort": "xhigh"},
        "tools": [{"name": "Read", "description": "liest", "input_schema": {"type": "object"}},
                  {"type": "web_search_20250305", "name": "web_search"}],
        "tool_choice": {"type": "any"},
        "messages": [
            {"role": "user", "content": [{"type": "text", "text": "Lies a.txt"},
                                         {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "QUJD"}}]},
            {"role": "assistant", "content": [{"type": "thinking", "thinking": "hm", "signature": "x"},
                                              {"type": "text", "text": "Mach ich."},
                                              {"type": "tool_use", "id": "t1", "name": "Read", "input": {"path": "a.txt"}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1",
                                          "content": [{"type": "text", "text": "inhalt"},
                                                      {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "WFla"}}]},
                                         {"type": "text", "text": "und?"}]},
        ],
    }
    r = venice.convert_request(body, venice.strip_suffix)
    assert r["model"] == "deepseek-v4-1-flash-1214"
    assert r["venice_parameters"] == {"include_venice_system_prompt": False}
    assert r["reasoning_effort"] == "high" and r["tool_choice"] == "required"
    assert [t["function"]["name"] for t in r["tools"]] == ["Read"]          # Server-Werkzeuge fallen weg
    m = r["messages"]
    assert m[0] == {"role": "system", "content": "Sei nett."}
    assert m[1]["content"][1]["image_url"]["url"] == "data:image/png;base64,QUJD"
    assert m[2]["reasoning_content"] == "hm" and m[2]["content"] == "Mach ich."
    assert json.loads(m[2]["tool_calls"][0]["function"]["arguments"]) == {"path": "a.txt"}
    assert m[3]["role"] == "tool" and m[3]["tool_call_id"] == "t1" and m[3]["content"].startswith("inhalt")
    assert m[4]["role"] == "user"
    assert m[4]["content"][1]["image_url"]["url"] == "data:image/jpeg;base64,WFla"
    assert m[4]["content"][-1] == {"type": "text", "text": "und?"}
    assert r["stream_options"] == {"include_usage": True}


def _chunk(delta=None, finish=None, usage=None):
    c = {"choices": [{"index": 0, "delta": delta or {}, "finish_reason": finish}]}
    if usage:
        c["usage"] = usage
    return c


def test_stream_translator_thinking_text_tool():
    tr = venice.StreamTranslator("m")
    ev = tr.start()
    for c in [_chunk({"reasoning_content": "denk"}), _chunk({"content": "Hallo"}),
              _chunk({"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "Read", "arguments": ""}}]}),
              _chunk({"tool_calls": [{"index": 0, "function": {"arguments": '{"pa'}}, {"index": 0, "function": {"arguments": 'th":1}'}}]}),
              _chunk({}, "tool_calls"),
              {"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 7, "prompt_tokens_details": {"cached_tokens": 60}}}]:
        ev += tr.feed(c)
    ev += tr.end()
    types = [e[0] for e in ev]
    assert types[0] == "message_start" and types[-1] == "message_stop"
    starts = [e[1]["content_block"]["type"] for e in ev if e[0] == "content_block_start"]
    assert starts == ["thinking", "text", "tool_use"]
    assert [e[1]["index"] for e in ev if e[0] == "content_block_start"] == [0, 1, 2]
    assert types.count("content_block_stop") == 3
    sig = [e for e in ev if e[0] == "content_block_delta" and e[1]["delta"]["type"] == "signature_delta"]
    assert len(sig) == 1 and sig[0][1]["index"] == 0
    js = "".join(e[1]["delta"]["partial_json"] for e in ev if e[0] == "content_block_delta" and e[1]["delta"]["type"] == "input_json_delta")
    assert json.loads(js) == {"path": 1}
    md = [e[1] for e in ev if e[0] == "message_delta"][0]
    assert md["delta"]["stop_reason"] == "tool_use"
    assert md["usage"]["input_tokens"] == 40 and md["usage"]["cache_read_input_tokens"] == 60 and md["usage"]["output_tokens"] == 7


def test_stream_translator_two_parallel_tools():
    tr = venice.StreamTranslator("m")
    ev = tr.feed(_chunk({"tool_calls": [{"index": 0, "id": "a", "function": {"name": "A", "arguments": "{}"}}]}))
    ev += tr.feed(_chunk({"tool_calls": [{"index": 1, "id": "b", "function": {"name": "B", "arguments": "{}"}}]}))
    ev += tr.end()
    names = [e[1]["content_block"]["name"] for e in ev if e[0] == "content_block_start"]
    assert names == ["A", "B"]


def test_convert_response_non_stream():
    r = venice.convert_response({"id": "x", "choices": [{"finish_reason": "stop", "message": {
        "content": "ok", "reasoning_content": "r", "tool_calls": None}}], "usage": {"prompt_tokens": 5, "completion_tokens": 2}}, "m")
    assert [b["type"] for b in r["content"]] == ["thinking", "text"]
    assert r["stop_reason"] == "end_turn" and r["usage"]["input_tokens"] == 5


class _FakeVenice(BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _FakeVenice.seen.append((self.headers.get("Authorization"), body))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for c in [_chunk({"content": "Hal"}), _chunk({"content": "lo"}, "stop"),
                  {"choices": [], "usage": {"prompt_tokens": 3, "completion_tokens": 2}}]:
            self.wfile.write(f"data: {json.dumps(c)}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")


@pytest.fixture
def fake_venice():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _FakeVenice)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/chat"
    srv.shutdown()


def _post(url, body, token):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + token})
    return urllib.request.urlopen(req, timeout=10)


def test_proxy_end_to_end_stream_and_auth(fake_venice):
    px = venice.VeniceProxy(lambda: "GEHEIM", venice.strip_suffix, url=fake_venice)
    try:
        url = px.base_url + "/v1/messages?beta=true"
        with pytest.raises(urllib.error.HTTPError) as e:
            _post(url, {"model": "m", "messages": []}, "falsch")
        assert e.value.code == 401
        with _post(url, {"model": "m[1m]", "stream": True, "max_tokens": 10,
                         "messages": [{"role": "user", "content": "hi"}]}, px.token) as r:
            raw = r.read().decode()
        auth, sent = _FakeVenice.seen[-1]
        assert auth == "Bearer GEHEIM" and sent["model"] == "m"
        data = [json.loads(l[5:]) for l in raw.splitlines() if l.startswith("data:")]
        text = "".join(d["delta"]["text"] for d in data if d["type"] == "content_block_delta")
        assert text == "Hallo" and data[-1]["type"] == "message_stop"
        with _post(px.base_url + "/v1/messages/count_tokens", {"messages": [{"role": "user", "content": "x" * 350}]}, px.token) as r:
            assert json.load(r)["input_tokens"] > 50
    finally:
        px.stop()
