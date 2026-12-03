cmake_minimum_required(VERSION 3.16)

# Use the same sensor drivers as the real firmware
set(EXTRA_COMPONENT_DIRS "${CMAKE_CURRENT_LIST_DIR}/../components")

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(sensor_tests)
