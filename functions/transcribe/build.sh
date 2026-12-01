#!/bin/bash
set -e

virtualenv --without-pip virtualenv
pip install --only-binary=:all: -r requirements.txt --target virtualenv/lib/python3.13/site-packages
