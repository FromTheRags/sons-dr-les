cmake_minimum_required(VERSION 3.21)
project(sons-droles LANGUAGES CXX C)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Check bundled cmake/sdl3 vendor directories first on Windows
set(SDL3_VENDOR_DIR "${CMAKE_CURRENT_SOURCE_DIR}/cmake/sdl3")
if(EXISTS "${SDL3_VENDOR_DIR}/SDL3")
    list(APPEND CMAKE_PREFIX_PATH "${SDL3_VENDOR_DIR}/SDL3" "${SDL3_VENDOR_DIR}/SDL3_ttf")
endif()

# Try finding system / vendor SDL3 and SDL3_ttf
find_package(SDL3 CONFIG QUIET)
find_package(SDL3_ttf CONFIG QUIET)

# If not found via CONFIG, try find_package without CONFIG (e.g. FindPkgConfig)
if(NOT SDL3_FOUND OR NOT SDL3_ttf_FOUND)
    find_package(PkgConfig QUIET)
    if(PKG_CONFIG_FOUND)
        if(NOT SDL3_FOUND)
            pkg_check_modules(PKG_SDL3 QUIET sdl3)
            if(PKG_SDL3_FOUND)
                find_package(SDL3 QUIET)
            endif()
        endif()
        if(NOT SDL3_ttf_FOUND)
            pkg_check_modules(PKG_SDL3_TTF QUIET sdl3-ttf)
            if(PKG_SDL3_TTF_FOUND)
                find_package(SDL3_ttf QUIET)
            endif()
        endif()
    endif()
endif()

# Fallback on Windows: download official release VC zip via FetchContent if still not found
if(WIN32 AND (NOT SDL3_FOUND OR NOT SDL3_ttf_FOUND))
    include(FetchContent)
    if(NOT SDL3_FOUND)
        FetchContent_Declare(
            SDL3_prebuilt
            URL "https://github.com/libsdl-org/SDL/releases/download/release-3.2.0/SDL3-devel-3.2.0-VC.zip"
        )
        FetchContent_MakeAvailable(SDL3_prebuilt)
        list(APPEND CMAKE_PREFIX_PATH "${sdl3_prebuilt_SOURCE_DIR}")
        find_package(SDL3 CONFIG REQUIRED)
    endif()
    if(NOT SDL3_ttf_FOUND)
        FetchContent_Declare(
            SDL3_ttf_prebuilt
            URL "https://github.com/libsdl-org/SDL_ttf/releases/download/release-3.2.2/SDL3_ttf-devel-3.2.2-VC.zip"
        )
        FetchContent_MakeAvailable(SDL3_ttf_prebuilt)
        list(APPEND CMAKE_PREFIX_PATH "${sdl3_ttf_prebuilt_SOURCE_DIR}")
        find_package(SDL3_ttf CONFIG REQUIRED)
    endif()
endif()

# Fallback on Linux if still not found: FetchContent build from source
if(NOT SDL3_FOUND)
    include(FetchContent)
    FetchContent_Declare(
        SDL3
        GIT_REPOSITORY https://github.com/libsdl-org/SDL.git
        GIT_TAG release-3.2.0
    )
    FetchContent_MakeAvailable(SDL3)
endif()

if(NOT SDL3_ttf_FOUND)
    include(FetchContent)
    FetchContent_Declare(
        SDL3_ttf
        GIT_REPOSITORY https://github.com/libsdl-org/SDL_ttf.git
        GIT_TAG release-3.2.2
    )
    FetchContent_MakeAvailable(SDL3_ttf)
endif()

# Source files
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
    ${CMAKE_CURRENT_SOURCE_DIR}/source
    ${CMAKE_CURRENT_SOURCE_DIR}
)

target_link_libraries(sons-droles PRIVATE
    SDL3::SDL3
    SDL3_ttf::SDL3_ttf
)

if(MSVC)
    # Sources contain UTF-8 text ("Sons Drôles", "DÉFAITE !")
    target_compile_options(sons-droles PRIVATE /utf-8)
    # GUI app: no console window (SDL_main.h provides WinMain)
    set_target_properties(sons-droles PROPERTIES WIN32_EXECUTABLE TRUE)
endif()

if(WIN32 AND MINGW)
    target_link_options(sons-droles PRIVATE -mwindows -static-libgcc -static-libstdc++)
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

# On Windows, copy the SDL3 / SDL3_ttf DLLs next to the executable, wherever
# they were found (vendored cmake/sdl3, downloaded prebuilt, or MSYS2)
if(WIN32)
    add_custom_command(
        TARGET sons-droles POST_BUILD
        COMMAND "$<IF:$<BOOL:$<TARGET_RUNTIME_DLLS:sons-droles>>,${CMAKE_COMMAND};-E;copy_if_different;$<TARGET_RUNTIME_DLLS:sons-droles>;$<TARGET_FILE_DIR:sons-droles>,${CMAKE_COMMAND};-E;true>"
        COMMAND_EXPAND_LISTS
        COMMENT "Copying SDL3 runtime DLLs"
    )
endif()

# Install rules
install(TARGETS sons-droles DESTINATION bin)
install(DIRECTORY assets DESTINATION bin)
