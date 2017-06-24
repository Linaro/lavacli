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

    # "methods"
    sys_methods = sub.add_parser("methods", help="List methods")
    sys_sub = sys_methods.add_subparsers(dest="sub_sub_sub_command",
                                         help="Sub commands")
    sys_sub.required = True
    sys_sub.add_parser("list", help="List available methods")

    sys_help = sys_sub.add_parser("help", help="Method help")
    sys_help.add_argument("method", help="Method name")

    sys_signature = sys_sub.add_parser("signature", help="Method signature")
    sys_signature.add_argument("method", help="Method name")

    # "version"
    sub.add_parser("version", help="Return the server version")

    # "whoami"
    sub.add_parser("whoami", help="Return the current username")


def help():
    return "System information"


def handle_methods(proxy, options):
    if options.sub_sub_sub_command == "help":
        print(proxy.system.methodHelp(options.method))
    elif options.sub_sub_sub_command == "signature":
        print(proxy.system.methodSignature(options.method))
    else:
        # Fallback to "list"
        methods = proxy.system.listMethods()
        for method in methods:
            print(method)


def handle_version(proxy, options):
    print(proxy.system.version())


def handle_whoami(proxy, options):
    username = proxy.system.whoami()
    if username is None:
        print("<AnonymousUser>")
    else:
        print(username)


def handle(proxy, options, config):
    if options.sub_sub_command == "methods":
        handle_methods(proxy, options)
    elif options.sub_sub_command == "version":
        handle_version(proxy, options)
    elif options.sub_sub_command == "whoami":
        handle_whoami(proxy, options)
