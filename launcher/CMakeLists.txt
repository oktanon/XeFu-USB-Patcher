cmake_minimum_required(VERSION 3.20)
project(xefu_usb_launcher C)

set(CMAKE_C_STANDARD 17)
set(CMAKE_C_STANDARD_REQUIRED ON)

add_executable(default main.c)
target_compile_options(default PRIVATE -Wall -Wextra -Werror)

xsdk_add_xex(default TITLE_ID 0x58454655 NAME "XeFu USB Launcher" VERSION 1.0.0.0)
