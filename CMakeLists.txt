cmake_minimum_required(VERSION 3.22)

# Mac: one universal build (Apple Silicon and Intel) that runs on macOS 10.13 and newer.
# Must be set before project(); ignored on other systems.
if(CMAKE_HOST_APPLE)
    set(CMAKE_OSX_DEPLOYMENT_TARGET "10.13" CACHE STRING "Oldest macOS version the plugin runs on")
    set(CMAKE_OSX_ARCHITECTURES "arm64;x86_64" CACHE STRING "Mac architectures to build")
endif()

project(Anbu VERSION 2.0.0 LANGUAGES C CXX)
# The release label (what the launcher and the installer show). project() only takes numbers, so a pre-release
# suffix lives here; .github/workflows/build.yml publishes exactly this version.
set(ANBU_RELEASE_VERSION "2.0.0-beta.4")

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

# Static MSVC runtime: no Visual C++ Redistributable needed on the target machine.
if(MSVC)
    set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
endif()

# JUCE: local folder (ANBU_JUCE_DIR) or fetched automatically from GitHub
if(ANBU_JUCE_DIR)
    add_subdirectory(${ANBU_JUCE_DIR} juce_build)
else()
    include(FetchContent)
    FetchContent_Declare(JUCE
        GIT_REPOSITORY https://github.com/juce-framework/JUCE.git
        GIT_TAG        8.0.8
        GIT_SHALLOW    TRUE)
    FetchContent_MakeAvailable(JUCE)
endif()

# 4 UI KIT (design system: top bar, preset menu, control behaviour, typography, vendor metadata).
# Pinned to kit 1.4.0. A local checkout can be given with -DFOUR_UI_KIT_DIR=<path>.
set(FOUR_UI_KIT_SHA 8bdbd35ac7606585ab0ab4f8bddad0792478912f)   # kit 1.6.0 proposed on top of 1.5.0 (smoked-glass bar), branch claude/laughing-cori-xumalm
if(NOT FOUR_UI_KIT_DIR)
    include(FetchContent)
    FetchContent_Declare(FourUiKit
        GIT_REPOSITORY https://github.com/R4N-WAV/4-UI-KIT.git
        GIT_TAG        ${FOUR_UI_KIT_SHA})
    FetchContent_MakeAvailable(FourUiKit)
    set(FOUR_UI_KIT_DIR ${fouruikit_SOURCE_DIR})
endif()
juce_add_module(${FOUR_UI_KIT_DIR}/juce/four_ui)
include(${FOUR_UI_KIT_DIR}/generated/metadata/Anbu.cmake)    # vendor 4 Audio, code 4Aud, com.fouraudio.anbu, categories

set(ANBU_COMMON_DEFS
    ANBU_VERSION_STRING="${ANBU_RELEASE_VERSION}"
    JUCE_WEB_BROWSER=0
    JUCE_USE_CURL=0
    JUCE_REPORT_APP_USAGE=0
    JUCE_VST3_CAN_REPLACE_VST2=0)

if(UNIX AND NOT APPLE)   # only for test builds in the Linux build environment
    list(APPEND ANBU_COMMON_DEFS
        JUCE_USE_XRANDR=0 JUCE_USE_XINERAMA=0 JUCE_USE_XCURSOR=0
        JUCE_USE_XRENDER=0 JUCE_USE_XSHM=0 JUCE_ALSA=0 JUCE_JACK=0)
endif()

# Windows: VST3. Mac: VST3 and Audio Unit (Logic Pro, GarageBand and other AU hosts).
set(ANBU_FORMATS VST3)
if(APPLE)
    list(APPEND ANBU_FORMATS AU)
endif()

# The 4 (owner's master artwork, private: never committed to this public repo). If Resources/brand/4_master.png is
# present (a local copy, or CI's ANBU_MARK_4_PNG_B64 secret), the kit's own tools/make_mark_variants.py makes the white
# and black versions (colour change only, alpha verified) at configure time.
option(ANBU_REQUIRE_MARK "Fail the configure when the 4 cannot be embedded (release builds)" OFF)
set(ANBU_MARK_SEVERITY WARNING)
if(ANBU_REQUIRE_MARK)
    set(ANBU_MARK_SEVERITY FATAL_ERROR)
endif()
set(ANBU_MARK_MASTER ${CMAKE_CURRENT_SOURCE_DIR}/Resources/brand/4_master.png)
if(EXISTS ${ANBU_MARK_MASTER})
    find_package(Python3 COMPONENTS Interpreter)
    if(Python3_FOUND)
        set(_mk ${CMAKE_CURRENT_BINARY_DIR}/mark_variants)
        execute_process(COMMAND ${Python3_EXECUTABLE} -I ${FOUR_UI_KIT_DIR}/tools/make_mark_variants.py ${ANBU_MARK_MASTER} ${_mk}
                        RESULT_VARIABLE _mk_rc OUTPUT_VARIABLE _mk_out ERROR_VARIABLE _mk_err)
        message(STATUS "The 4: ${_mk_out}${_mk_err}")
        if(_mk_rc EQUAL 0)
            file(COPY_FILE ${_mk}/4_white.png ${CMAKE_CURRENT_SOURCE_DIR}/Resources/brand/mark_4_white.png ONLY_IF_DIFFERENT)
            file(COPY_FILE ${_mk}/4_black.png ${CMAKE_CURRENT_SOURCE_DIR}/Resources/brand/mark_4_black.png ONLY_IF_DIFFERENT)
        else()
            message(${ANBU_MARK_SEVERITY} "make_mark_variants.py failed: the top bar will have no 4")
        endif()
    endif()
endif()
if(NOT EXISTS ${CMAKE_CURRENT_SOURCE_DIR}/Resources/brand/mark_4_white.png)
    message(${ANBU_MARK_SEVERITY} "The 4 is not supplied (Resources/brand): this build's top bar shows no mark. Not for release.")
endif()

# The rendered face (tools/face/assets.py) and, when the owner has supplied them, the two colour versions of the 4
# (made by the kit's tools/make_mark_variants.py; private, not in git: Resources/brand/mark_4_white.png, mark_4_black.png)
file(GLOB ANBU_GUI_FILES CONFIGURE_DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/Resources/face/* ${CMAKE_CURRENT_SOURCE_DIR}/Resources/brand/mark_4_*.png)
juce_add_binary_data(AnbuGui HEADER_NAME BinaryData.h NAMESPACE BinaryData SOURCES ${ANBU_GUI_FILES})
set_target_properties(AnbuGui PROPERTIES POSITION_INDEPENDENT_CODE ON)

juce_add_plugin(Anbu
    ${FOUR_ANBU_JUCE_ARGS}
    FORMATS                     ${ANBU_FORMATS}
    COPY_PLUGIN_AFTER_BUILD     FALSE
    VERSION                     ${PROJECT_VERSION})

target_sources(Anbu PRIVATE Source/PluginProcessor.cpp Source/PluginEditor.cpp Source/Presets.cpp)
target_include_directories(Anbu PRIVATE ${FOUR_UI_KIT_DIR}/generated)
target_include_directories(Anbu PRIVATE Source)
target_compile_definitions(Anbu PUBLIC ${ANBU_COMMON_DEFS})
target_link_libraries(Anbu
    PRIVATE AnbuGui four_ui juce::juce_audio_utils juce::juce_dsp
    PUBLIC juce::juce_recommended_config_flags juce::juce_recommended_lto_flags juce::juce_recommended_warning_flags)

# Offline renderer: runs the real plugin processor over a raw float32 stereo file (for measurements)
option(ANBU_BUILD_TOOLS "Build the offline render tool" OFF)
if(ANBU_BUILD_TOOLS)
    juce_add_console_app(AnbuRender PRODUCT_NAME "AnbuRender")
    target_sources(AnbuRender PRIVATE Tests/AnbuRender.cpp Source/PluginProcessor.cpp Source/PluginEditor.cpp Source/Presets.cpp)
    target_include_directories(AnbuRender PRIVATE Source ${FOUR_UI_KIT_DIR}/generated)
    target_compile_definitions(AnbuRender PRIVATE ${ANBU_COMMON_DEFS} JUCE_MODAL_LOOPS_PERMITTED=0)
    target_link_libraries(AnbuRender PRIVATE AnbuGui four_ui juce::juce_audio_utils juce::juce_dsp juce::juce_recommended_config_flags)
endif()

# Robustness checks (sample rates, block sizes, layouts, automation, latency, state); run in CI
if(ANBU_BUILD_TOOLS)
    juce_add_console_app(AnbuStress PRODUCT_NAME "AnbuStress")
    target_sources(AnbuStress PRIVATE Tests/AnbuStress.cpp Source/PluginProcessor.cpp Source/PluginEditor.cpp Source/Presets.cpp)
    target_include_directories(AnbuStress PRIVATE Source ${FOUR_UI_KIT_DIR}/generated)
    target_compile_definitions(AnbuStress PRIVATE ${ANBU_COMMON_DEFS} JUCE_MODAL_LOOPS_PERMITTED=0)
    target_link_libraries(AnbuStress PRIVATE AnbuGui four_ui juce::juce_audio_utils juce::juce_dsp juce::juce_recommended_config_flags)
endif()

option(ANBU_BUILD_SNAPSHOT "Build the headless editor snapshot tool" OFF)
if(ANBU_BUILD_SNAPSHOT)
    juce_add_console_app(AnbuSnapshot PRODUCT_NAME "AnbuSnapshot")
    target_sources(AnbuSnapshot PRIVATE Tests/AnbuSnapshot.cpp Source/PluginProcessor.cpp Source/PluginEditor.cpp Source/Presets.cpp)
    target_include_directories(AnbuSnapshot PRIVATE Source ${FOUR_UI_KIT_DIR}/generated)
    target_compile_definitions(AnbuSnapshot PRIVATE ${ANBU_COMMON_DEFS} JUCE_MODAL_LOOPS_PERMITTED=1)
    target_link_libraries(AnbuSnapshot PRIVATE AnbuGui four_ui juce::juce_audio_utils juce::juce_dsp juce::juce_recommended_config_flags)
endif()

# beta.2 unit checks: Color candidate B residual and the two-state smoother against the Data Pack tables (JUCE-free)
if(ANBU_BUILD_TOOLS)
    add_executable(Beta2Unit Tests/Beta2Unit.cpp)
    target_include_directories(Beta2Unit PRIVATE Source)
endif()

# callback-time benchmark (harness only)
if(ANBU_BUILD_TOOLS)
    juce_add_console_app(AnbuBench PRODUCT_NAME "AnbuBench")
    target_sources(AnbuBench PRIVATE Tests/AnbuBench.cpp Source/PluginProcessor.cpp Source/PluginEditor.cpp Source/Presets.cpp)
    target_include_directories(AnbuBench PRIVATE Source ${FOUR_UI_KIT_DIR}/generated)
    target_compile_definitions(AnbuBench PRIVATE ${ANBU_COMMON_DEFS} JUCE_MODAL_LOOPS_PERMITTED=0)
    target_link_libraries(AnbuBench PRIVATE AnbuGui four_ui juce::juce_audio_utils juce::juce_dsp juce::juce_recommended_config_flags)
endif()

# Partition-invariance probe (harness only)
if(ANBU_BUILD_TOOLS)
    juce_add_console_app(AnbuPartition PRODUCT_NAME "AnbuPartition")
    target_sources(AnbuPartition PRIVATE Tests/AnbuPartition.cpp Source/PluginProcessor.cpp Source/PluginEditor.cpp Source/Presets.cpp)
    target_include_directories(AnbuPartition PRIVATE Source ${FOUR_UI_KIT_DIR}/generated)
    target_compile_definitions(AnbuPartition PRIVATE ${ANBU_COMMON_DEFS} JUCE_MODAL_LOOPS_PERMITTED=0)
    target_link_libraries(AnbuPartition PRIVATE AnbuGui four_ui juce::juce_audio_utils juce::juce_dsp juce::juce_recommended_config_flags)
endif()
