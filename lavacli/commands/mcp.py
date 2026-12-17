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

# The mcp module is an optional dependency: every import of it is local, so
# that the other lavacli commands keep working without it installed.
# pylint: disable=import-outside-toplevel

import os
import signal
import sys
import threading
import xmlrpc.client

from lavacli import docs
from lavacli.__about__ import __version__
from lavacli.utils import (
    DEVICE_HEALTHS,
    JOB_HEALTHS,
    JOB_STATES,
    WORKER_HEALTHS,
    exc2str,
    safe_yaml,
    uri_hostname,
)

# Jobs read at most by one filtered jobs_list call
JOBS_SCAN_LIMIT = 5000

_yaml_lock = threading.Lock()


def configure_parser(parser, version):
    parser.add_argument(
        "--transport",
        default="stdio",
        choices=["stdio", "streamable-http"],
        help="MCP transport [default=stdio]",
    )
    parser.add_argument(
        "--host", default="127.0.0.1", help="listening address for streamable-http"
    )
    parser.add_argument(
        "--port", type=int, default=8000, help="listening port for streamable-http"
    )


def help_string():
    return "start a MCP server"


def create_server(options, instance, setup_error=None):
    # Create the MCP server and return it with the arguments for run().
    from mcp.server.mcpserver import MCPServer

    instructions = f"""Read and Write access to the LAVA instance at {instance}.

LAVA runs test jobs on real and virtual boards.

A *job* is submitted against a *device-type* (a model of board, like 'qemu' or
'bcm2711-rpi-4-b'), scheduled on a *device* (one physical board, also called
'DUT' by users) which is attached to a *worker* (the machine driving that
board).

Jobs, devices and workers all carry a *state* (where they are in their
lifecycle) and a *health* (whether they are usable or, for a finished job,
whether it passed).

For each job, a set of results are created. When a job health is COMPLETE,
every steps in the job definition where able to complete and you can inspect
the results to know which tests passed or failed. When a job is INCOMPLETE, one
or multiple steps where not ran properly and the results may be incomplete or
invalid.

Most tools only read the instance. A few change it: job_submit, job_resubmit,
job_cancel, device_type_template_set, device_type_health_check_set,
device_type_update, device_update, device_dictionary_set and worker_update.

A device-type template or a device dictionary is the configuration LAVA uses to
run every job on the matching boards: read the current one and check the
documentation before replacing it, a wrong value breaks every job of that
device-type or device.

Use documentation_list and documentation_fetch to read the official LAVA
documentation before guessing how a field or a job definition works.

To find out why a job is INCOMPLETE, or why its results are wrong, read the
'user/advanced-tutorials/debugging-job' page: it lists the common failures,
how to recognize them in the logs and how to fix them."""
    if setup_error is not None:
        instructions += f"""

lavacli is not set up, every tool using the instance fails with: {setup_error}
Tell the user to create an identity with 'lavacli identities add' (see
'lavacli identities add --help') and to reconnect this server. The
documentation tools still work."""

    server = MCPServer("lavacli", instructions=instructions, version=__version__)
    if options.transport == "stdio":
        return (server, {})
    return (
        server,
        {
            "host": options.host,
            "port": options.port,
            "streamable_http_path": "/",
        },
    )


def to_json(data):
    """Make an XML-RPC answer JSON serializable."""
    if isinstance(data, xmlrpc.client.DateTime):
        return data.value
    if isinstance(data, xmlrpc.client.Binary):
        return data.data.decode("utf-8", errors="replace")
    if isinstance(data, bytes):
        return data.decode("utf-8", errors="replace")
    if isinstance(data, dict):
        return {k: to_json(v) for k, v in data.items()}
    if isinstance(data, (list, tuple)):
        return [to_json(v) for v in data]
    return data


def load_yaml(text):
    """Parse YAML, one thread at a time: the parser is shared."""
    with _yaml_lock:
        return safe_yaml.load(text)


def to_cases(data, metadata):
    """Parse a YAML list of test cases, dropping the bulky metadata."""
    cases = load_yaml(str(data)) or []
    if not metadata:
        for case in cases:
            case.pop("metadata", None)
    return to_json(cases)


def handle(proxy, options, config):
    version = config["version"]
    # Only the hostname: the uri carries the username and the token, which
    # have no reason to be handed over to an LLM.
    instance = uri_hostname(options.uri)

    # Imported here: the mcp module is an optional dependency, every other
    # lavacli command works without it.
    try:
        from mcp.server.mcpserver.exceptions import ToolError
        from mcp.types import ToolAnnotations

        mcp, run_args = create_server(options, instance, config.get("setup_error"))
    except ImportError as exc:
        # Report the real import error: the module is sometimes installed but
        # in a version this command cannot drive.
        print(
            f"Unable to start the MCP server: {exc}\n"
            "The 'mcp' python module, version 2.x, is required by 'lavacli mcp'.\n"
            "Install it with: pip install lavacli[mcp]",
            file=sys.stderr,
        )
        return 1

    if "setup_error" in config:

        class Unconfigured:
            """Stand-in for the proxy: every XML-RPC call reports the setup error."""

            def __getattr__(self, name):
                return self

            def __call__(self, *args):
                raise ToolError(config["setup_error"])

        proxy = Unconfigured()

    # Annotations tell the client what a tool does before it runs it, so that
    # it can ask the user about the few tools changing the instance and leave
    # the others alone.
    def read_only(title):
        """Arguments of mcp.tool() for a tool that only reads the instance."""
        return {
            "title": title,
            "annotations": ToolAnnotations(
                title=title,
                readOnlyHint=True,
                destructiveHint=False,
                idempotentHint=True,
            ),
        }

    def write(title):
        """Arguments of mcp.tool() for a tool that changes the instance."""
        return {
            "title": title,
            "annotations": ToolAnnotations(
                title=title, readOnlyHint=False, destructiveHint=True
            ),
        }

    # The XML-RPC proxy is not reentrant while the server answers requests
    # from several threads.
    lock = threading.Lock()

    def rpc(method, *args):
        """Call an XML-RPC method and return a JSON serializable answer."""
        try:
            with lock:
                return to_json(method(*args))
        except xmlrpc.client.Error as exc:
            raise ToolError(exc2str(exc, options.uri)) from exc

    def worker_device_names(worker):
        """Return the hostnames of the devices of a worker, None for no worker."""
        if worker is None:
            return None
        return set(rpc(proxy.scheduler.workers.show, worker)["devices"])

    ########
    # Jobs #
    ########
    @mcp.tool(**read_only("List jobs"))
    def jobs_list(
        state: str | None = None,
        health: str | None = None,
        start: int = 0,
        limit: int = 25,
        since: int = 0,
        verbose: bool = False,
        device: str | None = None,
        device_type: str | None = None,
        submitter: str | None = None,
        error_type: str | None = None,
        worker: str | None = None,
    ) -> list:
        """List the test jobs of the instance, most recent first.

        Args:
            state: Keep only jobs in this state — one of: SUBMITTED,
                   SCHEDULING, SCHEDULED, RUNNING, CANCELING, FINISHED
            health: Keep only jobs with this health — one of: UNKNOWN,
                    COMPLETE, INCOMPLETE, CANCELED
            start: Skip the N first jobs (default: 0)
            limit: Return at most N jobs (default: 25)
            since: Keep only jobs that finished in the last N minutes
                   (default: 0, no filter). Required with the filters below.
            verbose: Add the error_type and error_msg of failing jobs
                     (default: False)
            device: Keep only the jobs that ran on this device, e.g. 'qemu-01'
            device_type: Keep only the jobs of this device-type, e.g. 'qemu'
            submitter: Keep only the jobs of this user, e.g. 'lava-health'
                       for the health-checks
            error_type: Keep only the jobs that failed with this error type,
                        e.g. 'Infrastructure', 'Job', 'Test'
            worker: Keep only the jobs that ran on the devices attached to this
                    worker, e.g. 'worker-01'. The devices attached now: a
                    device moved from another worker brings its older jobs.

        When filtering per device, device_type, submitter, error_type and
        worker: the jobs of the 'since' window are read here, a page at a time,
        until 'limit' of them match. At most 5000 jobs are read per call: when
        that stops the search, a last entry {"scan_limit_reached": true,
        "scanned": N} is added.  Narrow the window with 'since', 'state' or
        'health' and call again.

        Returns:
            One entry per job with its id, description, submitter, device-type,
            device ('actual_device'), start and end times, state and health.
        """
        if state is not None and state not in JOB_STATES:
            raise ToolError(f"invalid state '{state}': expected one of {JOB_STATES}")
        if health is not None and health not in JOB_HEALTHS:
            raise ToolError(f"invalid health '{health}': expected one of {JOB_HEALTHS}")

        def clean(job):
            # The verbose answer is always requested from the server: it is the
            # only one carrying the device. Drop what was not asked for.
            if not verbose:
                job.pop("error_msg", None)
                job.pop("error_type", None)
            return job

        filters = {
            "actual_device": device,
            "device_type": device_type,
            "submitter": submitter,
            "error_type": error_type,
        }
        filters = {k: v for k, v in filters.items() if v is not None}
        if not filters and worker is None:
            jobs = rpc(
                proxy.scheduler.jobs.list, state, health, start, limit, since, True
            )
            return [clean(job) for job in jobs]

        if since <= 0:
            raise ToolError(
                "'since' is required with device, device_type, submitter, "
                "error_type or worker: every job of the window has to be read"
            )
        worker_devices = worker_device_names(worker)
        matches = []
        skipped = 0
        scanned = 0
        while len(matches) < limit and scanned < JOBS_SCAN_LIMIT:
            jobs = rpc(
                proxy.scheduler.jobs.list, state, health, scanned, 100, since, True
            )
            if not jobs:
                return matches
            # Advance by what the server actually returned, not by what was asked.
            scanned += len(jobs)
            for job in jobs:
                if any(job.get(k) != v for k, v in filters.items()):
                    continue
                if worker_devices is not None and (
                    job.get("actual_device") not in worker_devices
                ):
                    continue
                if skipped < start:
                    skipped += 1
                    continue
                matches.append(clean(job))
                if len(matches) == limit:
                    return matches
        if len(matches) < limit:
            matches.append({"scan_limit_reached": True, "scanned": scanned})
        return matches

    @mcp.tool(**read_only("Job statistics"))
    def jobs_stats(
        since: int = 1440, device_type: str | None = None, worker: str | None = None
    ) -> list:
        """Count the finished jobs of every device, to rank them by failure rate.

        Use it instead of paging through jobs_list to find out which devices
        fail the most: the jobs are counted here, only one line per device is
        returned.

        Args:
            since: Count the jobs that finished in the last N minutes
                   (default: 1440, the last 24 hours)
            device_type: Keep only the devices of this device-type
                         (default: every device-type)
            worker: Keep only the devices attached to this worker
                    (default: every worker)

        Returns:
            One entry per device, the highest failure rate first, with its
            'device', 'device_type', the number of 'total', 'complete',
            'incomplete' and 'canceled' jobs, the 'failure_rate' (incomplete
            out of complete + incomplete, canceled jobs left out) and
            'error_types', the number of incomplete jobs per error type
            (Infrastructure, Job, Test, ...). Look at the failing jobs of one
            device with jobs_list(device=..., health='INCOMPLETE', since=...,
            verbose=True).
        """
        if since <= 0:
            raise ToolError("'since' should be a positive number of minutes")
        worker_devices = worker_device_names(worker)
        stats = {}
        start = 0
        while True:
            jobs = rpc(
                proxy.scheduler.jobs.list, "FINISHED", None, start, 100, since, True
            )
            if not jobs:
                break
            # Advance by what the server actually returned, not by what was asked.
            start += len(jobs)
            for job in jobs:
                if device_type is not None and job.get("device_type") != device_type:
                    continue
                # Jobs canceled before being scheduled never got a device.
                device = job.get("actual_device")
                if not device:
                    continue
                if worker_devices is not None and device not in worker_devices:
                    continue
                entry = stats.setdefault(
                    device,
                    {
                        "device": device,
                        "device_type": job.get("device_type"),
                        "total": 0,
                        "complete": 0,
                        "incomplete": 0,
                        "canceled": 0,
                        "error_types": {},
                    },
                )
                entry["total"] += 1
                health = (job.get("health") or "").lower()
                if health in ("complete", "incomplete", "canceled"):
                    entry[health] += 1
                if health == "incomplete":
                    error_type = job.get("error_type") or "Unknown"
                    entry["error_types"][error_type] = (
                        entry["error_types"].get(error_type, 0) + 1
                    )

        for entry in stats.values():
            ran = entry["complete"] + entry["incomplete"]
            entry["failure_rate"] = round(entry["incomplete"] / ran, 4) if ran else 0.0
        return sorted(
            stats.values(),
            key=lambda e: (e["failure_rate"], e["incomplete"]),
            reverse=True,
        )

    @mcp.tool(**read_only("Show job"))
    def job_show(job_id: str) -> dict:
        """Show the details of one test job.

        Args:
            job_id: Job id, e.g. '1234' or '1234.0' for a multinode sub-job

        Returns:
            The job id, description, submitter, device-type, device, state,
            health, timings and, when it failed, its failure comment and
            error type.
        """
        return rpc(proxy.scheduler.jobs.show, job_id)

    @mcp.tool(**read_only("Job definition"))
    def job_definition(job_id: str) -> str:
        """Return the yaml definition submitted for one test job.

        This is what the job was asked to do: the images deployed, the boot
        method and the test suites.

        Args:
            job_id: Job id, e.g. '1234'
        """
        return str(rpc(proxy.scheduler.jobs.definition, job_id))

    @mcp.tool(**read_only("Job configuration"))
    def job_config(job_id: str) -> dict:
        """Return the configuration files the dispatcher used to run one job.

        Use it to rule out a misconfiguration of the device or of the worker:
        these are the files as the dispatcher received them, after LAVA
        rendered the device dictionary and the device-type template.

        Args:
            job_id: Job id, e.g. '1234'

        Returns:
            'definition' (the job definition, split per role for multinode),
            'device' (the rendered device configuration), 'dispatcher' (the
            worker configuration), 'env' and 'env_dut' (the environment
            variables of the worker and of the board). A file the job did not
            use is null.
        """
        names = ("definition", "device", "dispatcher", "env", "env_dut")
        return dict(zip(names, rpc(proxy.scheduler.jobs.configuration, job_id)))

    @mcp.tool(**read_only("Job logs"))
    def job_logs(job_id: str, start: int = 0, limit: int = 100) -> dict:
        """Return the logs of one test job.

        Use it to find out what actually happened on the board: the serial
        output, the commands LAVA sent and the errors it hit.

        Jobs log up to tens of thousands of lines. When a job fails, the
        error is usually at the end of the log: start with start=-100 to get
        the last 100 lines.

        To read the whole log:

        * in chunks: call with start=0, then again with start increased by
          the 'count' of the previous answer. The end of the log is reached
          when 'count' is lower than 'limit'.
        * in one call: set limit=0, every line from start to the end is
          returned. Keep it for short logs (see 'total'): a long log can
          exceed what the client accepts in a single answer.

        Args:
            job_id: Job id, e.g. '1234'
            start: First log line to return (default: 0). A negative value
                   counts from the end of the log: -100 for the last 100
                   lines.
            limit: How many lines to return (default: 100), 0 to return every
                   line up to the end of the log.

        Returns:
            'finished' tells whether the job is over (when False, more lines
            will show up later), 'total' is the number of lines of the log
            (missing before LAVA 2026.10 unless start is negative), 'start'
            and 'count' locate the returned lines, and each entry of 'logs'
            has 'dt' (timestamp), 'lvl' (one of exception, error, warning,
            info, debug, target, input, feedback, results) and 'msg'.
            'target' is the board output. 'input' is the content written to
            the board serial by LAVA.
        """
        # scheduler.jobs.logs_count was added in LAVA 2026.10
        total = None
        if version >= (2026, 10):
            total = rpc(proxy.scheduler.jobs.logs_count, job_id)

        if start < 0:
            if total is None:
                # Download the whole log and keep the requested lines from the
                # end of the buffer.
                finished, data = rpc(proxy.scheduler.jobs.logs, job_id, 0, None)
                logs = load_yaml(str(data)) or []
                total = len(logs)
                start = max(0, total + start)
                logs = logs[start : start + limit if limit else None]
            else:
                # The number of log lines is known, request only the end
                start = max(0, total + start)
                finished, data = rpc(
                    proxy.scheduler.jobs.logs,
                    job_id,
                    start,
                    start + limit if limit else None,
                )
                logs = load_yaml(str(data)) or []
        else:
            # Download the requested chunk
            finished, data = rpc(
                proxy.scheduler.jobs.logs,
                job_id,
                start,
                start + limit if limit else None,
            )
            logs = load_yaml(str(data)) or []
        answer = {
            "finished": finished,
            "start": start,
            "count": len(logs),
            "logs": to_json(logs),
        }
        if total is not None:
            answer["total"] = total
        return answer

    @mcp.tool(**read_only("Find job errors"))
    def job_find_errors(job_id: str, limit: int = 100) -> dict:
        """Return the errors logged by one test job.

        A shortcut to the cause of a failure: only the log lines with the
        'error' or 'exception' level are returned. Read the lines before them
        with job_logs(start=line - 50, limit=50): the error is usually the
        consequence of what the board printed just before.

        Args:
            job_id: Job id, e.g. '1234'
            limit: Return at most the N last errors (default: 100), 0 for
                   every error

        Returns:
            'total' is the number of lines of the log, 'count' the number of
            errors found and each entry of 'errors' has 'line' (its index in
            the log, for job_logs), 'dt', 'lvl' and 'msg'.
        """
        if limit < 0:
            raise ToolError("'limit' should be a positive number")
        _, data = rpc(proxy.scheduler.jobs.logs, job_id, 0, None)
        logs = load_yaml(str(data)) or []
        errors = [
            {"line": index, **entry}
            for index, entry in enumerate(logs)
            if entry.get("lvl") in ("error", "exception")
        ]
        return {
            "total": len(logs),
            "count": len(errors),
            "errors": to_json(errors[-limit:] if limit else errors),
        }

    @mcp.tool(**read_only("Validate job definition"))
    def job_validate(definition: str, strict: bool = False) -> dict:
        """Check a job definition against the schema of the instance.

        Nothing is submitted. Call it before job_submit: a definition the
        schema refuses is rejected at submission time anyway.

        Args:
            definition: The yaml job definition
            strict: Also refuse the keys the schema does not know about
                    (default: False)

        Returns:
            'valid', and for an invalid definition 'path' (the faulty key)
            and 'msg' (why it is refused).
        """
        ret = rpc(proxy.scheduler.jobs.validate, definition, strict)
        if not ret:
            return {"valid": True}
        return {"valid": False, "path": ret.get("path"), "msg": ret.get("msg")}

    @mcp.tool(**read_only("Job queue"))
    def jobs_queue(device_types: list[str] | None = None, limit: int = 25) -> list:
        """List the jobs waiting for a device to become available.

        Args:
            device_types: Only queue the jobs requesting these device-types
                          (default: every device-type)
            limit: Return at most N jobs (default: 25)
        """
        return rpc(proxy.scheduler.jobs.queue, device_types or None, 0, limit)

    @mcp.tool(**write("Submit job"))
    def job_submit(definition: str) -> dict:
        """Submit a new test job to the instance.

        The job is queued: the scheduler runs it once a device of the
        requested device-type is free. Follow it with job_show and job_logs.

        Writing a definition from scratch rarely works: start from the
        job_definition of a job that ran on the same device-type, or read the
        documentation of the job definition format first. Check it with
        job_validate before submitting.

        Args:
            definition: The yaml job definition

        Returns:
            'job_ids', the ids of the jobs that were created: one, or one per
            role for a multinode definition.
        """
        job_ids = rpc(proxy.scheduler.jobs.submit, definition)
        if not isinstance(job_ids, list):
            job_ids = [job_ids]
        return {"job_ids": [str(job_id) for job_id in job_ids]}

    @mcp.tool(**write("Cancel job"))
    def job_cancel(job_id: str) -> str:
        """Cancel one test job.

        The job moves to the CANCELING state, then ends up FINISHED with the
        CANCELED health. A job that already finished cannot be canceled.

        Args:
            job_id: Job id, e.g. '1234' or '1234.0' for a multinode sub-job
        """
        rpc(proxy.scheduler.jobs.cancel, job_id)
        return f"job {job_id} canceled"

    @mcp.tool(**write("Resubmit job"))
    def job_resubmit(job_id: str) -> dict:
        """Submit again the definition of an existing test job.

        Use it to retry a job that failed because of the infrastructure: the
        new job runs the very same definition, on any device of the
        device-type. Follow it with job_show and job_logs.

        Args:
            job_id: Job id, e.g. '1234'

        Returns:
            'job_ids', the ids of the jobs that were created: one, or the
            multinode job id for a multinode job.
        """
        job_ids = rpc(proxy.scheduler.jobs.resubmit, job_id)
        if not isinstance(job_ids, list):
            job_ids = [job_ids]
        return {"job_ids": [str(job_id) for job_id in job_ids]}

    ###########
    # Results #
    ###########
    @mcp.tool(**read_only("Job test suites"))
    def job_suites(job_id: str) -> list:
        """List the test suites of one finished test job.

        A job stores its results as test cases grouped in test suites. LAVA
        adds a 'lava' suite holding the result of every action it ran, next
        to one suite per test definition of the job.

        Args:
            job_id: Job id, e.g. '1234'

        Returns:
            One entry per suite with its 'name', its database 'id' and the
            'job' it belongs to. Feed a name to job_results.
        """
        suites = rpc(proxy.results.get_testjob_suites_list_yaml, job_id)
        return to_json(load_yaml(str(suites)) or [])

    @mcp.tool(**read_only("Job results"))
    def job_results(
        job_id: str,
        suite: str | None = None,
        case: str | None = None,
        start: int = 0,
        limit: int = 100,
        metadata: bool = False,
    ) -> dict:
        """List the test case results of one test job.

        Narrow it down the way the 'lavacli results' command does: the whole
        job, one of its suites, or a single test case.

        Args:
            job_id: Job id, e.g. '1234'
            suite: Keep only this suite, as named by job_suites, e.g. 'lava'
                   (default: every suite of the job)
            case: Keep only this test case, as named by a previous call.
                  Requires 'suite'.
            start: Skip the N first test cases (default: 0)
            limit: Return at most N test cases (default: 100)
            metadata: Keep the per-case metadata, which is bulky but holds
                      the details of a failure. Turn it on once narrowed
                      down to the failing case (default: False)

        Returns:
            'start' and 'count' locate the returned cases and 'total' counts
            the cases of the whole job, or is null when 'suite' asked the
            server for a single page: there, keep paging while 'count'
            equals 'limit'. Each entry of 'results' has its 'name', 'suite',
            'result' (pass, fail, skip or unknown), 'measurement' and 'unit'
            when the test recorded one, 'url' and the log lines it came from.
        """
        if case is not None:
            if suite is None:
                raise ToolError("'suite' is required to name a 'case'")
            data = rpc(proxy.results.get_testcase_results_yaml, job_id, suite, case)
            cases = to_cases(data, metadata)
            return {
                "start": 0,
                "count": len(cases),
                "total": len(cases),
                "results": cases,
            }

        if suite is not None:
            # The server pages this one, so the total is not known.
            data = rpc(
                proxy.results.get_testsuite_results_yaml, job_id, suite, limit, start
            )
            cases = to_cases(data, metadata)
            return {
                "start": start,
                "count": len(cases),
                "total": None,
                "results": cases,
            }

        # The whole job comes as one answer: page through it here.
        data = rpc(proxy.results.get_testjob_results_yaml, job_id)
        cases = to_cases(data, metadata)
        page = cases[start : start + limit] if limit else cases[start:]
        return {
            "start": start,
            "count": len(page),
            "total": len(cases),
            "results": page,
        }

    @mcp.tool(**read_only("Job metadata"))
    def job_metadata(job_id: str) -> dict:
        """Return the metadata of one test job.

        Mixes what the job definition declared with what LAVA recorded while
        running it: the git revisions of the test definitions, the boot
        commands, the images deployed.

        Args:
            job_id: Job id, e.g. '1234'
        """
        return rpc(proxy.results.get_testjob_metadata, job_id)

    ################
    # Device types #
    ################
    @mcp.tool(**read_only("List device-types"))
    def device_types_list(all_device_types: bool = False) -> list:
        """List the device-types of the instance.

        A device-type is a model of board. Jobs request a device-type, the
        scheduler then picks one of its devices.

        Args:
            all_device_types: Include the device-types without any device
                              (default: False)

        Returns:
            One entry per device-type with its name and the number of devices
            that are installed, idle and busy.
        """
        return rpc(proxy.scheduler.device_types.list, all_device_types)

    @mcp.tool(**read_only("Show device-type"))
    def device_type_show(name: str) -> dict:
        """Show the details of one device-type.

        Args:
            name: Device-type name, e.g. 'qemu'

        Returns:
            The name, description, aliases, health-check settings and the
            number of devices of this device-type.
        """
        return rpc(proxy.scheduler.device_types.show, name)

    @mcp.tool(**read_only("Device-type devices"))
    def device_type_devices(name: str, health: str | None = None) -> list:
        """List the devices of one device-type.

        Args:
            name: Device-type name, e.g. 'qemu'
            health: Keep only the devices with this health — one of: UNKNOWN,
                    MAINTENANCE, GOOD, BAD, LOOPING, RETIRED
        """
        return rpc(proxy.scheduler.device_types.devices, name, health)

    @mcp.tool(**read_only("Device-type template"))
    def device_type_template(name: str) -> str:
        """Return the jinja2 template of one device-type.

        The template is the configuration shared by every device of the
        device-type: the boot and deploy methods it supports, its timeouts
        and its default bootloader settings. Each device extends it with its
        own device dictionary, so read both to know how a device is really
        configured.

        A device-type template is generic to every devices of this type while
        the device dictionary is board specific.

        Args:
            name: Device-type name, e.g. 'qemu'
        """
        return str(rpc(proxy.scheduler.device_types.get_template, name))

    @mcp.tool(**write("Set device-type template"))
    def device_type_template_set(name: str, template: str) -> str:
        """Replace the jinja2 template of one device-type.

        The template is picked up by every job started from then on, on every
        device of the device-type at once: read the current one with
        device_type_template and keep everything that is not being changed.

        Args:
            name: Device-type name, e.g. 'qemu'
            template: The whole jinja2 template, not a patch of it
        """
        rpc(proxy.scheduler.device_types.set_template, name, template)
        return f"template of device-type '{name}' updated"

    @mcp.tool(**read_only("Device-type health-check"))
    def device_type_health_check(name: str) -> str:
        """Return the health-check job definition of one device-type.

        The health-check is the job LAVA submits by itself, on a schedule, to
        tell whether the devices of this device-type still work. A device
        failing it goes to the BAD health and stops taking jobs.

        Not every device-type has one: the call fails when there is none.

        Args:
            name: Device-type name, e.g. 'qemu'
        """
        return str(rpc(proxy.scheduler.device_types.get_health_check, name))

    @mcp.tool(**write("Set device-type health-check"))
    def device_type_health_check_set(name: str, definition: str) -> str:
        """Replace the health-check job definition of one device-type.

        The health-check is used for every health-check started from then on,
        on every device of the device-type at once: a broken one sends every
        device to the BAD health. Read the current one with
        device_type_health_check and keep everything that is not being
        changed. Check the new definition with job_validate before setting
        it.

        Args:
            name: Device-type name, e.g. 'qemu'
            definition: The whole yaml job definition, not a patch of it. An
                        empty definition removes the health-check.
        """
        rpc(proxy.scheduler.device_types.set_health_check, name, definition)
        if not definition:
            return f"health-check of device-type '{name}' removed"
        return f"health-check of device-type '{name}' updated"

    @mcp.tool(**write("Update device-type"))
    def device_type_update(
        name: str,
        description: str | None = None,
        display: bool | None = None,
        owners_only: bool | None = None,
        health_frequency: int | None = None,
        health_denominator: str | None = None,
        health_disabled: bool | None = None,
    ) -> str:
        """Update the properties of one device-type.

        Only the given properties are changed. Disabling the health-checks
        stops LAVA from noticing a broken device: the devices keep taking
        jobs and failing them.

        Args:
            name: Device-type name, e.g. 'qemu'
            description: New description
            display: Whether the device-type is shown in the web UI
            owners_only: Whether the devices are only visible to their owners
            health_frequency: Run a health-check every N hours or jobs, see
                              'health_denominator'
            health_denominator: Unit of 'health_frequency' — one of: hours,
                                jobs
            health_disabled: Stop running the health-checks of this
                             device-type
        """
        if health_denominator is not None and health_denominator not in (
            "hours",
            "jobs",
        ):
            raise ToolError(
                f"invalid health_denominator '{health_denominator}': "
                "expected 'hours' or 'jobs'"
            )
        if health_frequency is not None and health_frequency <= 0:
            raise ToolError("'health_frequency' should be a positive number")
        rpc(
            proxy.scheduler.device_types.update,
            name,
            description,
            display,
            owners_only,
            health_frequency,
            health_denominator,
            health_disabled,
        )
        return f"device-type '{name}' updated"

    ###########
    # Devices #
    ###########
    @mcp.tool(**read_only("List devices"))
    def devices_list(all_devices: bool = False) -> list:
        """List the devices of the instance.

        A device is one board, attached to a worker and running the jobs
        submitted for its device-type.

        Args:
            all_devices: Include the retired devices (default: False)

        Returns:
            One entry per device with its hostname, device-type, state,
            health and current job.
        """
        return rpc(proxy.scheduler.devices.list, all_devices)

    @mcp.tool(**read_only("Show device"))
    def device_show(name: str) -> dict:
        """Show the details of one device.

        Args:
            name: Device hostname, e.g. 'qemu-01'

        Returns:
            The hostname, device-type, state, health, description, worker,
            tags, current job and whether a device dictionary is set.
        """
        return rpc(proxy.scheduler.devices.show, name)

    @mcp.tool(**write("Update device"))
    def device_update(
        name: str,
        health: str | None = None,
        description: str | None = None,
        worker: str | None = None,
        device_type: str | None = None,
        user: str | None = None,
        group: str | None = None,
        public: bool | None = None,
        reason: str | None = None,
    ) -> dict:
        """Update the properties of one device.

        Only the given properties are changed. Setting the health to
        MAINTENANCE or RETIRED stops the device from taking new jobs, but does
        not cancel the job it is running: the answer gives that job, which
        should only be canceled with job_cancel when the user asked for it.
        Setting the health to UNKNOWN makes LAVA run a health-check before any
        other job.

        Args:
            name: Device hostname, e.g. 'qemu-01'
            health: New health — one of: GOOD, UNKNOWN, LOOPING, BAD,
                    MAINTENANCE, RETIRED
            description: New description
            worker: Hostname of the worker the device is attached to
            device_type: New device-type. Ignored by servers older than
                         2022.4.
            user: Username of the owner, exclusive with 'group'
            group: Name of the group owning the device, exclusive with 'user'
            public: Whether every user can see the device
            reason: Why the health changed, kept in the device history.
                    Ignored by servers older than 2025.12.

        Returns:
            'device', and for the MAINTENANCE and RETIRED healths
            'current_job', the id of the job still running on the device or
            null.
        """
        if health is not None and health not in DEVICE_HEALTHS:
            raise ToolError(
                f"invalid health '{health}': expected one of {DEVICE_HEALTHS}"
            )
        if user is not None and group is not None:
            raise ToolError("'user' and 'group' are exclusive")
        args = [name, worker, user, group, public, health, description]
        if version >= (2022, 4):
            args.append(device_type)
        if version >= (2025, 12):
            args.append(reason)
        rpc(proxy.scheduler.devices.update, *args)
        answer = {"device": name}
        if health in ("MAINTENANCE", "RETIRED"):
            device = rpc(proxy.scheduler.devices.show, name)
            answer["current_job"] = device["current_job"]
        return answer

    @mcp.tool(**read_only("Device dictionary"))
    def device_dictionary(name: str, render: bool = True) -> str:
        """Return the device dictionary of one device.

        The dictionary holds the per-device configuration the dispatcher
        needs: the power commands, the serial connection and the bootloader
        settings.

        Args:
            name: Device hostname, e.g. 'qemu-01'
            render: Render the jinja2 template into the final yaml
                    configuration, instead of returning the template
                    (default: True)
        """
        return str(rpc(proxy.scheduler.devices.get_dictionary, name, render, None))

    @mcp.tool(**write("Set device dictionary"))
    def device_dictionary_set(name: str, config: str) -> str:
        """Replace the device dictionary of one device.

        The dictionary is picked up by every job started on that device from
        then on: read the current one with device_dictionary(render=False),
        which returns the jinja2 source this tool expects back, and keep
        everything that is not being changed.

        Args:
            name: Device hostname, e.g. 'qemu-01'
            config: The whole jinja2 dictionary, not a patch of it. It extends
                    the template of the device-type, so it usually starts with
                    '{% extends "qemu.jinja2" %}'.
        """
        if not rpc(proxy.scheduler.devices.set_dictionary, name, config):
            raise ToolError(f"unable to set the dictionary of device '{name}'")
        return f"dictionary of device '{name}' updated"

    ###########
    # Workers #
    ###########
    @mcp.tool(**read_only("List workers"))
    def workers_list(all_workers: bool = False) -> list:
        """List the workers of the instance.

        A worker is a machine running lava-dispatcher: it drives the devices
        attached to it and runs their jobs.

        Args:
            all_workers: Include the retired workers (default: False).
                         Ignored by servers older than 2023.3.
        """
        if version >= (2023, 3):
            return rpc(proxy.scheduler.workers.list, all_workers)
        return rpc(proxy.scheduler.workers.list)

    @mcp.tool(**read_only("Show worker"))
    def worker_show(name: str) -> dict:
        """Show the details of one worker.

        Args:
            name: Worker hostname, e.g. 'worker-01'

        Returns:
            The hostname, description, state, health, the devices attached to
            it and the last time it pinged the server.
        """
        worker = rpc(proxy.scheduler.workers.show, name)
        # The token lets anyone holding it act as the worker: it has no
        # reason to be handed over to an LLM.
        worker.pop("token", None)
        return worker

    @mcp.tool(**read_only("Worker configuration"))
    def worker_config(name: str) -> dict:
        """Return the configuration files of one worker, as stored now.

        These are the files the next jobs on the devices of this worker will
        run with: compare them with job_config, the files a past job ran
        with, to tell whether the worker configuration changed since.

        Args:
            name: Worker hostname, e.g. 'worker-01'

        Returns:
            'dispatcher' (the lava-dispatcher configuration), 'env' and
            'env_dut' (the environment variables of the worker and of the
            boards). A file the worker does not have is null.
        """
        getters = {
            "dispatcher": "get_config",
            "env": "get_env",
            "env_dut": "get_env_dut",
        }
        files = {}
        for key, getter in getters.items():
            try:
                files[key] = str(rpc(getattr(proxy.scheduler.workers, getter), name))
            except ToolError as exc:
                # A missing file is a 404, every other error is reported.
                cause = exc.__cause__
                if not (
                    isinstance(cause, xmlrpc.client.Fault) and cause.faultCode == 404
                ):
                    raise
                files[key] = None
        # An unknown worker is a 404 as well: report it instead of three
        # missing files.
        if None in files.values():
            rpc(proxy.scheduler.workers.show, name)
        return files

    @mcp.tool(**write("Update worker"))
    def worker_update(
        name: str,
        health: str | None = None,
        description: str | None = None,
        job_limit: int | None = None,
    ) -> dict:
        """Update the properties of one worker.

        Only the given properties are changed. A worker in MAINTENANCE or
        RETIRED does not start new jobs on any of its devices, but does not
        cancel the jobs they are running: the answer gives those jobs, which
        should only be canceled with job_cancel when the user asked for it.

        Args:
            name: Worker hostname, e.g. 'worker-01'
            health: New health — one of: ACTIVE, MAINTENANCE, RETIRED
            description: New description
            job_limit: Maximum number of jobs running at once on the worker,
                       0 for no limit. Ignored by servers older than 2020.1.

        Returns:
            'worker', and for the MAINTENANCE and RETIRED healths
            'running_jobs', the mapping of device hostname -> id of the job
            still running on it.
        """
        if health is not None and health not in WORKER_HEALTHS:
            raise ToolError(
                f"invalid health '{health}': expected one of {WORKER_HEALTHS}"
            )
        if job_limit is not None and job_limit < 0:
            raise ToolError("'job_limit' should be a positive number")
        args = [name, description, health]
        if version >= (2020, 1):
            args.append(job_limit)
        rpc(proxy.scheduler.workers.update, *args)
        answer = {"worker": name}
        if health in ("MAINTENANCE", "RETIRED"):
            devices = worker_device_names(name)
            answer["running_jobs"] = {
                device["hostname"]: device["current_job"]
                for device in rpc(proxy.scheduler.devices.list)
                if device["hostname"] in devices and device["current_job"] is not None
            }
        return answer

    ########
    # Tags #
    ########
    @mcp.tool(**read_only("List tags"))
    def tags_list() -> list:
        """List the device tags of the instance.

        A tag marks a hardware feature of some devices of a device-type, like
        a USB stick or a display. A job listing tags in its definition only
        runs on a device carrying all of them: a job requiring a tag no idle
        device carries waits in the queue.

        Returns:
            One entry per tag with its 'name' and 'description'.
        """
        return rpc(proxy.scheduler.tags.list)

    @mcp.tool(**read_only("Show tag"))
    def tag_show(name: str) -> dict:
        """Show one device tag and the devices carrying it.

        Args:
            name: Tag name, e.g. 'usb-stick'

        Returns:
            The 'name', 'description' and 'devices' (hostnames) of the tag.
        """
        return rpc(proxy.scheduler.tags.show, name)

    ##########
    # System #
    ##########
    @mcp.tool(**read_only("System information"))
    def system_info() -> dict:
        """Tell which LAVA instance this server talks to, and as whom.

        Call it when a tool is refused: the tools act with the permissions of
        'user', and an anonymous user (null) can only read public data.

        Returns:
            'instance' (hostname), 'version' (the LAVA version it runs) and
            'user' (the username the tools act as, null for anonymous).
        """
        return {
            "instance": instance,
            "version": config.get("server_version"),
            "user": rpc(proxy.system.whoami),
        }

    #################
    # Documentation #
    #################
    # The documentation of the release the instance runs, or the development
    # branch for a development build. The version string is needed: the
    # parsed version drops the '.devNNNN' suffix of development builds.
    doc_ref = docs.ref_for_version(config.get("server_version"))

    @mcp.tool(**read_only("List documentation pages"))
    def documentation_list() -> dict[str, str]:
        """List the pages of the official LAVA documentation.

        The pages are the ones of the LAVA version this instance runs.

        Returns:
            A mapping of page name -> page title. Page names are the argument
            expected by documentation_fetch, e.g. 'admin/first-steps'.
        """
        try:
            return docs.pages(doc_ref)
        except (OSError, ValueError) as exc:
            raise ToolError(f"unable to list the documentation: {exc}") from exc

    @mcp.tool(**read_only("Fetch documentation page"))
    def documentation_fetch(page: str) -> str:
        """Download one page of the official LAVA documentation, as markdown.

        Covers the job definition format, the test definitions, the device
        dictionaries, the scheduler and the administration of an instance.

        Args:
            page: Page name from documentation_list, e.g.
                  'user/basic-tutorials/job-definition'
        """
        try:
            return docs.fetch(page, doc_ref)
        except (OSError, ValueError) as exc:
            raise ToolError(str(exc)) from exc

    ###########
    # Prompts #
    ###########
    def scope(device_type, worker):
        """Describe the devices a prompt is restricted to."""
        parts = []
        if device_type:
            parts.append(f"of the device-type '{device_type}'")
        if worker:
            parts.append(f"attached to the worker '{worker}'")
        return " ".join(parts)

    def scope_filters(device_type, worker):
        """Render the filters of a prompt as tool arguments."""
        return "".join(
            f", {key}='{value}'"
            for key, value in (("device_type", device_type), ("worker", worker))
            if value
        )

    @mcp.prompt()
    def devices_status(
        hours: int = 24, device_type: str | None = None, worker: str | None = None
    ) -> str:
        """Report the status of the devices from the jobs of the last hours.

        Args:
            hours: Look at the jobs that finished in the last N hours
                   (default: 24)
            device_type: Only look at the devices of this device-type
            worker: Only look at the devices attached to this worker
        """
        since = hours * 60
        devices = scope(device_type, worker)
        filters = scope_filters(device_type, worker)
        return f"""Look at the jobs that finished in the last {hours} hours on the \
LAVA instance at {instance}{" for the devices " + devices if devices else ""}. \
Group the failures by root cause and, for each group, tell me which \
device-types and devices are affected and whether it looks like an \
infrastructure or a test issue. Then tell me which devices fail the most.

1. Read the documentation with \
documentation_fetch(page='user/advanced-tutorials/debugging-job'): it lists \
the common failures and how to recognize them in the logs.
2. Rank the devices with jobs_stats(since={since}{filters}). Rank them by \
failure rate, not by number of failures: a device running many jobs fails more \
often without being worse than the others.
3. List the failing jobs with jobs_list(health='INCOMPLETE', since={since}, \
verbose=True{filters}). Keep reading while the answer is full, and never take \
an answer ending with 'scan_limit_reached' for the complete list.
4. For each failure, find the errors of its log with job_find_errors, then \
read the lines before them with job_logs(start=line - 50, limit=50): the \
error is usually the consequence of what the board printed just before. When \
no error was logged, read the end of the log with job_logs(start=-100) and, \
when that is not enough, the lines before. Read job_definition to know what \
was under test (the images, the firmware or kernel builds) and device_show \
to know whether the device is still usable.
5. Group the failures by root cause, from what the logs show, not from the \
error_type or the error_msg alone: LAVA sometimes labels a dead board or a \
power failure as a Test error.
6. Decide between infrastructure and test for each group:
   * a health-check (submitter 'lava-health') runs a known-good image: when it \
fails, suspect the board, its power control or its serial line;
   * compare the failing device with the other devices of its device-type, \
with jobs_list(device_type=..., since={since}) or jobs_stats: a failure seen on \
one board only points at that board, the same failure on every board points at \
the job or the software under test;
   * compare the devices of the same worker: failures shared by every device \
of a worker point at the worker, failures of a few devices at their own \
hardware or configuration;
   * failures of many devices within a few minutes point at a shared \
resource, like a download server or the network.
   When a device shows hardware or power failures, read its \
device_dictionary(render=False): a wrong value (port, serial number, \
command copied from another device) explains failures that the logs alone do \
not. The dictionary may have changed since: job_config gives the device \
configuration the failing job really ran with, and the configuration and \
environment of its worker.
7. When the window holds too few failures to tell, say so and widen it.

Answer with one section per root cause (the jobs, device-types and devices \
affected, what happened, the infrastructure or test verdict and why, how \
confident you are), then a table of the devices ranked by failure rate and \
the next steps. The next steps may propose to put the broken devices in \
maintenance with device_update(health='MAINTENANCE', reason=...). Do not \
change the instance: no job submission, cancellation, health or configuration \
change without asking first."""

    @mcp.prompt()
    def device_dictionaries_review(
        device_type: str | None = None, worker: str | None = None
    ) -> str:
        """Look for mistakes in the device dictionaries of the devices.

        Args:
            device_type: Only review the devices of this device-type
            worker: Only review the devices attached to this worker
        """
        devices = scope(device_type, worker)
        filters = scope_filters(device_type, worker)
        if device_type:
            listing = f"device_type_devices(name='{device_type}')"
        else:
            listing = "devices_list()"
        if worker:
            listing += f", keeping the devices listed by worker_show(name='{worker}')"
        return f"""Look at the device dictionary of every \
device{" " + devices if devices else ""} of the LAVA instance at {instance} \
and find the configuration mistakes, like a value copied from another device \
and never updated.

1. List the devices with {listing}. Leave out the retired devices.
2. Read the dictionary of each one with device_dictionary(render=False): it \
holds the per-device values, without the device-type template around them.
3. Within each device-type, compare the values of every device, line by line. \
A device usually differs from its siblings only by its own resources: a value \
that matches a sibling's resource, or a command not using the device's own \
values, is suspicious. For instance a power or reset command reaching another \
device's port, or a serial number that is not the one the device declares \
elsewhere in its dictionary. Check if the two devices are on the same worker \
or not as two devices on two different workers, might use the exact same \
commands. \
4. Across every device read, look for a physical resource assigned to two \
devices: servo or debug ports, serial numbers of the boards and the debug \
cables, console ports on each worker, PDU outlets and relays, USB hub ports, \
SD-mux ids, IP and MAC addresses.
5. Also report the commands that cannot work: an empty power-off command, a \
reset that never powers the board off, a command that only echoes.
6. For each suspicious device, check with jobs_stats(since=10080{filters}) and \
jobs_list(device=..., health='INCOMPLETE', since=10080, verbose=True) whether \
it fails, and whether the wrong value is in use: job_config gives the device \
configuration a failing job really ran with, and its logs show the commands \
that were run.

Answer with a table of the findings ranked by severity: a bug causing \
failures, a mistake not failing yet, probably deliberate, cosmetic. For each \
one, give the devices, the faulty lines and the value they should have when \
it is known. Say how many dictionaries were read and which checks found \
nothing. Do not change any device dictionary: propose the fix and wait for a \
confirmation."""

    # Could be removed once
    # https://github.com/modelcontextprotocol/python-sdk/issues/2663 is merged
    signal.signal(signal.SIGINT, lambda *_: os._exit(0))
    mcp.run(options.transport, **run_args)
    return 0
