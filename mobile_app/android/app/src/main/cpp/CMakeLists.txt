cmake_minimum_required(VERSION 3.22.1)
project(nllb_ort LANGUAGES CXX)

add_library(nllb_ort SHARED
    nllb_ort.cpp
)

target_include_directories(nllb_ort PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/ort_headers
)

find_library(log-lib log)

target_link_libraries(nllb_ort
    ${CMAKE_DL_LIBS}
    ${log-lib}
)
