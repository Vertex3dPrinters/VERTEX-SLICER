cmake_minimum_required(VERSION 3.15)
project(vertex_icon LANGUAGES CXX)
add_executable(vertex_icon raster.cpp)
target_include_directories(vertex_icon PRIVATE "${NANOSVG_INCLUDE_DIR}")
