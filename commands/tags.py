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
    sub.required = True

    # "add"
    tags_add = sub.add_parser("add", help="Add a tag")
    tags_add.add_argument("tag", help="Tag name")
    tags_add.add_argument("--description", default=None,
                          help="Tag description")

    # "list"
    sub.add_parser("list", help="List tags")

    # "rm"
    tags_rm = sub.add_parser("rm", help="Remove a tag")
    tags_rm.add_argument("tag", help="Tag name")


def help():
    return "Manage tags"


def handle_add(proxy, options):
    proxy.scheduler.tags.add(options.tag, options.description)


def handle_list(proxy, options):
    tags = proxy.scheduler.tags.list()
    for tag in tags:
        # TODO: improve printing
        print(tag)


def handle_rm(proxy, options):
    proxy.scheduler.tags.rm(options.tag)


def handle(proxy, options):
    if options.sub_sub_command == "add":
        handle_add(proxy, options)
    elif options.sub_sub_command == "rm":
        handle_rm(proxy, options)
    else:
        # Fallback to "list"
        handle_list(proxy, options)
