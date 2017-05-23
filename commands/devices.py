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

import argparse


def configure_parser(parser):
    sub = parser.add_subparsers(dest="sub_sub_command", help="Sub commands")
    devices_add = sub.add_parser("add", help="Add a device")

    devices_config = sub.add_parser("config", help="Device configuration")

    # "add"
    devices_config.add_argument("hostname", help="Hostname of the device")
    devices_config.add_argument("--raw", action="store_true", default=False,
                                help="Return the raw configuration. "
                                     "By default configuration is returned "
                                     "after the template rendering")

    # "details"
    devices_details = sub.add_parser("details", help="Details of a device")
    devices_details.add_argument("hostname", help="Hostname of the device")

    # "list"
    devices_list = sub.add_parser("list", help="List available devices")

    # "update"
    devices_update = sub.add_parser("update", help="Update device properties")
    devices_update.add_argument("hostname",
                                help="Hostname of the device")
    devices_update.add_argument("--description", default=None,
                                help="Update the description")
    display = devices_update.add_mutually_exclusive_group()
    display.add_argument("--public", default=None, action="store_true",
                         help="Make the device public")
    display.add_argument("--private", dest="public", action="store_false",
                         help="Make the device private")
    devices_update.add_argument("--status", default=None,
                                choices=["OFFLINE", "IDLE", "RUNNING",
                                         "OFFLINING", "RETIRED", "RESERVED"],
                                help="Update the device status")
    devices_update.add_argument("--health", default=None,
                                choices=["UNKNOWN", "PASS", "FAIL", "LOOPING"],
                                help="Update the device health status")
    devices_update.add_argument("--worker", default=None,
                                help="Update the worker")


def help():
    return "Manage devices"


def handle_config(proxy, options):
    config = proxy.scheduler.devices.config(options.hostname,
                                            options.raw)
    print(config)


def handle_details(proxy, options):
    device = proxy.scheduler.devices.details(options.hostname)
    print("name        : %s" % device["hostname"])
    print("device-type : %s" % device["device_type"])
    print("status      : %s" % device["status"])
    print("health      : %s" % device["health"])
    print("health job  : %s" % device["health_job"])
    print("description : %s" % device["description"])
    print("public      : %s" % device["public"])
    print("pipeline    : %s" % device["pipeline"])
    print("device-dict : %s" % bool(device["device_dict"]))
    print("worker      : %s" % device["worker"])
    print("current job : %s" % device["current_job"])


def handle_list(proxy, options):
    devices = proxy.scheduler.devices.list()
    for device in devices:
        # TODO: improve printing
        print(device)


def handle_update(proxy, options):
    proxy.scheduler.devices.update(options.hostname,
                                   options.status,
                                   options.health,
                                   options.description,
                                   options.worker,
                                   options.public)


def handle(proxy, options):
    if options.sub_sub_command == "add":
        handle_add(proxy, options)
    elif options.sub_sub_command == "config":
        handle_config(proxy, options)
    elif options.sub_sub_command == "details":
        handle_details(proxy, options)
    elif options.sub_sub_command == "update":
        handle_update(proxy, options)
    else:
        # Fallback to "list"
        handle_list(proxy, options)
