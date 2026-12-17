# vim: set ts=4

# Copyright 2026 Rémi Duraffort
# This file is part of lavacli.
#
# lavacli is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# lavacli is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with lavacli.  If not, see <http://www.gnu.org/licenses/>

# pylint: disable=import-outside-toplevel

import asyncio
import json
import re
import sys
import xmlrpc.client
from concurrent.futures import ThreadPoolExecutor

import pytest

from lavacli import docs, main
from lavacli.commands import mcp as mcp_command

TOOLS = [
    "device_dictionary",
    "device_dictionary_set",
    "device_show",
    "device_type_devices",
    "device_type_health_check",
    "device_type_health_check_set",
    "device_type_show",
    "device_type_template",
    "device_type_template_set",
    "device_type_update",
    "device_types_list",
    "device_update",
    "devices_list",
    "documentation_fetch",
    "documentation_list",
    "job_cancel",
    "job_config",
    "job_definition",
    "job_find_errors",
    "job_logs",
    "job_metadata",
    "job_resubmit",
    "job_results",
    "job_show",
    "job_submit",
    "job_suites",
    "job_validate",
    "jobs_list",
    "jobs_queue",
    "jobs_stats",
    "system_info",
    "tag_show",
    "tags_list",
    "worker_config",
    "worker_show",
    "worker_update",
    "workers_list",
]


def server_class():
    """Return the MCPServer class, skipping the test without the mcp module."""
    pytest.importorskip("mcp")
    from mcp.server.mcpserver import MCPServer

    return MCPServer


def tool_error():
    from mcp.server.mcpserver.exceptions import ToolError

    return ToolError


@pytest.fixture
def server(setup, monkeypatch):
    """Start 'lavacli mcp', catch the server instead of serving requests."""
    cls = server_class()
    started = {}

    def fake_run(self, transport="stdio", **kwargs):
        started["server"] = self
        started["transport"] = transport
        started["kwargs"] = kwargs

    monkeypatch.setattr(cls, "run", fake_run)

    def start(data, argv=None):
        monkeypatch.setattr(sys, "argv", argv or ["lavacli", "mcp"])
        monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", data)
        assert main() == 0  # nosec
        return started

    return start


def call(server, tool, /, **arguments):
    """Call one tool and return the text it answered, error included."""
    try:
        result = asyncio.run(server.call_tool(tool, arguments))
    except tool_error() as exc:
        return str(exc)
    return "".join(block.text for block in result.content if block.type == "text")


def version(value="2025.01"):
    return {"request": "system.version", "args": (), "ret": value}


def logs_count(value, job_id="1234"):
    return {"request": "scheduler.jobs.logs_count", "args": (job_id,), "ret": value}


def test_load_yaml_from_several_threads():
    texts = [
        "".join(f"- {{job: {job}, line: {line}}}\n" for line in range(100))
        for job in range(8)
    ]
    with ThreadPoolExecutor(8) as executor:
        loaded = list(executor.map(mcp_command.load_yaml, texts * 10))
    expected = [[{"job": job, "line": line} for line in range(100)] for job in range(8)]
    assert loaded == expected * 10  # nosec


def test_mcp_tools(server):
    started = server([version()])
    tools = asyncio.run(started["server"].list_tools())
    assert sorted(tool.name for tool in tools) == TOOLS  # nosec
    assert started["transport"] == "stdio"  # nosec
    assert started["kwargs"] == {}  # nosec


def test_mcp_streamable_http(server):
    started = server(
        [version()],
        ["lavacli", "mcp", "--transport", "streamable-http", "--port", "8080"],
    )
    assert started["transport"] == "streamable-http"  # nosec
    assert started["kwargs"] == {  # nosec
        "host": "127.0.0.1",
        "port": 8080,
        "streamable_http_path": "/",
    }


def test_mcp_devices_list(server):
    devices = [
        {
            "hostname": "qemu-01",
            "type": "qemu",
            "state": "Idle",
            "health": "Good",
            "current_job": None,
        }
    ]
    started = server(
        [
            version(),
            {"request": "scheduler.devices.list", "args": (False,), "ret": devices},
            {"request": "scheduler.devices.list", "args": (True,), "ret": devices},
        ]
    )
    assert json.loads(call(started["server"], "devices_list")) == devices[0]  # nosec
    call(started["server"], "devices_list", all_devices=True)


def test_mcp_job_show(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.jobs.show",
                "args": ("1234",),
                "ret": {
                    "id": 1234,
                    "state": "Finished",
                    "health": "Complete",
                    "submit_time": xmlrpc.client.DateTime("20260101T10:00:00"),
                },
            },
        ]
    )
    job = json.loads(call(started["server"], "job_show", job_id="1234"))
    # The XML-RPC dates are not JSON serializable.
    assert job["submit_time"] == "20260101T10:00:00"  # nosec


def test_mcp_jobs_list_invalid_state(server):
    started = server([version()])
    assert "invalid state 'BOGUS'" in call(  # nosec
        started["server"], "jobs_list", state="BOGUS"
    )


def job_entry(job_id, device, health="Complete", error_type=None, **kwargs):
    entry = {
        "id": job_id,
        "actual_device": device,
        "device_type": "qemu",
        "submitter": "lava-health",
        "health": health,
        "error_type": error_type,
        "error_msg": "failed" if error_type else None,
    }
    entry.update(kwargs)
    return entry


def decode_all(answer):
    """Decode the JSON objects of a list answer, one text block each."""
    decoder = json.JSONDecoder()
    objects, index = [], 0
    while index < len(answer):
        obj, index = decoder.raw_decode(answer, index)
        objects.append(obj)
    return objects


def test_mcp_jobs_list(server):
    started = server(
        [
            version(),
            {
                # The verbose answer is always requested: it carries the device
                "request": "scheduler.jobs.list",
                "args": (None, "INCOMPLETE", 0, 25, 0, True),
                "ret": [job_entry(1, "qemu-01", "Incomplete", "Test")],
            },
            {
                "request": "scheduler.jobs.list",
                "args": (None, "INCOMPLETE", 0, 25, 0, True),
                "ret": [job_entry(1, "qemu-01", "Incomplete", "Test")],
            },
        ]
    )
    job = json.loads(call(started["server"], "jobs_list", health="INCOMPLETE"))
    assert job["actual_device"] == "qemu-01"  # nosec
    assert "error_type" not in job and "error_msg" not in job  # nosec
    job = json.loads(
        call(started["server"], "jobs_list", health="INCOMPLETE", verbose=True)
    )
    assert job["error_type"] == "Test"  # nosec


def test_mcp_jobs_list_filters(server):
    def page(start, ret):
        return {
            "request": "scheduler.jobs.list",
            "args": ("FINISHED", None, start, 100, 60, True),
            "ret": ret,
        }

    started = server(
        [
            version(),
            page(
                0,
                [
                    job_entry(6, "qemu-01", "Incomplete", "Infrastructure"),
                    job_entry(5, "qemu-02", "Incomplete", "Infrastructure"),
                    job_entry(4, "qemu-01", submitter="ci"),
                ],
            ),
            page(
                3,
                [
                    job_entry(3, "qemu-01", "Incomplete", "Infrastructure"),
                    job_entry(2, "qemu-01", "Incomplete", "Test"),
                ],
            ),
            page(5, []),
        ]
    )
    jobs = decode_all(
        call(
            started["server"],
            "jobs_list",
            state="FINISHED",
            since=60,
            device="qemu-01",
            submitter="lava-health",
            error_type="Infrastructure",
            start=1,
        )
    )
    # Job 6 is skipped by start=1, the others do not match every filter
    assert [job["id"] for job in jobs] == [3]  # nosec


def test_mcp_jobs_list_filters_limit(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.jobs.list",
                "args": (None, None, 0, 100, 60, True),
                "ret": [job_entry(i, "qemu-01") for i in range(3, 0, -1)],
            },
        ]
    )
    # The search stops as soon as 'limit' jobs matched
    jobs = decode_all(
        call(started["server"], "jobs_list", since=60, device="qemu-01", limit=2)
    )
    assert [job["id"] for job in jobs] == [3, 2]  # nosec


def test_mcp_jobs_list_filters_scan_limit(server, monkeypatch):
    monkeypatch.setattr(mcp_command, "JOBS_SCAN_LIMIT", 2)
    started = server(
        [
            version(),
            {
                "request": "scheduler.jobs.list",
                "args": (None, None, 0, 100, 60, True),
                "ret": [job_entry(2, "qemu-02"), job_entry(1, "qemu-01")],
            },
        ]
    )
    jobs = decode_all(call(started["server"], "jobs_list", since=60, device="qemu-01"))
    assert jobs[0]["id"] == 1  # nosec
    assert jobs[-1] == {"scan_limit_reached": True, "scanned": 2}  # nosec


def test_mcp_jobs_list_filters_without_since(server):
    started = server([version()])
    assert "'since' is required" in call(  # nosec
        started["server"], "jobs_list", device="qemu-01"
    )


def worker_show(devices, name="worker-01"):
    return {
        "request": "scheduler.workers.show",
        "args": (name,),
        "ret": {"hostname": name, "devices": devices},
    }


def test_mcp_jobs_list_worker(server):
    started = server(
        [
            version(),
            worker_show(["qemu-01", "qemu-03"]),
            {
                "request": "scheduler.jobs.list",
                "args": (None, None, 0, 100, 60, True),
                "ret": [
                    job_entry(3, "qemu-03"),
                    job_entry(2, "qemu-02"),
                    job_entry(1, "qemu-01", device_type="juno"),
                ],
            },
            {
                "request": "scheduler.jobs.list",
                "args": (None, None, 3, 100, 60, True),
                "ret": [],
            },
        ]
    )
    jobs = decode_all(
        call(
            started["server"],
            "jobs_list",
            since=60,
            worker="worker-01",
            device_type="qemu",
        )
    )
    # qemu-02 is on another worker, job 1 is not a qemu job
    assert [job["id"] for job in jobs] == [3]  # nosec


def test_mcp_jobs_list_unknown_worker(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.workers.show",
                "args": ("worker-99",),
                "ret": {"fault_code": 404},
            },
        ]
    )
    assert "fault string" in call(  # nosec
        started["server"], "jobs_list", since=60, worker="worker-99"
    )


def test_mcp_jobs_stats_worker(server):
    started = server(
        [
            version(),
            worker_show(["qemu-01"]),
            {
                "request": "scheduler.jobs.list",
                "args": ("FINISHED", None, 0, 100, 1440, True),
                "ret": [job_entry(2, "qemu-02"), job_entry(1, "qemu-01")],
            },
            {
                "request": "scheduler.jobs.list",
                "args": ("FINISHED", None, 2, 100, 1440, True),
                "ret": [],
            },
        ]
    )
    stats = json.loads(call(started["server"], "jobs_stats", worker="worker-01"))
    assert stats["device"] == "qemu-01"  # nosec
    assert stats["total"] == 1  # nosec


def test_mcp_jobs_stats(server):
    def job(device, health, error_type=None, device_type="qemu"):
        return {
            "actual_device": device,
            "device_type": device_type,
            "health": health,
            "error_type": error_type,
        }

    def jobs_list(start, ret):
        return {
            "request": "scheduler.jobs.list",
            "args": ("FINISHED", None, start, 100, 60, True),
            "ret": ret,
        }

    started = server(
        [
            version(),
            jobs_list(
                0,
                [
                    job("qemu-01", "Complete"),
                    job("qemu-01", "Incomplete", "Infrastructure"),
                    job("qemu-02", "Complete"),
                    # Canceled before being scheduled: no device
                    job(None, "Canceled"),
                ],
            ),
            jobs_list(
                4,
                [
                    job("qemu-01", "Canceled"),
                    job("juno-01", "Incomplete", "Test", "juno"),
                ],
            ),
            jobs_list(6, []),
        ]
    )
    stats = decode_all(call(started["server"], "jobs_stats", since=60))
    assert [e["device"] for e in stats] == ["juno-01", "qemu-01", "qemu-02"]  # nosec
    assert stats[1] == {  # nosec
        "device": "qemu-01",
        "device_type": "qemu",
        "total": 3,
        "complete": 1,
        "incomplete": 1,
        "canceled": 1,
        "error_types": {"Infrastructure": 1},
        "failure_rate": 0.5,
    }
    assert stats[2]["failure_rate"] == 0.0  # nosec


def test_mcp_jobs_stats_device_type(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.jobs.list",
                "args": ("FINISHED", None, 0, 100, 1440, True),
                "ret": [
                    {
                        "actual_device": "qemu-01",
                        "device_type": "qemu",
                        "health": "Complete",
                    },
                    {
                        "actual_device": "juno-01",
                        "device_type": "juno",
                        "health": "Complete",
                    },
                ],
            },
            {
                "request": "scheduler.jobs.list",
                "args": ("FINISHED", None, 2, 100, 1440, True),
                "ret": [],
            },
        ]
    )
    answer = json.loads(call(started["server"], "jobs_stats", device_type="juno"))
    assert answer["device"] == "juno-01"  # nosec
    assert "positive number" in call(started["server"], "jobs_stats", since=0)  # nosec


def test_mcp_job_logs(server):
    logs = '- {"dt": "2026-01-01T10:00:00", "lvl": "target", "msg": "booting"}\n'
    started = server(
        [
            version("2026.10"),
            logs_count(1),
            {
                "request": "scheduler.jobs.logs",
                "args": ("1234", 0, 100),
                "ret": [False, xmlrpc.client.Binary(logs.encode("utf-8"))],
            },
        ]
    )
    answer = json.loads(call(started["server"], "job_logs", job_id="1234"))
    assert answer["finished"] is False  # nosec
    assert answer["total"] == 1  # nosec
    assert answer["count"] == 1  # nosec
    assert answer["logs"][0]["msg"] == "booting"  # nosec


def test_mcp_job_logs_until_the_end(server):
    logs = '- {"dt": "2026-01-01T10:00:00", "lvl": "target", "msg": "login:"}\n'
    started = server(
        [
            version(),
            {
                # limit=0: no end line, the server returns the rest of the log.
                "request": "scheduler.jobs.logs",
                "args": ("1234", 42, None),
                "ret": [True, xmlrpc.client.Binary(logs.encode("utf-8"))],
            },
        ]
    )
    answer = json.loads(
        call(started["server"], "job_logs", job_id="1234", start=42, limit=0)
    )
    assert answer["finished"] is True  # nosec
    assert answer["start"] == 42  # nosec
    assert answer["count"] == 1  # nosec


def test_mcp_job_logs_from_the_end(server):
    logs = '- {"dt": "2026-01-01T10:00:00", "lvl": "error", "msg": "failed"}\n'
    started = server(
        [
            version("2026.10"),
            logs_count(1500),
            {
                # The last 100 lines
                "request": "scheduler.jobs.logs",
                "args": ("1234", 1400, 1500),
                "ret": [True, xmlrpc.client.Binary(logs.encode("utf-8"))],
            },
            logs_count(1500),
            {
                # More lines asked than the log has: from the first line
                "request": "scheduler.jobs.logs",
                "args": ("1234", 0, None),
                "ret": [True, xmlrpc.client.Binary(logs.encode("utf-8"))],
            },
        ]
    )
    answer = json.loads(call(started["server"], "job_logs", job_id="1234", start=-100))
    assert answer["total"] == 1500  # nosec
    assert answer["start"] == 1400  # nosec
    answer = json.loads(
        call(started["server"], "job_logs", job_id="1234", start=-5000, limit=0)
    )
    assert answer["start"] == 0  # nosec


def test_mcp_job_logs_before_2026_10(server):
    logs = '- {"dt": "2026-01-01T10:00:00", "lvl": "target", "msg": "booting"}\n'
    started = server(
        [
            # Development builds of 2026.09 are too old as well
            version("2026.09.dev0130"),
            # scheduler.jobs.logs_count is never called
            {
                "request": "scheduler.jobs.logs",
                "args": ("1234", 0, 100),
                "ret": [True, xmlrpc.client.Binary(logs.encode("utf-8"))],
            },
        ]
    )
    answer = json.loads(call(started["server"], "job_logs", job_id="1234"))
    assert "total" not in answer  # nosec
    assert answer["count"] == 1  # nosec


def test_mcp_job_logs_from_the_end_before_2026_10(server):
    logs = "".join(
        f'- {{"dt": "2026-01-01T10:00:00", "lvl": "target", "msg": "line {i}"}}\n'
        for i in range(5)
    )
    full_log = {
        # Without the number of lines, the whole log is downloaded
        "request": "scheduler.jobs.logs",
        "args": ("1234", 0, None),
        "ret": [True, xmlrpc.client.Binary(logs.encode("utf-8"))],
    }
    started = server([version("2026.09"), full_log, full_log, full_log])
    answer = json.loads(call(started["server"], "job_logs", job_id="1234", start=-2))
    assert answer["total"] == 5  # nosec
    assert answer["start"] == 3  # nosec
    assert [line["msg"] for line in answer["logs"]] == ["line 3", "line 4"]  # nosec
    answer = json.loads(
        call(started["server"], "job_logs", job_id="1234", start=-4, limit=1)
    )
    assert answer["start"] == 1  # nosec
    assert [line["msg"] for line in answer["logs"]] == ["line 1"]  # nosec
    answer = json.loads(
        call(started["server"], "job_logs", job_id="1234", start=-5000, limit=0)
    )
    assert answer["start"] == 0  # nosec
    assert answer["count"] == 5  # nosec


def test_mcp_job_logs_unknown_job(server):
    started = server(
        [
            version("2026.10"),
            {
                "request": "scheduler.jobs.logs_count",
                "args": ("1234",),
                "ret": {"fault_code": 404},
            },
        ]
    )
    assert "fault string" in call(started["server"], "job_logs", job_id="1234")  # nosec


def test_mcp_workers_list_before_2023_03(server):
    started = server(
        [
            version("2023.02"),
            {"request": "scheduler.workers.list", "args": (), "ret": ["worker-01"]},
        ]
    )
    assert "worker-01" in call(started["server"], "workers_list")  # nosec


def test_mcp_workers_list(server):
    started = server(
        [
            version("2023.03"),
            {
                "request": "scheduler.workers.list",
                "args": (False,),
                "ret": ["worker-01"],
            },
        ]
    )
    assert "worker-01" in call(started["server"], "workers_list")  # nosec


def test_mcp_worker_show_hides_token(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.workers.show",
                "args": ("worker-01",),
                "ret": {"hostname": "worker-01", "devices": [], "token": "s3cr3t"},
            },
        ]
    )
    worker = json.loads(call(started["server"], "worker_show", name="worker-01"))
    assert worker["hostname"] == "worker-01"  # nosec
    assert "token" not in worker  # nosec


def test_mcp_fault(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.workers.show",
                "args": ("nope",),
                "ret": {"fault_code": 404},
            },
        ]
    )
    # The XML-RPC error is reported to the client, not swallowed.
    assert "fault string" in call(
        started["server"], "worker_show", name="nope"
    )  # nosec


def client_call(server, tool, /, **arguments):
    """Call one tool through a client, as an LLM would."""
    from mcp import Client

    async def run():
        async with Client(server) as client:
            return await client.call_tool(tool, arguments)

    result = asyncio.run(run())
    return result.is_error, "".join(block.text for block in result.content)


def test_mcp_client_sees_the_connection_errors(server):
    error = xmlrpc.client.ProtocolError(
        "https://lava.example.com/RPC2", 500, "Connection refused", ""
    )
    started = server(
        [
            version(),
            {"request": "scheduler.workers.show", "args": ("w1",), "ret": error},
        ]
    )
    is_error, text = client_call(started["server"], "worker_show", name="w1")
    assert is_error  # nosec
    assert "Connection refused" in text  # nosec


def test_mcp_client_does_not_see_the_unexpected_errors(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.workers.show",
                "args": ("w1",),
                "ret": KeyError("private detail"),
            },
        ]
    )
    is_error, text = client_call(started["server"], "worker_show", name="w1")
    assert is_error  # nosec
    assert text == "Error executing tool worker_show"  # nosec


def test_mcp_documentation(server, monkeypatch):
    refs = []

    def pages(ref):
        refs.append(ref)
        return {"index": "Welcome to LAVA"}

    monkeypatch.setattr(docs, "pages", pages)
    monkeypatch.setattr(docs, "fetch", lambda page, ref: f"# {page}@{ref}\n")
    started = server([version("2026.07")])

    assert "Welcome to LAVA" in call(started["server"], "documentation_list")  # nosec
    # The documentation follows the release the instance runs.
    assert refs == ["2026.07"]  # nosec
    assert (
        call(started["server"], "documentation_fetch", page="index")
        == "# index@2026.07\n"
    )  # nosec


def test_mcp_documentation_development_build(server, monkeypatch):
    refs = []

    def pages(ref):
        refs.append(ref)
        return {"index": "Welcome to LAVA"}

    monkeypatch.setattr(docs, "pages", pages)
    started = server([version("2026.09.dev0130")])

    call(started["server"], "documentation_list")
    # A development build runs commits made after the 2026.09 tag.
    assert refs == ["master"]  # nosec


def test_mcp_instructions_point_to_debugging(server):
    started = server([version()])
    # Triaging a failure starts with the list of the common ones.
    assert (  # nosec
        "user/advanced-tutorials/debugging-job" in started["server"].instructions
    )


def test_mcp_documentation_error(server, monkeypatch):
    def fetch(page, ref):
        raise ValueError(f"no such documentation page: '{page}'")

    monkeypatch.setattr(docs, "fetch", fetch)
    started = server([version()])
    assert "no such documentation page" in call(  # nosec
        started["server"], "documentation_fetch", page="nope"
    )


def test_mcp_without_the_mcp_module(setup, monkeypatch, capsys):
    def create_server(options, instance, setup_error=None):
        raise ImportError("No module named 'mcp'")

    monkeypatch.setattr(mcp_command, "create_server", create_server)
    monkeypatch.setattr(sys, "argv", ["lavacli", "mcp"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [version()])

    assert main() == 1  # nosec
    assert "pip install lavacli[mcp]" in capsys.readouterr()[1]  # nosec


CASES = """
- {name: http-download, suite: lava, result: pass, measurement: '2.5', unit: seconds,
   metadata: {case: http-download, definition: lava, level: '1.2'}}
- {name: smoke-tests, suite: 0_smoke-tests, result: fail, measurement: '', unit: '',
   metadata: {case: smoke-tests, definition: 0_smoke-tests}}
"""

ONE_CASE = """
- {name: http-download, suite: lava, result: pass, measurement: '2.5', unit: seconds,
   metadata: {case: http-download, definition: lava, level: '1.2'}}
"""


def test_mcp_job_suites(server):
    suites = "- {name: lava, job: '1234', id: '1'}\n"
    started = server(
        [
            version(),
            {
                "request": "results.get_testjob_suites_list_yaml",
                "args": ("1234",),
                "ret": suites,
            },
        ]
    )
    answer = json.loads(call(started["server"], "job_suites", job_id="1234"))
    assert answer["name"] == "lava"  # nosec


def test_mcp_job_results(server):
    started = server(
        [
            version(),
            {
                "request": "results.get_testjob_results_yaml",
                "args": ("1234",),
                "ret": CASES,
            },
        ]
    )
    answer = json.loads(call(started["server"], "job_results", job_id="1234"))
    assert answer["total"] == 2  # nosec
    assert answer["count"] == 2  # nosec
    assert answer["results"][0]["name"] == "http-download"  # nosec
    assert answer["results"][0]["result"] == "pass"  # nosec
    # The bulky metadata is dropped unless it is asked for.
    assert "metadata" not in answer["results"][0]  # nosec


def test_mcp_job_results_paging(server):
    started = server(
        [
            version(),
            {
                "request": "results.get_testjob_results_yaml",
                "args": ("1234",),
                "ret": CASES,
            },
        ]
    )
    answer = json.loads(
        call(started["server"], "job_results", job_id="1234", start=1, limit=1)
    )
    assert answer["total"] == 2  # nosec
    assert answer["start"] == 1  # nosec
    assert [case["name"] for case in answer["results"]] == ["smoke-tests"]  # nosec


def test_mcp_job_results_one_suite(server):
    started = server(
        [
            version(),
            {
                "request": "results.get_testsuite_results_yaml",
                # The server does the paging: limit then offset.
                "args": ("1234", "lava", 100, 0),
                "ret": CASES,
            },
        ]
    )
    answer = json.loads(
        call(started["server"], "job_results", job_id="1234", suite="lava")
    )
    assert answer["count"] == 2  # nosec
    # The server only returned a page: the total is unknown.
    assert answer["total"] is None  # nosec
    assert answer["results"][1]["suite"] == "0_smoke-tests"  # nosec


def test_mcp_job_results_one_case(server):
    started = server(
        [
            version(),
            {
                "request": "results.get_testcase_results_yaml",
                "args": ("1234", "lava", "http-download"),
                "ret": ONE_CASE,
            },
        ]
    )
    answer = json.loads(
        call(
            started["server"],
            "job_results",
            job_id="1234",
            suite="lava",
            case="http-download",
            metadata=True,
        )
    )
    assert answer["count"] == 1  # nosec
    # The metadata is where a failure is explained.
    assert answer["results"][0]["metadata"]["level"] == "1.2"  # nosec


def test_mcp_job_results_case_without_suite(server):
    started = server([version()])
    assert "'suite' is required" in call(  # nosec
        started["server"], "job_results", job_id="1234", case="http-download"
    )


def test_mcp_job_metadata(server):
    started = server(
        [
            version(),
            {
                "request": "results.get_testjob_metadata",
                "args": ("1234",),
                "ret": {"source": "https://gitlab.com/lava/functional-tests.git"},
            },
        ]
    )
    answer = json.loads(call(started["server"], "job_metadata", job_id="1234"))
    assert answer["source"].endswith("functional-tests.git")  # nosec


def test_mcp_instructions_hide_the_token(server):
    started = server(
        [version()],
        [
            "lavacli",
            "--uri",
            "https://someone:s3cr3t-token@lava.example.com/RPC2",
            "mcp",
        ],
    )
    instructions = started["server"].instructions
    # The uri carries the credentials, only the hostname may reach the LLM.
    assert "lava.example.com" in instructions  # nosec
    assert "s3cr3t-token" not in instructions  # nosec
    assert "someone" not in instructions  # nosec


def test_mcp_device_type_template(server):
    template = "{% extends 'base-uboot.jinja2' %}\n"
    started = server(
        [
            version(),
            {
                "request": "scheduler.device_types.get_template",
                "args": ("qemu",),
                "ret": xmlrpc.client.Binary(template.encode("utf-8")),
            },
        ]
    )
    assert (
        call(started["server"], "device_type_template", name="qemu") == template
    )  # nosec


def test_mcp_device_type_health_check(server):
    health_check = "job_name: qemu health check\n"
    started = server(
        [
            version(),
            {
                "request": "scheduler.device_types.get_health_check",
                "args": ("qemu",),
                "ret": xmlrpc.client.Binary(health_check.encode("utf-8")),
            },
        ]
    )
    assert (  # nosec
        call(started["server"], "device_type_health_check", name="qemu") == health_check
    )


def test_mcp_device_type_without_health_check(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.device_types.get_health_check",
                "args": ("qemu",),
                "ret": {"fault_code": 404},
            },
        ]
    )
    assert "fault string" in call(  # nosec
        started["server"], "device_type_health_check", name="qemu"
    )


def test_mcp_job_submit(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.jobs.submit",
                "args": ("job: definition",),
                "ret": 1234,
            },
        ]
    )
    answer = json.loads(
        call(started["server"], "job_submit", definition="job: definition")
    )
    assert answer["job_ids"] == ["1234"]  # nosec


def test_mcp_job_submit_multinode(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.jobs.submit",
                "args": ("job: definition",),
                "ret": ["1234.0", "1234.1"],
            },
        ]
    )
    answer = json.loads(
        call(started["server"], "job_submit", definition="job: definition")
    )
    assert answer["job_ids"] == ["1234.0", "1234.1"]  # nosec


def test_mcp_job_cancel(server):
    started = server(
        [
            version(),
            {"request": "scheduler.jobs.cancel", "args": ("1234",), "ret": True},
        ]
    )
    assert "job 1234 canceled" in call(  # nosec
        started["server"], "job_cancel", job_id="1234"
    )


def test_mcp_job_cancel_error(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.jobs.cancel",
                "args": ("1234",),
                "ret": {"fault_code": 403},
            },
        ]
    )
    assert "fault string" in call(  # nosec
        started["server"], "job_cancel", job_id="1234"
    )


def test_mcp_device_type_template_set(server):
    template = "{% extends 'base.jinja2' %}\n"
    started = server(
        [
            version(),
            {
                "request": "scheduler.device_types.set_template",
                "args": ("qemu", template),
                "ret": True,
            },
        ]
    )
    assert "updated" in call(  # nosec
        started["server"], "device_type_template_set", name="qemu", template=template
    )


def test_mcp_job_config(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.jobs.configuration",
                "args": ("1234",),
                "ret": [
                    xmlrpc.client.Binary(b"job_name: test\n"),
                    xmlrpc.client.Binary(b"device_info: []\n"),
                    None,
                    xmlrpc.client.Binary(b"overrides: {}\n"),
                    None,
                ],
            },
        ]
    )
    answer = json.loads(call(started["server"], "job_config", job_id="1234"))
    assert answer == {  # nosec
        "definition": "job_name: test\n",
        "device": "device_info: []\n",
        "dispatcher": None,
        "env": "overrides: {}\n",
        "env_dut": None,
    }


def test_mcp_job_find_errors(server):
    logs = """- {"dt": "2026-01-01T00:00:00", "lvl": "info", "msg": "start"}
- {"dt": "2026-01-01T00:00:01", "lvl": "error", "msg": "error 1"}
- {"dt": "2026-01-01T00:00:02", "lvl": "target", "msg": "kernel panic"}
- {"dt": "2026-01-01T00:00:03", "lvl": "exception", "msg": "error 2"}
- {"dt": "2026-01-01T00:00:04", "lvl": "error", "msg": "error 3"}
"""
    full_log = {
        "request": "scheduler.jobs.logs",
        "args": ("1234", 0, None),
        "ret": [True, xmlrpc.client.Binary(logs.encode("utf-8"))],
    }
    started = server([version(), full_log, full_log])
    answer = json.loads(call(started["server"], "job_find_errors", job_id="1234"))
    assert answer["total"] == 5  # nosec
    assert answer["count"] == 3  # nosec
    assert [(e["line"], e["msg"]) for e in answer["errors"]] == [  # nosec
        (1, "error 1"),
        (3, "error 2"),
        (4, "error 3"),
    ]
    # Only the last errors
    answer = json.loads(
        call(started["server"], "job_find_errors", job_id="1234", limit=2)
    )
    assert answer["count"] == 3  # nosec
    assert [e["msg"] for e in answer["errors"]] == ["error 2", "error 3"]  # nosec
    assert "positive" in call(  # nosec
        started["server"], "job_find_errors", job_id="1234", limit=-1
    )


def test_mcp_job_validate(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.jobs.validate",
                "args": ("job_name: test\n", False),
                "ret": {},
            },
            {
                "request": "scheduler.jobs.validate",
                "args": ("job_name: 1\n", True),
                "ret": {"path": "job_name", "msg": "expected str"},
            },
        ]
    )
    answer = json.loads(
        call(started["server"], "job_validate", definition="job_name: test\n")
    )
    assert answer == {"valid": True}  # nosec
    answer = json.loads(
        call(
            started["server"],
            "job_validate",
            definition="job_name: 1\n",
            strict=True,
        )
    )
    assert answer == {  # nosec
        "valid": False,
        "path": "job_name",
        "msg": "expected str",
    }


def test_mcp_device_type_health_check_set(server):
    definition = "job_name: health-check\n"
    started = server(
        [
            version(),
            {
                "request": "scheduler.device_types.set_health_check",
                "args": ("qemu", definition),
                "ret": None,
            },
            {
                "request": "scheduler.device_types.set_health_check",
                "args": ("qemu", ""),
                "ret": None,
            },
        ]
    )
    assert "updated" in call(  # nosec
        started["server"],
        "device_type_health_check_set",
        name="qemu",
        definition=definition,
    )
    assert "removed" in call(  # nosec
        started["server"], "device_type_health_check_set", name="qemu", definition=""
    )


@pytest.mark.parametrize(
    "server_version,args",
    [
        ("2022.01", ("qemu-01", None, None, None, None, "MAINTENANCE", None)),
        ("2025.01", ("qemu-01", None, None, None, None, "MAINTENANCE", None, None)),
        (
            "2025.12",
            ("qemu-01", None, None, None, None, "MAINTENANCE", None, None, "broken"),
        ),
    ],
)
def test_mcp_device_update_health(server, server_version, args):
    started = server(
        [
            version(server_version),
            {"request": "scheduler.devices.update", "args": args, "ret": None},
            {
                "request": "scheduler.devices.show",
                "args": ("qemu-01",),
                "ret": {"hostname": "qemu-01", "current_job": 1234},
            },
        ]
    )
    answer = json.loads(
        call(
            started["server"],
            "device_update",
            name="qemu-01",
            health="MAINTENANCE",
            reason="broken",
        )
    )
    assert answer == {"device": "qemu-01", "current_job": 1234}  # nosec


def test_mcp_device_update_properties(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.devices.update",
                "args": (
                    "qemu-01",
                    "worker-02",
                    None,
                    "lab",
                    True,
                    None,
                    "desc",
                    "kvm",
                ),
                "ret": None,
            },
        ]
    )
    answer = call(
        started["server"],
        "device_update",
        name="qemu-01",
        worker="worker-02",
        group="lab",
        public=True,
        description="desc",
        device_type="kvm",
    )
    # The running job is only looked for when the device stops taking jobs
    assert json.loads(answer) == {"device": "qemu-01"}  # nosec


def test_mcp_device_update_invalid(server):
    started = server([version()])
    assert "invalid health 'ACTIVE'" in call(  # nosec
        started["server"], "device_update", name="qemu-01", health="ACTIVE"
    )
    assert "exclusive" in call(  # nosec
        started["server"], "device_update", name="qemu-01", user="me", group="lab"
    )


@pytest.mark.parametrize(
    "server_version,args",
    [
        ("2019.12", ("worker-01", "desc", "MAINTENANCE")),
        ("2025.01", ("worker-01", "desc", "MAINTENANCE", 2)),
    ],
)
def test_mcp_worker_update(server, server_version, args):
    started = server(
        [
            version(server_version),
            {"request": "scheduler.workers.update", "args": args, "ret": None},
            {
                "request": "scheduler.workers.show",
                "args": ("worker-01",),
                "ret": {"hostname": "worker-01", "devices": ["qemu-01", "qemu-02"]},
            },
            {
                "request": "scheduler.devices.list",
                "args": (),
                "ret": [
                    {"hostname": "qemu-01", "current_job": 1234},
                    {"hostname": "qemu-02", "current_job": None},
                    {"hostname": "qemu-03", "current_job": 5678},
                ],
            },
        ]
    )
    answer = json.loads(
        call(
            started["server"],
            "worker_update",
            name="worker-01",
            health="MAINTENANCE",
            description="desc",
            job_limit=2,
        )
    )
    assert answer == {  # nosec
        "worker": "worker-01",
        "running_jobs": {"qemu-01": 1234},
    }


def test_mcp_worker_update_active(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.workers.update",
                "args": ("worker-01", None, "ACTIVE", None),
                "ret": None,
            },
        ]
    )
    answer = call(started["server"], "worker_update", name="worker-01", health="ACTIVE")
    assert json.loads(answer) == {"worker": "worker-01"}  # nosec


def test_mcp_worker_update_invalid(server):
    started = server([version()])
    assert "invalid health 'GOOD'" in call(  # nosec
        started["server"], "worker_update", name="worker-01", health="GOOD"
    )
    assert "positive" in call(  # nosec
        started["server"], "worker_update", name="worker-01", job_limit=-1
    )


def test_mcp_device_dictionary_set(server):
    config = "{% extends 'qemu.jinja2' %}\n"
    started = server(
        [
            version(),
            {
                "request": "scheduler.devices.set_dictionary",
                "args": ("qemu-01", config),
                "ret": True,
            },
        ]
    )
    assert "updated" in call(  # nosec
        started["server"], "device_dictionary_set", name="qemu-01", config=config
    )


def test_mcp_device_dictionary_set_refused(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.devices.set_dictionary",
                "args": ("qemu-01", "broken"),
                # The server answers False instead of raising.
                "ret": False,
            },
        ]
    )
    assert "unable to set the dictionary" in call(  # nosec
        started["server"], "device_dictionary_set", name="qemu-01", config="broken"
    )


@pytest.mark.parametrize(
    "ret,job_ids", [(5678, ["5678"]), (["5678.0", "5678.1"], ["5678.0", "5678.1"])]
)
def test_mcp_job_resubmit(server, ret, job_ids):
    started = server(
        [
            version(),
            {"request": "scheduler.jobs.resubmit", "args": ("1234",), "ret": ret},
        ]
    )
    answer = call(started["server"], "job_resubmit", job_id="1234")
    assert json.loads(answer) == {"job_ids": job_ids}  # nosec


def test_mcp_device_type_update(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.device_types.update",
                "args": ("qemu", None, False, None, 24, "hours", None),
                "ret": None,
            },
        ]
    )
    assert "updated" in call(  # nosec
        started["server"],
        "device_type_update",
        name="qemu",
        display=False,
        health_frequency=24,
        health_denominator="hours",
    )


def test_mcp_device_type_update_invalid(server):
    started = server([version()])
    assert "invalid health_denominator 'days'" in call(  # nosec
        started["server"], "device_type_update", name="qemu", health_denominator="days"
    )
    assert "positive" in call(  # nosec
        started["server"], "device_type_update", name="qemu", health_frequency=0
    )


def test_mcp_worker_config(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.workers.get_config",
                "args": ("worker-01",),
                "ret": xmlrpc.client.Binary(b"dispatcher_ip: 10.0.0.1\n"),
            },
            {
                "request": "scheduler.workers.get_env",
                "args": ("worker-01",),
                "ret": "overrides: {}\n",
            },
            {
                "request": "scheduler.workers.get_env_dut",
                "args": ("worker-01",),
                "ret": {"fault_code": 404},
            },
            {
                "request": "scheduler.workers.show",
                "args": ("worker-01",),
                "ret": {"hostname": "worker-01"},
            },
        ]
    )
    answer = json.loads(call(started["server"], "worker_config", name="worker-01"))
    assert answer == {  # nosec
        "dispatcher": "dispatcher_ip: 10.0.0.1\n",
        "env": "overrides: {}\n",
        "env_dut": None,
    }


def test_mcp_worker_config_unknown_worker(server):
    started = server(
        [version()]
        + [
            {
                "request": f"scheduler.workers.{getter}",
                "args": ("nope",),
                "ret": {"fault_code": 404},
            }
            for getter in ("get_config", "get_env", "get_env_dut")
        ]
        + [
            {
                "request": "scheduler.workers.show",
                "args": ("nope",),
                "ret": {"fault_code": 404},
            }
        ]
    )
    # Reported as an error, not as a worker without any file.
    assert "fault string" in call(
        started["server"], "worker_config", name="nope"
    )  # nosec


def test_mcp_worker_config_error(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.workers.get_config",
                "args": ("worker-01",),
                "ret": {"fault_code": 403},
            },
        ]
    )
    assert "fault string" in call(  # nosec
        started["server"], "worker_config", name="worker-01"
    )


def test_mcp_tags(server):
    started = server(
        [
            version(),
            {
                "request": "scheduler.tags.list",
                "args": (),
                "ret": [{"name": "usb", "description": "USB stick"}],
            },
            {
                "request": "scheduler.tags.show",
                "args": ("usb",),
                "ret": {
                    "name": "usb",
                    "description": "USB stick",
                    "devices": ["qemu-01"],
                },
            },
        ]
    )
    # A one-item list is answered as that item, like devices_list.
    assert json.loads(call(started["server"], "tags_list")) == {  # nosec
        "name": "usb",
        "description": "USB stick",
    }
    assert json.loads(call(started["server"], "tag_show", name="usb")) == {  # nosec
        "name": "usb",
        "description": "USB stick",
        "devices": ["qemu-01"],
    }


@pytest.mark.parametrize("user", ["admin", None])
def test_mcp_system_info(server, user):
    started = server(
        [
            version("2026.10"),
            {"request": "system.whoami", "args": (), "ret": user},
        ]
    )
    assert json.loads(call(started["server"], "system_info")) == {  # nosec
        "instance": "lava.example.com",
        "version": "2026.10",
        "user": user,
    }


WRITE_TOOLS = [
    "device_dictionary_set",
    "device_type_health_check_set",
    "device_type_template_set",
    "device_type_update",
    "device_update",
    "job_cancel",
    "job_resubmit",
    "job_submit",
    "worker_update",
]


def test_mcp_tools_annotations(server):
    """Only the tools changing the instance are flagged as such."""
    started = server([version()])
    tools = asyncio.run(started["server"].list_tools())
    for tool in tools:
        read_only = tool.name not in WRITE_TOOLS
        assert tool.annotations.read_only_hint is read_only  # nosec
        assert tool.annotations.destructive_hint is not read_only  # nosec
        assert tool.title  # nosec
        assert tool.annotations.title == tool.title  # nosec


PROMPTS = ["device_dictionaries_review", "devices_status"]


def prompt(server, name, /, **arguments):
    """Render one prompt and return its text."""
    result = asyncio.run(server.get_prompt(name, arguments))
    return "".join(message.content.text for message in result.messages)


def test_mcp_prompts(server):
    started = server([version()])
    prompts = asyncio.run(started["server"].list_prompts())
    assert sorted(p.name for p in prompts) == PROMPTS  # nosec
    for p in prompts:
        # Every argument is optional: the prompts work on the whole instance.
        assert not any(arg.required for arg in p.arguments)  # nosec


@pytest.mark.parametrize("name", PROMPTS)
def test_mcp_prompt_tools(server, name):
    """The prompts only call tools that exist."""
    started = server([version()])
    for arguments in ({}, {"device_type": "juno", "worker": "w4"}):
        text = prompt(started["server"], name, **arguments)
        called = set(re.findall(r"\b([a-z_]+)\(", text))
        assert called  # nosec
        assert called <= set(TOOLS), called - set(TOOLS)  # nosec


def test_mcp_prompt_devices_status(server):
    started = server([version()])
    text = prompt(started["server"], "devices_status")
    assert "last 24 hours" in text  # nosec
    assert "jobs_stats(since=1440)" in text  # nosec
    assert "jobs_list(health='INCOMPLETE', since=1440, verbose=True)" in text  # nosec
    assert "device-type '" not in text  # nosec
    assert "job_find_errors" in text  # nosec
    assert "job_config" in text  # nosec
    assert "device_update(health='MAINTENANCE'" in text  # nosec

    text = prompt(
        started["server"], "devices_status", hours="48", device_type="juno", worker="w4"
    )
    assert "last 48 hours" in text  # nosec
    assert "of the device-type 'juno' attached to the worker 'w4'" in text  # nosec
    assert "jobs_stats(since=2880, device_type='juno', worker='w4')" in text  # nosec


def test_mcp_prompt_device_dictionaries_review(server):
    started = server([version()])
    text = prompt(started["server"], "device_dictionaries_review")
    assert "devices_list()" in text  # nosec
    assert "device_dictionary(render=False)" in text  # nosec
    assert "job_config" in text  # nosec

    text = prompt(
        started["server"], "device_dictionaries_review", device_type="juno", worker="w4"
    )
    assert "device_type_devices(name='juno')" in text  # nosec
    assert "worker_show(name='w4')" in text  # nosec


def test_mcp_missing_config(server, monkeypatch, tmp_path):
    """Without configuration, the server starts and its tools report why."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "empty"))
    started = server([])
    message = (
        f"Configuration file '{tmp_path / 'empty' / 'lavacli.yaml'}' not found. "
        "Create it or pass the server URI with --uri."
    )
    assert message in started["server"].instructions  # nosec
    assert call(started["server"], "devices_list") == (  # nosec
        f"Error executing tool devices_list: {message}"
    )
    assert call(started["server"], "job_show", job_id="1") == (  # nosec
        f"Error executing tool job_show: {message}"
    )


def test_mcp_unknown_identity(server):
    started = server([], ["lavacli", "--identity", "missing", "mcp"])
    assert "Unknown identity 'missing'" in started["server"].instructions  # nosec
    assert call(started["server"], "workers_list") == (  # nosec
        "Error executing tool workers_list: Unknown identity 'missing'"
    )


def test_mcp_setup_error_keeps_documentation(server, monkeypatch, tmp_path):
    """The documentation tools do not need the instance."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "empty"))
    monkeypatch.setattr(docs, "pages", lambda ref: {"index": "LAVA"})
    started = server([])
    assert "LAVA" in call(started["server"], "documentation_list")  # nosec
