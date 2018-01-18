#!/bin/sh
set -e

echo "Remove old sources"
rm -rf build
mkdir build
cd build

echo "Clone sources"
git clone https://git.linaro.org/lava/lavacli.git lavacli-src
cd lavacli-src
rm -rf .git gitignore

echo "Create the package"
ln -s lavacli/__main__.py .
python3 -m zipfile -c ../lavacli.zip .
cd ..
echo "#!/usr/bin/env python3.5" > lavacli
cat lavacli.zip >> lavacli
chmod +x lavacli
