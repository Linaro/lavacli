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
    devices_details = sub.add_parser("details", help="Show device details")
    devices_details.add_argument("name", help="Name of the device")
    devices_list = sub.add_parser("list", help="List available devices")


def help():
    return "Manage devices"


def handle_details(proxy, options):
    device = proxy.scheduler.devices.details(options.name)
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


def handle(proxy, options):
    if options.sub_sub_command == "add":
        handle_add(proxy, options)
    elif options.sub_sub_command == "details":
        handle_details(proxy, options)
    else:
        handle_list(proxy, options)
