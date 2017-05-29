#!/usr/bin/python3
# -*- coding: utf-8 -*-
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

import time
import yaml


def configure_parser(parser):
    sub = parser.add_subparsers(dest="sub_sub_command", help="Sub commands")

    jobs_logs = sub.add_parser("logs", help="Get logs")
    jobs_logs.add_argument("job_id", help="Job id")
    jobs_logs.add_argument("--no-follow", default=False, action="store_true",
                           help="Do not keep polling until the end of the job")
    jobs_logs.add_argument("--polling", default=5, type=int,
                           help="Polling in seconds, 5s by default")


def help():
    return "Manage jobs"


# Shell colors
COLORS = {"exception": "\033[1;31m]",
          "error": "\033[1;31m",
          "warning": "\033[1;33m",
          "info": "\033[1;37m",
          "debug": "",
          "target": "\033[32m",
          "kbd": "\033[0;35m",
          "results": "\033[1;34m"}
COLORS_END = "\033[0m"


def print_logs(logs):
    for line in logs:
        timestamp = line["dt"].split(".")[0]
        level = line["lvl"]
        if isinstance(line["msg"], dict) and "sending" in line["msg"].keys():
            level = "kbd"
            msg = str(line["msg"]["sending"])
        else:
            msg = str(line["msg"])
        msg = msg.rstrip("\n")

        print("\033[1;30m" + timestamp + "\033[0m " +
              COLORS[level] + msg + COLORS_END)


def handle_logs(proxy, options):
    lines = 0
    while True:
        (finished, data) = proxy.scheduler.jobs.logs(options.job_id, lines)
        logs = yaml.load(str(data), Loader=yaml.CLoader)
        if logs:
            print_logs(logs)
            lines += len(logs)
        # Loop only if the job is not finished
        if finished or options.no_follow:
            return

        # Wait some time
        time.sleep(options.polling)


def handle(proxy, options):
    if options.sub_sub_command == "logs":
        handle_logs(proxy, options)
