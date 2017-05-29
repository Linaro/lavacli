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

    # "add"
    dt_add = sub.add_parser("add", help="Add a device type")
    dt_add.add_argument("name", help="Name of the device-type")
    dt_add.add_argument("--description", default=None,
                        help="Device-type description")
    dt_add.add_argument("--owners-only", action="store_true", default=False,
                        help="Devices are only visible to owners")
    dt_health = dt_add.add_argument_group("health check")
    dt_health.add_argument("--health-frequency", default=24,
                           help="How often to run health checks.")
    dt_health.add_argument("--health-denominator", default="hours",
                           choices=["hours", "jobs"],
                           help="Initiate health checks by hours or by jobs.")

    # "details"
    dt_details = sub.add_parser("details", help="Show device-type details")
    dt_details.add_argument("name", help="Name of the device-type")

    # "list"
    dt_list = sub.add_parser("list", help="List available device-types")
    dt_list.add_argument("--all", "-a", dest="show_all",
                         default=False, action="store_true",
                         help="Show all device types in the database, "
                              "including non-installed ones")


def help():
    return "Manage device-types"


def handle_add(proxy, options):
    pass


def handle_details(proxy, options):
    dt = proxy.scheduler.device_types.details(options.name)
    print("name            : %s" % dt["name"])
    print("description     : %s" % dt["description"])
    print("display         : %s" % dt["display"])
    print("public          : %s" % dt["owners_only"])
    print("health disabled : %s" % dt["health_disabled"])
    print("aliases         : %s" % dt["aliases"])
    print("devices         : %s" % dt["devices"])


def handle_list(proxy, options):
    device_types = proxy.scheduler.device_types.list(options.show_all)
    for dt in device_types:
        # TODO: improve printing
        print(dt)


def handle(proxy, options):
    if options.sub_sub_command == "add":
        handle_add(proxy, options)
    elif options.sub_sub_command == "details":
        handle_details(proxy, options)
    else:
        handle_list(proxy, options)
