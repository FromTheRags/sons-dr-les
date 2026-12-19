cmake_minimum_required(VERSION 3.16)
project(sons-droles LANGUAGES CXX C)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Version from the git tag (git describe), or -DSONS_DROLES_VERSION=...
if(NOT SONS_DROLES_VERSION)
    find_package(Git QUIET)
    if(GIT_FOUND)
        execute_process(
            COMMAND "${GIT_EXECUTABLE}" describe --tags --always --dirty
            WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
            OUTPUT_VARIABLE SONS_DROLES_VERSION
            OUTPUT_STRIP_TRAILING_WHITESPACE
            ERROR_QUIET
        )
    endif()
endif()
string(REGEX REPLACE "^v" "" SONS_DROLES_VERSION "${SONS_DROLES_VERSION}")
if(NOT SONS_DROLES_VERSION MATCHES "^[0-9]")
    # No tag reachable: "dev" or "dev-<commit>"
    if(SONS_DROLES_VERSION)
        set(SONS_DROLES_VERSION "dev-${SONS_DROLES_VERSION}")
    else()
        set(SONS_DROLES_VERSION "dev")
    endif()
    set(SONS_DROLES_VERSION_DISPLAY "${SONS_DROLES_VERSION}")
else()
    set(SONS_DROLES_VERSION_DISPLAY "v${SONS_DROLES_VERSION}")
endif()
string(REGEX MATCH "^[0-9]+(\\.[0-9]+)*" SONS_DROLES_VERSION_NUMERIC "${SONS_DROLES_VERSION}")
if(NOT SONS_DROLES_VERSION_NUMERIC)
    set(SONS_DROLES_VERSION_NUMERIC "0.0.0")
endif()
message(STATUS "Sons Drôles version: ${SONS_DROLES_VERSION_DISPLAY}")
# Read by the Inno Setup step (line 1: version, line 2: numeric version)
file(WRITE "${CMAKE_BINARY_DIR}/version.txt"
    "${SONS_DROLES_VERSION}\n${SONS_DROLES_VERSION_NUMERIC}\n")

# Architecture detection (x64 vs x86) for Windows prebuilt libraries
if(CMAKE_SIZEOF_VOID_P EQUAL 8)
    set(ARCH_DIR "x64")
else()
    set(ARCH_DIR "x86")
endif()

set(SDL12_VENDOR_DIR "${CMAKE_CURRENT_SOURCE_DIR}/cmake/sdl12")

# 1. Try finding system SDL 1.2
find_package(SDL QUIET)

# 2. Try finding system SDL_ttf
find_path(SDL_TTF_INCLUDE_DIR NAMES SDL_ttf.h
    PATH_SUFFIXES SDL include/SDL include
    PATHS
        ${SDL_INCLUDE_DIR}
        /usr/include/SDL
        /usr/local/include/SDL
        /opt/homebrew/include/SDL
        /opt/local/include/SDL
)

find_library(SDL_TTF_LIBRARY
    NAMES SDL_ttf SDL_ttf-static
    PATH_SUFFIXES lib
    PATHS
        /usr/lib
        /usr/local/lib
        /opt/homebrew/lib
        /opt/local/lib
)

# 3. Automatic fallback on Windows (CLion / Visual Studio / MinGW) using bundled cmake/sdl12
if(WIN32)
    if(NOT SDL_FOUND OR NOT SDL_INCLUDE_DIR OR NOT SDL_LIBRARY)
        set(SDL_INCLUDE_DIR "${SDL12_VENDOR_DIR}/include/SDL" CACHE PATH "SDL Include Dir" FORCE)
        find_library(SDL_LIBRARY_BUNDLED NAMES SDL PATHS "${SDL12_VENDOR_DIR}/lib/${ARCH_DIR}" NO_DEFAULT_PATH)
        set(SDL_LIBRARY "${SDL_LIBRARY_BUNDLED}" CACHE FILEPATH "SDL Library" FORCE)
        set(SDL_FOUND TRUE)
    endif()

    if(NOT SDL_TTF_INCLUDE_DIR)
        set(SDL_TTF_INCLUDE_DIR "${SDL12_VENDOR_DIR}/include/SDL" CACHE PATH "SDL TTF Include Dir" FORCE)
    endif()

    if(NOT SDL_TTF_LIBRARY)
        find_library(SDL_TTF_LIBRARY_BUNDLED NAMES SDL_ttf PATHS "${SDL12_VENDOR_DIR}/lib/${ARCH_DIR}" NO_DEFAULT_PATH)
        set(SDL_TTF_LIBRARY "${SDL_TTF_LIBRARY_BUNDLED}" CACHE FILEPATH "SDL TTF Library" FORCE)
    endif()
endif()

if(NOT SDL_TTF_INCLUDE_DIR OR NOT SDL_TTF_LIBRARY)
    find_package(PkgConfig QUIET)
    if(PKG_CONFIG_FOUND)
        pkg_check_modules(PKG_SDL_TTF QUIET SDL_ttf)
        if(PKG_SDL_TTF_FOUND)
            set(SDL_TTF_INCLUDE_DIR ${PKG_SDL_TTF_INCLUDE_DIRS})
            set(SDL_TTF_LIBRARY ${PKG_SDL_TTF_LIBRARIES})
        endif()
    endif()
endif()

if(NOT SDL_FOUND OR NOT SDL_LIBRARY)
    message(FATAL_ERROR "SDL 1.2 library not found. Please install libsdl1.2-dev or equivalent.")
endif()

if(NOT SDL_TTF_LIBRARY)
    message(FATAL_ERROR "SDL_ttf library not found. Please install libsdl-ttf2.0-dev or equivalent.")
endif()

# Source files from source/ directory
set(SOURCES
    source/main.cpp
    source/assets.cpp
    source/audio.cpp
    source/renderer.cpp
    source/game.cpp
)

# Windows icon resource
if(WIN32)
    if(MINGW OR MSVC)
        if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/icone.rc")
            list(APPEND SOURCES icone.rc)
        endif()
    endif()
endif()

# Executable target
add_executable(sons-droles ${SOURCES})

target_include_directories(sons-droles PRIVATE
    ${SDL_INCLUDE_DIR}
    ${SDL_TTF_INCLUDE_DIR}
    ${CMAKE_CURRENT_SOURCE_DIR}/source
    ${CMAKE_CURRENT_SOURCE_DIR}
)

target_link_libraries(sons-droles PRIVATE
    ${SDL_LIBRARY}
    ${SDL_TTF_LIBRARY}
)

target_compile_definitions(sons-droles PRIVATE
    "SONS_DROLES_VERSION=\"${SONS_DROLES_VERSION_DISPLAY}\""
)

if(MSVC)
    # Sources contain UTF-8 text ("Sons Drôles", "GAGNÉ !")
    target_compile_options(sons-droles PRIVATE /utf-8)
    # Stays a console app: in GUI mode the bundled SDLmain.lib redirects
    # stdout/stderr through the old CRT's __iob_func table and crashes.
endif()

if(WIN32)
    if(MSVC)
        find_library(LEGACY_STDIO_LIB legacy_stdio_definitions)
        if(LEGACY_STDIO_LIB)
            target_link_libraries(sons-droles PRIVATE ${LEGACY_STDIO_LIB})
        endif()
        find_library(SDLMAIN_LIBRARY NAMES SDLmain PATHS "${SDL12_VENDOR_DIR}/lib/${ARCH_DIR}" ${SDL_INCLUDE_DIR}/../lib)
        if(SDLMAIN_LIBRARY)
            target_link_libraries(sons-droles PRIVATE ${SDLMAIN_LIBRARY})
        endif()
    endif()
    if(MINGW)
        target_link_libraries(sons-droles PRIVATE mingw32)
        target_link_options(sons-droles PRIVATE -mwindows -static-libgcc -static-libstdc++)

        # Copy MinGW runtime DLLs next to the executable if present
        get_filename_component(MINGW_BIN_DIR "${CMAKE_CXX_COMPILER}" DIRECTORY)
        foreach(MINGW_DLL libgcc_s_seh-1.dll libstdc++-6.dll libwinpthread-1.dll)
            if(EXISTS "${MINGW_BIN_DIR}/${MINGW_DLL}")
                add_custom_command(
                    TARGET sons-droles POST_BUILD
                    COMMAND ${CMAKE_COMMAND} -E copy_if_different
                        "${MINGW_BIN_DIR}/${MINGW_DLL}"
                        "$<TARGET_FILE_DIR:sons-droles>/"
                    COMMENT "Copying MinGW runtime DLL ${MINGW_DLL}"
                )
            endif()
        endforeach()
    endif()
endif()

# Copy assets to output directory
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/assets")
    add_custom_command(
        TARGET sons-droles POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_directory
            "${CMAKE_CURRENT_SOURCE_DIR}/assets"
            "$<TARGET_FILE_DIR:sons-droles>/assets"
        COMMAND ${CMAKE_COMMAND} -E copy_directory
            "${CMAKE_CURRENT_SOURCE_DIR}/assets"
            "$<TARGET_FILE_DIR:sons-droles>"
        COMMENT "Copying assets directory and files to output"
    )
endif()

# On Windows, also copy bundled DLLs next to the executable
if(WIN32 AND EXISTS "${SDL12_VENDOR_DIR}/lib/${ARCH_DIR}")
    file(GLOB BUNDLED_DLLS CONFIGURE_DEPENDS "${SDL12_VENDOR_DIR}/lib/${ARCH_DIR}/*.dll")
    foreach(DLL_FILE ${BUNDLED_DLLS})
        add_custom_command(
            TARGET sons-droles POST_BUILD
            COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${DLL_FILE}"
                "$<TARGET_FILE_DIR:sons-droles>/"
            COMMENT "Copying runtime DLL ${DLL_FILE}"
        )
    endforeach()
endif()

# Install rules
install(TARGETS sons-droles DESTINATION bin)
install(DIRECTORY assets/ DESTINATION bin/assets)
install(DIRECTORY assets/ DESTINATION bin)
