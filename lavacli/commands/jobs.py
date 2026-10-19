# vim: set ts=4

# Copyright 2017 Rémi Duraffort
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

import argparse
import ast
import contextlib
import datetime
import json
import os
import pathlib
import re
import shlex
import sys
import time
import xmlrpc.client
from collections import defaultdict
from urllib.parse import urlparse

from ruamel.yaml.error import YAMLError

from lavacli.utils import (
    JOB_HEALTHS,
    JOB_STATES,
    binary2str,
    exc2str,
    fetch_jobs,
    fetch_jobs_concurrent,
    log_yaml,
    print_error_summary,
    safe_yaml,
)


def configure_log_options(parser):
    parser.add_argument(
        "--filters",
        default=None,
        type=str,
        help="comma separated list of levels to show",
    )
    parser.add_argument(
        "--polling",
        default=5,
        type=int,
        help="polling interval in seconds [default=5s]",
    )
    parser.add_argument(
        "--quiet",
        default=False,
        action="store_true",
        help="only print the job phases (deploy, boot, ...) and the DUT output",
    )
    parser.add_argument(
        "--raw", default=False, action="store_true", help="print raw logs"
    )
    parser.add_argument("--start", default=0, type=int, help="start at the given line")
    parser.add_argument("--end", default=None, type=int, help="end at the given line")


def configure_parser(parser, version):
    sub = parser.add_subparsers(dest="sub_sub_command", help="Sub commands")
    sub.required = True

    # "cancel"
    jobs_cancel = sub.add_parser("cancel", help="cancel a job")
    jobs_cancel.add_argument("job_id", nargs="+", help="job id")

    if version >= (2023, 10):
        # "autocancel"
        jobs_autocancel = sub.add_parser(
            "autocancel",
            help="cancel jobs that take longer than job timeout and the specific duration",
        )
        jobs_autocancel.add_argument(
            "--duration", type=int, required=True, help="duration in minutes"
        )
        jobs_autocancel.add_argument(
            "--dry-run",
            action="store_true",
            default=False,
            help="do not cancel the jobs",
        )

    # "config"
    jobs_config = sub.add_parser("config", help="job configuration")
    jobs_config.add_argument("job_id", help="job id")
    jobs_config.add_argument(
        "--dest", default=".", help="save files into this directory"
    )

    # "definition"
    jobs_definition = sub.add_parser("definition", help="job definition")
    jobs_definition.add_argument("job_id", help="job id")

    # "find-errors"
    jobs_find_errors = sub.add_parser("find-errors", help="Find errors in recent jobs")
    jobs_find_errors.add_argument(
        "--limit", type=int, default=100, help="Number of jobs to fetch"
    )
    jobs_find_errors.add_argument(
        "--since", type=int, default=None, help="Jobs from the last N minutes"
    )

    # "list"
    jobs_list = sub.add_parser("list", help="list jobs")
    jobs_list.add_argument(
        "--state",
        type=str,
        default=None,
        choices=JOB_STATES,
        help="filter jobs by state",
    )
    jobs_list.add_argument(
        "--health",
        type=str,
        default=None,
        choices=JOB_HEALTHS,
        help="filter jobs by health",
    )
    jobs_list.add_argument(
        "--since",
        type=int,
        default=0,
        help="Filter by jobs which completed in the last N minutes.",
    )
    jobs_list.add_argument(
        "--verbose",
        dest="verbose",
        action="store_true",
        help="If verbose is True, add extra keys, including error_type.",
    )
    jobs_list.add_argument(
        "--start", type=int, default=0, help="skip the N first jobs [default=0]"
    )
    jobs_list.add_argument(
        "--limit", type=int, default=25, help="limit to N jobs [default=25]"
    )
    out_format = jobs_list.add_mutually_exclusive_group()
    out_format.add_argument(
        "--json",
        dest="output_format",
        default=None,
        action="store_const",
        const="json",
        help="print as json",
    )
    out_format.add_argument(
        "--yaml",
        dest="output_format",
        default=None,
        action="store_const",
        const="yaml",
        help="print as yaml",
    )

    # "logs"
    jobs_logs = sub.add_parser("logs", help="get logs")
    jobs_logs.add_argument("job_id", help="job id")
    jobs_logs.add_argument(
        "--no-follow",
        default=False,
        action="store_true",
        help="do not keep polling until the end of the job",
    )
    configure_log_options(jobs_logs)

    # "queue"
    jobs_queue = sub.add_parser("queue", help="job queue")
    jobs_queue.add_argument("device_types", nargs="*", help="filter by device-types")
    out_format = jobs_queue.add_mutually_exclusive_group()
    out_format.add_argument(
        "--json",
        dest="output_format",
        default=None,
        action="store_const",
        const="json",
        help="print as json",
    )
    out_format.add_argument(
        "--yaml",
        dest="output_format",
        action="store_const",
        const="yaml",
        default=None,
        help="print as yaml",
    )
    jobs_queue.add_argument(
        "--start", type=int, default=0, help="skip the N first jobs [default=0]"
    )
    jobs_queue.add_argument(
        "--limit", type=int, default=25, help="limit to N jobs [default=25]"
    )

    # "resubmit"
    jobs_resubmit = sub.add_parser("resubmit", help="resubmit a job")
    jobs_resubmit.add_argument("job_id", help="job id")
    jobs_resubmit.add_argument(
        "--url",
        action="store_true",
        dest="print_url",
        default=False,
        help="Print the full url",
    )
    jobs_resubmit.add_argument(
        "--follow",
        default=True,
        dest="no_follow",
        action="store_false",
        help="resubmit and poll for the logs",
    )
    configure_log_options(jobs_resubmit)

    # "run"
    jobs_run = sub.add_parser("run", help="run the job")
    jobs_run.add_argument(
        "definition", type=argparse.FileType("r"), help="job definition"
    )
    jobs_run.add_argument(
        "--no-follow",
        default=False,
        action="store_true",
        help="do not keep polling until the end of the job",
    )
    configure_log_options(jobs_run)

    # "show"
    jobs_show = sub.add_parser("show", help="job details")
    jobs_show.add_argument("job_id", help="job id")
    out_format = jobs_show.add_mutually_exclusive_group()
    out_format.add_argument(
        "--json",
        dest="output_format",
        default=None,
        action="store_const",
        const="json",
        help="print as json",
    )
    out_format.add_argument(
        "--yaml",
        dest="output_format",
        action="store_const",
        const="yaml",
        default=None,
        help="print as yaml",
    )

    # "submit"
    jobs_submit = sub.add_parser("submit", help="submit a new job")
    jobs_submit.add_argument(
        "definition", nargs="+", type=argparse.FileType("r"), help="job definition"
    )
    jobs_submit.add_argument(
        "--url",
        action="store_true",
        dest="print_url",
        default=False,
        help="Print the full url",
    )
    jobs_submit.add_argument(
        "--follow",
        default=True,
        dest="no_follow",
        action="store_false",
        help="resubmit and poll for the logs",
    )
    configure_log_options(jobs_submit)

    if version >= (2019, 3):
        # "validate"
        jobs_validate = sub.add_parser("validate", help="validate the job definition")
        jobs_validate.add_argument(
            "definition", type=argparse.FileType("r"), help="job definition"
        )
        jobs_validate.add_argument(
            "--strict", action="store_true", default=False, help="check in strict mode"
        )

    # "wait"
    jobs_wait = sub.add_parser("wait", help="wait for the job to finish")
    jobs_wait.add_argument("job_id", help="job id")
    jobs_wait.add_argument(
        "--polling",
        default=5,
        type=int,
        help="polling interval in seconds [default=5s]",
    )
    jobs_wait.add_argument(
        "--timeout",
        default=0,
        type=int,
        help="Maximum time to wait in seconds, 0 to disable [default=0s]",
    )


def help_string():
    return "manage jobs"


def handle_cancel(proxy, options, _):
    ret = 0
    for job_id in options.job_id:
        try:
            proxy.scheduler.jobs.cancel(job_id)
        except xmlrpc.client.Error as exc:
            print(
                f"Unable to cancel job {job_id}: {exc2str(exc, options.uri)}",
                file=sys.stderr,
            )
            ret = 1
    return ret


def handle_autocancel(proxy, options, _):
    # Jobs that still running within its timeout shouldn't be canceled.
    skip_list = []
    # A loop is needed as the list api only returns the last 100 jobs.
    while True:
        jobs = proxy.scheduler.jobs.list(
            "RUNNING",
            None,
            0,
            100,
            None,
            False,
            options.duration,
        )

        if not jobs:
            break

        job_ids = [job["id"] for job in jobs]
        if set(job_ids).issubset(skip_list):
            break
        jobs = [job for job in jobs if job["id"] not in skip_list]

        duration = datetime.timedelta(minutes=options.duration)
        for job in jobs:
            job_id = job["id"]
            definition = proxy.scheduler.jobs.definition(job_id)
            data = safe_yaml.load(definition)["timeouts"]["job"]
            job_timeout = datetime.timedelta(
                days=data.get("days", 0),
                hours=data.get("hours", 0),
                minutes=data.get("minutes", 0),
                seconds=data.get("seconds", 0),
            )
            if duration > job_timeout:
                try:
                    if not options.dry_run:
                        proxy.scheduler.jobs.cancel(job_id)
                    print(
                        "[CANCELED] %s: [%s] (%s) - %s"
                        % (
                            job_id,
                            job["submitter"],
                            job["description"],
                            job["device_type"],
                        )
                    )
                except xmlrpc.client.Error as exc:
                    print(
                        f"Unable to cancel {job_id}: {exc2str(exc, options.uri)}",
                        file=sys.stderr,
                    )
                    return 1
            else:
                print(
                    "[  SKIP  ] %s: [%s] (%s) - %s - timeout not reached yet"
                    % (
                        job_id,
                        job["submitter"],
                        job["description"],
                        job["device_type"],
                    )
                )
                skip_list.append(job_id)

    return 0


def handle_config(proxy, options, _):
    config = proxy.scheduler.jobs.configuration(options.job_id)
    definition, device, dispatcher, env, env_dut = config

    # Create the directory if needed
    dest = pathlib.Path(options.dest)
    with contextlib.suppress(FileExistsError):
        dest.mkdir(mode=0o755)

    # Save the files
    # The server sends the files as bytes, so they are received as Binary.
    # Any of them can be None when the job did not use the corresponding file.
    for filename, data in [
        ("definition.yaml", definition),
        ("device.yaml", device),
        ("dispatcher.yaml", dispatcher),
        ("env.yaml", env),
        ("env.dut.yaml", env_dut),
    ]:
        if isinstance(data, xmlrpc.client.Binary):
            data = data.data.decode("utf-8")
        if data is None:
            continue
        with (dest / filename).open("w", encoding="utf-8") as f_out:
            f_out.write(data)
    return 0


def handle_definition(proxy, options, _):
    print(proxy.scheduler.jobs.definition(options.job_id))
    return 0


def handle_list(proxy, options, config):
    jobs = proxy.scheduler.jobs.list(
        options.state,
        options.health,
        options.start,
        options.limit,
        options.since,
        options.verbose,
    )

    if options.output_format == "json":
        print(json.dumps(jobs))
    elif options.output_format == "yaml":
        safe_yaml.dump(jobs, sys.stdout)
    else:
        print(f"Jobs (from {1 + options.start} to {options.start + options.limit}):")
        for job in jobs:
            if options.verbose:
                if job["error_type"]:
                    print(
                        "* %s: %s,%s [%s] (%s) - %s %s <%s> <%s> %s: %s"
                        % (
                            job["id"],
                            job["state"],
                            job["health"],
                            job["submitter"],
                            job["description"],
                            job["device_type"],
                            job["actual_device"],
                            job["start_time"],
                            job["end_time"],
                            job["error_type"],
                            job["error_msg"],
                        )
                    )
                else:
                    print(
                        "* %s: %s,%s [%s] (%s) - %s %s <%s> <%s>"
                        % (
                            job["id"],
                            job["state"],
                            job["health"],
                            job["submitter"],
                            job["description"],
                            job["device_type"],
                            job["actual_device"],
                            job["start_time"],
                            job["end_time"],
                        )
                    )

            else:
                print(
                    "* %s: %s,%s [%s] (%s) - %s"
                    % (
                        job["id"],
                        job["state"],
                        job["health"],
                        job["submitter"],
                        job["description"],
                        job["device_type"],
                    )
                )
    return 0


if os.environ.get("FORCE_COLOR") or sys.stdout.isatty():
    COLORS = {
        "exception": "\033[1;31m",
        "error": "\033[1;31m",
        "warning": "\033[1;33m",
        "info": "\033[1;37m",
        "debug": "\033[0;37m",
        "target": "\033[32m",
        "input": "\033[0;35m",
        "feedback": "\033[0;33m",
        "results": "\033[1;34m",
        "action": "\033[1m",
        "command": "\033[1;36m",
        "dt": "\033[0;90m",
        "end": "\033[0m",
    }
else:
    COLORS = {
        "exception": "",
        "error": "",
        "warning": "",
        "info": "",
        "debug": "",
        "target": "",
        "input": "",
        "feedback": "",
        "results": "",
        "action": "",
        "command": "",
        "dt": "",
        "end": "",
    }


# Top level actions are logged at the info level with a level without any dot
# (sub actions are "1.1", "1.2", ...)
QUIET_ACTION_PATTERN = re.compile(r"^start: (\d+) (\S+)")
QUIET_DOWNLOAD_PATTERN = re.compile(r"^downloading (\S+)", re.IGNORECASE)
QUIET_FETCHING_TEST = re.compile(r"^Fetching tests from (\S+)")

# "88MB downloaded in 2.42s (36.41MB/s)"
QUIET_DOWNLOADED_PATTERN = re.compile(
    r"\b(?:downloaded|transferred) in\b", re.IGNORECASE
)
# "Calling: ['laacli', 'power', '12v', 'off']" and "Returned 0 in 41 seconds"
QUIET_CALLING_PATTERN = re.compile(r"^Calling: (\[.*\])$")
QUIET_RETURNED_PATTERN = re.compile(r"^Returned \d+ in \d+ seconds?")


def deploy_images(params):
    """List the images to deploy, looking for dicts with an url"""
    names = []
    for key, value in params.items():
        if not isinstance(value, dict):
            continue
        if "url" in value:
            names.append(key)
        else:
            # "images" is a dict of dicts
            names.extend(
                k for (k, v) in value.items() if isinstance(v, dict) and "url" in v
            )
    return names


def describe_deploy(params):
    msg = "deploy"
    if params.get("to"):
        msg += " to %s" % params["to"]
    details = deploy_images(params)
    if params.get("os"):
        details.insert(0, params["os"])
    if details:
        msg += " (%s)" % ", ".join(str(d) for d in details)
    if params.get("postprocess"):
        msg += " with postprocess"
    return msg


def describe_boot(params):
    msg = "boot"
    if params.get("method"):
        msg += " with %s" % params["method"]
    details = []
    for key in ["commands", "media", "type"]:
        # "commands" can also be a list of bootloader commands
        if isinstance(params.get(key), str):
            details.append(params[key])
    if details:
        msg += " (%s)" % ", ".join(details)
    return msg


def describe_test(params):
    names = []
    for key in ["definitions", "monitors", "interactive"]:
        for item in params.get(key) or []:
            if isinstance(item, dict) and item.get("name"):
                names.append(str(item["name"]))
    msg = "test"
    if names:
        msg += " (%s)" % ", ".join(names)
    return msg


def describe_action(name, params):
    """Describe one action of the job definition"""
    if name == "deploy":
        return describe_deploy(params)
    if name == "boot":
        return describe_boot(params)
    if name == "test":
        return describe_test(params)
    if params.get("name"):
        return "%s (%s)" % (name, params["name"])
    return str(name)


def job_definition(proxy, job_id):
    """Download and parse the job definition"""
    try:
        return safe_yaml.load(proxy.scheduler.jobs.definition(job_id))
    except (xmlrpc.client.Error, YAMLError):
        return None


def describe_command(msg):
    """Format a command, from ['laacli', 'power', 'off'] to $ laacli power off"""
    try:
        cmd = shlex.join(ast.literal_eval(msg))
    except (SyntaxError, ValueError, TypeError):
        cmd = msg
    return COLORS["command"] + "$ " + cmd + COLORS["end"]


RESULT_ICONS = {
    "pass": "\u2713",  # check mark
    "fail": "\u2717",  # ballot X
    "skip": "\u2298",  # circled division slash
    "unknown": "\u003f",  # question mark
}


def describe_result(msg):
    """Format a lava result as <icon> <definition>.<case>: <result>"""
    case = str(msg.get("case", ""))
    definition = msg.get("definition")
    name = "%s.%s" % (definition, case) if definition else case
    result = msg.get("result", "")
    icon = RESULT_ICONS.get(result, "\u2022")  # bullet
    text = "%s %s: %s" % (icon, name, result)
    if msg.get("measurement") is not None:
        text += " (%s%s)" % (msg["measurement"], msg.get("units") or "")
    return text


class QuietFilter:
    """
    Filter and reformat the logs to only print top level actions and DUT
    interaction
    """

    def __init__(self, definition=None):
        self.actions = {}
        self.level = None
        actions = definition.get("actions") if isinstance(definition, dict) else None
        for index, action in enumerate(actions or [], start=1):
            if not isinstance(action, dict) or not action:
                continue
            (name, params) = next(iter(action.items()))
            if not isinstance(params, dict):
                params = {}
            self.actions[str(index)] = describe_action(name, params)

    def __call__(self, logs):
        lines = []
        for line in logs:
            level = line["lvl"]
            msg = line["msg"]
            if level in ["input", "target", "feedback", "error", "exception"]:
                lines.append(line)
                continue
            if level == "results" and isinstance(msg, dict):
                # Indent the results under the current action and print the
                # failures in red
                if msg.get("result") == "fail":
                    level = "error"
                lines.append(dict(line, lvl=level, msg="    " + describe_result(msg)))
                continue
            if isinstance(msg, dict) and "sending" in msg:
                # Commands sent to the DUT, formatted by print_logs
                lines.append(line)
                continue
            if not isinstance(msg, str):
                continue
            if msg.startswith("[lavacli]"):
                lines.append(line)
                continue
            match = QUIET_ACTION_PATTERN.match(msg)
            if level == "info" and match:
                (self.level, name) = match.groups()
                description = self.actions.get(self.level, name)
                lines.append(
                    dict(line, lvl="action", msg=f"{self.level}. {description}")
                )
                continue
            match = QUIET_DOWNLOAD_PATTERN.match(msg)
            if match:
                # Indent the downloads under the current action
                lines.append(dict(line, msg="    \u2192 " + match.group(1)))
                continue
            if QUIET_DOWNLOADED_PATTERN.search(msg):
                # Size, duration and speed, below the corresponding url
                lines.append(dict(line, msg="      " + msg))
                continue
            match = QUIET_FETCHING_TEST.match(msg)
            if match:
                lines.append(dict(line, msg="    \u2192 " + match.group(1)))
            match = QUIET_CALLING_PATTERN.match(msg)
            if match:
                command = describe_command(match.group(1))
                lines.append(dict(line, msg="    " + command))
                continue
            if msg.startswith(">>"):
                # Output of a command, that can be multi lines
                output = "\n".join(
                    "      " + out for out in msg[2:].lstrip(" ").splitlines()
                )
                lines.append(dict(line, msg=output))
                continue
            if QUIET_RETURNED_PATTERN.match(msg):
                lines.append(dict(line, msg="      " + msg))
                continue
        return lines


def print_logs(logs, raw, filters, quiet=None):
    filters = [] if filters is None else filters.split(",")
    if quiet is not None:
        logs = quiet(logs)
    if raw:
        for line in logs:
            if filters and not line["lvl"] in filters:
                continue
            sys.stdout.write("- ")
            log_yaml.dump(
                line,
                sys.stdout,
            )
    else:
        for line in logs:
            timestamp = line["dt"].split(".")[0]
            level = line["lvl"]
            if filters and level not in filters:
                continue
            if isinstance(line["msg"], dict) and "sending" in line["msg"].keys():
                level = "input"
                msg = str(line["msg"]["sending"])
            elif isinstance(line["msg"], bytes):
                msg = line["msg"].decode("utf-8", errors="replace")
            else:
                msg = str(line["msg"])
            msg = msg.rstrip("\n")

            ns = ""
            if level == "feedback" and "ns" in line:
                ns = " <" + COLORS["feedback"] + line["ns"] + COLORS["end"] + ">"
            print(
                COLORS["dt"]
                + timestamp
                + COLORS["end"]
                + ns
                + " "
                + COLORS[level]
                + msg
                + COLORS["end"]
            )


def _download_logs(proxy, version, job_id, start, end):
    (finished, data) = proxy.scheduler.jobs.logs(job_id, start, end)
    logs = safe_yaml.load(binary2str(data))
    return (finished, logs)


def handle_logs(proxy, options, config):
    # In quiet mode, describe the actions using the job definition
    quiet = None
    if options.quiet:
        quiet = QuietFilter(job_definition(proxy, options.job_id))

    # Loop
    lines = options.start
    while True:
        try:
            (finished, logs) = _download_logs(
                proxy, config["version"], options.job_id, lines, options.end
            )
            if logs:
                print_logs(logs, options.raw, options.filters, quiet)
                lines += len(logs)
            # Loop only if the job is not finished
            if (
                finished
                or options.no_follow
                or (options.end is not None and lines >= options.end)
            ):
                break
        except xmlrpc.client.ProtocolError as exc:
            # Ignore temporary Internal Server Error as we already got some logs
            if lines > options.start and exc.errcode == 500:
                pass

        # Wait some time
        time.sleep(options.polling)

    # Print the failure comment if the job is finished
    if finished:
        details = proxy.scheduler.jobs.show(options.job_id)
        if details.get("failure_comment"):
            print_logs(
                [
                    {
                        "dt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        "lvl": "info",
                        "msg": "[lavacli] Failure comment: %s"
                        % details["failure_comment"],
                    }
                ],
                options.raw,
                options.filters,
            )
    return 0


def handle_queue(proxy, options, config):
    dts = options.device_types if options.device_types else None
    data = proxy.scheduler.jobs.queue(dts, options.start, options.limit)
    if options.output_format == "json":
        print(json.dumps(data))
    elif options.output_format == "yaml":
        safe_yaml.dump(data, sys.stdout)
    else:
        print(f"Jobs (from {1+options.start} to {options.start + options.limit}):")
        for job in data:
            print(
                f"* {job['id']}: {job['submitter']} ({job['description'] or ''}) - {job['requested_device_type']}"
            )
    return 0


def handle_resubmit(proxy, options, config):
    job_id = proxy.scheduler.jobs.resubmit(options.job_id)

    if options.no_follow:
        prefix = ""
        if options.print_url:
            parsed = urlparse(options.uri)
            host = parsed.netloc.split("@")[-1]
            prefix = f"{parsed.scheme}://{host}/scheduler/job/"

        if isinstance(job_id, list):
            for job in job_id:
                print(prefix + str(job))
        else:
            print(prefix + str(job_id))

    else:
        print_logs(
            [
                {
                    "dt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "lvl": "info",
                    "msg": "[lavacli] Job %s submitted" % job_id,
                }
            ],
            options.raw,
            options.filters,
        )

        follow_logs(job_id, proxy, options, config)
    return 0


def follow_logs(job_id, proxy, options, config):
    # Add the job_id to options for handle_logs
    # For multinode, print something and loop on all jobs
    if isinstance(job_id, list):
        for job in job_id:
            print_logs(
                [
                    {
                        "dt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        "lvl": "info",
                        "msg": "[lavacli] Seeing %s logs" % job,
                    }
                ],
                options.raw,
                options.filters,
            )
            options.job_id = job
            handle_logs(proxy, options, config)
    else:
        options.job_id = str(job_id)
        handle_logs(proxy, options, config)


def handle_run(proxy, options, config):
    job_id = proxy.scheduler.jobs.submit(options.definition.read())
    print_logs(
        [
            {
                "dt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "lvl": "info",
                "msg": "[lavacli] Job %s submitted" % job_id,
            }
        ],
        options.raw,
        options.filters,
    )

    # Add the job_id to options for handle_logs
    # For multinode, print something and loop on all jobs
    if isinstance(job_id, list):
        for job in job_id:
            print_logs(
                [
                    {
                        "dt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        "lvl": "info",
                        "msg": "[lavacli] Seeing %s logs" % job,
                    }
                ],
                options.raw,
                options.filters,
            )
            options.job_id = job
            handle_logs(proxy, options, config)
    else:
        options.job_id = job_id
        handle_logs(proxy, options, config)
    return 0


def handle_show(proxy, options, config):
    job = proxy.scheduler.jobs.show(options.job_id)

    if options.output_format in ("json", "yaml"):
        submit_time = job.get("submit_time")
        job["submit_time"] = submit_time.value if submit_time else None
        start_time = job.get("start_time")
        job["start_time"] = start_time.value if start_time else None
        end_time = job.get("end_time")
        job["end_time"] = end_time.value if end_time else None

    if options.output_format == "json":
        print(json.dumps(job))
    elif options.output_format == "yaml":
        safe_yaml.dump(job, sys.stdout)
    else:
        print("id          : %s" % job["id"])
        print("description : %s" % job["description"])
        print("submitter   : %s" % job["submitter"])
        print("device-type : %s" % job["device_type"])
        print("device      : %s" % job["device"])
        print("health-check: %s" % job["health_check"])
        print("state       : %s" % job["state"])
        print("Health      : %s" % job["health"])
        if job.get("failure_comment"):
            print("failure     : %s" % job["failure_comment"])
        if job.get("error_type"):
            print("error       : %s: %s" % (job["error_type"], job["error_msg"]))
        print("pipeline    : %s" % job["pipeline"])
        print("tags        : %s" % str(job["tags"]))
        print("visibility  : %s" % job["visibility"])
        print("submit time : %s" % job["submit_time"])
        print("start time  : %s" % job["start_time"])
        print("end time    : %s" % job["end_time"])
    return 0


def handle_submit(proxy, options, config):
    prefix = ""
    if options.print_url:
        parsed = urlparse(options.uri)
        host = parsed.netloc.split("@")[-1]
        prefix = f"{parsed.scheme}://{host}/scheduler/job/"

    for definition in options.definition:
        try:
            job_id = proxy.scheduler.jobs.submit(definition.read())
            if options.no_follow:
                if isinstance(job_id, list):
                    for job in job_id:
                        print(prefix + str(job))
                else:
                    print(prefix + str(job_id))
        except xmlrpc.client.Error as exc:
            print(
                f"Unable to submit {definition.name}: {exc2str(exc, options.uri)}",
                file=sys.stderr,
            )
            return 1

    if not options.no_follow:
        follow_logs(job_id, proxy, options, config)

    return 0


def handle_validate(proxy, options, _):
    ret = proxy.scheduler.jobs.validate(options.definition.read(), options.strict)
    if not ret:
        return 0
    print("key: %s" % ret["path"])
    print("msg: %s" % ret["msg"])
    return 1


def handle_wait(proxy, options, _):
    job = proxy.scheduler.jobs.show(options.job_id)
    old_state = ""
    time_elapsed = 0
    while job["state"] != "Finished":
        if old_state != job["state"]:
            if old_state:
                sys.stdout.write("\n")
            sys.stdout.write(job["state"])
        else:
            sys.stdout.write(".")
        sys.stdout.flush()
        old_state = job["state"]
        time.sleep(options.polling)
        job = proxy.scheduler.jobs.show(options.job_id)
        if options.timeout > 0:
            time_elapsed = time_elapsed + options.polling
            if time_elapsed > options.timeout:
                print("timeout!")
                return 1
    if old_state != job["state"] and old_state:
        sys.stdout.write("\n")
    return 0


def handle_find_errors(proxy, options, config):
    """Main function to fetch and process LAVA jobs."""

    parsed = urlparse(options.uri)
    host = parsed.netloc.split("@")[-1]
    url = f"{parsed.scheme}://{host}"

    job_numbers = fetch_jobs(proxy, None, "INCOMPLETE", options.limit, options.since)
    if not job_numbers:
        print("No jobs found.")
        return 0

    print(f"\nTotal jobs found: {len(job_numbers)}")
    print("Fetching job details concurrently...")

    error_summary = defaultdict(lambda: defaultdict(list))

    def fetch_job_details(proxy, job_id):
        """Fetch job details for a single job ID."""
        return proxy.scheduler.jobs.show(job_id)

    def progress_callback(processed, total):
        """Show progress every 10 jobs or at the end."""
        if processed % 10 == 0 or processed == total:
            print(f"Processed {processed}/{total} jobs...")

    # Fetch all job details concurrently
    results = fetch_jobs_concurrent(
        proxy,
        job_numbers,
        fetch_job_details,
        max_workers=20,
        progress_callback=progress_callback,
    )

    # Process results
    for job_id, job_data in results:
        if isinstance(job_data, Exception):
            print(f"Error fetching job {job_id}: {job_data}")
            continue

        if job_data:
            device_name = job_data.get("device") or job_data.get("device_type")
            job_url = f"{url}/scheduler/job/{job_id}"
            # error_msg is always sent by the server, but is None when
            # the job does not have any metadata.
            error_msg = (job_data.get("error_msg") or "").strip()
            if error_msg:
                error_summary[error_msg][device_name].append(job_url)

    print_error_summary(error_summary, summary=True)
    print_error_summary(error_summary, summary=False)
    return 0


def handle(proxy, options, config):
    handlers = {
        "cancel": handle_cancel,
        "autocancel": handle_autocancel,
        "config": handle_config,
        "definition": handle_definition,
        "list": handle_list,
        "logs": handle_logs,
        "queue": handle_queue,
        "resubmit": handle_resubmit,
        "run": handle_run,
        "show": handle_show,
        "submit": handle_submit,
        "validate": handle_validate,
        "wait": handle_wait,
        "find-errors": handle_find_errors,
    }
    return handlers[options.sub_sub_command](proxy, options, config)
