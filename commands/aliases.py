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
import yaml


def configure_parser(parser):
    sub = parser.add_subparsers(dest="sub_sub_command", help="Sub commands")
    sub.required = True

    # "add"
    aliases_add = sub.add_parser("add", help="Add an alias")
    aliases_add.add_argument("alias", help="Alias name")

    # "delete"
    aliases_del = sub.add_parser("delete", help="Delete an alias")
    aliases_del.add_argument("alias", help="Alias name")

    # "list"
    aliases_list = sub.add_parser("list", help="List available aliases")
    aliases_list.add_argument("--yaml", dest="output_format", default=None,
                              action="store_const", const="yaml",
                              help="Print as yaml")

    # "show"
    aliases_show = sub.add_parser("show", help="Show alias details")
    aliases_show.add_argument("alias", help="Alias")
    aliases_show.add_argument("--yaml", dest="output_format",
                              action="store_const", const="yaml",
                              default=None, help="Print as yaml")


def help():
    return "Manage aliases"


def handle_add(proxy, options):
    proxy.scheduler.aliases.add(options.alias)


def handle_delete(proxy, options):
    proxy.scheduler.aliases.delete(options.alias)


def handle_list(proxy, options):
    aliases = proxy.scheduler.aliases.list()
    if options.output_format == "yaml":
        print(yaml.dump(aliases).rstrip("\n"))
    else:
        print("Aliases:")
        for alias in aliases:
            print("* %s" % alias)


def handle_show(proxy, options):
    alias = proxy.scheduler.aliases.show(options.alias)
    if options.output_format == "yaml":
        print(yaml.dump(alias).rstrip("\n"))
    else:
        print("name        : %s" % alias["name"])
        print("device-types:")
        for dt in alias["device_types"]:
            print("* %s" % dt)


def handle(proxy, options, config):
    if options.sub_sub_command == "add":
        handle_add(proxy, options)
    elif options.sub_sub_command == "delete":
        handle_delete(proxy, options)
    elif options.sub_sub_command == "list":
        handle_list(proxy, options)
    elif options.sub_sub_command == "show":
        handle_show(proxy, options)
