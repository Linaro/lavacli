# -*- coding: utf-8 -*-
# vim: set ts=4

# Copyright 2018 Rémi Duraffort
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

import json
import sys
import time
import xmlrpc.client
import yaml

from lavacli import main


def test_jobs_cancel(setup, monkeypatch, capsys):
    version = "2018.4"
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "cancel", "1234"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.cancel",
                                                             "args": ("1234", ),
                                                             "ret": None}])
    assert main() == 0
    assert capsys.readouterr().out == ""


def test_jobs_config(setup, monkeypatch, capsys, tmpdir):
    version = "2018.4"
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "config", "1234", "--dest", str(tmpdir)])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.configuration",
                                                             "args": ("1234", ),
                                                             "ret": ["definition", "device", "dispatcher", "env", "env.dut"]}])
    assert main() == 0
    assert capsys.readouterr().out == ""
    with open(str(tmpdir / "definition.yaml")) as f_in:
        assert f_in.read() == "definition"
    with open(str(tmpdir / "device.yaml")) as f_in:
        assert f_in.read() == "device"
    with open(str(tmpdir / "dispatcher.yaml")) as f_in:
        assert f_in.read() == "dispatcher"
    with open(str(tmpdir / "env.yaml")) as f_in:
        assert f_in.read() == "env"
    with open(str(tmpdir / "env.dut.yaml")) as f_in:
        assert f_in.read() == "env.dut"


def test_jobs_definition(setup, monkeypatch, capsys):
    version = "2018.4"
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "definition", "1234"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.definition",
                                                             "args": ("1234", ),
                                                             "ret": "definition"}])
    assert main() == 0
    assert capsys.readouterr().out == "definition\n"


def test_jobs_list_before_2018_1(setup, monkeypatch, capsys):
    version = "2017.12"
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "list"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.list",
                                                             "args": (0, 25),
                                                             "ret": [{"id": "16", "description": "hello", "device_type": "bbb", "status": "Complete", "submitter": "lava"},
                                                                     {"id": "15", "description": "world", "device_type": "qemu", "status": "Incomplete", "submitter": "lab"},
                                                                     {"id": "14", "description": "health", "device_type": "docker", "status": "Canceled", "submitter": "lava-health"},
                                                                     {"id": "12", "description": "something", "device_type": "", "status": "Running", "submitter": "admin"}]}])
    assert main() == 0
    assert capsys.readouterr().out == """Jobs (from 1 to 25):
* 16: Complete [lava] (hello) - bbb
* 15: Incomplete [lab] (world) - qemu
* 14: Canceled [lava-health] (health) - docker
* 12: Running [admin] (something) - 
"""


def test_jobs_list_before_2018_4(setup, monkeypatch, capsys):
    version = "2018.2"
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "list"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.list",
                                                             "args": (0, 25),
                                                             "ret": [{"id": "16", "description": "hello", "device_type": "bbb", "health": "Complete", "state": "Runished", "submitter": "lava"},
                                                                     {"id": "15", "description": "world", "device_type": "qemu", "health": "Incomplete", "state": "Finished", "submitter": "lab"},
                                                                     {"id": "14", "description": "health", "device_type": "docker", "health": "Canceled", "state": "Finished", "submitter": "lava-health"},
                                                                     {"id": "12", "description": "something", "device_type": "", "health": "Unknown", "state": "Running", "submitter": "admin"}]}])
    assert main() == 0
    assert capsys.readouterr().out == """Jobs (from 1 to 25):
* 16: Runished,Complete [lava] (hello) - bbb
* 15: Finished,Incomplete [lab] (world) - qemu
* 14: Finished,Canceled [lava-health] (health) - docker
* 12: Running,Unknown [admin] (something) - 
"""


def test_jobs_list(setup, monkeypatch, capsys):
    version = "2018.4"
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "list"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.list",
                                                             "args": (None, None, 0, 25),
                                                             "ret": [{"id": "16", "description": "hello", "device_type": "bbb", "health": "Complete", "state": "Rinished", "submitter": "lava"},
                                                                     {"id": "15", "description": "world", "device_type": "qemu", "health": "Incomplete", "state": "Finished", "submitter": "lab"},
                                                                     {"id": "14", "description": "health", "device_type": "docker", "health": "Canceled", "state": "Finished", "submitter": "lava-health"},
                                                                     {"id": "12", "description": "something", "device_type": "", "health": "Unknown", "state": "Running", "submitter": "admin"}]}])
    assert main() == 0
    assert capsys.readouterr().out == """Jobs (from 1 to 25):
* 16: Rinished,Complete [lava] (hello) - bbb
* 15: Finished,Incomplete [lab] (world) - qemu
* 14: Finished,Canceled [lava-health] (health) - docker
* 12: Running,Unknown [admin] (something) - 
"""


def test_jobs_list_json(setup, monkeypatch, capsys):
    version = "2018.4"
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "list", "--json"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.list",
                                                             "args": (None, None, 0, 25),
                                                             "ret": [{"id": "16", "description": "hello", "device_type": "bbb", "health": "Complete", "state": "Rinished", "submitter": "lava"},
                                                                     {"id": "15", "description": "world", "device_type": "qemu", "health": "Incomplete", "state": "Finished", "submitter": "lab"},
                                                                     {"id": "14", "description": "health", "device_type": "docker", "health": "Canceled", "state": "Finished", "submitter": "lava-health"},
                                                                     {"id": "12", "description": "something", "device_type": "", "health": "Unknown", "state": "Running", "submitter": "admin"}]}])
    assert main() == 0
    assert json.loads(capsys.readouterr().out) == [{"id": "16", "description": "hello", "device_type": "bbb", "health": "Complete", "state": "Rinished", "submitter": "lava"},
                                                   {"id": "15", "description": "world", "device_type": "qemu", "health": "Incomplete", "state": "Finished", "submitter": "lab"},
                                                   {"id": "14", "description": "health", "device_type": "docker", "health": "Canceled", "state": "Finished", "submitter": "lava-health"},
                                                   {"id": "12", "description": "something", "device_type": "", "health": "Unknown", "state": "Running", "submitter": "admin"}]


def test_jobs_list_yaml(setup, monkeypatch, capsys):
    version = "2018.4"
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "list", "--yaml"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.list",
                                                             "args": (None, None, 0, 25),
                                                             "ret": [{"id": "16", "description": "hello", "device_type": "bbb", "health": "Complete", "state": "Rinished", "submitter": "lava"},
                                                                     {"id": "15", "description": "world", "device_type": "qemu", "health": "Incomplete", "state": "Finished", "submitter": "lab"},
                                                                     {"id": "14", "description": "health", "device_type": "docker", "health": "Canceled", "state": "Finished", "submitter": "lava-health"},
                                                                     {"id": "12", "description": "something", "device_type": "", "health": "Unknown", "state": "Running", "submitter": "admin"}]}])
    assert main() == 0
    assert capsys.readouterr().out == """- {description: hello, device_type: bbb, health: Complete, id: '16', state: Rinished,
  submitter: lava}
- {description: world, device_type: qemu, health: Incomplete, id: '15', state: Finished,
  submitter: lab}
- {description: health, device_type: docker, health: Canceled, id: '14', state: Finished,
  submitter: lava-health}
- {description: something, device_type: '', health: Unknown, id: '12', state: Running,
  submitter: admin}
"""


def test_jobs_list_filtering(setup, monkeypatch, capsys):
    version = "2018.4"
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "list", "--state", "RUNNING"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.list",
                                                             "args": ("RUNNING", None, 0, 25),
                                                             "ret": []}])
    assert main() == 0
    assert capsys.readouterr().out == "Jobs (from 1 to 25):\n"


def test_jobs_list_filtering2(setup, monkeypatch, capsys):
    version = "2018.4"
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "list", "--health", "CANCELED", "--start", "45", "--limit", "56"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.list",
                                                             "args": (None, "CANCELED", 45, 56),
                                                             "ret": []}])
    assert main() == 0
    assert capsys.readouterr().out == "Jobs (from 46 to 101):\n"


def test_jobs_logs(setup, monkeypatch, capsys):
    version = "2018.4"
    now = xmlrpc.client.DateTime("20180128T01:01:01")

    def sleep(duration):
        assert duration == 5
    monkeypatch.setattr(time, "sleep", sleep)
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "logs", "1234"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.logs",
                                                             "args": ("1234", 0),
                                                             "ret": (False, '- {"dt": "2018-04-23T12:07:02.569264", "lvl": "info", "msg": "lava-dispatcher, installed at version: 2018.4-1"}')},
                                                            {"request": "scheduler.jobs.logs",
                                                             "args": ("1234", 1),
                                                             "ret": (True, """- {"dt": "2018-04-23T12:07:02.572789", "lvl": "results", "msg": {"case": "validate", "definition": "lava", "result": "pass"}}
- {"dt": "2018-04-23T12:07:02.573414", "lvl": "debug", "msg": "start: 1.1 download-retry (timeout 00:02:00) [common]"}""")},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("1234", ),
                                                             "ret": {"id": "1234",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "health": "Complete",
                                                                     "state": "Finished",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": now,
                                                                     "end_time": now,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": None}}])
    assert main() == 0
    lines = capsys.readouterr().out.split("\n")
    assert lines[0] == "2018-04-23T12:07:02 lava-dispatcher, installed at version: 2018.4-1"
    assert lines[1][:20] == "2018-04-23T12:07:02 "
    print(lines[1][20:])
    assert yaml.load(lines[1][20:]) == {'case': 'validate', 'definition': 'lava', 'result': 'pass'}
    assert lines[2] == "2018-04-23T12:07:02 start: 1.1 download-retry (timeout 00:02:00) [common]"


def test_jobs_logs_failure_comment_and_polling(setup, monkeypatch, capsys):
    version = "2018.4"
    now = xmlrpc.client.DateTime("20180128T01:01:01")

    def sleep(duration):
        assert duration == 10
    monkeypatch.setattr(time, "sleep", sleep)
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "logs", "--polling", "10", "1234"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.logs",
                                                             "args": ("1234", 0),
                                                             "ret": (False, '- {"dt": "2018-04-23T12:07:02.569264", "lvl": "info", "msg": "lava-dispatcher, installed at version: 2018.4-1"}')},
                                                            {"request": "scheduler.jobs.logs",
                                                             "args": ("1234", 1),
                                                             "ret": (True, """- {"dt": "2018-04-23T12:07:02.572789", "lvl": "results", "msg": {"case": "validate", "definition": "lava", "result": "pass"}}
- {"dt": "2018-04-23T12:07:02.573414", "lvl": "debug", "msg": "start: 1.1 download-retry (timeout 00:02:00) [common]"}""")},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("1234", ),
                                                             "ret": {"id": "1234",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "health": "Incomplete",
                                                                     "state": "Finished",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": now,
                                                                     "end_time": now,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": "A small issue was found"}}])
    assert main() == 0
    lines = capsys.readouterr().out.split("\n")
    assert lines[0] == "2018-04-23T12:07:02 lava-dispatcher, installed at version: 2018.4-1"
    assert lines[1][:20] == "2018-04-23T12:07:02 "
    assert yaml.load(lines[1][20:]) == {'case': 'validate', 'definition': 'lava', 'result': 'pass'}
    assert lines[2] == "2018-04-23T12:07:02 start: 1.1 download-retry (timeout 00:02:00) [common]"
    assert lines[3].endswith("lavacli] Failure comment: A small issue was found")


def test_jobs_logs_filtering(setup, monkeypatch, capsys):
    version = "2018.4"
    now = xmlrpc.client.DateTime("20180128T01:01:01")

    def sleep(duration):
        assert duration == 5
    monkeypatch.setattr(time, "sleep", sleep)
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "logs", "1234", "--filters", "info,debug"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.logs",
                                                             "args": ("1234", 0),
                                                             "ret": (False, '- {"dt": "2018-04-23T12:07:02.569264", "lvl": "info", "msg": "lava-dispatcher, installed at version: 2018.4-1"}')},
                                                            {"request": "scheduler.jobs.logs",
                                                             "args": ("1234", 1),
                                                             "ret": (True, """- {"dt": "2018-04-23T12:07:02.572789", "lvl": "results", "msg": {"case": "validate", "definition": "lava", "result": "pass"}}
- {"dt": "2018-04-23T12:07:02.573414", "lvl": "debug", "msg": "start: 1.1 download-retry (timeout 00:02:00) [common]"}""")},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("1234", ),
                                                             "ret": {"id": "1234",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "health": "Complete",
                                                                     "state": "Finished",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": now,
                                                                     "end_time": now,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": None}}])
    assert main() == 0
    assert capsys.readouterr().out == """2018-04-23T12:07:02 lava-dispatcher, installed at version: 2018.4-1
2018-04-23T12:07:02 start: 1.1 download-retry (timeout 00:02:00) [common]
"""


def test_jobs_logs_raw(setup, monkeypatch, capsys):
    version = "2018.4"
    now = xmlrpc.client.DateTime("20180128T01:01:01")

    def sleep(duration):
        assert duration == 5
    monkeypatch.setattr(time, "sleep", sleep)
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "logs", "1234", "--raw"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.logs",
                                                             "args": ("1234", 0),
                                                             "ret": (False, '- {"dt": "2018-04-23T12:07:02.569264", "lvl": "info", "msg": "lava-dispatcher, installed at version: 2018.4-1"}')},
                                                            {"request": "scheduler.jobs.logs",
                                                             "args": ("1234", 1),
                                                             "ret": (True, """- {"dt": "2018-04-23T12:07:02.572789", "lvl": "results", "msg": {"case": "validate", "definition": "lava", "result": "pass"}}
- {"dt": "2018-04-23T12:07:02.573414", "lvl": "debug", "msg": "start: 1.1 download-retry (timeout 00:02:00) [common]"}""")},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("1234", ),
                                                             "ret": {"id": "1234",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "health": "Complete",
                                                                     "state": "Finished",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": now,
                                                                     "end_time": now,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": None}}])
    assert main() == 0
    assert capsys.readouterr().out == """- {"dt": "2018-04-23T12:07:02.569264", "lvl": "info", "msg": "lava-dispatcher, installed at version: 2018.4-1"}
- {"dt": "2018-04-23T12:07:02.572789", "lvl": "results", "msg": {"case": "validate", "definition": "lava", "result": "pass"}}
- {"dt": "2018-04-23T12:07:02.573414", "lvl": "debug", "msg": "start: 1.1 download-retry (timeout 00:02:00) [common]"}
"""


def test_jobs_logs_raw_filter(setup, monkeypatch, capsys):
    version = "2018.4"
    now = xmlrpc.client.DateTime("20180128T01:01:01")

    def sleep(duration):
        assert duration == 5
    monkeypatch.setattr(time, "sleep", sleep)
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "logs", "1234", "--raw", "--filters", "debug,results"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.logs",
                                                             "args": ("1234", 0),
                                                             "ret": (False, '- {"dt": "2018-04-23T12:07:02.569264", "lvl": "info", "msg": "lava-dispatcher, installed at version: 2018.4-1"}')},
                                                            {"request": "scheduler.jobs.logs",
                                                             "args": ("1234", 1),
                                                             "ret": (True, """- {"dt": "2018-04-23T12:07:02.572789", "lvl": "results", "msg": {"case": "validate", "definition": "lava", "result": "pass"}}
- {"dt": "2018-04-23T12:07:02.573414", "lvl": "debug", "msg": "start: 1.1 download-retry (timeout 00:02:00) [common]"}""")},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("1234", ),
                                                             "ret": {"id": "1234",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "health": "Complete",
                                                                     "state": "Finished",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": now,
                                                                     "end_time": now,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": None}}])
    assert main() == 0
    assert capsys.readouterr().out == """- {"dt": "2018-04-23T12:07:02.572789", "lvl": "results", "msg": {"case": "validate", "definition": "lava", "result": "pass"}}
- {"dt": "2018-04-23T12:07:02.573414", "lvl": "debug", "msg": "start: 1.1 download-retry (timeout 00:02:00) [common]"}
"""


def test_jobs_resubmit(setup, monkeypatch, capsys):
    version = "2018.4"
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "resubmit", "1234"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.resubmit",
                                                             "args": ("1234", ),
                                                             "ret": 1234}])
    assert main() == 0
    assert capsys.readouterr().out == "1234\n"


def test_jobs_resubmit_url(setup, monkeypatch, capsys):
    version = "2018.4"
    monkeypatch.setattr(sys, "argv", ["lavacli", "--uri", "https://localhost:8000/RPC2", "jobs", "resubmit", "1234", "--url"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.resubmit",
                                                             "args": ("1234", ),
                                                             "ret": 1234}])
    assert main() == 0
    assert capsys.readouterr().out == "https://localhost:8000/scheduler/job/1234\n"


def test_jobs_resubmit_mutlinode(setup, monkeypatch, capsys):
    version = "2018.4"
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "resubmit", "1234"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.resubmit",
                                                             "args": ("1234", ),
                                                             "ret": [1234, 1235]}])
    assert main() == 0
    assert capsys.readouterr().out == "1234\n1235\n"


def test_jobs_resubmit_mutlinode_url(setup, monkeypatch, capsys):
    version = "2018.4"
    monkeypatch.setattr(sys, "argv", ["lavacli", "--uri", "https://example.com/RPC2", "jobs", "resubmit", "1234", "--url"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.resubmit",
                                                             "args": ("1234", ),
                                                             "ret": [1234, 1345]}])
    assert main() == 0
    assert capsys.readouterr().out == "https://example.com/scheduler/job/1234\nhttps://example.com/scheduler/job/1345\n"


def test_jobs_resubmit_follow(setup, monkeypatch, capsys):
    version = "2018.4"
    now = xmlrpc.client.DateTime("20180128T01:01:01")

    def sleep(duration):
        assert duration == 5
    monkeypatch.setattr(time, "sleep", sleep)
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "resubmit", "1234", "--follow", "--filters", "info,debug"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.resubmit",
                                                             "args": ("1234", ),
                                                             "ret": 1234},
                                                            {"request": "scheduler.jobs.logs",
                                                             "args": ("1234", 0),
                                                             "ret": (False, '- {"dt": "2018-04-23T12:07:02.569264", "lvl": "info", "msg": "lava-dispatcher, installed at version: 2018.4-1"}')},
                                                            {"request": "scheduler.jobs.logs",
                                                             "args": ("1234", 1),
                                                             "ret": (True, """- {"dt": "2018-04-23T12:07:02.572789", "lvl": "results", "msg": {"case": "validate", "definition": "lava", "result": "pass"}}
- {"dt": "2018-04-23T12:07:02.573414", "lvl": "debug", "msg": "start: 1.1 download-retry (timeout 00:02:00) [common]"}""")},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("1234", ),
                                                             "ret": {"id": "1234",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "health": "Complete",
                                                                     "state": "Finished",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": now,
                                                                     "end_time": now,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": None}}])
    assert main() == 0
    lines = capsys.readouterr().out.split("\n")
    assert lines[0].endswith("[lavacli] Job 1234 submitted")
    assert lines[1] == "2018-04-23T12:07:02 lava-dispatcher, installed at version: 2018.4-1"
    assert lines[2] == "2018-04-23T12:07:02 start: 1.1 download-retry (timeout 00:02:00) [common]"


def test_jobs_run(setup, monkeypatch, capsys, tmpdir):
    version = "2018.4"
    now = xmlrpc.client.DateTime("20180128T01:01:01")

    def sleep(duration):
        assert duration == 5
    with open(str(tmpdir / "job.yaml"), "w") as f_out:
        f_out.write("job definition")
    monkeypatch.setattr(time, "sleep", sleep)
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "run", str(tmpdir / "job.yaml")])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.submit",
                                                             "args": ("job definition", ),
                                                             "ret": "4567"},
                                                            {"request": "scheduler.jobs.logs",
                                                             "args": ("4567", 0),
                                                             "ret": (False, '- {"dt": "2018-04-23T12:07:02.569264", "lvl": "info", "msg": "lava-dispatcher, installed at version: 2018.4-1"}')},
                                                            {"request": "scheduler.jobs.logs",
                                                             "args": ("4567", 1),
                                                             "ret": (True, """- {"dt": "2018-04-23T12:07:02.572789", "lvl": "results", "msg": {"case": "validate", "definition": "lava", "result": "pass"}}
- {"dt": "2018-04-23T12:07:02.573414", "lvl": "debug", "msg": "start: 1.1 download-retry (timeout 00:02:00) [common]"}""")},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("4567", ),
                                                             "ret": {"id": "4567",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "health": "Complete",
                                                                     "state": "Finished",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": now,
                                                                     "end_time": now,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": None}}])
    assert main() == 0
    lines = capsys.readouterr().out.split("\n")
    assert lines[0].endswith("[lavacli] Job 4567 submitted")
    assert lines[1] == "2018-04-23T12:07:02 lava-dispatcher, installed at version: 2018.4-1"
    assert lines[2][:20] == "2018-04-23T12:07:02 "
    assert yaml.load(lines[2][20:]) == {'case': 'validate', 'definition': 'lava', 'result': 'pass'}
    assert lines[3] == "2018-04-23T12:07:02 start: 1.1 download-retry (timeout 00:02:00) [common]"


def test_jobs_show_before_2018_1(setup, monkeypatch, capsys):
    version = "2017.12"
    now = xmlrpc.client.DateTime("20180128T01:01:01")
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "show", "789"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("789", ),
                                                             "ret": {"id": "789",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "status": "Complete",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": now,
                                                                     "end_time": now,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": None}}])
    assert main() == 0
    assert capsys.readouterr().out == """id          : 789
description : desc
submitter   : lava-admin
device-type : qemu
device      : qemu01
health-check: False
status      : Complete
pipeline    : True
tags        : []
visibility  : Publicly visible
submit time : 20180128T01:01:01
start time  : 20180128T01:01:01
end time    : 20180128T01:01:01
"""


def test_jobs_show(setup, monkeypatch, capsys):
    version = "2018.4"
    now = xmlrpc.client.DateTime("20180128T01:01:01")
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "show", "789"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("789", ),
                                                             "ret": {"id": "789",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "health": "Complete",
                                                                     "state": "Finished",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": now,
                                                                     "end_time": now,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": None}}])
    assert main() == 0
    assert capsys.readouterr().out == """id          : 789
description : desc
submitter   : lava-admin
device-type : qemu
device      : qemu01
health-check: False
state       : Finished
Health      : Complete
pipeline    : True
tags        : []
visibility  : Publicly visible
submit time : 20180128T01:01:01
start time  : 20180128T01:01:01
end time    : 20180128T01:01:01
"""


def test_jobs_show_failure_comment(setup, monkeypatch, capsys):
    version = "2018.4"
    now = xmlrpc.client.DateTime("20180128T01:01:01")
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "show", "789"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("789", ),
                                                             "ret": {"id": "789",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "health": "Incomplete",
                                                                     "state": "Finished",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": now,
                                                                     "end_time": now,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": "Something went wrong"}}])
    assert main() == 0
    assert capsys.readouterr().out == """id          : 789
description : desc
submitter   : lava-admin
device-type : qemu
device      : qemu01
health-check: False
state       : Finished
Health      : Incomplete
failure     : Something went wrong
pipeline    : True
tags        : []
visibility  : Publicly visible
submit time : 20180128T01:01:01
start time  : 20180128T01:01:01
end time    : 20180128T01:01:01
"""


def test_jobs_show_json(setup, monkeypatch, capsys):
    version = "2018.4"
    now = xmlrpc.client.DateTime("20180128T01:01:01")
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "show", "789", "--json"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("789", ),
                                                             "ret": {"id": "789",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "health": "Complete",
                                                                     "state": "Finished",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": now,
                                                                     "end_time": now,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": None}}])
    assert main() == 0
    assert json.loads(capsys.readouterr().out) == {"id": "789", "description": "desc", "device": "qemu01", "device_type": "qemu", "health_check": False,
                                                   "pipeline": True, "health": "Complete", "state": "Finished", "submitter": "lava-admin", "submit_time": "20180128T01:01:01",
                                                   "start_time": "20180128T01:01:01", "end_time": "20180128T01:01:01", "tags": [], "visibility": "Publicly visible", "failure_comment": None}


def test_jobs_show_yaml(setup, monkeypatch, capsys):
    version = "2018.4"
    now = xmlrpc.client.DateTime("20180128T01:01:01")
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "show", "789", "--yaml"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("789", ),
                                                             "ret": {"id": "789",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "health": "Complete",
                                                                     "state": "Finished",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": now,
                                                                     "end_time": now,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": None}}])
    assert main() == 0
    assert capsys.readouterr().out == """description: desc
device: qemu01
device_type: qemu
end_time: 20180128T01:01:01
failure_comment: null
health: Complete
health_check: false
id: '789'
pipeline: true
start_time: 20180128T01:01:01
state: Finished
submit_time: 20180128T01:01:01
submitter: lava-admin
tags: []
visibility: Publicly visible
"""


def test_jobs_submit(setup, monkeypatch, capsys, tmpdir):
    version = "2018.4"
    with open(str(tmpdir / "job.yaml"), "w") as f_out:
        f_out.write("job definition as yaml")
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "submit", str(tmpdir / "job.yaml")])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.submit",
                                                             "args": ("job definition as yaml", ),
                                                             "ret": 5689}])
    assert main() == 0
    assert capsys.readouterr().out == "5689\n"


def test_jobs_submit_url(setup, monkeypatch, capsys, tmpdir):
    version = "2018.4"
    with open(str(tmpdir / "job.yaml"), "w") as f_out:
        f_out.write("job definition as yaml")
    monkeypatch.setattr(sys, "argv", ["lavacli", "--uri", "https://localhost:8000/RPC2", "jobs", "submit", str(tmpdir / "job.yaml"), "--url"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.submit",
                                                             "args": ("job definition as yaml", ),
                                                             "ret": 5689}])
    assert main() == 0
    assert capsys.readouterr().out == "https://localhost:8000/scheduler/job/5689\n"


def test_jobs_submit_url_identity_default(setup, monkeypatch, capsys, tmpdir):
    version = "2018.4"
    with open(str(tmpdir / "job.yaml"), "w") as f_out:
        f_out.write("job definition as yaml")
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "submit", str(tmpdir / "job.yaml"), "--url"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.submit",
                                                             "args": ("job definition as yaml", ),
                                                             "ret": 5689}])
    assert main() == 0
    assert capsys.readouterr().out == "https://lava.example.com/scheduler/job/5689\n"


def test_jobs_submit_url_identity_admin(setup, monkeypatch, capsys, tmpdir):
    version = "2018.4"
    with open(str(tmpdir / "job.yaml"), "w") as f_out:
        f_out.write("job definition as yaml")
    with open(str(tmpdir / "lavacli.yaml"), "w") as f_conf:
        f_conf.write(yaml.dump({"default": {"uri": "https://lava.example.com/RPC2"},
                                "admin": {"uri": "https://localhost:8001/RPC2"}}))
    monkeypatch.setattr(sys, "argv", ["lavacli", "-i", "admin", "jobs", "submit", str(tmpdir / "job.yaml"), "--url"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.submit",
                                                             "args": ("job definition as yaml", ),
                                                             "ret": 5689}])
    assert main() == 0
    assert capsys.readouterr().out == "https://localhost:8001/scheduler/job/5689\n"


def test_jobs_submit_multiple(setup, monkeypatch, capsys, tmpdir):
    version = "2018.4"
    with open(str(tmpdir / "job1.yaml"), "w") as f_out:
        f_out.write("first job definition as yaml")
    with open(str(tmpdir / "job2.yaml"), "w") as f_out:
        f_out.write("second job definition as yaml")
    with open(str(tmpdir / "job3.yaml"), "w") as f_out:
        f_out.write("third job definition as yaml")
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "submit", str(tmpdir / "job1.yaml"), str(tmpdir / "job2.yaml"), str(tmpdir / "job3.yaml")])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.submit",
                                                             "args": ("first job definition as yaml", ),
                                                             "ret": 5689},
                                                            {"request": "scheduler.jobs.submit",
                                                             "args": ("second job definition as yaml", ),
                                                             "ret": 5690},
                                                            {"request": "scheduler.jobs.submit",
                                                             "args": ("third job definition as yaml", ),
                                                             "ret": [5691, 5692]}])
    assert main() == 0
    assert capsys.readouterr().out == "5689\n5690\n5691\n5692\n"


def test_jobs_submit_multinode(setup, monkeypatch, capsys, tmpdir):
    version = "2018.4"
    with open(str(tmpdir / "job.yaml"), "w") as f_out:
        f_out.write("job definition as yaml")
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "submit", str(tmpdir / "job.yaml")])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.submit",
                                                             "args": ("job definition as yaml", ),
                                                             "ret": [5689, 5698]}])
    assert main() == 0
    assert capsys.readouterr().out == "5689\n5698\n"


def test_jobs_submit_multinode_url(setup, monkeypatch, capsys, tmpdir):
    version = "2018.4"
    with open(str(tmpdir / "job.yaml"), "w") as f_out:
        f_out.write("job definition as yaml")
    monkeypatch.setattr(sys, "argv", ["lavacli", "--uri", "https://localhost:8000/RPC2", "jobs", "submit", str(tmpdir / "job.yaml"), "--url"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.submit",
                                                             "args": ("job definition as yaml", ),
                                                             "ret": [5689, 5698]}])
    assert main() == 0
    assert capsys.readouterr().out == "https://localhost:8000/scheduler/job/5689\nhttps://localhost:8000/scheduler/job/5698\n"


def test_jobs_wait(setup, monkeypatch, capsys):
    version = "2018.4"
    now = xmlrpc.client.DateTime("20180128T01:01:01")

    def sleep(duration):
        assert duration == 5
    monkeypatch.setattr(time, "sleep", sleep)
    monkeypatch.setattr(sys, "argv", ["lavacli", "jobs", "wait", "1234"])
    monkeypatch.setattr(xmlrpc.client.ServerProxy, "data", [{"request": "system.version", "args": (), "ret": version},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("1234", ),
                                                             "ret": {"id": "1234",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "health": "Unknown",
                                                                     "state": "Submitted",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": None,
                                                                     "end_time": None,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": None}},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("1234", ),
                                                             "ret": {"id": "1234",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "health": "Unknown",
                                                                     "state": "Running",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": now,
                                                                     "end_time": None,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": None}},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("1234", ),
                                                             "ret": {"id": "1234",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "health": "Unknown",
                                                                     "state": "Running",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": now,
                                                                     "end_time": None,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": None}},
                                                            {"request": "scheduler.jobs.show",
                                                             "args": ("1234", ),
                                                             "ret": {"id": "1234",
                                                                     "description": "desc",
                                                                     "device": "qemu01",
                                                                     "device_type": "qemu",
                                                                     "health_check": False,
                                                                     "pipeline": True,
                                                                     "health": "Complete",
                                                                     "state": "Finished",
                                                                     "submitter": "lava-admin",
                                                                     "submit_time": now,
                                                                     "start_time": now,
                                                                     "end_time": now,
                                                                     "tags": [],
                                                                     "visibility": "Publicly visible",
                                                                     "failure_comment": None}}])

    assert main() == 0
    assert capsys.readouterr().out == "Submitted\nRunning.\n"
