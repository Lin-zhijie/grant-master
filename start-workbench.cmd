@echo off
@chcp 65001 >nul
rem 启动器会先验证本机地址，错误诊断不会交给系统打开。
node "%~dp0workbench\launch.cjs" %*
exit /b %errorlevel%