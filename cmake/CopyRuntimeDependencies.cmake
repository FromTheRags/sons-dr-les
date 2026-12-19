if(NOT DEFINED EXECUTABLE OR NOT DEFINED DESTINATION OR NOT DEFINED MINGW_BIN_DIR)
    message(FATAL_ERROR "EXECUTABLE, DESTINATION, and MINGW_BIN_DIR must be set.")
endif()

if(POLICY CMP0207)
    cmake_policy(SET CMP0207 NEW)
endif()

# The build directory already holds copies of some MinGW DLLs (copied there
# post-build), so a DLL can be found both next to the executable and in
# MINGW_BIN_DIR. Collect those conflicts instead of failing, and pick one.
file(GET_RUNTIME_DEPENDENCIES
    EXECUTABLES "${EXECUTABLE}"
    DIRECTORIES "${MINGW_BIN_DIR}"
    RESOLVED_DEPENDENCIES_VAR RUNTIME_DEPENDENCIES
    UNRESOLVED_DEPENDENCIES_VAR UNRESOLVED_DEPENDENCIES
    CONFLICTING_DEPENDENCIES_PREFIX CONFLICTING
    PRE_EXCLUDE_REGEXES "^api-ms-.*" "^ext-ms-.*"
    # Case-insensitive: the system root may be reported as C:/Windows or C:/WINDOWS
    POST_EXCLUDE_REGEXES ".*[/\\\\][Ww][Ii][Nn][Dd][Oo][Ww][Ss][/\\\\][Ss][Yy][Ss][Tt][Ee][Mm]32[/\\\\].*"
)

if(UNRESOLVED_DEPENDENCIES)
    message(FATAL_ERROR "Unresolved runtime dependencies: ${UNRESOLVED_DEPENDENCIES}")
endif()

foreach(CONFLICT_NAME IN LISTS CONFLICTING_FILENAMES)
    list(GET CONFLICTING_${CONFLICT_NAME} 0 CONFLICT_PATH)
    message(STATUS "Using ${CONFLICT_PATH} for ${CONFLICT_NAME}")
    list(APPEND RUNTIME_DEPENDENCIES "${CONFLICT_PATH}")
endforeach()

foreach(DEPENDENCY IN LISTS RUNTIME_DEPENDENCIES)
    file(COPY "${DEPENDENCY}" DESTINATION "${DESTINATION}")
endforeach()
