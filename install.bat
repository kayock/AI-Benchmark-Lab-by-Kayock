@echo off
cd /d "%~dp0"
if exist .venv goto existing
if defined LAB_INSTALL_PYTHON (
    "%LAB_INSTALL_PYTHON%" -m venv .venv
) else (
    py -3 -m venv .venv
)
if errorlevel 1 exit /b 1
.venv\Scripts\python.exe -m pip install --only-binary=:all: -c constraints.txt --upgrade pip
if errorlevel 1 exit /b 1
.venv\Scripts\python.exe -m pip install --only-binary=:all: -c constraints.txt -r requirements.txt
if errorlevel 1 exit /b 1
.venv\Scripts\python.exe -m pip uninstall -y setuptools
if errorlevel 1 exit /b 1
.venv\Scripts\python.exe scripts\verify_install.py --record
exit /b %errorlevel%
:existing
if not exist .venv\.lab-install-complete goto unverified
if not exist .venv\Scripts\python.exe goto unverified
.venv\Scripts\python.exe scripts\verify_install.py
exit /b %errorlevel%
:unverified
echo Existing unverified .venv retained. Use a new application directory. 1>&2
exit /b 1
