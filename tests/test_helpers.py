# vim: set ts=4

# Copyright 2018 Rémi Duraffort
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

import xmlrpc.client

from lavacli.utils import VERSION_LATEST, binary2str, parse_version


def test_parse_version():
    assert parse_version("2018.5.post1-2~bpo9+1.1debian9.1") == (2018, 5)  # nosec
    assert parse_version("2018.5.post1-1+stretch") == (2018, 5)  # nosec
    assert parse_version("2019.1-1-1") == (2019, 1)  # nosec
    assert parse_version("2019.1.post2-1+stretch") == (2019, 1)  # nosec
    assert parse_version("2019.01.post2-1+stretch") == (2019, 1)  # nosec


def test_parse_version_errors():
    assert parse_version(1) == VERSION_LATEST  # nosec
    assert parse_version("201812") == VERSION_LATEST  # nosec


def test_binary2str():
    # The server sends files as bytes: they are received as Binary, whose
    # str() would decode them as latin-1.
    data = "device — élan\n"
    assert binary2str(xmlrpc.client.Binary(data.encode("utf-8"))) == data  # nosec
    assert binary2str(data.encode("utf-8")) == data  # nosec
    # Older servers sending a plain string are left untouched.
    assert binary2str(data) == data  # nosec
