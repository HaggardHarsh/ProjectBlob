cmake_minimum_required(VERSION 3.15)
project(blob_frontend CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# ─── Find Dependencies ───
find_package(SDL2 REQUIRED CONFIG)
if(DEFINED SDL2_VERSION AND SDL2_VERSION VERSION_LESS "2.0.18")
    message(FATAL_ERROR "Blob needs SDL 2.0.18 or newer for smooth geometry rendering")
endif()
find_package(gRPC CONFIG REQUIRED)
find_package(Protobuf CONFIG QUIET)
if(NOT TARGET protobuf::libprotobuf)
    find_package(Protobuf REQUIRED)
endif()

if(WIN32)
    add_compile_definitions(NOMINMAX WIN32_LEAN_AND_MEAN)
endif()
find_package(X11 QUIET)

# ─── Proto Generation ───
set(PROTO_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../proto")
set(PROTO_FILE "${PROTO_DIR}/blob_service.proto")
set(PROTO_SRC "${CMAKE_CURRENT_BINARY_DIR}/blob_service.pb.cc")
set(PROTO_HDR "${CMAKE_CURRENT_BINARY_DIR}/blob_service.pb.h")
set(GRPC_SRC "${CMAKE_CURRENT_BINARY_DIR}/blob_service.grpc.pb.cc")
set(GRPC_HDR "${CMAKE_CURRENT_BINARY_DIR}/blob_service.grpc.pb.h")

set(PROTOC $<TARGET_FILE:protobuf::protoc>)
set(GRPC_CPP_PLUGIN $<TARGET_FILE:gRPC::grpc_cpp_plugin>)

add_custom_command(
    OUTPUT ${PROTO_SRC} ${PROTO_HDR} ${GRPC_SRC} ${GRPC_HDR}
    COMMAND ${PROTOC}
    ARGS --grpc_out=${CMAKE_CURRENT_BINARY_DIR}
         --cpp_out=${CMAKE_CURRENT_BINARY_DIR}
         --plugin=protoc-gen-grpc=${GRPC_CPP_PLUGIN}
         -I ${PROTO_DIR}
         ${PROTO_FILE}
    DEPENDS ${PROTO_FILE}
    COMMENT "Generating gRPC/Protobuf C++ stubs"
)

# ─── Source Files ───
include_directories(${CMAKE_CURRENT_BINARY_DIR})
include_directories(src)

add_library(blob_protocol STATIC ${PROTO_SRC} ${GRPC_SRC})
target_link_libraries(blob_protocol PUBLIC gRPC::grpc++ gRPC::grpc protobuf::libprotobuf)

file(GLOB_RECURSE SRC_FILES
    "src/*.cpp"
    "src/*.h"
)

# ─── Executable ───
add_executable(blob_overlay ${SRC_FILES})
target_compile_definitions(blob_overlay PRIVATE SDL_MAIN_HANDLED)

target_link_libraries(blob_overlay
    SDL2::SDL2
    gRPC::grpc++
    gRPC::grpc
    protobuf::libprotobuf
    blob_protocol
)

if(X11_FOUND)
    target_compile_definitions(blob_overlay PRIVATE BLOB_HAVE_X11=1)
    target_include_directories(blob_overlay PRIVATE ${X11_INCLUDE_DIR})
    target_link_libraries(blob_overlay ${X11_LIBRARIES})
endif()

# ─── Compiler Warnings ───
if(MSVC)
    target_compile_options(blob_overlay PRIVATE /W4 /utf-8)
    # Deploy the compiler runtime beside the executable for PCs without VC Redist.
    set(CMAKE_INSTALL_SYSTEM_RUNTIME_LIBS_SKIP TRUE)
    set(CMAKE_INSTALL_OPENMP_LIBRARIES TRUE)
    include(InstallRequiredSystemLibraries)
    if(NOT CMAKE_INSTALL_SYSTEM_RUNTIME_LIBS)
        message(FATAL_ERROR "MSVC redistributable libraries were not found")
    endif()
    foreach(runtime IN LISTS CMAKE_INSTALL_SYSTEM_RUNTIME_LIBS)
        add_custom_command(TARGET blob_overlay POST_BUILD
            COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${runtime}" "$<TARGET_FILE_DIR:blob_overlay>"
            VERBATIM)
    endforeach()
else()
target_compile_options(blob_overlay PRIVATE
    -Wall -Wextra -Wpedantic
    -Wno-unused-parameter
    -Wno-unused-variable
)
endif()

add_executable(blob_ipc_smoke
    tests/grpc_client_smoke.cpp
    src/ipc/grpc_client.cpp
)
target_include_directories(blob_ipc_smoke PRIVATE ${CMAKE_CURRENT_BINARY_DIR} src)
target_link_libraries(blob_ipc_smoke blob_protocol)

enable_testing()
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    add_executable(blob_chat_launcher_smoke tests/chat_launcher_smoke.cpp src/app/chat_launcher.cpp)
    target_include_directories(blob_chat_launcher_smoke PRIVATE src)
    add_test(NAME blob_chat_launcher_smoke COMMAND blob_chat_launcher_smoke)
    add_test(NAME blob_video_backend_smoke COMMAND ${CMAKE_COMMAND}
        -DBLOB_OVERLAY=$<TARGET_FILE:blob_overlay>
        -P ${CMAKE_CURRENT_SOURCE_DIR}/tests/video_backend_smoke.cmake)
endif()
add_executable(blob_render_smoke
    tests/render_smoke.cpp
    src/blob/animation.cpp
    src/blob/physics.cpp
    src/overlay/renderer.cpp
)
target_include_directories(blob_render_smoke PRIVATE src)
target_link_libraries(blob_render_smoke SDL2::SDL2)
add_test(NAME blob_render_smoke COMMAND blob_render_smoke)
set_tests_properties(blob_render_smoke PROPERTIES ENVIRONMENT "SDL_VIDEODRIVER=dummy")

add_executable(blob_attachment_drop_smoke
    tests/attachment_drop_smoke.cpp src/overlay/input.cpp src/ipc/grpc_client.cpp)
target_include_directories(blob_attachment_drop_smoke PRIVATE ${CMAKE_CURRENT_BINARY_DIR} src)
target_link_libraries(blob_attachment_drop_smoke SDL2::SDL2 blob_protocol)
add_test(NAME blob_attachment_drop_smoke COMMAND blob_attachment_drop_smoke)

add_test(NAME blob_desktop_headless COMMAND blob_overlay --demo --frames 3)
set_tests_properties(blob_desktop_headless PROPERTIES ENVIRONMENT "SDL_VIDEODRIVER=dummy")

add_executable(blob_animation_smoke tests/animation_smoke.cpp src/app/settings.cpp
    src/blob/animation.cpp src/blob/physics.cpp)
target_include_directories(blob_animation_smoke PRIVATE src)
target_link_libraries(blob_animation_smoke SDL2::SDL2)
add_test(NAME blob_animation_smoke COMMAND blob_animation_smoke)

add_executable(blob_bubble_smoke tests/conversation_bubble_smoke.cpp src/ui/conversation_bubble.cpp)
target_include_directories(blob_bubble_smoke PRIVATE ${CMAKE_CURRENT_BINARY_DIR} src)
target_link_libraries(blob_bubble_smoke SDL2::SDL2 blob_protocol)
add_test(NAME blob_bubble_smoke COMMAND blob_bubble_smoke)
set_tests_properties(blob_bubble_smoke PROPERTIES ENVIRONMENT "SDL_VIDEODRIVER=dummy")

if(WIN32 AND TARGET SDL2::SDL2main)
    target_link_libraries(blob_render_smoke SDL2::SDL2main)
    target_link_libraries(blob_attachment_drop_smoke SDL2::SDL2main)
    target_link_libraries(blob_animation_smoke SDL2::SDL2main)
    target_link_libraries(blob_bubble_smoke SDL2::SDL2main)
endif()

if(WIN32)
    add_executable(blob_windows_launcher_smoke tests/windows_launcher_smoke.cpp src/app/chat_launcher.cpp)
    target_include_directories(blob_windows_launcher_smoke PRIVATE src)
    add_test(NAME blob_windows_launcher_smoke COMMAND blob_windows_launcher_smoke)
endif()
