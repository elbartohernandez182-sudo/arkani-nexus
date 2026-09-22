#!/bin/bash
cd ~/NEXUS/NEXUS-RAD
uvicorn main:app --host 127.0.0.1 --port 8090 --reload --ws none
