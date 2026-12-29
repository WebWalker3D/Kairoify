# Copyright (c) 2026 WebWalker3D. Licensed under CPAL-1.0; see LICENSE.
cmake_minimum_required(VERSION 3.22)
project(kairoify_speech C CXX)
include(FetchContent)
FetchContent_Declare(whisper
    URL https://github.com/ggml-org/whisper.cpp/archive/refs/tags/v1.9.5.tar.gz
    URL_HASH SHA256=ff1a9053feb509ff9d7729703355541ae9690073a6b1c40eb692c962e0dc1720)
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(WHISPER_BUILD_EXAMPLES ON CACHE BOOL "" FORCE)
set(WHISPER_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(WHISPER_BUILD_SERVER OFF CACHE BOOL "" FORCE)
set(GGML_NATIVE OFF CACHE BOOL "" FORCE)
FetchContent_MakeAvailable(whisper)
configure_file("${whisper_SOURCE_DIR}/LICENSE" "${CMAKE_BINARY_DIR}/whisper-LICENSE" COPYONLY)
