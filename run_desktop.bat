@echo off
title ROXI Desktop AI Workstation
echo Starting ROXI Standalone Windows Application...
start "" "%~dp0src-tauri\target\x86_64-pc-windows-gnu\release\roxi.exe"
exit
