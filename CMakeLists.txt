cmake_minimum_required(VERSION 3.20)

project(FARM_Farm_to_Market_Supply_Optimization_Network VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_executable(farm_optimizer main.cpp)
target_compile_options(farm_optimizer PRIVATE
    $<$<CXX_COMPILER_ID:GNU,Clang>:-Wall;-Wextra;-Wpedantic;-Wconversion;-Wshadow>
)

include(CTest)
if(BUILD_TESTING)
    add_test(NAME native_optimizer_self_test COMMAND farm_optimizer --self-test)
endif()
