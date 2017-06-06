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
import csv
import sys
import yaml


def configure_parser(parser):
    sub = parser.add_subparsers(dest="sub_sub_command", help="Sub commands")
    sub.required = True

    # "add"
    devices_add = sub.add_parser("add", help="Add a device")
    devices_add.add_argument("hostname", help="Hostname of the device")
    devices_add.add_argument("--type", required=True, help="Device-type")
    devices_add.add_argument("--worker", required=True, help="Worker hostname")
    devices_add.add_argument("--description", default=None,
                             help="Device description")

    owner = devices_add.add_mutually_exclusive_group()
    owner.add_argument("--user", default=None, help="Device owner")
    owner.add_argument("--group", default=None, help="Device owner")

    devices_add.add_argument("--status", default=None,
                             choices=["OFFLINE", "IDLE", "RUNNING",
                                      "OFFLINING", "RETIRED", "RESERVED"],
                             help="Device status")
    devices_add.add_argument("--health", default=None,
                             choices=["UNKNOWN", "PASS", "FAIL", "LOOPING"],
                             help="Device health status")

    devices_add.add_argument("--private", action="store_true", default=False,
                             help="Private device, public by default")

    # "config"
    devices_config = sub.add_parser("config", help="Device configuration")
    config_sub = devices_config.add_subparsers(dest="sub_sub_sub_command",
                                               help="Sub commands")
    config_sub.required = True
    config_get = config_sub.add_parser("get",
                                       help="Get the device configuration")
    config_get.add_argument("hostname", help="Hostname of the device")
    config_get.add_argument("--raw", action="store_true", default=False,
                            help="Return the raw configuration. "
                                 "By default the template is rendered.")

    config_set = config_sub.add_parser("set",
                                       help="Set the device configuration")
    config_set.add_argument("hostname", help="Hostname of the device")
    config_set.add_argument("config", type=argparse.FileType('r'),
                            help="Configuration file")

    # "show"
    devices_show = sub.add_parser("show", help="Show device details")
    devices_show.add_argument("hostname", help="Device hostname")
    devices_show.add_argument("--yaml", dest="output_format",
                              action="store_const", const="yaml",
                              default=None, help="Print as yaml")

    # "list"
    devices_list = sub.add_parser("list", help="List available devices")
    devices_list_format = devices_list.add_mutually_exclusive_group()
    devices_list_format.add_argument("--csv", dest="output_format",
                                     action="store_const", const="csv",
                                     help="Print as CSV")
    devices_list_format.add_argument("--yaml", dest="output_format",
                                     action="store_const", const="yaml",
                                     help="Print as yaml")

    # "tags"
    devices_tags = sub.add_parser("tags", help="Manage tags")
    tags_sub = devices_tags.add_subparsers(dest="sub_sub_sub_command",
                                           help="Sub commands")
    tags_sub.required = True
    tags_add = tags_sub.add_parser("add", help="Add a tag")
    tags_add.add_argument("hostname", help="Hostname of the device")
    tags_add.add_argument("tag", help="Name of the tag")

    tags_list = tags_sub.add_parser("list", help="List tags")
    tags_list.add_argument("hostname", help="Hostname of the device")
    tags_list.add_argument("--yaml", dest="output_format",
                           action="store_const", const="yaml",
                           help="Print as yaml")

    tags_del = tags_sub.add_parser("delete", help="Remove a tag")
    tags_del.add_argument("hostname", help="Hostname of the device")
    tags_del.add_argument("tag", help="Name of the tag")

    # "update"
    devices_update = sub.add_parser("update", help="Update device properties")
    devices_update.add_argument("hostname",
                                help="Hostname of the device")
    devices_update.add_argument("--worker", default=None,
                                help="Update the worker")
    devices_update.add_argument("--description", default=None,
                                help="Update the description")

    owner = devices_update.add_mutually_exclusive_group()
    owner.add_argument("--user", default=None, help="Device owner")
    owner.add_argument("--group", default=None, help="Device owner")

    devices_update.add_argument("--status", default=None,
                                choices=["OFFLINE", "IDLE", "RUNNING",
                                         "OFFLINING", "RETIRED", "RESERVED"],
                                help="Update the device status")
    devices_update.add_argument("--health", default=None,
                                choices=["UNKNOWN", "PASS", "FAIL", "LOOPING"],
                                help="Update the device health status")

    display = devices_update.add_mutually_exclusive_group()
    display.add_argument("--public", default=None, action="store_true",
                         help="Make the device public")
    display.add_argument("--private", dest="public", action="store_false",
                         help="Make the device private")


def help():
    return "Manage devices"


def handle_add(proxy, options):
    proxy.scheduler.devices.add(options.hostname, options.type,
                                options.worker, options.user,
                                options.group, not options.private,
                                options.status, options.health,
                                options.description)


def handle_config(proxy, options):
    if options.sub_sub_sub_command == "get":
        config = proxy.scheduler.devices.get_config(options.hostname,
                                                    options.raw)
        print(str(config).rstrip("\n"))
    else:
        config = options.config.read()
        ret = proxy.scheduler.devices.set_config(options.hostname,
                                                 config)
        # TODO: return the right value
        if not ret:
            print("Unable to set the configuration")


def handle_show(proxy, options):
    device = proxy.scheduler.devices.show(options.hostname)

    if options.output_format == "yaml":
        print(yaml.dump(device).rstrip("\n"))
    else:
        print("name        : %s" % device["hostname"])
        print("device-type : %s" % device["device_type"])
        print("status      : %s" % device["status"])
        print("user        : %s" % device["user"])
        print("group       : %s" % device["group"])
        print("health      : %s" % device["health"])
        print("health job  : %s" % device["health_job"])
        print("description : %s" % device["description"])
        print("public      : %s" % device["public"])
        print("pipeline    : %s" % device["pipeline"])
        print("device-dict : %s" % device["has_device_dict"])
        print("worker      : %s" % device["worker"])
        print("current job : %s" % device["current_job"])
        print("tags        : %s" % device["tags"])


def handle_list(proxy, options):
    devices = proxy.scheduler.devices.list()

    if options.output_format == "csv":
        writer = csv.DictWriter(sys.stdout, ["hostname", "type", "status", "current_job", "pipeline"])
        writer.writeheader()
        for device in devices:
            writer.writerow(device)
    elif options.output_format == "yaml":
        print(yaml.dump(devices).rstrip("\n"))
    else:
        for device in devices:
            print("%s (%s): %s" % (device["hostname"], device["type"], device["status"]))


def handle_tags(proxy, options):
    if options.sub_sub_sub_command == "add":
        proxy.scheduler.devices.tags.add(options.hostname, options.tag)
    elif options.sub_sub_sub_command == "delete":
        proxy.scheduler.devices.tags.delete(options.hostname, options.tag)
    else:
        tags = proxy.scheduler.devices.tags.list(options.hostname)
        if options.output_format == "yaml":
            print(yaml.dump(tags).rstrip("\n"))
        else:
            print(tags)


def handle_update(proxy, options):
    proxy.scheduler.devices.update(options.hostname, options.worker,
                                   options.user, options.group,
                                   options.public, options.status,
                                   options.health, options.description)


def handle(proxy, options):
    if options.sub_sub_command == "add":
        handle_add(proxy, options)
    elif options.sub_sub_command == "config":
        handle_config(proxy, options)
    elif options.sub_sub_command == "list":
        handle_list(proxy, options)
    elif options.sub_sub_command == "show":
        handle_show(proxy, options)
    elif options.sub_sub_command == "tags":
        handle_tags(proxy, options)
    elif options.sub_sub_command == "update":
        handle_update(proxy, options)
