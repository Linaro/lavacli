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


def configure_parser(parser):
    sub = parser.add_subparsers(dest="sub_sub_command", help="Sub commands")
    workers_add = sub.add_parser("add", help="Add a worker")
    workers_add.add_argument("hostname", type=str,
                             help="Hostname of the worker")
    workers_add.add_argument("--description", type=str, default=None,
                             help="Worker description")
    workers_add.add_argument("--disabled", action="store_true",
                             default=False, help="Create a disabled worker")

    # "add"
    update_parser = sub.add_parser("update", help="Update worker properties")
    update_parser.add_argument("hostname", type=str,
                               help="Hostname of the worker")

    # "config"
    # TODO: get and set the configuration in /etc/lava-server/dispatcher.d/

    # "details"
    workers_details = sub.add_parser("details", help="Details of a worker")
    workers_details.add_argument("hostname", help="Hostname of the worker")

    # "list"
    workers_list = sub.add_parser("list", help="List workers")

    # "update"
    update_parser.add_argument("--description", type=str, default=None,
                               help="Worker description")
    display = update_parser.add_mutually_exclusive_group()
    display.add_argument("--disable", action="store_false",
                         default=None, dest="display",
                         help="Disable the worker")
    display.add_argument("--enable", action="store_true",
                         default=None, dest="display",
                         help="Enable the worker")


def help():
    return "Manage workers"


def handle_add(proxy, options):
    proxy.scheduler.workers.add(options.hostname,
                                options.description,
                                options.disabled)


def handle_details(proxy, options):
    worker = proxy.scheduler.workers.details(options.hostname)
    print("hostname    : %s" % worker["hostname"])
    print("description : %s" % worker["description"])
    print("master      : %s" % worker["master"])
    print("hidden      : %s" % worker["hidden"])
    print("devices     : %s" % worker["devices"])


def handle_list(proxy, options):
    workers = proxy.scheduler.workers.list()
    for worker in workers:
        # TODO: improve printing
        print(worker)


def handle_update(proxy, options):
    proxy.scheduler.workers.update(options.hostname,
                                   options.description,
                                   not options.display)


def handle(proxy, options):
    if options.sub_sub_command == "add":
        handle_add(proxy, options)
    elif options.sub_sub_command == "details":
        handle_details(proxy, options)
    elif options.sub_sub_command == "update":
        handle_update(proxy, options)
    else:
        # Fallback to "list"
        handle_list(proxy, options)
